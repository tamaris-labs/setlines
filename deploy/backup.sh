#!/bin/sh
# Setlines backup: the database (pg_dump) and the uploaded files, in a single archive.
#
#   sh backup.sh             one backup now (e.g. docker compose exec backup sh /deploy/backup.sh)
#
#   BACKUP_DIR        archive folder (default: /backups)
#   STORAGE_DIR       uploaded files (default: /storage)
#   BACKUP_KEEP_DAYS  retention, in days (default: 30)
#   BACKUP_PASSPHRASE encryption passphrase (AES-256, openssl), at least 12 characters: REQUIRED
#   BACKUP_ALLOW_PLAINTEXT=true  only way around it, for a throwaway trial: plaintext archive
#   ENV_FILE          instance configuration (.env), added to the encrypted archive
#                     (default: /deploy/env)
#   PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE: database access
#
# The database isolates organisations (row-level security): the backup reads with system access.
#
# Format 2: the archive is written as a stream (tar, then encryption, with no intermediate copy of
# the files and no plaintext archive on disk); uploaded files are under "fichiers/". Before
# starting, free space is compared with what is needed: otherwise it refuses and writes nothing.
# restore.sh reads formats 1 and 2.
case "${1:-}" in -h|--help) awk 'NR>1&&/^#/{sub(/^# ?/,"");print;next}NR>1{exit}' "$0"; exit 0 ;; esac
set -eu
BACKUP_DIR=${BACKUP_DIR:-/backups}
STORAGE_DIR=${STORAGE_DIR:-/storage}
KEEP=${BACKUP_KEEP_DAYS:-30}
# Configuration de l'instance à joindre à l'archive chiffrée (B-02) ; absente : rien
ENV_FILE=${ENV_FILE:-/deploy/env}

# openssl est dans l'image du service « backup » (deploy/backup/Dockerfile), installé à sa
# construction : plus d'installation à l'exécution, qui échouait quand deux sauvegardes se
# disputaient le verrou d'apk ou que le dépôt Alpine était injoignable (#174). Une seule tentative
# reste pour une image postgres nue (restauration à la main) ; sinon, message clair.
# Les sauvegardes passent l'une après l'autre (verrou ci-dessous).
installer_openssl() {
  command -v openssl >/dev/null 2>&1 && return 0
  apk add --no-cache openssl >/dev/null 2>&1 || true
  command -v openssl >/dev/null 2>&1 && return 0
  echo "openssl absent de l'image : utilisez l'image setline-backup (deploy/backup/Dockerfile)" >&2
  return 1
}
if command -v flock >/dev/null 2>&1; then
  exec 9> /tmp/setline-sauvegarde.lock
  flock 9
fi

STAMP=$(date +%Y%m%d-%H%M%S)
# Deux sauvegardes dans la même seconde ne s'écrasent pas
while [ -e "$BACKUP_DIR/setline-$STAMP.tar.enc" ] || [ -e "$BACKUP_DIR/setline-$STAMP.tar" ]; do
  sleep 1
  STAMP=$(date +%Y%m%d-%H%M%S)
done
mkdir -p "$BACKUP_DIR"
# Restes d'une sauvegarde tuée (arrêt du conteneur, mémoire) : sinon un dump orphelin garde sa place
# et fait refuser les suivantes ; 6 h, bien au-delà d'une sauvegarde en cours (rm ne suit pas le lien)
find "$BACKUP_DIR" -maxdepth 1 \( -name '.travail-*' -o -name '.setline-*.encours' \) -mmin +360 \
  -exec rm -rf {} + 2> /dev/null || true
# Dossier de travail à côté des archives : un seul disque à compter, et rien dans /tmp du conteneur
WORK="$BACKUP_DIR/.travail-$STAMP"
mkdir -m 700 "$WORK"
trap 'rm -rf "$WORK"' EXIT

# Une archive en clair contient toute la base et tous les documents : on refuse (audit T-03)
if [ -z "${BACKUP_PASSPHRASE:-}" ] && [ "${BACKUP_ALLOW_PLAINTEXT:-false}" != "true" ]; then
  echo "Sauvegarde REFUSÉE : BACKUP_PASSPHRASE est vide. Renseignez-la dans .env (openssl rand -base64 32)," >&2
  echo "conservez-la dans votre coffre de mots de passe, puis relancez : docker compose up -d backup" >&2
  exit 2
fi
if [ -n "${BACKUP_PASSPHRASE:-}" ] && [ "${#BACKUP_PASSPHRASE}" -lt 12 ]; then
  echo "Sauvegarde REFUSÉE : BACKUP_PASSPHRASE doit compter 12 caractères au moins" >&2
  exit 2
fi

# Espace (E8) : l'export de la base (au plus sa taille), puis l'archive (base et fichiers), avec
# 10 % et 64 Mo de marge. En Ko, comme df et du.
BASE_KO=$(( $(PGOPTIONS="-c setline.bypass=on" psql -X -tA -c "select pg_database_size(current_database())") / 1024 ))
FICHIERS_KO=0
[ -d "$STORAGE_DIR" ] && FICHIERS_KO=$(du -sk "$STORAGE_DIR" | cut -f1)
BESOIN_KO=$(( (2 * BASE_KO + FICHIERS_KO) * 11 / 10 + 65536 ))
LIBRE_KO=$(df -Pk "$BACKUP_DIR" | awk 'NR == 2 {print $4}')
if [ "${BACKUP_SPACE_CHECK:-true}" = "true" ] && [ "$LIBRE_KO" -lt "$BESOIN_KO" ]; then
  echo "Sauvegarde REFUSÉE : $((LIBRE_KO / 1024)) Mo libres dans $BACKUP_DIR, $((BESOIN_KO / 1024)) Mo nécessaires." >&2
  echo "Libérez de la place (anciennes archives, BACKUP_KEEP_DAYS) ou agrandissez le disque : rien n'a été écrit" >&2
  exit 3
