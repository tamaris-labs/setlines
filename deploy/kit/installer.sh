#!/bin/sh
# Guided installation of Setlines from the kit. Help: sh installer.sh --help (text in usage()
# below, printed the same way through a link of another name or sh -s).
set -eu
usage() {
  cat <<'AIDE'
Guided installation of Setlines from the kit.

  sudo sh installer.sh                checks the kit, loads the images, asks the questions,
                                      writes .env and starts Setlines over HTTPS
  sudo sh installer.sh                run again on an installation: switch from trial to
                                      production, change address or certificate, without
                                      losing data
  sh installer.sh --verify            checks the signature and the checksums, installs nothing
                                      (also --verifier)
  sudo sh installer.sh --no-start     writes .env without starting (also --sans-demarrer)
  sudo sh installer.sh --diagnostic   same as sudo sh diagnostic.sh
  sh installer.sh --help              this help (also -h, --aide)
  sudo sh diagnostic.sh               installation status to attach to a support request

Without a terminal, or with --non-interactive (also --sans-question), answers come from the
environment, under the setting's name: SETLINE_ENV (evaluation or production), SETLINE_DOMAIN,
SETLINE_TLS, SETLINE_ADMIN_EMAIL, SETLINE_ADMIN_NAME, SETLINE_ORGANISATION, SETLINE_SMTP_HOST
(empty: links in the log, trial), SETLINE_SMTP_PORT, SETLINE_SMTP_SECURITY, SETLINE_SMTP_USER,
SETLINE_SMTP_PASSWORD, SETLINE_SMTP_FROM, SETLINE_BACKUP_PATH; in production,
SETLINE_COFFRE_CONFIRME=oui.

Updating to a new version (same folder, settings and backups kept):
  sudo python3 agent/setline-agent.py mettre-a-jour-kit setline-kit-VERSION.zip

The interface of the questions is in French; the French option names stay accepted.
AIDE
}
for arg in "$@"; do
  case "$arg" in -h|--aide|--help) usage; exit 0 ;; esac
done
cd "$(dirname "$0")"
KIT=$(pwd)
KIT_CIBLE=${SETLINE_KIT_DIR:-/srv/setline-kit}
SAUVEGARDES_DEFAUT=/srv/setline-sauvegardes

VERIFIER=; DEMARRER=1; NI=
for arg in "$@"; do
  case "$arg" in
    --verify|--verifier) VERIFIER=1 ;;
    --no-start|--sans-demarrer) DEMARRER= ;;
    --non-interactive|--sans-question) NI=1 ;;
    --diagnostic) exec sh ./diagnostic.sh ;;
    *) echo "Option inconnue : $arg (sh installer.sh --help, ou --aide)" >&2; exit 2 ;;
  esac
done
[ -t 0 ] || NI=1

die() { printf '\nErreur : %s\n' "$*" >&2; exit 1; }
warn() { printf 'Attention : %s\n' "$*" >&2; }
titre() { printf '\n== %s\n' "$*"; }

# --- Lancé depuis le code source (essai d'un tiers, 16/12 ; 1.2.1) ---
# L'archive « Source code » de GitHub, ou un clone, porte deploy/kit/installer.sh sans les images :
# le dire avant « SHA256SUMS absent ». Le kit construit n'a pas build-kit.sh.
if [ ! -f images.tar.gz ] && [ -f build-kit.sh ]; then
  die "Vous êtes dans le code source : téléchargez setline-kit-VERSION.zip (page Télécharger, ou les fichiers joints à la version sur GitHub), décompressez-le et lancez son installer.sh. Les archives « Source code » ne contiennent pas le kit et ne s'installent pas.
       This is the source code: download setline-kit-VERSION.zip (Download page, or the files attached to the GitHub release), unzip it and run its installer.sh. The \"Source code\" archives do not contain the kit and cannot be installed."
fi

# --- Prérequis (A5 : messages qui disent la vraie cause) ---

openssl_3() {
  command -v openssl >/dev/null 2>&1 || return 1
  case "$(openssl version 2>/dev/null)" in "OpenSSL "[3-9]*) return 0 ;; esac
  return 1
}

verifier_docker() {
  command -v docker >/dev/null 2>&1 || die "Docker n'est pas installé sur ce serveur : voir PREPARER-SERVEUR.md (Docker Engine 24 ou plus, avec Docker Compose v2)."
  if ! err=$(docker info 2>&1 >/dev/null); then
    case "$err" in
      *"permission denied"*|*"Permission denied"*)
        die "Docker refuse l'accès à l'utilisateur $(id -un) : relancez avec sudo (sudo sh installer.sh), ou ajoutez-le au groupe docker (sudo usermod -aG docker $(id -un), puis reconnectez-vous). Docker lui-même est bien installé." ;;
      *)
        die "Le service Docker ne répond pas : démarrez-le (sudo systemctl start docker). Détail : $(printf '%s' "$err" | head -2)" ;;
    esac
  fi
  docker compose version >/dev/null 2>&1 || die "Docker Compose v2 est requis (paquet docker-compose-plugin) : la commande « docker compose version » doit répondre."
}

# --- Kit signé par l'éditeur (B-06, rc.25) ---
# La liste des empreintes porte une signature Ed25519, vérifiée avec la clé publique de l'éditeur
# (celle de l'agent) ; puis chaque fichier. Un kit non signé n'est accepté que déclaré
# (SETLINE_KIT_NON_SIGNE=1 : construction de test). Le zip a sa propre signature, à vérifier
# avant de l'ouvrir (LISEZMOI.md, « Vérifier le kit »).
echo "Vérification de la signature et de l'intégrité du kit…"
command -v sha256sum >/dev/null 2>&1 || die "sha256sum est requis pour vérifier le kit (paquet coreutils)"
[ -f SHA256SUMS ] || die "SHA256SUMS absent : kit incomplet, installation refusée"
signed=""
if [ -f SHA256SUMS.sig ]; then
  if ! openssl_3; then
    if [ "${SETLINE_KIT_NON_SIGNE:-}" != 1 ]; then
      trouve=$(openssl version 2>/dev/null || echo "aucun")
      die "OpenSSL 3 est requis pour vérifier la signature du kit (trouvé : $trouve). Le kit n'est pas en cause : ce serveur est trop ancien (Ubuntu 24.04 ou Debian 12, et plus récents ; voir PREPARER-SERVEUR.md)."
    fi
  else
    pub=$(mktemp)
    sed -n '/-----BEGIN PUBLIC KEY-----/,/-----END PUBLIC KEY-----/p' agent/setline-agent.py > "$pub"
    if openssl pkeyutl -verify -pubin -inkey "$pub" -rawin -in SHA256SUMS -sigfile SHA256SUMS.sig > /dev/null 2>&1; then
      signed=1
    fi
    rm -f "$pub"
  fi
