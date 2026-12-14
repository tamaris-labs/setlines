#!/bin/sh
# Installation diagnostic, with no secret: version, services, health, certificate, backups, disk
# space, latest warnings. Writes a file to attach to a support request; nothing is sent.
#
#   sudo sh diagnostic.sh            file diagnostic-YYYYMMDD-HHMM.txt in this folder
#   sudo sh diagnostic.sh -          on screen
#
# Never in the file: passwords, keys, tokens, backup passphrase, database content. Email
# addresses are masked (d...@domain), and so are sign-in links.
case "${1:-}" in -h|--help) awk 'NR>1&&/^#/{sub(/^# ?/,"");print;next}NR>1{exit}' "$0"; exit 0 ;; esac
set -u
cd "$(dirname "$0")" || exit 1
SORTIE=${1:-diagnostic-$(date +%Y%m%d-%H%M).txt}

# Réglages montrés : ceux qui ne sont pas secrets, et seulement s'ils sont renseignés pour les autres
MONTRES="SETLINE_VERSION SETLINE_ENV SETLINE_PUBLIC_URL SETLINE_DOMAIN SETLINE_TLS COMPOSE_PROFILES SETLINE_BIND SETLINE_PORT SETLINE_COOKIE_SECURE SETLINE_SMTP_HOST SETLINE_SMTP_PORT SETLINE_SMTP_SECURITY SETLINE_SMTP_AUTH SETLINE_SMTP_OAUTH_TENANT SETLINE_SMTP_OAUTH_CLIENT_ID SETLINE_LINKS_IN_LOG SETLINE_BACKUP_PATH BACKUP_HOUR BACKUP_KEEP_DAYS SETLINE_MAP_TILES SETLINE_AI_PROVIDER SETLINE_CLAMAV_HOST SETLINE_MANAGEMENT_SCOPES SETLINE_WORKERS"

masquer() {
  sed -E \
    -e 's/([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})/\1…@\2/g' \
    -e 's/(token|jeton|password|passphrase|secret|key)([=:" ]+)[^ &",]+/\1\2***/Ig' \
    -e 's/(Bearer|Basic) [A-Za-z0-9._~+\/=-]+/\1 ***/g'
}
env_get() { sed -n "s/^$1=//p" .env 2>/dev/null | tail -1 | sed -e "s/^'\(.*\)'\$/\1/" -e 's/^"\(.*\)"$/\1/'; }
section() { printf '\n== %s\n' "$1"; }

