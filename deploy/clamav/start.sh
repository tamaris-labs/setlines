#!/bin/sh
# ClamAV start-up: one signature update BEFORE clamd, so that it never loads the image's
# signatures (older than those of the volume). Like the image's initial update (/init), without
# NotifyClamd: clamd is not there yet. Without network, clamd starts with the volume's
# signatures; the image's freshclam service then takes over.
case "${1:-}" in -h|--help) awk 'NR>1&&/^#/{sub(/^# ?/,"");print;next}NR>1{exit}' "$0"; exit 0 ;; esac
grep -v '^NotifyClamd' /etc/clamav/freshclam.conf > /tmp/freshclam-demarrage.conf
freshclam --foreground --stdout --config-file=/tmp/freshclam-demarrage.conf \
  || echo "freshclam : mise à jour impossible, signatures du volume gardées" >&2
rm -f /tmp/freshclam-demarrage.conf
exec /init "$@"