fi
if [ -z "$signed" ]; then
  if [ "${SETLINE_KIT_NON_SIGNE:-}" = 1 ]; then
    echo "Attention : kit non signé, accepté parce que SETLINE_KIT_NON_SIGNE=1" >&2
  elif [ -f SHA256SUMS.sig ]; then
    echo "Signature du kit invalide : installation refusée." >&2
    echo "Le kit a été modifié depuis sa signature. N'installez qu'un kit remis par l'éditeur (LISEZMOI.md, « Vérifier le kit »)." >&2
    exit 1
  else
    echo "Kit non signé : installation refusée." >&2
    echo "N'installez qu'un kit remis par l'éditeur (LISEZMOI.md, « Vérifier le kit »)." >&2
    exit 1
  fi
fi
sha256sum -c --quiet SHA256SUMS || die "Un fichier du kit a changé depuis sa construction : installation refusée."
[ -n "$VERIFIER" ] && { echo "Kit vérifié."; exit 0; }

command -v openssl >/dev/null 2>&1 || die "OpenSSL est requis pour générer les secrets (paquet openssl)"
verifier_docker

# --- Dossier fixe du kit (/srv/setline-kit) : l'agent et la mise à jour l'attendent ---

if [ ! -f .env ] && [ "$KIT" != "$KIT_CIBLE" ] && [ "${SETLINE_KIT_SUR_PLACE:-}" != 1 ]; then
  if [ -f "$KIT_CIBLE/.env" ]; then
    die "Setlines est déjà installé dans $KIT_CIBLE. Pour le mettre à jour avec ce kit : sudo python3 $KIT/agent/setline-agent.py mettre-a-jour-kit <le zip de ce kit>. Pour changer ses réglages : sudo sh $KIT_CIBLE/installer.sh"
  fi
  echo
  echo "Setlines s'installe dans $KIT_CIBLE : la mise à jour et l'agent de la console l'y trouvent."
  if [ -z "$NI" ]; then
    printf 'Copier le kit dans %s et continuer ? [O/n] ' "$KIT_CIBLE"
    read -r rep || rep=n
    case "$rep" in n|N|non|Non) die "Installation arrêtée. Pour installer ici malgré tout : SETLINE_KIT_SUR_PLACE=1 sudo sh installer.sh" ;; esac
  fi
  if ! mkdir -p "$KIT_CIBLE" 2>/dev/null || [ ! -w "$KIT_CIBLE" ]; then die "Impossible d'écrire dans $KIT_CIBLE : relancez avec sudo (sudo sh installer.sh)."; fi
  cp -a "$KIT"/. "$KIT_CIBLE"/
  echo "Kit copié dans $KIT_CIBLE ; suite de l'installation depuis ce dossier."
  exec sh "$KIT_CIBLE/installer.sh" "$@"
fi

# Une autre installation sur ce serveur partage le nom de projet « setline » et donc ses volumes
if [ ! -f .env ] && docker volume inspect setline_db-data >/dev/null 2>&1; then
  die "Une installation de Setlines existe déjà sur ce serveur (volume setline_db-data), avec un autre dossier. Pour la mettre à jour : sudo python3 agent/setline-agent.py mettre-a-jour-kit <le zip de ce kit>. Ne la remplacez pas sans sauvegarde (GUIDE-INSTALLATION.md, « Sauvegardes »)."
fi

# --- Images : chargées seulement si celles du manifeste manquent ---

images_presentes() {
  [ -f MANIFESTE ] || return 1
  grep '^image=' MANIFESTE | while read -r ligne; do
    nom=$(printf '%s' "${ligne#image=}" | cut -d' ' -f1)
    id=$(printf '%s' "${ligne#image=}" | cut -d' ' -f2)
    [ "$(docker image inspect -f '{{.Id}}' "$nom" 2>/dev/null)" = "$id" ] || { echo manque; break; }
  done | grep -q manque && return 1
  return 0
}
if images_presentes; then
  echo "Images déjà chargées."
else
  echo "Chargement des images (quelques minutes)…"
  gunzip -c images.tar.gz | docker load
fi

# --- Lecture et écriture de .env ---

env_get() {
  [ -f .env ] || return 0
  sed -n "s/^$1=//p" .env | tail -1 | tr -d '\r' | sed -e "s/^'\(.*\)'\$/\1/" -e 's/^"\(.*\)"$/\1/'
}
# Retour chariot d'une valeur collée ou déposée depuis Windows (essai réel du kit, 16/12 : un mot
# de passe SMTP terminé par \r, recopié dans .env, et l'envoi refusé) : retiré, en le disant
sans_cr() {
  case "$1" in
    *"$(printf '\r')"*)
      warn "retour chariot (fin de ligne Windows) retiré de la valeur de $2"
      printf '%s' "$1" | tr -d '\r' ;;
    *) printf '%s' "$1" ;;
  esac
}
# Valeur entre apostrophes si elle contient ce que Docker Compose interpréterait (G3) ; entre
# guillemets si elle contient une apostrophe (« Commune d'Essai »), sans $ ni \ ni " alors
env_quote() {
  case "$1" in
    *"'"*) printf '"%s"' "$1" ;;
    *[!A-Za-z0-9@._:/+,=-]*) printf "'%s'" "$1" ;;
    *) printf '%s' "$1" ;;
  esac
}
env_set() {
  K="$1" V="$(env_quote "$(sans_cr "$2" "$1")")" awk '
    BEGIN { k = ENVIRON["K"]; v = ENVIRON["V"] }
    index($0, k "=") == 1 { if (!d) { print k "=" v; d = 1 }; next }
    { print }
    END { if (!d) print k "=" v }' .env > .env.tmp
  cat .env.tmp > .env
  rm -f .env.tmp
}
secret() { openssl rand -base64 "$1" 2>/dev/null | tr -d '\n/+=' | cut -c1-"$2"; }

# --- Questions ---

