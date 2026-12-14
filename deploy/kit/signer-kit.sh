#!/bin/sh
# Signs the installation kit with the publisher's Ed25519 key:
#
#   KIT_SIGNING_KEY="<PEM private key>" sh deploy/kit/signer-kit.sh <kit folder> [kit.zip]
#
# - <folder>/SHA256SUMS.sig: signature of the checksum list; installer.sh checks it with the
#   agent's public key (agent/setline-agent.py) and refuses an unsigned kit;
# - <kit.zip>.sig: signature of the zip itself, to check before opening it (LISEZMOI.md):
#     openssl pkeyutl -verify -pubin -inkey cle-editeur.pem -rawin -in setline-kit-X.zip \
#       -sigfile setline-kit-X.zip.sig
# Signatures are raw (64 bytes). Requires OpenSSL 3.
case "${1:-}" in -h|--help) awk 'NR>1&&/^#/{sub(/^# ?/,"");print;next}NR>1{exit}' "$0"; exit 0 ;; esac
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
