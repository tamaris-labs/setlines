#!/bin/sh
# Signe le kit d'installation (B-06, rc.25) avec la clé Ed25519 de l'éditeur :
#
#   KIT_SIGNING_KEY="<clé privée PEM>" sh deploy/kit/signer-kit.sh <dossier du kit> [kit.zip]
#
# - <dossier>/SHA256SUMS.sig : signature de la liste des empreintes ; installer.sh la vérifie
#   avec la clé publique de l'agent (agent/setline-agent.py) et refuse un kit non signé ;
# - <kit.zip>.sig : signature du zip lui-même, à vérifier avant de l'ouvrir (LISEZMOI.md) :
#     openssl pkeyutl -verify -pubin -inkey cle-editeur.pem -rawin -in setline-kit-X.zip \
#       -sigfile setline-kit-X.zip.sig
# Les signatures sont brutes (64 octets). Demande OpenSSL 3.
set -eu
DIR=${1:?Indiquez le dossier du kit}
ZIP=${2:-}
[ -n "${KIT_SIGNING_KEY:-}" ] || { echo "KIT_SIGNING_KEY absent : kit non signé" >&2; exit 1; }
[ -f "$DIR/SHA256SUMS" ] || { echo "$DIR/SHA256SUMS introuvable" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
umask 077
printf '%s\n' "$KIT_SIGNING_KEY" > "$tmp/cle.pem"
umask 022
openssl pkeyutl -sign -inkey "$tmp/cle.pem" -rawin -in "$DIR/SHA256SUMS" -out "$DIR/SHA256SUMS.sig"
if [ -n "$ZIP" ]; then
  openssl pkeyutl -sign -inkey "$tmp/cle.pem" -rawin -in "$ZIP" -out "$ZIP.sig"
fi
echo "Kit signé : $DIR/SHA256SUMS.sig${ZIP:+ et $ZIP.sig}"