fi

PGOPTIONS="-c setline.bypass=on" pg_dump --format=custom --enable-row-security --no-owner \
  --file "$WORK/base.dump"
# Fichiers déposés lus sur place (lien suivi par tar -h) : aucune copie intermédiaire
if [ -d "$STORAGE_DIR" ]; then
  ln -s "$STORAGE_DIR" "$WORK/fichiers"
else
  mkdir "$WORK/fichiers"
fi
printf 'setline-sauvegarde 2\ndate %s\n' "$STAMP" > "$WORK/LISEZMOI"
CONTENU="LISEZMOI base.dump fichiers"
# Configuration de l'instance (B-02, rc.25) : le .env, monté en lecture seule, rejoint l'archive
# chiffrée. Sur une machine neuve, la phrase de chiffrement (au coffre) suffit à retrouver la clé
# de l'application, sans laquelle les secrets chiffrés en base (second facteur, clés d'IA) sont
# perdus : restore.sh --env <archive> > .env. Jamais dans une archive en clair.
CONFIG=false
if [ -n "${BACKUP_PASSPHRASE:-}" ] && [ -f "$ENV_FILE" ] && [ -r "$ENV_FILE" ]; then
  cp "$ENV_FILE" "$WORK/env"
  chmod 600 "$WORK/env"
  CONTENU="$CONTENU env"
  CONFIG=true
fi

OUT="$BACKUP_DIR/setline-$STAMP.tar"
# L'archive en clair reste dans le dossier de travail, effacé à la sortie, même en échec : le
# 8 novembre, openssl absent, cinq archives en clair (base et .env) étaient restées à côté des
# sauvegardes (0.1.8). L'archive chiffrée s'écrit sous un nom caché, puis prend le sien d'un coup.
ENCOURS="$BACKUP_DIR/.setline-$STAMP.encours"
trap 'rm -rf "$WORK"; rm -f "$ENCOURS"' EXIT
if [ -n "${BACKUP_PASSPHRASE:-}" ]; then
  installer_openssl
  # En flux (E8) : tar écrit, openssl chiffre ; un échec de tar se lit dans son fichier d'état
  # shellcheck disable=SC2086
  { tar -C "$WORK" -chf - $CONTENU || echo "$?" > "$WORK/tar.echec"; } \
    | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -out "$ENCOURS" -pass env:BACKUP_PASSPHRASE
  if [ -e "$WORK/tar.echec" ]; then
    echo "Sauvegarde ÉCHOUÉE : lecture de la base ou des fichiers interrompue ; rien n'a été gardé" >&2
    exit 1
  fi
  mv "$ENCOURS" "$OUT.enc"
  OUT="$OUT.enc"
  # Archive relue (B-02) : déchiffrée et listée avant d'être tenue pour bonne
  LISTE=$(openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in "$OUT" -pass env:BACKUP_PASSPHRASE | tar -tf -)
else
  echo "ATTENTION : archive NON chiffrée (BACKUP_ALLOW_PLAINTEXT=true)" >&2
  # shellcheck disable=SC2086
  tar -C "$WORK" -chf "$ENCOURS" $CONTENU
  mv "$ENCOURS" "$OUT"
  LISTE=$(tar -tf "$OUT")
fi
for f in $CONTENU; do
  if ! printf '%s\n' "$LISTE" | sed 's#/$##' | grep -qx "$f"; then
    echo "Sauvegarde ILLISIBLE : $f absent de l'archive relue ; archive retirée" >&2
    rm -f "$OUT"
    exit 1
  fi
done
chmod 600 "$OUT"
find "$BACKUP_DIR" -name 'setline-*.tar*' -type f -mtime +"$KEEP" -delete

# État lu par la console : ni chemin ni contenu, le dossier « etat » seul est monté dans l'API
mkdir -p "$BACKUP_DIR/etat"
case "$OUT" in *.enc) CHIFFREE=true ;; *) CHIFFREE=false ;; esac
printf '{"date": "%s", "size_bytes": %s, "encrypted": %s, "archives": %s, "keep_days": %s, "verified": true, "config": %s}\n' \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(wc -c < "$OUT" | tr -d ' ')" "$CHIFFREE" \
  "$(find "$BACKUP_DIR" -maxdepth 1 -name 'setline-*.tar*' -type f | wc -l | tr -d ' ')" "$KEEP" "$CONFIG" \
  > "$BACKUP_DIR/etat/.sauvegarde.tmp"
chmod 644 "$BACKUP_DIR/etat/.sauvegarde.tmp"
mv "$BACKUP_DIR/etat/.sauvegarde.tmp" "$BACKUP_DIR/etat/sauvegarde.json"
echo "Sauvegarde terminée : $OUT ($(du -h "$OUT" | cut -f1))"
