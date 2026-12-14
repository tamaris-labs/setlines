#!/bin/sh
# Restores a Setlines backup: REPLACES the database and the uploaded files.
#
#   restore.sh /backups/setline-YYYYMMDD-HHMMSS.tar[.enc]
#
# Stop the application first (docker compose stop api watch mailbox web), then start it again.
# Variables: as for backup.sh (PG*, STORAGE_DIR, BACKUP_PASSPHRASE for an encrypted archive);
# RESTORE_PGUSER and RESTORE_PGPASSWORD: owner account, if it differs from PGUSER.
#
#   restore.sh --env /backups/setline-....tar.enc > .env
# New machine: writes to standard output the configuration (.env) stored in the encrypted
# archive, without restoring anything. Only the BACKUP_PASSPHRASE, kept in the safe, is needed.
#
# Formats 1 (fichiers.tar inside the archive) and 2 (fichiers/ folder, archive read as a stream,
# with no decrypted copy on disk). After the restore, attachments recorded in the database whose
# file is missing are counted and listed: nothing is deleted, the operator decides.
case "${1:-}" in -h|--help) awk 'NR>1&&/^#/{sub(/^# ?/,"");print;next}NR>1{exit}' "$0"; exit 0 ;; esac
set -eu
ENV_ONLY=""
if [ "${1:-}" = "--env" ]; then
  ENV_ONLY=1
  shift
fi
ARCHIVE=${1:?Indiquez l\'archive à restaurer}
STORAGE_DIR=${STORAGE_DIR:-/storage}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# Machine neuve (--env) : seules la marque et la configuration sont sorties de l'archive
MEMBRES=""
[ -n "$ENV_ONLY" ] && MEMBRES="LISEZMOI env"
case "$ARCHIVE" in
  *.enc)
    : "${BACKUP_PASSPHRASE:?Archive chiffrée : renseignez BACKUP_PASSPHRASE}"
    # openssl est dans l'image du service « backup » ; une seule tentative d'installation reste
    # pour une image postgres nue (restauration à la main)
    command -v openssl >/dev/null 2>&1 || apk add --no-cache openssl >/dev/null 2>&1 || true
    command -v openssl >/dev/null 2>&1 || { echo "openssl absent de l'image : utilisez l'image setline-backup (deploy/backup/Dockerfile)" >&2; exit 1; }
    # Déchiffrée et ouverte en flux : pas de copie de l'archive en clair (1.0.6)
    # shellcheck disable=SC2086
    # Sans pipefail, chaque côté du tube écrit son échec : phrase fausse ou archive tronquée sont
    # dites clairement au lieu d'un arrêt muet (ou d'une archive coupée prise pour entière)
    { openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in "$ARCHIVE" -pass env:BACKUP_PASSPHRASE \
        2> "$WORK/openssl.log" || echo "$?" > "$WORK/openssl.echec"; } \
      | { tar -C "$WORK" -xf - $MEMBRES 2> "$WORK/tar.log" || [ -n "$ENV_ONLY" ] || echo "$?" > "$WORK/tar.echec"; }
    # --env : tar peut s'arrêter avant la fin du flux (openssl coupé) ; LISEZMOI absent le dit
    if [ -z "$ENV_ONLY" ] && { [ -e "$WORK/openssl.echec" ] || [ -e "$WORK/tar.echec" ]; }; then
      cat "$WORK/openssl.log" "$WORK/tar.log" >&2 2> /dev/null || true
      echo "Archive illisible : phrase de chiffrement ou fichier en cause" >&2
      exit 1
    fi
    ;;
  *)
    # shellcheck disable=SC2086
    tar -C "$WORK" -xf "$ARCHIVE" $MEMBRES 2> "$WORK/tar.log" || [ -n "$ENV_ONLY" ]
    ;;
esac
[ -f "$WORK/LISEZMOI" ] || { cat "$WORK/tar.log" >&2; echo "Archive illisible : phrase de chiffrement ou fichier en cause" >&2; exit 1; }
grep -qE '^setline-sauvegarde (1|2)$' "$WORK/LISEZMOI" || { echo "Ce n'est pas une sauvegarde Setlines" >&2; exit 1; }
if [ -n "$ENV_ONLY" ]; then
  [ -f "$WORK/env" ] || { echo "Cette archive ne contient pas la configuration (sauvegarde antérieure à la rc.25)" >&2; exit 1; }
  cat "$WORK/env"
  exit 0
