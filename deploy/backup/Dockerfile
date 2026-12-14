# Image du service « backup » : l'image PostgreSQL (mêmes pg_dump et psql que la base) avec openssl,
# installé à la construction et non plus au démarrage du conteneur (#174 : le verrou d'apk et
# l'absence d'accès au dépôt Alpine faisaient échouer des sauvegardes, surtout hors ligne).
# Même version de base que le service « db » (docker-compose.yml) : à changer ensemble.
# rclone (1.0.7) : copie des archives chiffrées hors du serveur (copie-sauvegardes.sh).
FROM postgres:16.10-alpine
RUN apk add --no-cache openssl rclone
