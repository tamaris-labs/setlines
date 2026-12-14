#!/bin/sh
# Restauration d'une instance depuis une de ses propres sauvegardes, sur la même machine
# (0.1.1, docs/etudes/restauration-console.md). Lancée par l'agent de la console (action
# « restauration ») ou à la main :
#
#   restaurer.sh ovh <demo|essai> <archive>      VPS (deploy/ovh/setline.sh)
#   restaurer.sh kit <dossier du kit> <archive>  instance du kit (docker compose)
#
# <archive> : nom seul, setline-AAAAMMJJ-HHMMSS.tar[.enc], présent dans les sauvegardes de
# l'instance. La phrase de chiffrement ne quitte pas la machine : restore.sh tourne dans le
# conteneur « backup », qui la lit dans le .env de l'instance.
#
# Déroulé : sauvegarde de sécurité de l'état actuel, arrêt de l'application, restauration,
# droits du rôle applicatif, relance, contrôle de santé. Si la restauration échoue, la sauvegarde
# de sécurité est remise en place et l'application relancée : le script sort alors en erreur.
# Une machine perdue se restaure toujours sur site (restore.sh --env, phrase du coffre).
set -u

MODE=${1:-}
CIBLE=${2:-}
ARCHIVE=${3:-}
ICI=$(cd "$(dirname "$0")" && pwd)

if ! printf '%s' "$ARCHIVE" | grep -Eq '^setline-[0-9]{8}-[0-9]{6}\.tar(\.enc)?$'; then
  echo "Archive refusée : nom attendu setline-AAAAMMJJ-HHMMSS.tar[.enc]" >&2
  exit 2
fi
case "$MODE" in
  ovh)
    case "$CIBLE" in demo | essai) ;; *) echo "Instance refusée : demo ou essai" >&2; exit 2 ;; esac
    c() { bash "$ICI/ovh/setline.sh" "$CIBLE" "$@"; }
    ;;
  kit)
    [ -f "$CIBLE/docker-compose.yml" ] || { echo "Dossier du kit introuvable : $CIBLE" >&2; exit 2; }
    c() { docker compose --project-directory "$CIBLE" "$@"; }
    ;;
  *)
    echo "Usage : restaurer.sh ovh <demo|essai> <archive> | restaurer.sh kit <dossier> <archive>" >&2
    exit 2
    ;;
esac

c exec -T backup test -f "/backups/$ARCHIVE" || { echo "Archive absente des sauvegardes de l'instance : $ARCHIVE" >&2; exit 2; }

relancer() {
  c run --rm --no-deps api python -m app.core.rls > /dev/null 2>&1 || echo "Droits du rôle applicatif : à vérifier (python -m app.core.rls)"
  c up -d --no-build > /dev/null 2>&1 || c up -d > /dev/null
  i=0
  while [ "$i" -lt 60 ]; do
    if c exec -T api python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=3)" > /dev/null 2>&1; then
      echo "Santé : l'application répond"
      return 0
    fi
    i=$((i + 1))
    sleep 5
  done
  echo "Santé : l'application ne répond pas après 5 minutes" >&2
  return 1
}

echo "1/4 Sauvegarde de sécurité de l'état actuel"
c exec -T backup sh /deploy/backup.sh || { echo "Sauvegarde de sécurité impossible : rien n'a été touché" >&2; exit 1; }
SECURITE=$(c exec -T backup sh -c 'ls -t /backups/setline-*.tar* 2>/dev/null | head -1' | tr -d '\r')
SECURITE=${SECURITE##*/}
[ -n "$SECURITE" ] || { echo "Sauvegarde de sécurité introuvable : rien n'a été touché" >&2; exit 1; }
echo "Sauvegarde de sécurité : $SECURITE"

echo "2/4 Arrêt de l'application"
c stop api watch mailbox web > /dev/null 2>&1 || true

echo "3/4 Restauration de $ARCHIVE"
if ! c exec -T backup sh /deploy/restore.sh "/backups/$ARCHIVE"; then
  echo "Restauration en échec : remise en place de $SECURITE" >&2
  c exec -T backup sh /deploy/restore.sh "/backups/$SECURITE" || echo "Remise en place en échec : intervenir sur la machine" >&2
  relancer
  exit 1
fi

echo "4/4 Relance"
relancer || exit 1
echo "Restauré : $ARCHIVE (sauvegarde de sécurité : $SECURITE)"