# Copie des sauvegardes hors du serveur (1.0.7, copy-backups.sh) : S3 (OVH, Scaleway, AWS,
# MinIO sur site…) ou SFTP. Sans terminal : SETLINE_COPIE et ses réglages dans l'environnement ;
# pour SFTP, l'empreinte du serveur doit alors être déposée dans copie/known_hosts.
regler_copie() {
  titre "Copie des sauvegardes hors du serveur"
  echo "Chaque nuit, les sauvegardes chiffrées peuvent partir vers un stockage S3 (OVH, Scaleway,"
  echo "AWS, MinIO dans vos murs…) ou un serveur SFTP. Sans copie, un serveur perdu emporte ses sauvegardes."
  for v in SETLINE_COPIE SETLINE_COPIE_S3_ENDPOINT SETLINE_COPIE_S3_REGION SETLINE_COPIE_S3_BUCKET \
    SETLINE_COPIE_S3_ACCESS_KEY SETLINE_COPIE_S3_SECRET_KEY SETLINE_COPIE_SFTP_HOST \
    SETLINE_COPIE_SFTP_PORT SETLINE_COPIE_SFTP_USER SETLINE_COPIE_SFTP_PATH; do
    eval "[ -n \"\${$v:-}\" ]" || eval "$v=\$(env_get $v)"
  done
  _dest=${SETLINE_COPIE:-aucune}
  SETLINE_COPIE=
  ask SETLINE_COPIE "Destination de la copie : s3, sftp ou aucune" "s3" "$_dest"
  case "$SETLINE_COPIE" in
    aucune | non | "")
      SETLINE_COPIE=
      [ "$SETLINE_ENV" = production ] && warn "aucune copie hors du serveur : copiez $SAUV ailleurs par vos propres moyens."
      return 0 ;;
    s3)
      ask SETLINE_COPIE_S3_ENDPOINT "Adresse du service S3 (https)" "https://s3.gra.io.cloud.ovh.net"
      case "$SETLINE_COPIE_S3_ENDPOINT" in https://?*) ;; *) die "adresse S3 en https attendue" ;; esac
      ask SETLINE_COPIE_S3_REGION "Région (vide si le service n'en demande pas)" "gra"
      ask SETLINE_COPIE_S3_BUCKET "Seau, suivi d'un dossier au besoin" "sauvegardes-setlines/mairie"
      ask SETLINE_COPIE_S3_ACCESS_KEY "Identifiant de la clé d'accès (une clé limitée à ce seau)" ""
      ask_secret SETLINE_COPIE_S3_SECRET_KEY "Clé secrète (non affichée)"
      { [ -n "$SETLINE_COPIE_S3_BUCKET" ] && [ -n "$SETLINE_COPIE_S3_ACCESS_KEY" ] && [ -n "$SETLINE_COPIE_S3_SECRET_KEY" ]; } \
        || die "seau, identifiant et clé secrète sont nécessaires pour la copie S3"
      # Compose lirait un $ dans une valeur entre guillemets : une clé avec apostrophe est refusée
      case "$SETLINE_COPIE_S3_ACCESS_KEY$SETLINE_COPIE_S3_SECRET_KEY" in *"'"*) die "clé S3 avec apostrophe : créez-en une autre" ;; esac ;;
    sftp)
      ask SETLINE_COPIE_SFTP_HOST "Serveur SFTP" "sauvegardes.mairie.local"
      ask SETLINE_COPIE_SFTP_PORT "Port" "22" "${SETLINE_COPIE_SFTP_PORT:-22}"
      ask SETLINE_COPIE_SFTP_USER "Compte sur ce serveur" "setlines"
      ask SETLINE_COPIE_SFTP_PATH "Dossier de dépôt sur ce serveur" "/srv/sauvegardes/setlines"
      { [ -n "$SETLINE_COPIE_SFTP_HOST" ] && [ -n "$SETLINE_COPIE_SFTP_USER" ] && [ -n "$SETLINE_COPIE_SFTP_PATH" ]; } \
        || die "serveur, compte et dossier sont nécessaires pour la copie SFTP"
      mkdir -p copie && chmod 700 copie
      if [ ! -s copie/cle ]; then
        command -v ssh-keygen >/dev/null 2>&1 || die "ssh-keygen absent : déposez une clé privée dans $KIT/copie/cle"
        ssh-keygen -q -t ed25519 -N '' -C "setlines-sauvegardes" -f copie/cle
        echo
        echo "Clé créée. Ajoutez cette ligne au fichier ~/.ssh/authorized_keys du compte $SETLINE_COPIE_SFTP_USER"
        echo "sur $SETLINE_COPIE_SFTP_HOST (de préférence limité au SFTP) :"
        echo "  $(cat copie/cle.pub)"
      fi
      chmod 600 copie/cle
      if [ ! -s copie/known_hosts ]; then
        ssh-keyscan -p "$SETLINE_COPIE_SFTP_PORT" "$SETLINE_COPIE_SFTP_HOST" > copie/.known_hosts.tmp 2>/dev/null || true
        [ -s copie/.known_hosts.tmp ] || die "serveur SFTP injoignable ($SETLINE_COPIE_SFTP_HOST:$SETLINE_COPIE_SFTP_PORT)"
        echo
        echo "Empreintes présentées par $SETLINE_COPIE_SFTP_HOST : comparez-les à celles du serveur."
        ssh-keygen -lf copie/.known_hosts.tmp | sed 's/^/  /'
        if ask_yn "Ces empreintes sont-elles bien celles de votre serveur ?" n n; then
          mv copie/.known_hosts.tmp copie/known_hosts
        else
          rm -f copie/.known_hosts.tmp
          die "empreinte non confirmée : déposez celle du serveur dans $KIT/copie/known_hosts, puis relancez."
        fi
      fi ;;
    *) die "destination inconnue : s3, sftp ou aucune" ;;
  esac
}

# ask VARIABLE "question" "exemple" "défaut" : la réponse donnée dans l'environnement l'emporte
# sans terminal ; avec un terminal, elle devient la valeur proposée
ask() {
  _var=$1; _q=$2; _ex=$3; _def=${4:-}
  eval "_pre=\${$_var:-}"
  [ -n "$_pre" ] && _def=$_pre
  if [ -n "$NI" ]; then
    _def=$(sans_cr "$_def" "$_var")
    eval "$_var=\$_def"
    return 0
  fi
  printf '\n%s\n' "$_q"
  [ -n "$_ex" ] && printf '  (exemple : %s)\n' "$_ex"
  if [ -n "$_def" ]; then printf '  [%s] > ' "$_def"; else printf '  > '; fi
  read -r _rep || die "Saisie interrompue"
  [ -n "$_rep" ] || _rep=$_def
  _rep=$(sans_cr "$_rep" "$_var")
  eval "$_var=\$_rep"
}
ask_secret() {
  _var=$1; _q=$2
  eval "_pre=\${$_var:-}"
  _pre=$(sans_cr "$_pre" "$_var")
  if [ -n "$NI" ]; then eval "$_var=\$_pre"; return 0; fi
  printf '\n%s\n' "$_q"
  [ -n "$_pre" ] && printf '  (Entrée : garder l'"'"'actuel)\n'
  printf '  > '
  stty -echo 2>/dev/null || true
  read -r _rep || _rep=
  stty echo 2>/dev/null || true
  printf '\n'
  [ -n "$_rep" ] || _rep=$_pre
  _rep=$(sans_cr "$_rep" "$_var")
  eval "$_var=\$_rep"
}
# ask_yn "question" défaut(o|n) [réponse sans terminal]
ask_yn() {
  if [ -n "$NI" ]; then
    case "${3:-$2}" in o|oui) return 0 ;; *) return 1 ;; esac
  fi
  while :; do
    if [ "$2" = o ]; then printf '\n%s [O/n] ' "$1"; else printf '\n%s [o/N] ' "$1"; fi
    read -r _rep || die "Saisie interrompue"
    [ -n "$_rep" ] || _rep=$2
    case "$_rep" in o|O|oui|Oui|OUI) return 0 ;; n|N|non|Non|NON) return 1 ;; esac
    echo "  Répondez o (oui) ou n (non)."
  done
}
# Une apostrophe avec $, \ ou " ne s'écrit pas sans ambiguïté dans .env
ecrivable() {
  # shellcheck disable=SC1003 # apostrophe, dollar, barre oblique inverse ou guillemet
  case "$2" in
    *"'"*'$'*|*'$'*"'"*|*"'"*'\'*|*'\'*"'"*|*"'"*'"'*|*'"'*"'"*)
      echo "  $1 : une apostrophe ne peut pas s'y mêler à \$, \\ ou \"."; return 1 ;;
  esac
  return 0
}
est_ip() { printf '%s' "$1" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}$'; }
est_courriel() { printf '%s' "$1" | grep -Eq '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'; }
est_exemple() { printf '%s' "$1" | grep -qi 'ma-commune\|^prénom nom$\|^prenom nom$'; }
port_pris() {
  command -v ss >/dev/null 2>&1 || return 1
  [ -n "$(ss -ltnH "sport = :$1" 2>/dev/null)" ]
}
caddy_actif() { [ -n "$(docker compose ps -q caddy 2>/dev/null)" ]; }

