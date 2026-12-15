#!/bin/sh
# Builds the Setlines installation kit: images (server as bytecode only), compose file, scripts,
# guides and licence, in a zip ready to hand over.
#
#   sh deploy/kit/build-kit.sh 0.1.0 [output folder, default: dist] [socle|pro, default: socle]
#
# Two editions: the core (setline-kit-<v>.zip, under EUPL, with no trace of pro/) and the Pro
# version (setline-kit-pro-<v>.zip, images setline-api-pro and setline-web-pro, never pushed to a
# registry), signed with the same key.
#
# Requires Docker.
case "${1:-}" in -h|--help) awk 'NR>1&&/^#/{sub(/^# ?/,"");print;next}NR>1{exit}' "$0"; exit 0 ;; esac
set -eu
VERSION=${1:?Indiquez la version, ex. 0.1.0}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mkdir -p "${2:-dist}" && cd "${2:-dist}" && pwd)
EDITION=${3:-socle}
case "$EDITION" in
  socle) SUFFIX= ; NAME="setline-kit-$VERSION" ;;
  pro) SUFFIX=-pro ; NAME="setline-kit-pro-$VERSION" ;;
  *) echo "Édition inconnue : $EDITION (socle ou pro)" >&2; exit 2 ;;
esac
DIR="$OUT/$NAME"
API="ghcr.io/tamaris-labs/setline-api$SUFFIX:$VERSION"
WEB="ghcr.io/tamaris-labs/setline-web$SUFFIX:$VERSION"
BACKUP="ghcr.io/tamaris-labs/setline-backup:$VERSION"
# Images tierces : celles, figées, du docker-compose.yml livré (une seule source de vérité)
THIRD=$(grep -oE '^\s+image: (postgres|caddy):[^ ]+' "$ROOT/deploy/docker-compose.yml" | awk '{print $2}' | sort -u)
IMAGES="$API $WEB $BACKUP $(echo $THIRD)"

echo "== Images"
# Commit d'origine : SETLINE_BUILD le donne quand le kit part de l'arbre exporté du socle, sans git (1.1.0)
BUILD=${SETLINE_BUILD:-$(git -C "$ROOT" rev-parse --short=12 HEAD 2>/dev/null || echo inconnu)}
if [ "$EDITION" = pro ]; then LICENSE_ID=LicenseRef-Setlines-Pro; else LICENSE_ID=EUPL-1.2; fi
docker build -q --build-arg BYTECODE=1 --build-arg LICENSE_ID="$LICENSE_ID" --build-arg EDITION="$EDITION" \
  --build-arg BUILD="$BUILD" --build-arg RELEASE="$VERSION" -t "$API" "$ROOT/backend"
docker build -q --build-arg EDITION="$EDITION" --build-arg BUILD="$BUILD" --build-arg RELEASE="$VERSION" \
  -t "$WEB" "$ROOT/frontend"
# Sauvegarde : PostgreSQL avec openssl, installé à la construction (#174)
docker build -q -t "$BACKUP" "$ROOT/deploy/backup"
for image in $THIRD; do docker pull -q "$image"; done

echo "== Contrôle : aucun fichier source Python dans l'image du serveur"
left=$(docker run --rm --entrypoint sh "$API" -c \
  'site=$(python -c "import sysconfig; print(sysconfig.get_paths()[\"purelib\"])"); find /app/app "$site/app" -name "*.py" | wc -l')
[ "$left" = "0" ] || { echo "Fichiers source restants : $left" >&2; exit 1; }

if [ "$EDITION" = socle ]; then
  echo "== Contrôle de non-fuite : aucune trace de la version Pro dans le socle"
  pro=$(docker run --rm --entrypoint sh "$API" -c \
    'site=$(python -c "import sysconfig; print(sysconfig.get_paths()[\"purelib\"])"); find /app "$site" -path "*/app/pro" -o -path "*/app/pro/*" | wc -l')
  [ "$pro" = "0" ] || { echo "Version Pro dans l'image du socle : $pro fichiers" >&2; exit 1; }
  docker run --rm --entrypoint sh "$WEB" -c '! grep -rlE "PptxGenJS|/pro/licence" /usr/share/nginx/html' \
    || { echo "Version Pro dans l'interface du socle" >&2; exit 1; }
fi

echo "== Assemblage"
rm -rf "$DIR" && mkdir -p "$DIR"
docker save $IMAGES | gzip -6 > "$DIR/images.tar.gz"
# Le kit n'a pas le code : les services utilisent les images chargées, sans « build ». Le compose du dépôt lit
# setline-api${SETLINE_IMAGE_SUFFIX:-} (VPS en Pro, 0.6.1) : le kit fixe son édition.
sed -e '/^    build: /d' \
    -e 's#setline-api${SETLINE_IMAGE_SUFFIX:-}:#setline-api'"$SUFFIX"':#' \
    -e 's#setline-web${SETLINE_IMAGE_SUFFIX:-}:#setline-web'"$SUFFIX"':#' \
    "$ROOT/deploy/docker-compose.yml" > "$DIR/docker-compose.yml"
