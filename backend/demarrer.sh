#!/bin/sh
# Démarrage de l'API (B-19, rc.26). Avec SETLINE_MIGRATION_DATABASE_URL (installation de
# production) : migrations et droits avec le compte propriétaire des tables, logins de l'API et de
# la sauvegarde créés ou remis au mot de passe de .env ; puis le serveur, avec son login sans
# privilège (SETLINE_DATABASE_URL), sans plus connaître le compte propriétaire.
set -e
if [ -n "${SETLINE_MIGRATION_DATABASE_URL:-}" ]; then
  alembic upgrade heads
  python -m app.core.rls
  unset SETLINE_MIGRATION_DATABASE_URL SETLINE_DB_APP_PASSWORD SETLINE_DB_BACKUP_PASSWORD
else
  alembic upgrade heads
fi
# SETLINE_WORKERS : nombre de processus ; « auto » (défaut) : un par cœur laissé à l'API, borné
# par la mémoire. SETLINE_DB_POOL_SIZE « auto » (défaut) : les 100 connexions de la base se
# partagent entre les processus (audit 1.0.5 ; app/core/workers.py écrit son choix au journal)
CHOIX=$(python -m app.core.workers)  # affectation : set -e arrête le démarrage s'il échoue
set -- $CHOIX
WORKERS=$1
export SETLINE_DB_POOL_SIZE="$2"
# Sans journal d'accès d'uvicorn (1.0.0) : il doublait la ligne JSON par requête
# (app/core/observability.py) et écrivait l'adresse complète, jeton de connexion compris
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "$WORKERS" --no-access-log