# Let's Encrypt testé avant (A4) : nom public, résolu vers une adresse publique, ports libres.
# Rend la raison d'un refus sur la sortie.
test_letsencrypt() {
  if est_ip "$1"; then echo "Let's Encrypt ne délivre pas de certificat pour une adresse IP."; return 1; fi
  case "$1" in *.*) ;; *) echo "« $1 » est un nom court, inconnu d'Internet."; return 1 ;; esac
  ips=$(getent ahostsv4 "$1" 2>/dev/null | awk '{print $1}' | sort -u)
  [ -n "$ips" ] || { echo "« $1 » ne se résout pas depuis ce serveur (DNS) : enregistrement à créer chez votre hébergeur de nom."; return 1; }
  for ip in $ips; do
    case "$ip" in
      10.*|127.*|192.168.*|169.254.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*|100.6[4-9].*|100.[7-9][0-9].*|100.1[01][0-9].*|100.12[0-7].*)
        echo "« $1 » pointe vers $ip, une adresse du réseau interne : Let's Encrypt ne peut pas la joindre depuis Internet."; return 1 ;;
    esac
  done
  if ! caddy_actif; then
    for p in 80 443; do
      port_pris "$p" && { echo "Le port $p est déjà pris sur ce serveur (un autre service web ?)."; return 1; }
    done
  fi
  return 0
}

# Certificat déposé par l'organisation : présent, valide, du bon nom, avec sa clé
test_client() {
  if [ ! -f certs/cert.pem ] || [ ! -f certs/key.pem ]; then echo "Déposez le certificat dans $KIT/certs/cert.pem (avec les intermédiaires) et sa clé dans $KIT/certs/key.pem."; return 1; fi
  openssl x509 -in certs/cert.pem -noout 2>/dev/null || { echo "certs/cert.pem n'est pas un certificat au format PEM (-----BEGIN CERTIFICATE-----)."; return 1; }
  openssl x509 -in certs/cert.pem -noout -checkend 0 >/dev/null 2>&1 || { echo "Le certificat a expiré ($(openssl x509 -in certs/cert.pem -noout -enddate | sed 's/notAfter=//'))."; return 1; }
  if est_ip "$1"; then
    openssl x509 -in certs/cert.pem -noout -checkip "$1" 2>/dev/null | grep -q 'does match' || { echo "Le certificat ne couvre pas l'adresse $1."; return 1; }
  else
    openssl x509 -in certs/cert.pem -noout -checkhost "$1" 2>/dev/null | grep -q 'does match' || { echo "Le certificat ne couvre pas le nom $1 (noms couverts : $(openssl x509 -in certs/cert.pem -noout -ext subjectAltName 2>/dev/null | tail -n +2 | tr -d ' '))."; return 1; }
  fi
  [ "$(openssl x509 -in certs/cert.pem -noout -pubkey 2>/dev/null)" = "$(openssl pkey -in certs/key.pem -pubout 2>/dev/null)" ] || { echo "certs/key.pem n'est pas la clé de ce certificat (ou elle est protégée par une phrase : fournissez-la sans)."; return 1; }
  chmod 600 certs/key.pem
  openssl x509 -in certs/cert.pem -noout -checkend 2592000 >/dev/null 2>&1 || warn "le certificat expire dans moins d'un mois : prévoyez son remplacement."
  return 0
}

choisir_certificat() {
  _nom=$1; _exclure=${2:-}
  if [ -n "${SETLINE_TLS:-}" ] && [ "$SETLINE_TLS" != "$_exclure" ]; then
    TLS=$SETLINE_TLS
  elif [ -n "$NI" ]; then
    if est_ip "$_nom"; then TLS=interne; elif [ -f certs/cert.pem ]; then TLS=client; else TLS=letsencrypt; fi
    [ "$TLS" = "$_exclure" ] && TLS=interne
  else
    echo
    echo "Certificat HTTPS de $_nom : deux questions, puis seulement les choix qui marchent."
    public=n
    if ! est_ip "$_nom" && [ "$_exclure" != letsencrypt ]; then
      ask_yn "1. Ce nom est-il joignable depuis Internet (DNS public, ports 80 et 443 ouverts vers ce serveur) ?" n && public=o
    fi
    propre=n
    ask_yn "2. Votre organisation fournit-elle un certificat pour ce nom (sa propre autorité ou un fournisseur) ?" n && propre=o
    set --
    [ "$public" = o ] && set -- "$@" letsencrypt
    [ "$propre" = o ] && [ "$_exclure" != client ] && set -- "$@" client
    [ "$_exclure" != interne ] && set -- "$@" interne
    conseil=$1
    echo
    i=0
    for c in "$@"; do
      i=$((i + 1))
      case "$c" in
        letsencrypt) libelle="Let's Encrypt : certificat gratuit, reconnu partout, renouvelé tout seul" ;;
        client) libelle="Certificat de votre organisation : déposé dans certs/cert.pem et certs/key.pem" ;;
        interne) libelle="Certificat interne créé par ce serveur : valable aussi pour une adresse IP ; les postes affichent un avertissement tant que son autorité n'y est pas installée" ;;
      esac
      [ "$c" = "$conseil" ] && libelle="$libelle (conseillé)"
      printf '  %s. %s\n' "$i" "$libelle"
    done
    while :; do
      printf '  Votre choix [1] > '
      read -r _rep || die "Saisie interrompue"
      [ -n "$_rep" ] || _rep=1
      if [ "$_rep" -ge 1 ] 2>/dev/null && [ "$_rep" -le "$#" ]; then
        eval "TLS=\${$_rep}"
        break
      fi
      echo "  Choix entre 1 et $#."
    done
  fi
  case "$TLS" in letsencrypt|client|interne|local) ;; *) die "SETLINE_TLS=$TLS inconnu : letsencrypt, client, interne ou local" ;; esac
  if [ "$TLS" = letsencrypt ] && [ "${SETLINE_TLS_SANS_TEST:-}" != 1 ]; then
    if ! raison=$(test_letsencrypt "$_nom"); then
      echo
      echo "Let's Encrypt ne marchera pas : $raison"
      [ -n "$NI" ] && [ -n "${SETLINE_TLS:-}" ] && die "certificat Let's Encrypt impossible (SETLINE_TLS_SANS_TEST=1 pour passer outre)"
      echo "Repli sur un autre certificat."
      SETLINE_TLS=
      choisir_certificat "$_nom" letsencrypt
      return 0
    fi
  fi
  if [ "$TLS" = client ]; then
    mkdir -p certs
    while ! raison=$(test_client "$_nom"); do
      echo
      echo "Certificat de l'organisation : $raison"
      [ -n "$NI" ] && die "certificat de l'organisation inutilisable"
      if ask_yn "Les fichiers sont-ils corrigés (sinon, choisir un autre certificat) ?" o; then continue; fi
      SETLINE_TLS=
      choisir_certificat "$_nom" client
      return 0
    done
    echo "Certificat de l'organisation vérifié : nom, validité, clé."
  fi
}