sed -e "s/^SETLINE_VERSION=.*/SETLINE_VERSION=$VERSION/" \
    ${KIT_EDITOR_EMAIL:+-e "s/^SETLINE_EDITOR_EMAIL=.*/SETLINE_EDITOR_EMAIL=$KIT_EDITOR_EMAIL/"} \
    -e "s/^# Version publiée à installer.*/# Version du kit (à changer lors d'une mise à jour)/" \
    "$ROOT/deploy/.env.example" > "$DIR/.env.example"
cp "$ROOT/deploy/Caddyfile" "$ROOT/deploy/backup.sh" "$ROOT/deploy/restore.sh" \
   "$ROOT/deploy/restore-instance.sh" "$ROOT/deploy/restaurer.sh" "$ROOT/deploy/backup-loop.sh" "$ROOT/deploy/perfs.py" \
   "$ROOT/deploy/copy-backups.sh" "$ROOT/deploy/copie-sauvegardes.sh" "$DIR/"
# Antivirus facultatif (profil « antivirus ») : sa configuration ; l'image se télécharge à
# l'activation, elle n'est pas dans le kit
mkdir -p "$DIR/clamav" && cp "$ROOT"/deploy/clamav/*.conf "$ROOT"/deploy/clamav/start.sh "$ROOT"/deploy/clamav/demarrer.sh "$DIR/clamav/"
# Agent de la console (rc.22, lot CG, D6) : livré désactivé ; rien ne l'installe ni ne le lance
mkdir -p "$DIR/agent" && cp "$ROOT/deploy/agent/setline-agent.py" "$ROOT/deploy/agent/setline-agent.service" "$DIR/agent/"
for f in installer.sh diagnostic.sh LISEZMOI.md COMPOSANTS-TIERS.md; do
  cp "$ROOT/deploy/kit/$f" "$DIR/"
done
# Licence (question 5) : l'EUPL pour le socle ; celle de la version Pro pour le kit Pro
if [ "$EDITION" = pro ]; then
  cp "$ROOT/deploy/kit/LICENCE-EVALUATION.md" "$DIR/"
else
  cp "$ROOT/LICENSE" "$DIR/LICENCE-EUPL.txt"
fi
# Certificat de l'organisation (SETLINE_TLS=client) : déposé ici par elle, jamais livré
mkdir -p "$DIR/certs"
printf '%s\n' "Certificat de votre organisation (SETLINE_TLS=client) : cert.pem, avec les intermédiaires," \
  "et key.pem, sans phrase. Certificat interne : installer.sh y exporte autorite-setlines.crt." > "$DIR/certs/LISEZMOI.txt"
# Autorité de certification interne (1.0.2) : ADFS ou Nextcloud internes, déposée par l'organisation
mkdir -p "$DIR/autorites" && cp "$ROOT/deploy/autorites/LISEZMOI.txt" "$DIR/autorites/"
# Table de clés du compte de service (1.0.8) : dossier réseau au nom de chaque personne
mkdir -p "$DIR/kerberos" && cp "$ROOT/deploy/kerberos/LISEZMOI.txt" "$DIR/kerberos/"
links='s#`demarrage\.md`#`GUIDE-DEMARRAGE.md`#g; s#`installation\.md`#`GUIDE-INSTALLATION.md`#g; s#(demarrage\.md)#(GUIDE-DEMARRAGE.md)#g; s#(installation\.md)#(GUIDE-INSTALLATION.md)#g; s#(manuel-par-profil\.md)#(MANUEL-PAR-PROFIL.md)#g; s#(preparer-serveur\.md)#(PREPARER-SERVEUR.md)#g; s#`preparer-serveur\.md`#`PREPARER-SERVEUR.md`#g; s#(rgpd\.md)#(RGPD.md)#g; s#`rgpd\.md`#`RGPD.md`#g;s#(dossier-securite\.md)#(DOSSIER-SECURITE.md)#g;s#\[`juridique/sous-traitance\.md`\](juridique/sous-traitance\.md)#le contrat de sous-traitance (à demander à l'\''éditeur)#g'
# Guide d'installation du kit (G4, A12) : sans les passages propres au dépôt (git, images tirées
# du registre), balisés <!-- depot --> ... <!-- /depot --> dans docs/installation.md
sed -e '/<!-- depot -->/,/<!-- \/depot -->/d' -e "$links" "$ROOT/docs/installation.md" > "$DIR/GUIDE-INSTALLATION.md"
# Préparer le serveur (A13, session Documents) : joint dès qu'il existe
if [ -f "$ROOT/docs/preparer-serveur.md" ]; then
  sed -e "$links" "$ROOT/docs/preparer-serveur.md" > "$DIR/PREPARER-SERVEUR.md"
fi
sed -e '/<!-- depot -->/,/<!-- \/depot -->/d' -e "$links" "$ROOT/docs/demarrage.md" > "$DIR/GUIDE-DEMARRAGE.md"
sed -e "$links" "$ROOT/docs/manuel-par-profil.md" > "$DIR/MANUEL-PAR-PROFIL.md"
sed -e "$links" "$ROOT/docs/rgpd.md" > "$DIR/RGPD.md"
# Dossier de sécurité pour le RSSI (0.2.6, S1)
sed -e "$links" "$ROOT/docs/dossier-securite.md" > "$DIR/DOSSIER-SECURITE.md"
printf '%s\n' "$VERSION" > "$DIR/VERSION"
# Manifeste de livraison (audit du 30 octobre, T1) : ce qui doit tourner après installation.
# Le contrôle après mise à jour compare /api/health et la page servie à ces valeurs.
# Kit Pro : la branche Alembic de la version Pro compte aussi (deux têtes)
MIGS="$ROOT/backend/migrations/versions/*.py"
[ "$EDITION" = pro ] && MIGS="$MIGS $ROOT/backend/app/pro/migrations/*.py"
# shellcheck disable=SC2086 # motifs de fichiers à développer
revs=$(sed -n 's/^revision[^=]*= *"\([0-9a-f]*\)".*/\1/p' $MIGS | sort)
# shellcheck disable=SC2086
downs=$(sed -n 's/^down_revision[^=]*= *"\([0-9a-f]*\)".*/\1/p' $MIGS | sort -u)
SCHEMA=$(for r in $revs; do echo "$downs" | grep -qx "$r" || printf '%s ' "$r"; done | sed 's/ $//')
{
  echo "version=$VERSION"
  echo "commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo inconnu)"
  echo "build=$BUILD"
  echo "edition=$EDITION"
  echo "construit_le=$(date -u +%Y-%m-%dT%H:%MZ)"
  echo "schema=$SCHEMA"
  for image in $API $WEB $BACKUP; do echo "image=$image $(docker image inspect -f '{{.Id}}' "$image")"; done
  # Images tierces (B-23) : identifiant local et empreinte du registre d'où elles viennent, pour
  # comparer avec « docker image inspect » sur le serveur ou retrouver l'image exacte
  for image in $THIRD; do
    echo "image=$image $(docker image inspect -f '{{.Id}}' "$image")"
    echo "digest=$(docker image inspect -f '{{join .RepoDigests " "}}' "$image")"
  done
} > "$DIR/MANIFESTE"
# Notes de version (B-23) : celles de cette version, sinon un renvoi vers la page des versions
notes=${SETLINE_NOTES:-$ROOT/docs/versions/v$VERSION.md}
{
  echo "# Setlines $VERSION : notes de version"
  echo
  if [ -f "$notes" ]; then
    sed -e '1{/^# /d;}' "$notes"
  else
    echo "Pas de notes pour cette construction : voir les versions publiées sur GitHub."
  fi
} > "$DIR/VERSIONS.md"
chmod +x "$DIR"/*.sh "$DIR/agent/setline-agent.py"
# Tous les fichiers, sous-dossiers compris (clamav/), chemins relatifs pour « sha256sum -c »
(cd "$DIR" && find . -type f ! -name SHA256SUMS ! -name SHA256SUMS.sig | sed 's#^\./##' | LC_ALL=C sort | xargs sha256sum > SHA256SUMS)

# Signature de l'éditeur (B-06, rc.25) : exigée à la publication (KIT_SIGNATURE_REQUISE=1) ;
# sans clé, kit de test, que installer.sh refuse sauf SETLINE_KIT_NON_SIGNE=1
if [ -n "${KIT_SIGNING_KEY:-}" ]; then
  sh "$ROOT/deploy/kit/sign-kit.sh" "$DIR"
elif [ "${KIT_SIGNATURE_REQUISE:-}" = 1 ]; then
  echo "KIT_SIGNING_KEY absent alors que la signature est exigée" >&2
  exit 1
else
  echo "== Kit non signé (construction de test)"
fi

# Sans `zip` (Git Bash du poste, avant-pr.sh), repli sur le module zipfile de Python (0.8.0)
zipper() {
  if command -v zip > /dev/null; then
    zip -qr "$1" "$2"
  else
    for py in python3 python; do
      if "$py" -c "" 2> /dev/null; then
        "$py" -m zipfile -c "$1" "$2"
        return
      fi
    done
    echo "Ni zip ni Python pour assembler le kit" >&2
    return 1
  fi
}
(cd "$OUT" && rm -f "$NAME.zip" && zipper "$NAME.zip" "$NAME" && sha256sum "$NAME.zip" > "$NAME.zip.sha256")
if [ -n "${KIT_SIGNING_KEY:-}" ]; then
  sh "$ROOT/deploy/kit/sign-kit.sh" "$DIR" "$OUT/$NAME.zip"
fi
echo "== Kit prêt : $OUT/$NAME.zip ($(du -h "$OUT/$NAME.zip" | cut -f1))"