rapport() {
  echo "Diagnostic Setlines du $(date '+%Y-%m-%d %H:%M %Z'), sur $(hostname 2>/dev/null || echo ?)"
  echo "Dossier : $(pwd)"

  section "Kit"
  cat VERSION 2>/dev/null || echo "VERSION absent"
  grep -E '^(version|commit|schema)=' MANIFESTE 2>/dev/null
  if sha256sum -c --quiet SHA256SUMS >/dev/null 2>&1; then echo "Fichiers du kit : conformes"
  else echo "Fichiers du kit : modifiés ou manquants (normal pour .env, sinon à signaler)"; sha256sum -c --quiet SHA256SUMS 2>&1 | head -5; fi

  section "Système"
  # shellcheck disable=SC1091
  (. /etc/os-release 2>/dev/null && echo "$PRETTY_NAME") || uname -sr
  echo "Noyau : $(uname -r) ; heure : $(date -u '+%H:%M:%S UTC')"
  echo "OpenSSL : $(openssl version 2>/dev/null || echo absent)"
  echo "Docker : $(docker version --format '{{.Server.Version}}' 2>&1 | head -1) ; Compose : $(docker compose version --short 2>&1 | head -1)"
  free -m 2>/dev/null | sed -n '1,2p'
  echo "Espace disque :"
  df -h . "$(env_get SETLINE_BACKUP_PATH | grep '^/' || echo .)" /var/lib/docker 2>/dev/null | awk '!seen[$0]++'

  section "Réglages (sans secret)"
  if [ -f .env ]; then
    for k in $MONTRES; do
      v=$(env_get "$k")
      grep -q "^$k=" .env && printf '%s=%s\n' "$k" "$v"
    done
    for k in SETLINE_SECRET_KEY BACKUP_PASSPHRASE POSTGRES_PASSWORD POSTGRES_APP_PASSWORD POSTGRES_BACKUP_PASSWORD SETLINE_MANAGEMENT_TOKEN SETLINE_SMTP_PASSWORD SETLINE_SMTP_OAUTH_CLIENT_SECRET; do
      if [ -n "$(env_get "$k")" ]; then echo "[renseigné] $k"; else echo "[VIDE] $k"; fi
    done
    echo "SETLINE_ADMIN_EMAIL : $(env_get SETLINE_ADMIN_EMAIL | masquer)"
    echo "Droits de .env : $(stat -c '%A %U' .env)"
  else
    echo ".env absent : lancez sudo sh installer.sh"
  fi

  # Microsoft 365 par OAuth 2.0 (0.6.0) : les deux adresses joignables depuis le conteneur
  if [ "$(env_get SETLINE_SMTP_AUTH)" = oauth2 ]; then
    section "Microsoft 365 (OAuth 2.0)"
    for cible in login.microsoftonline.com:443 smtp.office365.com:587; do
      if docker compose exec -T api python -c "import socket,sys;h,p=sys.argv[1].split(':');socket.create_connection((h,int(p)),timeout=5)" "$cible" > /dev/null 2>&1; then
        echo "  joignable    $cible"
      else
        echo "  INJOIGNABLE  $cible (pare-feu ou proxy sortant)"
      fi
    done
  fi

  section "Services"
  docker compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}\t{{.Image}}' 2>&1
  echo "Images attendues (MANIFESTE) :"
  grep '^image=' MANIFESTE 2>/dev/null | while read -r ligne; do
    nom=$(echo "${ligne#image=}" | cut -d' ' -f1); id=$(echo "${ligne#image=}" | cut -d' ' -f2)
    reel=$(docker image inspect -f '{{.Id}}' "$nom" 2>/dev/null)
    if [ "$reel" = "$id" ]; then echo "  ok      $nom"; elif [ -z "$reel" ]; then echo "  ABSENTE $nom"; else echo "  AUTRE   $nom"; fi
  done

  section "Santé"
  port=$(env_get SETLINE_PORT); port=${port:-8080}
  if command -v curl >/dev/null 2>&1; then
    curl -sS -m 5 "http://127.0.0.1:$port/api/health" 2>&1; echo
  else
    docker compose exec -T api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/api/health',timeout=5).read().decode())" 2>&1
  fi

  section "Certificat HTTPS"
  tls=$(env_get SETLINE_TLS); domaine=$(env_get SETLINE_DOMAIN)
  if [ -z "$tls" ] || [ "$tls" = local ]; then
    echo "Aucun (SETLINE_TLS=${tls:-non réglé})"
  else
    echo | openssl s_client -connect 127.0.0.1:443 -servername "$domaine" 2>/dev/null \
      | openssl x509 -noout -subject -issuer -enddate -ext subjectAltName 2>/dev/null || echo "Aucun certificat servi sur le port 443"
    [ "$tls" = client ] && cat "$(env_get SETLINE_BACKUP_PATH)/etat/certificat.json" 2>/dev/null
    echo "Dernières erreurs de Caddy :"
    docker compose logs --no-log-prefix --since 72h caddy 2>&1 | grep -iE '"level":"error"|error' | tail -5 | cut -c1-400
  fi

  section "Sauvegardes"
  dossier=$(env_get SETLINE_BACKUP_PATH)
  case "$dossier" in /*) ;; *) dossier="./${dossier#./}" ;; esac
  cat "$dossier/etat/sauvegarde.json" 2>/dev/null || echo "Aucune sauvegarde relevée"
  cat "$dossier/etat/copie.json" 2>/dev/null || echo "Aucune copie hors du serveur relevée"
  find "$dossier" -maxdepth 1 -name 'setline-*' -printf '%TY-%Tm-%Td %TH:%TM  %s  %f\n' 2>/dev/null | sort -r | head -3

  section "Agent de la console"
  if command -v systemctl >/dev/null 2>&1; then
    echo "Service : $(systemctl is-active setline-agent 2>/dev/null || echo absent)"
  fi

  section "Derniers avertissements (72 h)"
  for s in api backup caddy watch mailbox; do
    echo "-- $s"
    docker compose logs --no-log-prefix --since 72h "$s" 2>&1 \
      | grep -iE 'warn|attention|alerte|erreur|error|refus|installation :|traceback|exception' \
      | grep -v -E '" (200|201|204|304) ' | tail -12 | cut -c1-300
  done
}

if [ "$SORTIE" = - ]; then
  rapport 2>&1 | masquer
else
  rapport 2>&1 | masquer > "$SORTIE"
  chmod 644 "$SORTIE"
  echo "Diagnostic écrit dans $(pwd)/$SORTIE (aucun secret ; relisez-le avant de l'envoyer)."
fi