# Phrase et clé au coffre (S5) : obligatoire au passage en production, facultatif en essai
coffre() {
  echo
  echo "Deux secrets permettent de restaurer Setlines sur un autre serveur : la clé de l'application"
  echo "(SETLINE_SECRET_KEY) et la phrase des sauvegardes (BACKUP_PASSPHRASE). Perdus, les"
  echo "sauvegardes sont illisibles. Rangez-les dans votre coffre de mots de passe."
  if [ "$1" != production ]; then
    echo "En essai, c'est facultatif : ils restent dans .env (et la phrase dans Réglages)."
    return 0
  fi
  if [ -n "$NI" ]; then
    [ "${SETLINE_COFFRE_CONFIRME:-}" = oui ] || die "passage en production : confirmez que SETLINE_SECRET_KEY et BACKUP_PASSPHRASE sont au coffre (SETLINE_COFFRE_CONFIRME=oui)"
    return 0
  fi
  if ask_yn "Les afficher maintenant pour les copier ?" o; then
    printf '\n  SETLINE_SECRET_KEY = %s\n  BACKUP_PASSPHRASE  = %s\n' "$(env_get SETLINE_SECRET_KEY)" "$(env_get BACKUP_PASSPHRASE)"
  fi
  while :; do
    printf '\nTapez « rangés » quand les deux sont dans votre coffre > '
    read -r _rep || die "Saisie interrompue"
    case "$_rep" in rangés|ranges|rangé|range) break ;; esac
  done
  [ -t 1 ] && command -v clear >/dev/null 2>&1 && ask_yn "Effacer l'écran (les secrets y sont affichés) ?" o && clear
  return 0
}

# --- Réglages ---

NOUVEAU=
if [ ! -f .env ]; then
  NOUVEAU=1
  cp .env.example .env
  chmod 600 .env
  db=$(secret 32 40); key=$(secret 48 60); bk=$(secret 32 40); mg=$(secret 48 48)
  ap=$(secret 32 40); sv=$(secret 32 40)
  env_set POSTGRES_PASSWORD "$db"; env_set SETLINE_SECRET_KEY "$key"; env_set BACKUP_PASSPHRASE "$bk"
  env_set SETLINE_MANAGEMENT_TOKEN "$mg"; env_set POSTGRES_APP_PASSWORD "$ap"; env_set POSTGRES_BACKUP_PASSWORD "$sv"
  echo "Fichier .env créé : mot de passe de la base, clé de l'application et phrase des sauvegardes générés."
else
  chmod 600 .env
  # rc.22 : jeton de la connexion de gestion, sans aucune portée (rien ne remonte sans accord)
  if ! grep -q "^SETLINE_MANAGEMENT_TOKEN=" .env; then
    printf '\n# Connexion de gestion (rc.22) : rien ne remonte sans accord dans Réglages › Hébergement\nSETLINE_MANAGEMENT_TOKEN=%s\nSETLINE_MANAGEMENT_SCOPES=\n' "$(secret 48 48)" >> .env
  fi
  # rc.26 (B-19) : logins de la base pour l'API et la sauvegarde, créés au démarrage de l'API
  for cle in POSTGRES_APP_PASSWORD POSTGRES_BACKUP_PASSWORD BACKUP_PASSPHRASE; do
    if [ -z "$(env_get "$cle")" ]; then
      env_set "$cle" "$(secret 32 40)"
      echo "$cle ajouté à .env"
    fi
  done
  # Installation guidée interrompue avant d'écrire l'adresse : on reprend les questions, secrets
  # gardés
  [ -n "$(env_get SETLINE_PUBLIC_URL)" ] || NOUVEAU=1
fi

ENV_ACTUEL=$(env_get SETLINE_ENV)
TLS_ACTUEL=$(env_get SETLINE_TLS)
CHANGER=1
if [ -z "$NOUVEAU" ]; then
  titre "Setlines est déjà installé ici"
  echo "Mode : ${ENV_ACTUEL:-évaluation} ; adresse : $(env_get SETLINE_PUBLIC_URL) ; certificat : ${TLS_ACTUEL:-non réglé}"
  if [ -n "$NI" ]; then
    # Sans terminal : on ne change que ce qui est demandé dans l'environnement
    [ -n "${SETLINE_ENV:-}${SETLINE_DOMAIN:-}${SETLINE_TLS:-}" ] || CHANGER=
  else
    echo
    [ "$ENV_ACTUEL" != production ] && echo "  1. Passer en production (les données sont gardées)"
    echo "  2. Changer l'adresse, le certificat, l'administrateur ou le courriel"
    echo "  3. Ne rien changer (ajoute seulement les réglages manquants)"
    printf '  Votre choix > '
    read -r _rep || _rep=3
    case "$_rep" in
      1) [ "$ENV_ACTUEL" != production ] || die "déjà en production"; SETLINE_ENV=production ;;
      2) ;;
      *) CHANGER= ;;
    esac
  fi
fi

