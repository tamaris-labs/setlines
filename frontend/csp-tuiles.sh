#!/bin/sh
# Au démarrage de nginx (image officielle : /docker-entrypoint.d) : ajoute aux images de la CSP
# le serveur de tuiles de la carte des sites, et lui seul (voir csp.ts, même calcul).
#   SETLINE_MAP_TILES absent ou « ign » : Géoplateforme de l'IGN ; « osm » : OpenStreetMap ;
#   adresse https complète : son origine ; vide : aucun tiers. Une adresse invalide est ignorée.
set -eu
conf=${SETLINE_NGINX_CONF:-/etc/nginx/conf.d/default.conf}
if [ "${SETLINE_MAP_TILES+set}" = set ]; then setting=$SETLINE_MAP_TILES; else setting=ign; fi
setting=$(printf '%s' "$setting" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
case "$setting" in
  "") origin="" ;;
  ign) origin="https://data.geopf.fr" ;;
  osm) origin="https://tile.openstreetmap.org" ;;
  *)
    origin=$(printf '%s\n' "$setting" | grep -oE '^https://[A-Za-z0-9.-]+(:[0-9]+)?([/?]|$)' | head -n 1 | sed 's#[/?]$##' || true)
    [ -n "$origin" ] || echo "csp-tuiles : SETLINE_MAP_TILES invalide (https requis), carte sans fond" >&2
    ;;
esac
if [ -n "$origin" ]; then
  sed -i "s#__SETLINE_TILES__# $origin#" "$conf"
else
  sed -i "s#__SETLINE_TILES__##" "$conf"
fi
echo "csp-tuiles : images autorisées depuis ${origin:-aucun serveur tiers}"
