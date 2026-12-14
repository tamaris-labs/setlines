#!/bin/sh
# Le serveur ne tourne pas en root (audit du 28 octobre, T-08). Lancé en root, on rend le
# stockage à l'utilisateur setline (volumes créés par une version antérieure, restauration),
# puis on lui passe la main ; lancé directement sous un autre utilisateur, rien à faire.
set -e
if [ "$(id -u)" = "0" ]; then
  mkdir -p "${SETLINE_STORAGE_DIR:-/app/storage}"
  chown -R setline:setline "${SETLINE_STORAGE_DIR:-/app/storage}"
  exec setpriv --reuid=setline --regid=setline --init-groups "$@"
fi
exec "$@"
