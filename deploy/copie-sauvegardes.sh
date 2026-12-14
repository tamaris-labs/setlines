#!/bin/sh
# Copie hors du serveur des sauvegardes chiffrées du kit (1.0.7), vers un stockage S3 (OVH,
# Scaleway, AWS, MinIO sur site…) ou un serveur SFTP, par rclone. Lancée par backup-loop.sh après
# chaque sauvegarde réussie, dans le conteneur « backup » ; réglée à l'installation (installer.sh).
# Reprend la copie du VPS de démonstration (deploy/ovh/envoyer-sauvegardes.sh), qui ne change pas.
#
#   SETLINE_COPIE              vide : aucune copie (rien n'est touché) ; s3 ; sftp
#   SETLINE_COPIE_JOURS        conservation sur la destination, en jours (défaut : 90)
#   S3   : SETLINE_COPIE_S3_ENDPOINT (https), SETLINE_COPIE_S3_REGION, SETLINE_COPIE_S3_BUCKET
#          (seau, suivi d'un dossier au besoin : seau/setlines), SETLINE_COPIE_S3_ACCESS_KEY,
#          SETLINE_COPIE_S3_SECRET_KEY
#   SFTP : SETLINE_COPIE_SFTP_HOST, SETLINE_COPIE_SFTP_PORT (défaut 22), SETLINE_COPIE_SFTP_USER,
#          SETLINE_COPIE_SFTP_PATH ; clé privée /copie/cle et empreinte du serveur
#          /copie/known_hosts (dossier « copie » du kit, monté en lecture seule)
#
# Seules les archives chiffrées (setline-*.tar.enc) partent ; une archive en clair arrête tout.
# État lu par l'agent et la console, sans destination ni secret : etat/copie.json (date de la
# dernière copie réussie, nombre d'archives là-bas, dernière erreur). Les accès ne sont jamais
# écrits dans un fichier ni dans le journal : rclone les lit dans son environnement.
set -eu
DIR=${BACKUP_DIR:-/backups}
ETAT=$DIR/etat
JOURS=${SETLINE_COPIE_JOURS:-90}
MODE=${SETLINE_COPIE:-}

[ -n "$MODE" ] || exit 0

etat() { # <date de la dernière réussite> <archives> <erreur>
  mkdir -p "$ETAT"
  erreur=$(printf '%s' "$3" | tr '\n\r\t' '   ' | tr -d '[:cntrl:]' | tr -d '"\134' | cut -c1-200)
  printf '{"date": %s, "archives": %s, "mode": "%s", "essai": "%s", "erreur": %s}\n' \
    "$([ -n "$1" ] && printf '"%s"' "$1" || echo null)" "${2:-null}" "$MODE" \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$([ -n "$erreur" ] && printf '"%s"' "$erreur" || echo null)" \
    > "$ETAT/.copie.tmp"
  chmod 644 "$ETAT/.copie.tmp"
  mv "$ETAT/.copie.tmp" "$ETAT/copie.json"
}
masquer() { # ni clé ni destination dans un message, même citées par rclone
  hote=${SETLINE_COPIE_S3_ENDPOINT:-}; hote=${hote#https://}
  awk -v l="${SETLINE_COPIE_S3_SECRET_KEY:-}|${SETLINE_COPIE_S3_ACCESS_KEY:-}|${hote%%/*}|${SETLINE_COPIE_S3_BUCKET:-}|${SETLINE_COPIE_SFTP_HOST:-}|${SETLINE_COPIE_SFTP_PATH:-}|${SETLINE_COPIE_SFTP_USER:-}" '
    BEGIN { n = split(l, v, "|") }
    function cacher(k) { if (length(k) < 4) return; while ((i = index($0, k)) > 0) $0 = substr($0, 1, i - 1) "***" substr($0, i + length(k)) }
    { for (j = 1; j <= n; j++) cacher(v[j]); print }'
}
precedente() { sed -n 's/.*"date": "\([^"]*\)".*/\1/p' "$ETAT/copie.json" 2>/dev/null || true; }
echec() {
  msg=$(printf '%s' "$1" | masquer)
  echo "ÉCHEC de la copie hors du serveur : $msg" >&2
  etat "$(precedente)" "" "$msg"
  exit 1
}

command -v rclone >/dev/null 2>&1 || echec "rclone absent de l'image de sauvegarde"
case "$JOURS" in '' | *[!0-9]*) echec "SETLINE_COPIE_JOURS doit être un nombre de jours" ;; esac
if find "$DIR" -maxdepth 1 -name 'setline-*.tar' -type f | grep -q .; then
  echec "archives NON chiffrées dans le dossier des sauvegardes : renseignez BACKUP_PASSPHRASE"