if [ -n "$CHANGER" ]; then
  # Valeurs proposées : la réponse donnée, sinon l'actuelle
  : "${SETLINE_ENV:=${ENV_ACTUEL:-}}"
  if [ -n "$NOUVEAU" ] && [ -z "$NI" ]; then
    titre "1. Essai ou production"
    echo "Essai : données fictives, sans obligation (double facteur, coffre) ; se passe en production"
    echo "plus tard en relançant sudo sh installer.sh, sans perdre les données."
    if ask_yn "Installer directement en production ?" n; then SETLINE_ENV=production; else SETLINE_ENV=evaluation; fi
  fi
  [ -n "$SETLINE_ENV" ] || SETLINE_ENV=evaluation
  [ "$SETLINE_ENV" = production ] || [ "$SETLINE_ENV" = evaluation ] || [ "$SETLINE_ENV" = development ] || die "SETLINE_ENV=$SETLINE_ENV : evaluation ou production"

  titre "2. Adresse"
  while :; do
    ask SETLINE_DOMAIN "Nom (ou adresse IP) par lequel les postes ouvriront Setlines" "setline.ma-commune.fr, ou 192.168.1.20" "$(env_get SETLINE_DOMAIN)"
    SETLINE_DOMAIN=$(printf '%s' "$SETLINE_DOMAIN" | sed -e 's#^[A-Za-z]*://##' -e 's#[/:].*$##' | tr '[:upper:]' '[:lower:]')
    if [ -z "$SETLINE_DOMAIN" ]; then msg="réponse obligatoire"
    elif est_exemple "$SETLINE_DOMAIN"; then msg="c'est l'exemple : indiquez le nom de votre serveur"
    elif ! printf '%s' "$SETLINE_DOMAIN" | grep -Eq '^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$'; then msg="nom invalide (lettres, chiffres, points et tirets)"
    elif [ "$SETLINE_DOMAIN" = localhost ] && [ "${SETLINE_TLS:-}" != local ]; then msg="localhost n'est joignable que depuis ce serveur : indiquez son nom ou son adresse IP"
    else break; fi
    [ -n "$NI" ] && die "SETLINE_DOMAIN : $msg"
    echo "  $msg."; SETLINE_DOMAIN=
  done

  titre "3. Certificat HTTPS"
  SETLINE_TLS=${SETLINE_TLS:-$TLS_ACTUEL}
  [ -z "$NI" ] && [ -n "$SETLINE_TLS" ] && [ "$SETLINE_TLS" != local ] && ! ask_yn "Garder le certificat actuel ($SETLINE_TLS) ?" o && SETLINE_TLS=
  choisir_certificat "$SETLINE_DOMAIN"
  echo "Certificat retenu : $TLS"
  if [ "$TLS" = local ]; then
    [ "$SETLINE_ENV" != production ] || die "SETLINE_TLS=local (HTTP sur cette machine, dépannage) est refusé en production"
    PUBLIC_URL="http://localhost:$(env_get SETLINE_PORT | grep . || echo 8080)"
  else
    PUBLIC_URL="https://$SETLINE_DOMAIN"
  fi

  titre "4. Administrateur et organisation"
  while :; do
    ask SETLINE_ADMIN_EMAIL "Courriel du premier administrateur (il reçoit le lien de connexion)" "dsi@ma-commune.fr" "$(env_get SETLINE_ADMIN_EMAIL)"
    if est_courriel "$SETLINE_ADMIN_EMAIL" && ! est_exemple "$SETLINE_ADMIN_EMAIL"; then break; fi
    [ -n "$NI" ] && die "SETLINE_ADMIN_EMAIL manquant, invalide ou d'exemple"
    echo "  Adresse invalide, ou celle de l'exemple."; SETLINE_ADMIN_EMAIL=
  done
  while :; do
    ask SETLINE_ADMIN_NAME "Son prénom et son nom" "Prénom Nom" "$(env_get SETLINE_ADMIN_NAME)"
    if [ -n "$SETLINE_ADMIN_NAME" ] && ! est_exemple "$SETLINE_ADMIN_NAME" && ecrivable "Nom" "$SETLINE_ADMIN_NAME"; then break; fi
    [ -n "$NI" ] && die "SETLINE_ADMIN_NAME manquant ou d'exemple"
    echo "  Obligatoire, et pas celui de l'exemple."; SETLINE_ADMIN_NAME=
  done
  while :; do
    ask SETLINE_ORGANISATION "Nom de l'organisation, tel qu'il s'affichera" "Commune de Ma-Commune" "$(env_get SETLINE_ORGANISATION)"
    if [ -n "$SETLINE_ORGANISATION" ] && ! est_exemple "$SETLINE_ORGANISATION" && ecrivable "Nom" "$SETLINE_ORGANISATION"; then break; fi
    [ -n "$NI" ] && die "SETLINE_ORGANISATION manquant ou d'exemple"
    echo "  Obligatoire, et pas celui de l'exemple."; SETLINE_ORGANISATION=
  done

  titre "5. Courriel"
  echo "Setlines envoie les liens de connexion par courriel."
  [ "$SETLINE_ENV" = production ] || echo "En essai, laissez vide : les liens s'écrivent alors dans le journal (lisible par qui administre le serveur)."
  while :; do
    ask SETLINE_SMTP_HOST "Serveur d'envoi (SMTP)" "smtp.ma-commune.fr" "$(env_get SETLINE_SMTP_HOST)"
    if [ -z "$SETLINE_SMTP_HOST" ]; then
      [ "$SETLINE_ENV" != production ] && break
      msg="obligatoire en production : sans courriel, personne ne reçoit son lien"
    elif est_exemple "$SETLINE_SMTP_HOST"; then msg="c'est l'exemple"
    elif ! printf '%s' "$SETLINE_SMTP_HOST" | grep -Eq '^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$'; then msg="nom de serveur invalide"
    else break; fi
    [ -n "$NI" ] && die "SETLINE_SMTP_HOST : $msg"
    echo "  $msg."; SETLINE_SMTP_HOST=
  done
  if [ -n "$SETLINE_SMTP_HOST" ]; then
    ask SETLINE_SMTP_PORT "Port" "587 (STARTTLS), 465 (TLS direct), 25 (relais interne)" "$(env_get SETLINE_SMTP_PORT | grep . || echo 587)"
    # shellcheck disable=SC2153 # affectée par ask (eval)
    case "$SETLINE_SMTP_PORT" in 465) sec=ssl ;; 25) sec=aucun ;; *) sec=starttls ;; esac
    [ -n "$(env_get SETLINE_SMTP_SECURITY)" ] && [ "$SETLINE_SMTP_PORT" = "$(env_get SETLINE_SMTP_PORT)" ] && sec=$(env_get SETLINE_SMTP_SECURITY)
    while :; do
      ask SETLINE_SMTP_SECURITY "Connexion au serveur : starttls, ssl (TLS direct) ou aucun (relais interne sans chiffrement)" "" "$sec"
      case "$SETLINE_SMTP_SECURITY" in starttls|ssl|aucun) break ;; esac
      [ -n "$NI" ] && die "SETLINE_SMTP_SECURITY : starttls, ssl ou aucun"
      SETLINE_SMTP_SECURITY=
    done
    ask SETLINE_SMTP_USER "Identifiant (vide si le serveur n'en demande pas)" "" "$(env_get SETLINE_SMTP_USER)"
    if [ -n "$SETLINE_SMTP_USER" ]; then
      [ -n "${SETLINE_SMTP_PASSWORD:-}" ] || SETLINE_SMTP_PASSWORD=$(env_get SETLINE_SMTP_PASSWORD)
      while :; do
        ask_secret SETLINE_SMTP_PASSWORD "Mot de passe (non affiché)"
        ecrivable "Mot de passe" "$SETLINE_SMTP_PASSWORD" && break
        [ -n "$NI" ] && die "SETLINE_SMTP_PASSWORD : apostrophe mêlée à \$, \ ou \""
        SETLINE_SMTP_PASSWORD=
      done
    else
      SETLINE_SMTP_PASSWORD=
    fi
    from=$(env_get SETLINE_SMTP_FROM)
    [ -n "$from" ] && ! est_exemple "$from" || from="Setlines <no-reply@${SETLINE_ADMIN_EMAIL#*@}>"
    ask SETLINE_SMTP_FROM "Expéditeur des courriels" "" "$from"
    LIENS=false
  else
    LIENS=true
  fi

  # Sauvegardes hors du dossier du kit (B9), même chemin d'une version à l'autre
  SAUV=${SETLINE_BACKUP_PATH:-$(env_get SETLINE_BACKUP_PATH)}
  SAUV=${SAUV:-$SAUVEGARDES_DEFAUT}
  case "$SAUV" in
    /*) ;;
    *)
      ancien=$SAUV; [ -n "$ancien" ] || ancien=./sauvegardes
      echo
      echo "Les sauvegardes sont dans le dossier du kit ($ancien) : elles disparaîtraient avec lui."
      if ask_yn "Les déplacer dans $SAUVEGARDES_DEFAUT ?" o n; then
        SAUV=$SAUVEGARDES_DEFAUT
        mkdir -p "$SAUV"
        if [ -d "$ancien" ]; then
          docker compose stop backup >/dev/null 2>&1 || true
          cp -a "$ancien"/. "$SAUV"/ && rm -rf "$ancien"
          echo "Sauvegardes déplacées dans $SAUV."
        fi
      elif [ "$SETLINE_ENV" = production ]; then
        warn "sauvegardes laissées dans le dossier du kit, à copier hors du serveur."
      fi
      ;;
  esac
  mkdir -p "$SAUV" 2>/dev/null || die "impossible de créer le dossier des sauvegardes $SAUV : relancez avec sudo (sudo sh installer.sh)"
  regler_copie

  titre "Récapitulatif"
  echo "  Mode           : $SETLINE_ENV"
  echo "  Adresse        : $PUBLIC_URL"
  echo "  Certificat     : $TLS"
  echo "  Administrateur : $SETLINE_ADMIN_NAME <$SETLINE_ADMIN_EMAIL>"
  echo "  Organisation   : $SETLINE_ORGANISATION"
  if [ "$LIENS" = true ]; then echo "  Courriel       : aucun (liens de connexion dans le journal)"
  else echo "  Courriel       : $SETLINE_SMTP_HOST:$SETLINE_SMTP_PORT ($SETLINE_SMTP_SECURITY), expéditeur $SETLINE_SMTP_FROM"; fi
  echo "  Sauvegardes    : $SAUV"
  case "$SETLINE_COPIE" in
    s3) echo "  Copie          : S3, $SETLINE_COPIE_S3_ENDPOINT, seau $SETLINE_COPIE_S3_BUCKET" ;;
    sftp) echo "  Copie          : SFTP, $SETLINE_COPIE_SFTP_USER@$SETLINE_COPIE_SFTP_HOST:$SETLINE_COPIE_SFTP_PATH" ;;
    *) echo "  Copie          : aucune hors du serveur" ;;
  esac
  ask_yn "Enregistrer ces réglages ?" o o || die "Rien n'a été changé dans les réglages."

  [ "$SETLINE_ENV" = production ] && [ "$ENV_ACTUEL" != production ] && coffre production

  env_set SETLINE_ENV "$SETLINE_ENV"
  env_set SETLINE_PUBLIC_URL "$PUBLIC_URL"
  env_set SETLINE_TLS "$TLS"
  profils=$(env_get COMPOSE_PROFILES | tr ',' '\n' | grep -v -e '^https$' -e '^$' | paste -sd, - || true)
  if [ "$TLS" = local ]; then
    env_set SETLINE_DOMAIN ""
    env_set SETLINE_COOKIE_SECURE false
    env_set COMPOSE_PROFILES "$profils"
  else
    env_set SETLINE_DOMAIN "$SETLINE_DOMAIN"
    env_set SETLINE_COOKIE_SECURE true
    env_set COMPOSE_PROFILES "https${profils:+,$profils}"
  fi
  env_set SETLINE_ADMIN_EMAIL "$SETLINE_ADMIN_EMAIL"
  env_set SETLINE_ADMIN_NAME "$SETLINE_ADMIN_NAME"
  env_set SETLINE_ORGANISATION "$SETLINE_ORGANISATION"
  env_set SETLINE_SMTP_HOST "$SETLINE_SMTP_HOST"
  if [ "$LIENS" = false ]; then
    env_set SETLINE_SMTP_PORT "$SETLINE_SMTP_PORT"
    env_set SETLINE_SMTP_SECURITY "$SETLINE_SMTP_SECURITY"
    env_set SETLINE_SMTP_USER "$SETLINE_SMTP_USER"
    env_set SETLINE_SMTP_PASSWORD "$SETLINE_SMTP_PASSWORD"
    env_set SETLINE_SMTP_FROM "$SETLINE_SMTP_FROM"
  fi
  env_set SETLINE_LINKS_IN_LOG "$LIENS"
  env_set SETLINE_BACKUP_PATH "$SAUV"
  env_set SETLINE_COPIE "$SETLINE_COPIE"
  for v in S3_ENDPOINT S3_REGION S3_BUCKET S3_ACCESS_KEY S3_SECRET_KEY SFTP_HOST SFTP_PORT SFTP_USER SFTP_PATH; do
    case "$SETLINE_COPIE:$v" in s3:S3_* | sftp:SFTP_*) eval "env_set SETLINE_COPIE_$v \"\${SETLINE_COPIE_$v:-}\"" ;; esac
  done
  echo "Réglages enregistrés dans $KIT/.env"
  [ "$SETLINE_ENV" = production ] || coffre evaluation
fi

if [ -z "$DEMARRER" ]; then
  echo "Démarrage : sudo docker compose up -d (depuis $KIT)"
  exit 0
fi

# --- Démarrage et contrôles ---

# Docker Compose préfère l'environnement à .env : les réponses données dans l'environnement
# (installation sans terminal) en sont retirées, pour que .env, seul, fasse foi, repli compris.
cles=$(sed -n 's/^\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p' .env)
for k in $cles; do unset "$k"; done
TLS=$(env_get SETLINE_TLS)
DOMAINE=$(env_get SETLINE_DOMAIN)
titre "Démarrage"
if [ -n "$TLS" ] && [ "$TLS" != local ] && ! caddy_actif; then
  for p in 80 443; do
    port_pris "$p" && die "le port $p est déjà pris sur ce serveur (un autre service web ?) : Setlines sert HTTPS sur 443 et redirige 80. Libérez-le, puis relancez sudo sh installer.sh."
  done
fi
mkdir -p certs
if [ "$TLS" = local ]; then docker compose rm -sf caddy >/dev/null 2>&1 || true; fi
docker compose up -d

# L'API refuse de démarrer sur un réglage dangereux (app/core/checks.py) : elle redémarre alors en
# boucle ; on le voit au nombre de redémarrages, sans attendre la fin du délai
attendre_api() {
  echo "Attente de l'application (jusqu'à trois minutes)…"
  etat=
  for _ in $(seq 1 36); do
    id=$(docker compose ps -aq api 2>/dev/null)
    etat=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id" 2>/dev/null || echo absent)
    [ "$etat" = healthy ] && break
    if [ "$(docker inspect -f '{{.RestartCount}}' "$id" 2>/dev/null || echo 0)" != 0 ] || [ "$etat" = exited ]; then etat=refus; break; fi
    sleep 5
  done
  if [ "$etat" != healthy ]; then
    echo "L'application ne démarre pas. Dernières lignes du journal :" >&2
    docker compose logs --no-log-prefix --tail 40 api 2>&1 | grep -iE 'installation|erreur|error|refus|manquant|exemple' | tail -8 >&2 || true
    die "corrigez .env (ou relancez sudo sh installer.sh), puis docker compose up -d. Diagnostic à transmettre : sudo sh diagnostic.sh"
  fi
  echo "Application démarrée."
}
attendre_api

# Le certificat est-il servi, au bon nom ? (Let's Encrypt : sinon repli)
tls_servi() {
  _ca=
  [ "$TLS" = interne ] && _ca="-CAfile certs/autorite-setlines.crt"
  if est_ip "$DOMAINE"; then _v="-verify_ip $DOMAINE"; else _v="-verify_hostname $DOMAINE"; fi
  # shellcheck disable=SC2086
  echo | openssl s_client -connect 127.0.0.1:443 -servername "$DOMAINE" $_v $_ca -verify_return_error >/dev/null 2>&1
}
exporter_autorite() {
  for _ in $(seq 1 24); do
    if docker compose exec -T caddy cat /data/caddy/pki/authorities/local/root.crt > certs/.autorite.tmp 2>/dev/null && [ -s certs/.autorite.tmp ]; then
      mv certs/.autorite.tmp certs/autorite-setlines.crt
      chmod 644 certs/autorite-setlines.crt
      return 0
    fi
    sleep 5
  done
  rm -f certs/.autorite.tmp
  return 1
}

if [ -n "$TLS" ] && [ "$TLS" != local ]; then
  [ "$TLS" = interne ] && { exporter_autorite || die "autorité du certificat interne introuvable : docker compose logs caddy"; }
  echo "Contrôle du certificat ($TLS)…"
  ok=
  for _ in $(seq 1 24); do
    if tls_servi; then ok=1; break; fi
    sleep 5
  done
  if [ -z "$ok" ] && [ "$TLS" = letsencrypt ]; then
    echo
    echo "Let's Encrypt n'a pas délivré de certificat pour $DOMAINE. Ce que dit Caddy :"
    docker compose logs --no-log-prefix --tail 40 caddy 2>&1 | grep -iE 'error|challenge|fail' | sed 's/.*"error":"\([^"]*\)".*/  \1/' | tail -3
    if [ -z "$NI" ] || [ "${SETLINE_TLS_REPLI:-}" = 1 ]; then
      echo "Repli sur un autre certificat."
      SETLINE_TLS=
      choisir_certificat "$DOMAINE" letsencrypt
      env_set SETLINE_TLS "$TLS"
      docker compose up -d
      attendre_api
      [ "$TLS" = interne ] && { exporter_autorite || die "autorité du certificat interne introuvable"; }
      for _ in $(seq 1 24); do
        if tls_servi; then ok=1; break; fi
        sleep 5
      done
    fi
  fi
  if [ -z "$ok" ]; then
    if [ "$TLS" = client ]; then
      warn "ce serveur ne reconnaît pas l'autorité de votre certificat ; vérifiez depuis un poste de l'organisation."
    else
      die "le certificat HTTPS n'est pas servi : docker compose logs caddy (diagnostic : sudo sh diagnostic.sh)"
    fi
  else
    echo "HTTPS en service : $(env_get SETLINE_PUBLIC_URL)"
  fi