fi

# Compte propriétaire des tables (B-19, rc.26) : la sauvegarde, elle, lit en lecture seule
if [ -n "${RESTORE_PGUSER:-}" ]; then
  PGUSER=$RESTORE_PGUSER
  PGPASSWORD=${RESTORE_PGPASSWORD:-}
  export PGUSER PGPASSWORD
fi
# Archive d'une version antérieure (0.1.4) : « --clean » n'efface que ce que l'archive contient, et
# une contrainte plus récente de la base cible (ex. clé du commanditaire, 0.1.2) bloquait tout. On
# vide donc d'abord tables et types du schéma, dans la même transaction que le rechargement : un
# échec ne laisse rien à moitié. L'application remonte ensuite la base au schéma de sa version
# (alembic upgrade head au démarrage).
{
  cat << 'SQL'
SET client_min_messages = warning;
DO $vider$
DECLARE r record;
BEGIN
  FOR r IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('DROP TABLE IF EXISTS public.%I CASCADE', r.tablename);
  END LOOP;
  FOR r IN SELECT sequence_name FROM information_schema.sequences WHERE sequence_schema = 'public' LOOP
    EXECUTE format('DROP SEQUENCE IF EXISTS public.%I CASCADE', r.sequence_name);
  END LOOP;
  FOR r IN SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
           WHERE n.nspname = 'public' AND t.typtype IN ('e', 'd') LOOP
    EXECUTE format('DROP TYPE IF EXISTS public.%I CASCADE', r.typname);
  END LOOP;
END
$vider$;
SQL
} > "$WORK/restauration.sql"
# Fichier complet d'abord : un pg_restore interrompu ne doit jamais aboutir à une transaction validée
pg_restore --clean --if-exists --no-owner --file - "$WORK/base.dump" >> "$WORK/restauration.sql"
PGOPTIONS="-c setline.bypass=on" psql -X -q -v ON_ERROR_STOP=1 --single-transaction \
  --dbname "${PGDATABASE:-setline}" --file "$WORK/restauration.sql" > /dev/null

mkdir -p "$STORAGE_DIR"
find "$STORAGE_DIR" -mindepth 1 -delete
if [ -d "$WORK/fichiers" ]; then
  # Format 2 : le dossier des fichiers, copié tel quel
  cp -a "$WORK/fichiers/." "$STORAGE_DIR/"
else
  tar -C "$STORAGE_DIR" -xf "$WORK/fichiers.tar"
fi

# Pièces sans fichier (SL-05, E8) : une pièce enregistrée en base dont le fichier manque au
# stockage (purge pendant la sauvegarde, copie incomplète). Comptées et listées, jamais effacées.
: > "$WORK/pieces"
CONTROLE_INCOMPLET=
for table in attachment recording; do
  PGOPTIONS="-c setline.bypass=on" psql -X -tA --dbname "${PGDATABASE:-setline}" \
    -c "select storage_key from $table where coalesce(storage_key, '') <> ''" \
    >> "$WORK/pieces" 2> "$WORK/psql.log" && continue
  # Table absente d'une archive ancienne : rien à compter ; toute autre erreur est dite, pas tue
  grep -q "does not exist" "$WORK/psql.log" && continue
  echo "ATTENTION : pièces de « $table » non contrôlées : $(head -n 1 "$WORK/psql.log")" >&2
  CONTROLE_INCOMPLET=1
done
: > "$WORK/manquantes"
while IFS= read -r cle; do
  if [ -n "$cle" ] && [ ! -f "$STORAGE_DIR/$cle" ]; then
    printf '%s\n' "$cle" >> "$WORK/manquantes"
  fi
done < "$WORK/pieces"
MANQUANTES=$(wc -l < "$WORK/manquantes" | tr -d ' ')
if [ "$MANQUANTES" -gt 0 ]; then
  echo "ATTENTION : $MANQUANTES pièce(s) enregistrée(s) sans fichier au stockage (elles répondront « introuvable ») :" >&2
  head -n 20 "$WORK/manquantes" >&2
fi
[ -z "${CONTROLE_INCOMPLET:-}" ] || MANQUANTES="$MANQUANTES, contrôle incomplet"
echo "Restauration terminée depuis $ARCHIVE ($MANQUANTES pièce(s) sans fichier). Relancez l'application."
