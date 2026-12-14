#!/bin/sh
# Au démarrage de nginx (image officielle : /docker-entrypoint.d) : nom et icône de l'application
# installée selon l'instance (0.1.14). SETLINE_INSTANCE_LABEL vaut « demo » ou « essai » sur
# demo.setlines.fr et essai.setlines.fr : « Setlines Démo » ou « Setlines Essai », icône barrée
# d'un bandeau. Absent ou autre valeur (instance d'un client) : « Setlines », icône seule.
set -eu
html=${SETLINE_HTML_DIR:-/usr/share/nginx/html}
case "${SETLINE_INSTANCE_LABEL:-}" in
  demo) nom="Setlines Démo"; suffixe=demo ;;
  essai) nom="Setlines Essai"; suffixe=essai ;;
  *) echo "instance-libelle : Setlines"; exit 0 ;;
esac
manifest="$html/manifest.webmanifest"
sed -i \
  -e "s#\"name\": \"Setlines\"#\"name\": \"$nom\"#" \
  -e "s#\"short_name\": \"Setlines\"#\"short_name\": \"$nom\"#" \
  -e "s#/icons/icon-192.png#/icons/icon-192-$suffixe.png#" \
  -e "s#/icons/icon-512.png#/icons/icon-512-$suffixe.png#" \
  -e "s#/icons/maskable-512.png#/icons/maskable-512-$suffixe.png#" \
  "$manifest"
sed -i \
  -e "s#<title>Setlines</title>#<title>$nom</title>#" \
  -e "s#content=\"Setlines\"#content=\"$nom\"#" \
  -e "s#/icons/apple-touch-icon.png#/icons/apple-touch-icon-$suffixe.png#" \
  "$html/index.html"
echo "instance-libelle : $nom"