fi

# Copie hors du serveur : un premier envoi (rien encore à copier) éprouve la destination
if [ -n "$(env_get SETLINE_COPIE)" ]; then
  echo "Essai de la copie hors du serveur…"
  if docker compose exec -T backup sh /deploy/copy-backups.sh; then
    echo "Destination de la copie joignable : les sauvegardes y partiront chaque nuit."
  else
    warn "la copie hors du serveur a échoué (message ci-dessus) : corrigez les réglages (sudo sh installer.sh). La console le signale tant qu'elle manque."
  fi
fi

# --- Fin ---

URL=$(env_get SETLINE_PUBLIC_URL)
ADMIN=$(env_get SETLINE_ADMIN_EMAIL)
titre "Setlines est installé ($(env_get SETLINE_ENV))"
echo "Ouvrez $URL depuis un poste, et saisissez $ADMIN."
if [ "$(env_get SETLINE_LINKS_IN_LOG)" = true ]; then
  echo "Sans courriel, le lien de connexion s'écrit dans le journal :"
  echo "  cd \"$KIT\" && sudo docker compose logs api | grep verify"
fi
case "$TLS" in
  interne)
    echo
    echo "Certificat interne : installez $KIT/certs/autorite-setlines.crt comme autorité de confiance"
    echo "sur les postes (stratégie de groupe, ou à la main) pour supprimer l'avertissement du navigateur." ;;
  letsencrypt|client)
    echo "Pare-feu : ouvrez le port 443 (et 80, qui redirige) vers ce serveur depuis les postes." ;;
esac
if [ "$(env_get SETLINE_ENV)" = production ]; then
  echo
  echo "Production : l'administrateur active son double facteur à la première connexion (application"
  echo "d'authentification sur téléphone)."
  [ -n "$(env_get SETLINE_COPIE)" ] || echo "Copiez $(env_get SETLINE_BACKUP_PATH) hors du serveur chaque jour."
else
  echo
  echo "Essai : données fictives seulement. Passer en production : sudo sh installer.sh (données gardées)."
fi
echo "En cas de difficulté : sudo sh diagnostic.sh, puis joignez le fichier produit à votre message."
echo "Agent de la Console Setlines (facultatif, désactivé) : « Relier à la Console » dans LISEZMOI.md."