fi

# Destination « copie » de rclone, décrite par l'environnement (aucun fichier de configuration)
export RCLONE_CONFIG=/dev/null
case "$MODE" in
  s3)
    for v in ENDPOINT BUCKET ACCESS_KEY SECRET_KEY; do
      eval "[ -n \"\${SETLINE_COPIE_S3_$v:-}\" ]" || echec "SETLINE_COPIE_S3_$v manquant dans .env"
    done
    case "$SETLINE_COPIE_S3_ENDPOINT" in https://*) ;; *) echec "adresse S3 en https attendue" ;; esac
    export RCLONE_CONFIG_COPIE_TYPE=s3 RCLONE_CONFIG_COPIE_PROVIDER=Other
    export RCLONE_CONFIG_COPIE_ENDPOINT="$SETLINE_COPIE_S3_ENDPOINT"
    export RCLONE_CONFIG_COPIE_REGION="${SETLINE_COPIE_S3_REGION:-}"
    export RCLONE_CONFIG_COPIE_ACCESS_KEY_ID="$SETLINE_COPIE_S3_ACCESS_KEY"
    export RCLONE_CONFIG_COPIE_SECRET_ACCESS_KEY="$SETLINE_COPIE_S3_SECRET_KEY"
    # Pas de création de seau ni de lecture des droits : une clé limitée à ce seau suffit
    export RCLONE_CONFIG_COPIE_NO_CHECK_BUCKET=true
    DEST="copie:${SETLINE_COPIE_S3_BUCKET%/}"
    ;;
  sftp)
    for v in HOST USER PATH; do
      eval "[ -n \"\${SETLINE_COPIE_SFTP_$v:-}\" ]" || echec "SETLINE_COPIE_SFTP_$v manquant dans .env"
    done
    [ -r /copie/cle ] || echec "clé SSH absente : copie/cle dans le dossier du kit"
    # Empreinte du serveur exigée : jamais d'envoi à un serveur qu'on n'a pas reconnu
    [ -s /copie/known_hosts ] || echec "empreinte du serveur absente : copie/known_hosts (installer.sh)"
    export RCLONE_CONFIG_COPIE_TYPE=sftp
    export RCLONE_CONFIG_COPIE_HOST="$SETLINE_COPIE_SFTP_HOST"
    export RCLONE_CONFIG_COPIE_PORT="${SETLINE_COPIE_SFTP_PORT:-22}"
    export RCLONE_CONFIG_COPIE_USER="$SETLINE_COPIE_SFTP_USER"
    export RCLONE_CONFIG_COPIE_KEY_FILE=/copie/cle
    export RCLONE_CONFIG_COPIE_KNOWN_HOSTS_FILE=/copie/known_hosts
    export RCLONE_CONFIG_COPIE_SHELL_TYPE=none
    DEST="copie:${SETLINE_COPIE_SFTP_PATH%/}"
    ;;
  *) echec "SETLINE_COPIE inconnu : s3, sftp ou vide" ;;
esac

journal=$(mktemp)
trap 'rm -f "$journal"' EXIT
garder() { # <commande rclone…> : sortie gardée pour le message d'échec, jamais les accès
  "$@" > "$journal" 2>&1 || { tail -n 3 "$journal" | masquer >&2; return 1; }
}
garder rclone copy "$DIR" "$DEST" --include 'setline-*.tar.enc' --max-depth 1 \
  --ignore-existing --retries 3 --low-level-retries 5 \
  || echec "envoi refusé ou destination injoignable ($(tail -n 1 "$journal" | cut -c1-120))"
# Conservation : seules nos archives, au-delà de la durée choisie
garder rclone delete "$DEST" --include 'setline-*.tar.enc' --max-depth 1 --min-age "${JOURS}d" \
  || echec "nettoyage de la destination refusé"
n=$(rclone lsf "$DEST" --include 'setline-*.tar.enc' --max-depth 1 2>/dev/null | wc -l | tr -d ' ')
etat "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$n" ""
echo "Copie hors du serveur : $n archive(s) chiffrée(s) sur la destination ($MODE)"
