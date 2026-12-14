#!/bin/sh
# Daily backup at BACKUP_HOUR (default: 2 am, Paris time: TZ of the service), in the "backup"
# container. Also checks, every day, the expiry of the organisation's own certificate
# (SETLINE_TLS=client): a warning in the log one month before, and etat/certificat.json, read by
# the API (status folder) and by diagnostic.sh. After each backup, copies it off the server if
# the kit is set up for it (copie-sauvegardes.sh); a failed copy is retried every hour until the
# next backup.
#
#   sh backup-loop.sh        runs forever (service "backup" of the compose file)
case "${1:-}" in -h|--help) awk 'NR>1&&/^#/{sub(/^# ?/,"");print;next}NR>1{exit}' "$0"; exit 0 ;; esac
HOUR=$(printf '%02d' "${BACKUP_HOUR:-2}")
if [ -z "${BACKUP_PASSPHRASE:-}" ] && [ "${BACKUP_ALLOW_PLAINTEXT:-false}" != "true" ]; then
  echo "ATTENTION : BACKUP_PASSPHRASE est vide, AUCUNE sauvegarde ne sera faite tant qu'elle ne sera pas renseignée" >&2
fi
echo "Sauvegarde quotidienne programmée à ${HOUR} h (conservation ${BACKUP_KEEP_DAYS:-30} jours)"
[ -n "${SETLINE_COPIE:-}" ] && echo "Copie hors du serveur après chaque sauvegarde (${SETLINE_COPIE})"

# Échéance du certificat déposé (certs/cert.pem) ; rien pour les autres modes, renouvelés par Caddy
certificat() {
  etat="${BACKUP_DIR:-/backups}/etat"
  if [ "${SETLINE_TLS:-}" != client ]; then
    rm -f "$etat/certificat.json"
    return 0
  fi
  pem=/certs/cert.pem
  command -v openssl >/dev/null 2>&1 || return 0
  if [ ! -r "$pem" ]; then
    echo "ATTENTION : SETLINE_TLS=client mais certs/cert.pem est absent ou illisible" >&2
    return 0
  fi
  fin=$(openssl x509 -in "$pem" -noout -enddate 2>/dev/null | sed 's/^notAfter=//')
  [ -n "$fin" ] || { echo "ATTENTION : certs/cert.pem illisible (format PEM attendu)" >&2; return 0; }
  # Jours restants, sans date GNU : openssl -checkend par paliers d'un jour
  jours=0
  while [ "$jours" -lt 400 ] && openssl x509 -in "$pem" -noout -checkend $(((jours + 1) * 86400)) >/dev/null 2>&1; do
    jours=$((jours + 1))
  done
  if ! openssl x509 -in "$pem" -noout -checkend 0 >/dev/null 2>&1; then
    jours=-1
    echo "ALERTE : le certificat de ${SETLINE_DOMAIN:-Setlines} a expiré ($fin) : remplacez certs/cert.pem et certs/key.pem, puis docker compose restart caddy" >&2
  elif [ "$jours" -lt 30 ]; then
    echo "ALERTE : le certificat de ${SETLINE_DOMAIN:-Setlines} expire dans $jours jour(s) ($fin) : remplacez certs/cert.pem et certs/key.pem, puis docker compose restart caddy" >&2
  fi
  mkdir -p "$etat"
  printf '{"date": "%s", "mode": "client", "nom": "%s", "expire_le": "%s", "jours": %s}\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${SETLINE_DOMAIN:-}" "$fin" "$jours" > "$etat/.certificat.tmp"
  chmod 644 "$etat/.certificat.tmp"
  mv "$etat/.certificat.tmp" "$etat/certificat.json"
}

while true; do
  today=$(date +%Y%m%d)
  if [ "$(cat /tmp/certificat 2>/dev/null)" != "$today" ]; then
    certificat && echo "$today" > /tmp/certificat
  fi
  if [ "$(date +%H)" = "$HOUR" ] && [ "$(cat /tmp/derniere 2>/dev/null)" != "$today" ]; then
    if sh /deploy/backup.sh; then
      echo "$today" > /tmp/derniere
      rm -f /tmp/copie-a-refaire
      [ -n "${SETLINE_COPIE:-}" ] && { sh /deploy/copie-sauvegardes.sh || date +%H > /tmp/copie-a-refaire; }
    fi
  elif [ -f /tmp/copie-a-refaire ] && [ "$(cat /tmp/copie-a-refaire)" != "$(date +%H)" ]; then
    if sh /deploy/copie-sauvegardes.sh; then rm -f /tmp/copie-a-refaire; else date +%H > /tmp/copie-a-refaire; fi
  fi
  sleep 300
done
