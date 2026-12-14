#!/bin/sh
# Démarrage de ClamAV (rc.20, #159) : une mise à jour des signatures AVANT clamd, pour qu'il ne
# charge jamais celles de l'image (plus anciennes que celles du volume). Comme la mise à jour
# initiale de l'image (/init), sans NotifyClamd : clamd n'est pas encore là. Sans réseau, clamd
# part avec les signatures du volume ; le service freshclam de l'image prend ensuite le relais.
grep -v '^NotifyClamd' /etc/clamav/freshclam.conf > /tmp/freshclam-demarrage.conf
freshclam --foreground --stdout --config-file=/tmp/freshclam-demarrage.conf \
  || echo "freshclam : mise à jour impossible, signatures du volume gardées" >&2
rm -f /tmp/freshclam-demarrage.conf
exec /init "$@"
