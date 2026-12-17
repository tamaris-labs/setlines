# Installer Setlines sur un serveur de votre organisation
<!-- depot -->

*[English version](installation.en.md)*
<!-- /depot -->

Ce guide s'adresse à la personne ou au service qui installe Setlines sur l'infrastructure de
l'organisation (la DSI, le service informatique ou le prestataire). Comptez une
heure, sauvegarde comprise. Pour prendre l'outil en main une fois installé, voir
[`demarrage.md`](demarrage.md).

## 1. Ce qu'il faut

| | Minimum (jusqu'à 1 000 inscrits environ) | Conseillé (plus de 1 000 inscrits) |
|---|---|---|
| Serveur | Linux 64 bits (Debian 12, Ubuntu 24.04 ou 26.04) | idem |
| Processeur, mémoire | 2 vCPU, 4 Go | 4 vCPU, 8 Go |
| Disque | 20 Go, plus les documents déposés | 50 Go |
| Logiciels | Docker Engine 24 ou plus, avec Docker Compose v2 ; OpenSSL 3 ; `unzip` (absent d'un Ubuntu de base : `sudo apt install unzip`) | idem |

Préparer la machine (droits Docker, ports, nom, heure), et la fiche à remettre à un prestataire :
[`preparer-serveur.md`](preparer-serveur.md).

### Dimensionner selon le nombre de personnes

Mesures de la 1.0.5 (audit de performances et d'architecture de l'éditeur),
sur 2, 4 et 6 cœurs, ramenées à un serveur virtuel deux fois plus lent par cœur que la machine de
mesure, et rapprochées de la mesure sur un VPS de la 0.1.16 (4 vCPU : 150 personnes actives sous
0,5 s). Une personne **active** travaille dans l'outil : un écran ou une saisie toutes les 20 à 40
secondes. Une personne **très active** enchaîne sans pause, toutes les 3 à 10 secondes, comme en
comité quand chacun ouvre le même écran. En général, 10 à 20 % des inscrits sont actifs au même
moment.

| Personnes actives en même temps | ou très actives | Inscrits, ordre de grandeur | Serveur | Réglage |
|---|---|---|---|---|
| jusqu'à 100 | 50 | 500 à 1 000 | 2 vCPU, 4 Go | aucun |
| jusqu'à 200 (150 mesurées sur un VPS en 0.1.16) | 75 | 1 000 à 2 000 | 4 vCPU, 8 Go | aucun |
| jusqu'à 300 | 100 | 1 500 à 3 000 | 6 vCPU, 8 à 12 Go | aucun |
| jusqu'à 400 (projection, non mesuré) | 130 | 2 000 à 4 000 | 8 vCPU, 16 Go | aucun |

Ce sont des ordres de grandeur : la ligne à 4 vCPU est mesurée sur un VPS, celles à 2 et 6 vCPU
sur la machine de mesure, celle à 8 vCPU est une projection. Sur la machine de mesure, aucune erreur jusqu'à 600 personnes actives sur 6 cœurs ; ce qui ralentit
d'abord, c'est l'arrivée de tout le monde dans la même minute, puis le temps revient sous 0,3 s.

- **Processus de l'API** : choisis au démarrage (`SETLINE_WORKERS=auto`), un par cœur laissé au
  conteneur (8 au plus), bornés par la mémoire (250 Mo chacun, la moitié laissée au reste). Les
  100 connexions de PostgreSQL se partagent entre eux (`SETLINE_DB_POOL_SIZE=auto` : 16 requêtes à
  la fois par processus jusqu'à 4 processus, 10 à 6, 6 à 8). Le journal de l'API écrit au démarrage
  le nombre retenu et ce qui l'a borné (mémoire, plafond, ou un réservoir fixé dans `.env`). Un
  nombre écrit dans `.env` l'emporte ; `SETLINE_DB_POOL_SIZE` fixé borne alors les processus (16 :
  4 au plus).
- **Cache de la base** (`SETLINE_PG_SHARED_BUFFERS`, 128 Mo par défaut) : un quart de la mémoire
  laissée à la base, dès que la base dépasse quelques centaines de Mo ; inutile avant.
- **Taille du portefeuille** : les vues de portefeuille relisent toutes les tâches de
  l'organisation. En 0.1.15, avec 1 300 tâches de plus, 150 personnes actives passaient de 0,45 s à
  1,3 s au p95, sans erreur. La 0.1.16 les allège (50 personnes très actives sur 2 600 tâches : p95
  0,49 s, p99 1,7 s au lieu de 4,1 s).
- **Plusieurs instances sur un même serveur** : additionner leurs personnes actives.
- **Suivre** : `docker compose logs --no-log-prefix --since 1h web | python3 perfs.py` donne la
  médiane, le p95, l'Apdex (satisfaction de 0 à 1 ; 0,94 et plus : excellent ; 0,85 : bon) et les
  écrans les plus lents.

Il faut aussi :

- **un nom** pour l'application, par exemple `setline.ma-commune.fr`, résolu par votre DNS
  (interne ou public). Pour un essai, l'adresse IP du serveur suffit ;
- **un certificat HTTPS** : Setlines est servi en HTTPS partout, même en essai (étape 4). Trois
  sources : Let's Encrypt (nom public joignable depuis Internet), le certificat de votre
  organisation, ou un certificat interne créé par le serveur ;
- **un compte SMTP** pour envoyer les liens de connexion. Sans lui, l'API refuse de démarrer,
  sauf choix explicite `SETLINE_LINKS_IN_LOG=true` (évaluation, refusé en production) : les liens
  sont alors écrits dans le journal, et quiconque lit ce journal peut se connecter à la place des
  personnes ;
- **un emplacement de sauvegarde** hors du serveur (partage réseau, sauvegarde de la VM).

Setlines n'appelle aucun service extérieur, sauf ceux que vous décidez d'activer :

- l'assistant IA, si vous en configurez un ;
- les canaux Teams ou Slack, si vous en déclarez ;
- l'envoi des retours vers GitHub, si vous renseignez un jeton.

## 2. Récupérer Setlines

**Avec le kit d'installation** (cas habituel) : le kit est le fichier `setline-kit-VERSION.zip`
(« setline » sans s), qui contient les images prêtes à l'emploi. Il se télécharge sur la page de
la version du dépôt (bouton « Télécharger le kit » de setlines.fr), ou vous est remis par
l'éditeur. **Ne prenez pas les archives « Source code »** de cette page : ce sont les sources,
sans les images, et leur `deploy/kit/installer.sh` refuse de s'installer (« SHA256SUMS absent »).

Depuis le serveur, s'il a accès à Internet (remplacez `VERSION`, par exemple `1.1.9`) :

```bash
wget https://github.com/tamaris-labs/setlines/releases/download/vVERSION/setline-kit-VERSION.zip \
     https://github.com/tamaris-labs/setlines/releases/download/vVERSION/setline-kit-VERSION.zip.sha256
sha256sum -c setline-kit-VERSION.zip.sha256    # doit répondre « OK »
```

Sinon, téléchargez ces deux fichiers sur un poste et copiez-les sur le serveur (`scp`, clé USB) :
le serveur n'a pas besoin d'accès à Internet. Puis :

```bash
unzip setline-kit-VERSION.zip && cd setline-kit-VERSION
sudo sh installer.sh
```

Sans `unzip` sur le serveur : `sudo apt install unzip`, ou bien
`python3 -m zipfile -e setline-kit-VERSION.zip .` qui fait la même chose.

L'**installation guidée** vérifie la signature et l'intégrité du kit, le copie dans
`/srv/setline-kit`, charge les images, puis pose ses questions (l'exemple est montré avant chaque
saisie) : essai ou production, l'adresse, le certificat HTTPS, l'administrateur et l'organisation,
le courriel. Elle écrit `.env` avec les secrets générés, démarre Setlines, contrôle que le
certificat est servi au bon nom, et donne l'adresse à ouvrir. Les étapes 3 et 4 ci-dessous
détaillent ce qu'elle règle ; il n'y a rien à faire à la main.

Messages au démarrage de l'installation, et leur vraie cause :

| Message | Cause, remède |
|---|---|
| « Docker refuse l'accès à l'utilisateur … » | L'utilisateur n'est pas dans le groupe `docker` : `sudo sh installer.sh` |
| « Docker Compose v2 est requis » | Le paquet `docker-compose-plugin` manque |
| « OpenSSL 3 est requis pour vérifier la signature » | Serveur trop ancien (Ubuntu 20.04, Debian 11) : le kit n'est pas en cause |
| « Signature du kit invalide » | Le kit a été modifié depuis sa signature : demandez-en un autre à l'éditeur |
| « Setlines est déjà installé dans /srv/setline-kit » | C'est une mise à jour : étape 7 |

<!-- depot -->
**Depuis le dépôt** (accès au code) :

```bash
git clone https://github.com/tamaris-labs/setlines.git
cd setlines/deploy
```

Les images sont alors construites sur place (`docker compose build`) ou tirées de
`ghcr.io/tamaris-labs`. Les étapes 3 et 4 se font à la main.
<!-- /depot -->

## 3. Régler l'installation

Le kit le fait pour vous (`sudo sh installer.sh`). Pour le faire à la main, ou pour comprendre
un réglage :

```bash
cp .env.example .env
chmod 600 .env
openssl rand -base64 32   # à coller dans POSTGRES_PASSWORD
openssl rand -base64 48   # à coller dans SETLINE_SECRET_KEY
openssl rand -base64 32   # à coller dans BACKUP_PASSPHRASE
openssl rand -hex 20      # à coller dans POSTGRES_APP_PASSWORD
openssl rand -hex 20      # à coller dans POSTGRES_BACKUP_PASSWORD
```

Puis ouvrez `.env` et renseignez au moins (les champs obligatoires sont vides ; l'exemple est
en commentaire, et une valeur d'exemple laissée bloque le démarrage) :

- `SETLINE_ENV` : `evaluation` (essai, données fictives) ou `production` ;
- `SETLINE_DOMAIN`, `SETLINE_TLS`, `SETLINE_PUBLIC_URL` : le nom servi en HTTPS, la source du
  certificat, et l'adresse `https://` de ce même nom (étape 4) ;
- `SETLINE_ADMIN_EMAIL`, `SETLINE_ADMIN_NAME` : le premier administrateur ;
- `SETLINE_ORGANISATION` : le nom de l'organisation, tel qu'il s'affichera. Son type (secteur
  public par défaut, ou secteur privé) se règle ensuite dans Réglages, onglet Référentiels ;
- `POSTGRES_PASSWORD`, `SETLINE_SECRET_KEY`, `BACKUP_PASSPHRASE`, `POSTGRES_APP_PASSWORD`,
  `POSTGRES_BACKUP_PASSWORD` : les valeurs générées ci-dessus (sans `BACKUP_PASSPHRASE`, aucune
  sauvegarde n'est faite ; voir « Comptes de la base » ci-dessous) ;
- `SETLINE_SMTP_*` : votre serveur d'envoi, et `SETLINE_SMTP_SECURITY` : `starttls` (port 587,
  défaut), `ssl` (TLS direct, port 465) ou `aucun` (relais interne, port 25). Pour une évaluation
  sans courriel, `SETLINE_LINKS_IN_LOG=true`. Un mot de passe copié depuis un fichier ou un poste
  Windows peut garder un retour chariot final, invisible : l'envoi échoue alors
  (`SMTPAuthenticationError` dans le journal de l'API). Retirez-le, puis relancez l'API :
  `sed -i "s/\r'\$/'/; s/\r\$//" .env && docker compose up -d api` (essai réel du kit, 1.1.9) ;
- `SETLINE_BACKUP_PATH` : le dossier des sauvegardes, hors du dossier du kit
  (`/srv/setline-sauvegardes` par défaut), pour qu'il survive aux mises à jour.

**Microsoft 365 (OAuth 2.0)** : Microsoft refuse l'envoi par identifiant et mot de passe
(SMTP AUTH) à partir de fin décembre 2026. Setlines s'y présente alors avec un jeton
d'application (0.6.0) :

1. dans le centre d'administration Entra, **inscrire une application** (« Inscriptions
   d'applications », un seul locataire) ; noter l'identifiant du locataire et celui de
   l'application, puis créer un **secret client** (noter sa date d'expiration) ;
2. dans « Autorisations des API », ajouter **Office 365 Exchange Online › Autorisations de
   l'application › `SMTP.SendAsApp`**, puis « Accorder le consentement administrateur » ;
3. dans Exchange Online (PowerShell), déclarer l'application et **autoriser la boîte d'envoi** :
   `New-ServicePrincipal -AppId <application> -ObjectId <objet de l'application d'entreprise>`,
   puis `Add-MailboxPermission -Identity projets@ma-commune.fr -User <objet> -AccessRights FullAccess` ;
4. dans `.env` :

   ```
   SETLINE_SMTP_HOST=smtp.office365.com
   SETLINE_SMTP_PORT=587
   SETLINE_SMTP_SECURITY=starttls
   SETLINE_SMTP_AUTH=oauth2
   SETLINE_SMTP_USER=projets@ma-commune.fr
   SETLINE_SMTP_OAUTH_TENANT=<identifiant du locataire>
   SETLINE_SMTP_OAUTH_CLIENT_ID=<identifiant de l'application>
   SETLINE_SMTP_OAUTH_CLIENT_SECRET=<secret client>
   SETLINE_SMTP_FROM=Setlines <projets@ma-commune.fr>
   ```

   puis `docker compose up -d` et le courriel d'essai (Réglages, ou
   `docker compose exec api python -m app.identity.mailtest vous@ma-commune.fr`), qui dit en clair
   un locataire, une application ou une boîte refusés. Le serveur doit joindre
   `login.microsoftonline.com` et `smtp.office365.com` (port 587) : `sh diagnostic.sh` le vérifie.
   Pensez à renouveler le secret avant son expiration.

**Sans application Entra** : l'administrateur Microsoft 365 peut aussi réactiver
SMTP AUTH pour la seule boîte d'envoi (centre d'administration Microsoft 365 › Utilisateurs ›
la boîte › Courrier › « Gérer les applications de messagerie » › cocher « SMTP authentifié »,
ou `Set-CASMailbox -Identity projets@ma-commune.fr -SmtpClientAuthenticationDisabled $false`).
Microsoft annonce cette réactivation possible jusqu'au second semestre 2027.

Une valeur avec des espaces, `#` ou `$` s'écrit entre apostrophes (`'mot de$passe'`) : sans elles,
Docker Compose la tronquerait sans le dire.

**Ajouter un administrateur, ou retrouver l'accès** : mettez une autre adresse dans
`SETLINE_ADMIN_EMAIL` et redémarrez (`docker compose up -d`) ; ce compte est créé administrateur,
les autres restent.

Facultatif : `SETLINE_MAP_TILES`, le fond de la carte des sites. Par défaut `ign` (Plan IGN,
service public de la Géoplateforme) ; `osm` pour OpenStreetMap ; une adresse `https://…/{z}/{x}/{y}`
pour votre propre serveur ; vide pour aucun fond. Le navigateur de chaque personne charge les
tuiles directement : leur origine, et elle seule, est ajoutée à la politique de sécurité (CSP)
au démarrage de l'interface. Aucun autre domaine tiers n'est jamais autorisé.

### Comptes de la base

Trois comptes PostgreSQL, chacun limité à son usage (rc.26) :

| Compte | Mot de passe | Sert à |
|---|---|---|
| `setline` | `POSTGRES_PASSWORD` | propriétaire des tables : migrations au démarrage de l'API, restauration |
| `setline_api` | `POSTGRES_APP_PASSWORD` | l'API, la veille et la relève des courriels : sans privilège, soumis au cloisonnement des organisations |
| `setline_backup` | `POSTGRES_BACKUP_PASSWORD` | la sauvegarde : lecture seule |

L'API crée `setline_api` et `setline_backup` à chaque démarrage (ou leur redonne le mot de passe
de `.env`), puis oublie le compte propriétaire. Elle refuse de démarrer si elle est connectée
avec un superutilisateur, sauf déclaré en développement (`SETLINE_ENV=development`).

Le cloisonnement en base (RLS) protège d'une **erreur de filtre** dans le code : une requête
oubliant l'organisation ne voit rien d'une autre. Il ne protège pas d'une **injection SQL** : le
réglage qui lève le cloisonnement pour les traitements système peut être posé par toute session.
Ce qui borne une injection, c'est ce login sans privilège (ni superutilisateur, ni création de
tables ou de rôles, ni lecture des fichiers du serveur) ; la défense contre l'injection elle-même
reste le code (requêtes paramétrées, aucune concaténation de SQL).

**Sessions et liens de connexion** : une session dure au plus 30 jours (`SETLINE_SESSION_DAYS`)
et se ferme après 12 heures sans activité (`SETLINE_SESSION_IDLE_HOURS`, 0 pour ne jamais la
fermer). Un lien de connexion vaut 20 minutes, une seule fois (`SETLINE_LOGIN_LINK_MINUTES`) ; il
ouvre une page « Se connecter », pour qu'une passerelle de messagerie qui analyse les liens ne le
consomme pas. Une session ouverte par la connexion unique n'est pas liée à l'annuaire : désactivez
aussi la personne dans Setlines (Équipe et droits), ce qui ferme ses sessions aussitôt.

**Conservez `SETLINE_SECRET_KEY` et `BACKUP_PASSPHRASE` dans votre coffre de mots de passe.**
Sans eux, une restauration sur un autre serveur perd les secrets enregistrés (clé d'IA, SSO) et
les sauvegardes chiffrées sont illisibles.

## 4. Démarrer

```bash
docker compose up -d
```

**HTTPS partout, même en essai.** Caddy, inclus dans le kit, sert Setlines en HTTPS sur le port
443 (le port 80 redirige) ; `COMPOSE_PROFILES=https` dans `.env` le démarre avec le reste. Le
certificat dépend de `SETLINE_TLS` :

| `SETLINE_TLS` | Quand | Ce qu'il faut |
|---|---|---|
| `letsencrypt` | le nom est public et le serveur joignable depuis Internet | DNS public vers le serveur, ports 80 et 443 ouverts ; renouvelé tout seul |
| `client` | votre organisation a son autorité de certification, ou achète ses certificats | `certs/cert.pem` (avec les intermédiaires) et `certs/key.pem` (sans phrase), au nom exact de `SETLINE_DOMAIN` |
| `interne` | serveur interne sans autre certificat, ou adresse IP | rien ; installer `certs/autorite-setlines.crt` sur les postes supprime l'avertissement du navigateur |
| `local` | dépannage sur la machine seulement | HTTP sur `http://localhost:8080`, refusé en production |

Le nom saisi (`SETLINE_DOMAIN`), celui du certificat et `SETLINE_PUBLIC_URL`
(`https://` suivi de ce nom) doivent concorder : l'API refuse de démarrer sinon, en disant
lequel diffère. Un nom public servi seulement en interne demande le certificat de
l'organisation ou le certificat interne (Let's Encrypt doit joindre le serveur).

- **Let's Encrypt** : l'installation guidée vérifie avant (nom résolu vers une adresse publique,
  ports libres), puis après (certificat servi) ; s'il n'arrive pas, elle se replie sur un autre
  choix.
- **Certificat de l'organisation** : l'installation vérifie le nom, la date et la clé. Le service
  de sauvegarde relève chaque jour son échéance ; un mois avant, une alerte s'écrit dans les
  journaux (`backup`, puis `api` au démarrage) et dans le diagnostic. Pour le remplacer : déposez
  les nouveaux fichiers dans `certs/`, puis `docker compose restart caddy`.
- **Certificat interne** : Caddy crée une autorité propre au serveur (dans son volume) et des
  certificats renouvelés tout seuls. L'installation exporte l'autorité dans
  `certs/autorite-setlines.crt`, à déployer sur les postes comme autorité de confiance
  (stratégie de groupe sous Windows). Valable aussi pour une adresse IP. Sur un poste, à la main :
  Windows, `certutil -user -addstore Root autorite-setlines.crt` (compte de la personne ; une
  fenêtre demande de confirmer) ; macOS, `sudo security add-trusted-cert -d -r trustRoot -k
  /Library/Keychains/System.keychain autorite-setlines.crt` ; Debian ou Ubuntu, copier le fichier
  dans `/usr/local/share/ca-certificates/` puis `sudo update-ca-certificates`. Pour vérifier
  depuis un poste sans rien installer : `curl --cacert autorite-setlines.crt
  https://ADRESSE/api/health` (sous Windows, ajouter `--ssl-no-revoke` : l'autorité interne ne
  publie pas de liste de révocation).
- **HSTS** (le navigateur refuse ensuite le HTTP pour ce nom) : seulement avec Let's Encrypt ou le
  certificat de l'organisation, jamais avec le certificat interne.

**Derrière votre propre reverse proxy** (nginx, HAProxy, F5…) : Setlines écoute aussi en HTTP sur
`127.0.0.1:8080`, pour Caddy, l'agent de la console et le dépannage. Pour qu'un reverse proxy
d'une autre machine le joigne, mettez `SETLINE_BIND=0.0.0.0`, retirez `https` de
`COMPOSE_PROFILES` et laissez `SETLINE_TLS` vide ; votre proxy porte le certificat et transmet
`X-Forwarded-For`.

**Antivirus des fichiers déposés** (facultatif) : ClamAV, en service séparé sur le réseau
interne de la pile. Il demande environ 1,3 Go de mémoire en plus (prévoir 2 Go libres) et une
sortie vers Internet pour la mise à jour quotidienne des signatures. Mettez
`SETLINE_CLAMAV_HOST=clamav` dans `.env`, puis :

```bash
sed -i 's/^COMPOSE_PROFILES=.*/COMPOSE_PROFILES=https,antivirus/' .env
docker compose up -d
```

Le premier démarrage charge les signatures (une à deux minutes). L'analyse reste ensuite
**désactivée** pour l'organisation tant que l'administration ne l'a pas activée dans
Réglages · Sécurité. Activée, un fichier infecté est refusé et noté au journal ; si le service
ne répond pas, le dépôt est refusé avec « réessayez ».

**Essai sur le réseau interne** : comme en production, en HTTPS, avec le certificat interne
(`SETLINE_TLS=interne`) et l'adresse IP ou le nom de la machine. Le HTTP simple n'est plus
proposé hors de la machine elle-même : en essai aussi, mots de passe et liens de connexion
circuleraient en clair.

**Passer d'essai en production**, sans perdre les données : `cd /srv/setline-kit && sudo sh
installer.sh`, choix 1. L'installation reprend les réponses données (on peut changer d'adresse ou
de certificat au passage), exige un serveur d'envoi, retire les liens de connexion du journal, et
fait confirmer que `SETLINE_SECRET_KEY` et `BACKUP_PASSPHRASE` sont rangés au coffre (elle peut
les afficher une fois pour les copier). Les sauvegardes restées dans le dossier du kit sont
proposées au déplacement vers `/srv/setline-sauvegardes`. En essai, ranger ces deux secrets est
conseillé, sans obligation.

Au premier démarrage, la base est créée, l'organisation et son administrateur aussi.
Vérifiez :

```bash
docker compose ps                  # tous les services « healthy » ou « running »
docker compose logs api | grep -i "installation\|setline"
curl -s http://127.0.0.1:8080/api/health
```

Le journal de l'API signale ce qui manque : SMTP absent, cookie non sécurisé derrière HTTPS,
clé trop courte. Un réglage dangereux bloque le démarrage : valeurs d'exemple laissées dans
`.env`, adresse publique qui ne correspond pas au nom servi en HTTPS, connexion de démonstration
ouverte sur une base qui contient de vraies données. En production (`SETLINE_ENV=production`),
tout avertissement bloque.

## 5. Première connexion

Ouvrez l'adresse publique, saisissez l'adresse de l'administrateur : le lien arrive par
courriel. Sans SMTP, il est dans le journal (depuis le dossier du kit, `/srv/setline-kit`, ou
`setlines/deploy` pour une installation depuis le dépôt) :

```bash
docker compose logs api | grep "auth/verify?token="
```

Le guide [`demarrage.md`](demarrage.md) prend le relais.

## 6. Sauvegardes

Le service `backup` sauvegarde chaque nuit, à `BACKUP_HOUR` (2 h par défaut), la base et les
documents déposés, dans `SETLINE_BACKUP_PATH`. Les archives sont gardées `BACKUP_KEEP_DAYS`
jours (30 par défaut) et toujours chiffrées avec `BACKUP_PASSPHRASE` (AES-256) : sans cette
phrase, le service refuse de sauvegarder et l'écrit dans son journal. **Copiez ce dossier hors du
serveur** : le kit le fait lui-même depuis la 1.0.7 (ci-dessous), ou votre outil de sauvegarde
habituel. Pour un essai jetable seulement, `BACKUP_ALLOW_PLAINTEXT=true` autorise des archives en
clair (jamais copiées hors du serveur).

**Copie hors du serveur (1.0.7).** L'installation demande où copier les archives : un seau **S3**
(OVH, Scaleway, AWS, MinIO sur site…, en https), un serveur **SFTP**, ou aucune copie. Après chaque
sauvegarde réussie, le service `backup` y copie les archives chiffrées (`setline-*.tar.enc`, jamais
une archive en clair) par rclone, sans réécrire celles déjà copiées, et retire là-bas celles de plus
de `SETLINE_COPIE_JOURS` jours (90 par défaut). Une copie manquée est retentée toutes les heures.
La clé de copie est lisible par qui prend le serveur : activez sur le seau le **versionnage** ou le
**verrouillage d'objet** (une rétention de 30 jours au moins), pour qu'elle ne puisse pas effacer
les copies déjà faites. Sur SFTP, une sauvegarde du serveur distant joue le même rôle.

- **S3** : `SETLINE_COPIE=s3`, puis `SETLINE_COPIE_S3_ENDPOINT`, `_REGION`, `_BUCKET`,
  `_ACCESS_KEY` et `_SECRET_KEY` ; une clé limitée à ce seau suffit.
- **SFTP** : `SETLINE_COPIE=sftp`, puis `SETLINE_COPIE_SFTP_HOST`, `_PORT`, `_USER` et `_PATH`.
  L'installation crée une clé dans `copie/cle` (sa partie publique est à ajouter au compte du
  serveur) et note l'empreinte du serveur dans `copie/known_hosts`, après l'avoir fait confirmer.
  En installation sans questions, déposez `copie/known_hosts` avant.

L'installation fait un premier essai et prévient s'il échoue. L'état de la dernière copie (date,
nombre d'archives, erreur) s'écrit dans `etat/copie.json` du dossier des sauvegardes ; l'agent le
remonte à la console, qui signale une copie jamais faite, en retard de plus de 26 h ou en échec. Pour
la régler après coup : les variables ci-dessus dans `.env`, puis `docker compose up -d backup`.

Depuis la 1.0.6, l'archive s'écrit en flux (sans copie intermédiaire des documents ni archive en
clair sur le disque) : il faut à peu près deux fois la taille de la base plus celle des documents
de place libre dans `SETLINE_BACKUP_PATH`. Sinon, la sauvegarde est refusée sans rien écrire, avec
la place qui manque dans le journal du service. Les archives des versions précédentes restent
restaurables.

Sauvegarde immédiate (avant une mise à jour, par exemple) :

```bash
docker compose exec backup sh /deploy/backup.sh
```

### Restaurer

La restauration **remplace** la base et les documents par ceux de l'archive.

```bash
docker compose stop api watch mailbox web
docker compose exec backup sh /deploy/restore.sh /backups/setline-AAAAMMJJ-HHMMSS.tar.enc
docker compose run --rm api python -m app.core.rls   # droits du rôle applicatif (autre serveur)
docker compose up -d
```

Après la restauration, les pièces enregistrées en base dont le fichier manque au stockage sont
comptées et listées (elles répondraient « introuvable ») : rien n'est effacé.

Chaque archive chiffrée contient aussi le fichier `.env` de l'installation, et elle est relue
(déchiffrée et listée) aussitôt écrite : une archive illisible est retirée et la sauvegarde
échoue. Sur un serveur neuf, la phrase `BACKUP_PASSPHRASE`, gardée au coffre, suffit à retrouver
la configuration, clé de l'application comprise (sans elle, les seconds facteurs et les clés
d'IA enregistrés seraient perdus) :

```bash
BACKUP_PASSPHRASE='…' sh restore.sh --env sauvegardes/setline-AAAAMMJJ-HHMMSS.tar.enc > .env
chmod 600 .env
```

Démarrez ensuite une fois Setlines (étape 4) pour créer la base, puis restaurez comme ci-dessus.
La CI joue ce parcours à chaque changement du kit, jusqu'à la connexion d'un administrateur avec
son second facteur. Testez une restauration au moins une fois par an, sur un serveur de recette :
une sauvegarde jamais restaurée n'est pas une sauvegarde.

Une archive d'une version antérieure se restaure sur une version plus récente (depuis la
0.1.4) : la base est vidée puis rechargée en une seule transaction, et l'application la remet au
schéma de sa version au démarrage. Avant la 0.1.4, une contrainte ajoutée depuis l'archive
bloquait la restauration. Elle s'arrêtait alors sans rien modifier.

Recette chronométrée de l'éditeur, sans rien envoyer à personne (0.1.4) :
la dernière archive de l'essai, prise sur la copie hors du VPS, est restaurée avec le kit publié
dans un projet Docker à part sur un poste, puis effacée. Le 9 novembre 2026 : archive de la nuit
(schéma 0.1.1) sur le kit 0.1.3, **3 min 40 s** dont la saisie de la phrase. Les nombres
d'organisations, de projets et de personnes sont identiques à ceux de l'essai en ligne.

## 7. Mettre à jour

**Avec le kit** : un seul mode d'emploi, sur le serveur, avec le zip de la nouvelle version.

```bash
cd /srv/setline-kit
sudo python3 agent/setline-agent.py mettre-a-jour-kit /chemin/setline-kit-NOUVELLE.zip
```

La commande vérifie la signature du zip, fait une sauvegarde, remplace les fichiers du kit sur
place sans toucher à `.env` ni aux sauvegardes, charge les images, redémarre, contrôle la version
servie, et revient en arrière si quelque chose échoue. Elle n'a besoin ni d'Internet ni de la
console. Les nouveautés et points d'attention sont dans `VERSIONS.md`, joint au kit.

Depuis la 0.2.2 ou avant, l'agent installé ne connaît pas encore cette commande : prenez celui du
nouveau zip (`LISEZMOI.md`, « Mettre à jour »).

Les évolutions de la base s'appliquent toutes seules au démarrage de l'API. Pour revenir en
arrière à la main, restaurez la sauvegarde faite avant la mise à jour, avec la version précédente.

**Socle ou version Pro** (0.6.0) : deux kits par version, signés de la même clé.
`setline-kit-<version>.zip` est le socle, sous licence EUPL ; `setline-kit-pro-<version>.zip`
ajoute les fonctions Pro, qui s'ouvrent par une licence déposée dans Réglages › Fonctions. Le kit
Pro et sa licence ne sont pas sur la page publique : l'éditeur les remet
([setlines.fr, page Contact](https://setlines.fr/contact.html?objet=commercial), « Demander une
présentation ou la version Pro »).
Passer du socle à la Pro : sauvegarde d'abord (obligatoire), puis la même commande
`mettre-a-jour-kit` avec le zip Pro ; la base reçoit les tables de la version Pro, rien du socle
ne change. Revenir au socle : uniquement en restaurant la sauvegarde faite avant le passage, avec
le kit du socle de la même version (les tables Pro ne se retirent pas à la main).

**Passer à la Pro depuis la console** (1.0.6), pour une instance suivie par la console de la
plateforme :

1. émettre la licence pour l'adresse de l'instance (Prospects › Licences Pro), ou vérifier qu'elle
   est valable ;
2. sur la fiche de la machine, « Mise à jour de l'instance », édition « Passer à la Pro » : la
   console propose les kits Pro de la version de l'instance ou plus récents, et les licences
   établies pour son adresse (relevée par l'agent) ;
3. l'agent (version 9 au moins) sauvegarde, pose le kit Pro, redémarre et contrôle la version
   servie ; en cas d'échec, il revient en arrière ;
4. déposer ensuite la licence dans Réglages › Fonctions pour ouvrir les fonctions Pro.

La console revoit la licence à chaque remise du zip : révoquée ou échue entre-temps, rien n'est
remis. Le passage est joué de bout en bout par l'éditeur à chaque version (socle installé,
passé à la Pro de la même version, licence déposée, mises à jour suivantes).

<!-- depot -->
**Depuis le dépôt** (images tirées du registre, accès requis) :

```bash
docker compose exec backup sh /deploy/backup.sh     # sauvegarde avant tout
sed -i "s/^SETLINE_VERSION=.*/SETLINE_VERSION=NOUVELLE/" .env   # version publiée visée
docker compose pull
docker compose up -d
docker compose up -d --no-deps --force-recreate backup   # reprend les scripts de sauvegarde à jour
```

Les notes de chaque version sont publiées sur GitHub.
<!-- /depot -->

## 8. Exploitation

| Besoin | Commande |
|---|---|
| État des services | `docker compose ps` |
| Journal de l'API | `docker compose logs -f api` |
| Version installée | `curl -s http://127.0.0.1:8080/api/health` |
| Diagnostic à joindre à une demande d'aide, sans secret | `sudo sh diagnostic.sh` (kit) |
| Passer d'essai en production, changer de certificat | `sudo sh installer.sh` (kit) |
| Redémarrer | `docker compose restart` |
| Arrêter | `docker compose down` (les données restent dans les volumes) |

La supervision peut interroger `/api/health` : `{"status":"ok","database":"ok"}` quand tout va
bien.

Depuis la 0.8.1, l'API écrit **une ligne JSON par requête** : identifiant, méthode, route sans
ses valeurs (`/api/projects/{project_id}`), statut, code d'erreur stable, durée en ms et
organisation, sans personne, adresse IP ni contenu. Chaque réponse porte l'en-tête
`X-Request-ID`, que le corps d'une erreur 500 reprend : une personne qui signale une erreur
donne cet identifiant, et `docker compose logs api | grep <identifiant>` retrouve la requête. Les
nombres d'erreurs par jour et par code se lisent par la connexion de gestion (portée
`observer`, `GET /api/management/errors`).

**Sécurité, ce que Setlines fait :**

- cloisonnement des organisations dans la base (RLS) ;
- en-têtes de sécurité et CSP stricte, aucun appel à un domaine tiers ;
- journal des connexions conservé un an ;
- limitation des demandes de lien.

**Ce qui vous revient :**

- le chiffrement du disque du serveur ;
- les mises à jour du système et de Docker ;
- la copie externe des sauvegardes ;
- le filtrage réseau : seul le port HTTPS est utile aux utilisateurs.

Le détail pour votre RSSI (flux réseau, comptes techniques, chiffrement, journaux, sauvegardes,
part de l'organisation) est dans le [dossier de sécurité](dossier-securite.md).
Le kit le contient sous le nom `DOSSIER-SECURITE.md`. Deux réglages de l'organisation y sont décrits :
le double facteur exigé de toute l'organisation (Réglages, Sécurité), qui demande que
`SETLINE_SECRET_KEY` soit définie et conservée au coffre, et le refus des fichiers à macros.

## 9. Connexion unique et intégrations

Une fois connecté, l'administrateur règle depuis **Réglages** :

- la connexion unique (Microsoft Entra ID, ProConnect ou tout fournisseur OpenID Connect : ADFS, Keycloak…) ;
- les canaux Teams et Slack ;
- les réponses par courriel ;
- l'assistant IA.

Aucune de ces intégrations n'est obligatoire.

**Connexion unique.** À la première connexion, Setlines relie la personne à son identité chez le
fournisseur (son identifiant stable), à condition que l'adresse soit garantie : « email_verified »
transmis, ProConnect, ou nom d'utilisateur (UPN) d'un annuaire Entra précis. Ensuite, c'est cet
identifiant qui fait foi, pas l'adresse. Un annuaire interne qui n'envoie pas « email_verified »
se déclare fiable dans son réglage. La case « connexion unique obligatoire » supprime les liens
par courriel pour les domaines indiqués ; la démonstration les garde, et la recette aussi avec
`SETLINE_SSO_BYPASS=true` (à ne pas laisser en production).

**Réponses par courriel.** Pour qu'une personne réponde au courriel d'une mention et que sa
réponse s'ajoute au fil, réglez dans l'onglet « Teams, Slack et courriel » une boîte que
l'organisation a déjà (par exemple `setlines@exemple.fr`) : serveur IMAP, port (993), identifiant,
mot de passe, dossier (INBOX), puis « Tester la connexion ». Le service `mailbox` la relève chaque
minute ; sans boîte réglée, il ne fait rien. Prérequis : IMAP sur TLS avec un certificat valide
(pas de connexion en clair), `SETLINE_SECRET_KEY` défini (le mot de passe est chiffré), et un
serveur qui accepte les adresses en « + » (`setlines+…@exemple.fr`) ; à défaut, la référence de
l'objet `[ref:…]` suffit. Les messages lus sont rangés dans `Setlines/traités` ou
`Setlines/rejetés`. Gmail : activez la validation en deux étapes et créez un mot de passe
d'application. Microsoft 365 n'accepte plus l'IMAP par mot de passe : la connexion OAuth n'est
pas encore prise en charge. Le relais `SETLINE_INBOUND_DOMAIN` (sous-domaine, MX) reste possible.

**Appels sortants.** Le serveur n'appelle jamais les adresses réservées (métadonnées des
hébergeurs cloud). Un annuaire ou un modèle d'IA sur le réseau interne reste possible
(`SETLINE_OUTBOUND_ALLOW_PRIVATE=true`, réglage par défaut) ; un serveur qui héberge plusieurs
organisations le passe à `false`.
Destinations qu'une organisation peut ajouter depuis l'application, à ouvrir au pare-feu si elle
s'en sert : le dépôt de code (GitLab, GitHub, Gitea) et, en Pro depuis la 0.6.3, le site Jira
(`<site>.atlassian.net` ou le Jira Server ou Data Center interne, en HTTPS, appels en lecture
seule). Le bouton « Tester » du réglage dit si le site répond depuis le serveur.

**Annuaire Active Directory seul.** Setlines ne se branche pas directement sur l'annuaire (LDAP) :
il verrait passer les mots de passe. Trois chemins, tous en OpenID Connect :

1. **ADFS** (Windows Server 2016 et suivants) : dans la console ADFS, un « groupe d'applications »
   de type « application serveur », avec l'adresse de retour que donne le réglage de connexion
   unique de Setlines ; l'émetteur est `https://<serveur-adfs>/adfs`. Recopier l'identifiant et le
   secret dans Setlines, puis cocher « Ce fournisseur garantit les adresses de courriel » si ADFS n'envoie pas
   « email_verified ».
   Trois réglages côté ADFS (1.0.2) : une règle de revendication qui envoie l'adresse de courriel
   (attribut LDAP « E-Mail-Addresses » vers « email », ou l'UPN si c'est l'adresse de la personne) ;
   une règle « groupes » seulement si Setlines doit lire les groupes ; et, si le certificat d'ADFS
   vient de l'autorité interne de l'organisation, son certificat racine (`.pem` ou `.crt`) dans le
   dossier `autorites/` du kit, lu au démarrage de l'API. Setlines refuse un jeton sans
   identifiant de clé (`kid`) dès qu'ADFS publie plusieurs clés de signature.
2. **Keycloak devant l'annuaire** (fédération LDAP de Keycloak) : Setlines se branche sur Keycloak
   comme sur tout fournisseur OpenID Connect (`https://<keycloak>/realms/<royaume>`). C'est le
   chemin le plus courant sans Microsoft 365.
3. **Synchronisation vers Entra ID** (Entra Connect), quand l'organisation a déjà Microsoft 365 :
   Setlines se branche alors sur Entra ID.

**Stockage des fichiers dans Nextcloud, ownCloud ou un serveur WebDAV (1.0.2, 1.0.7).** Chaque organisation choisit où vivent les
fichiers de ses projets : dans Setlines, ou dans son Nextcloud. Setlines lit et écrit le dossier de
chaque projet au nom de la personne connectée (OAuth 2.0), jamais avec un compte de service :
chacun n'y voit que ce que Nextcloud lui permet de voir, et rien n'est recopié.

1. Dans Nextcloud, *Administration › Sécurité › Clients OAuth 2.0* : ajouter un client nommé
   « Setlines » avec l'adresse de retour `https://<adresse de Setlines>/api/documents/callback`.
2. Dans Setlines, *Réglages › Stockage › Fichiers des projets* : l'adresse de Nextcloud (en
   HTTPS), l'identifiant et le secret du client, puis cocher « Fichiers des projets dans Nextcloud ».
3. Facultatif : le dossier racine où Setlines crée le dossier de chaque nouveau projet (lien
   copié depuis Nextcloud, relié avec le compte de l'administratrice).

Chacun relie ensuite son compte dans *Mes sessions* ou depuis l'onglet Échanges d'un projet. Les
fichiers déjà déposés dans Setlines restent lisibles ; revenir à Setlines n'efface rien. Un serveur
Nextcloud dont le certificat vient d'une autorité interne demande son certificat racine dans
`autorites/`, comme ADFS. Un départ (compte désactivé ou effacé) retire aussitôt les jetons de la
personne. Un **partage réseau Samba** se relie aussi à un projet : son chemin est gardé et copié en
un clic ; avec Active Directory, il peut aussi s'ouvrir dans le panneau au nom de chaque personne
(1.0.8, ci-dessous).

**ownCloud (1.0.7)** : même parcours, vérifié avec ownCloud Server 10.15. Dans ownCloud,
*Paramètres › Administration › Sécurité*, application OAuth 2 : ajouter un client avec la même
adresse de retour, puis choisir « ownCloud » dans *Réglages › Stockage*.

**Serveur WebDAV (1.0.7)** : pour un NAS ou un serveur de fichiers sans OAuth. Choisir « WebDAV »
et indiquer l'adresse WebDAV du dossier commun, en HTTPS (`https://nas.exemple.fr/webdav/Projets`).
Il n'y a pas de client à déclarer : chacun entre, dans *Mes sessions*, son identifiant et un **mot de
passe d'application** propre à Setlines (à créer sur le serveur quand il le permet). Setlines le
vérifie, le garde chiffré, ne le montre jamais et ne l'écrit pas au journal ; un mot de passe refusé
plus tard délie le compte. Seuls les dossiers sous l'adresse déclarée se relient.

**SharePoint et OneDrive (édition Pro, 1.0.3).** Même parcours que Nextcloud, par Microsoft Graph,
si la licence ouvre « Fichiers des projets dans SharePoint et OneDrive » :

1. Dans Entra ID, *Inscriptions d'applications* : une application dédiée « Setlines », adresse de
   retour (Web) `https://<adresse de Setlines>/api/documents/callback`, un secret client, et les
   autorisations déléguées `Files.ReadWrite.All`, `User.Read` et `offline_access`. Setlines
   n'atteint que ce que la personne connectée peut lire ou écrire, et seulement dans le dossier
   relié au projet ; le consentement de l'administrateur peut être donné une fois pour tous.
2. Dans Setlines, *Réglages › Stockage › Fichiers des projets* : choisir
   Microsoft 365, l'adresse SharePoint de l'organisation (`https://<organisation>.sharepoint.com`,
   pas celle des OneDrive), l'annuaire (identifiant ou domaine), l'identifiant et le secret de
   l'application.
3. Facultatif : le dossier racine, lien copié depuis SharePoint ou OneDrive.

Seuls `login.microsoftonline.com`, `graph.microsoft.com` et, pour un fichier de plus de 4 Mo, les
hôtes SharePoint de l'organisation sont appelés. Sans la licence, la source est ignorée sans rien
effacer et les fichiers vivent dans Setlines ; tout revient avec la licence.

**Google Drive (édition Pro, 1.0.7).** Même parcours, par l'API Google Drive, si la licence ouvre
« Fichiers des projets dans Google Drive ». Jamais de compte de service : chacun agit avec son propre
compte Google Workspace.

1. Dans la console Google Cloud de l'organisation : un projet dédié, l'API Google Drive activée, un
   écran de consentement **interne** (comptes de l'organisation seulement) et un client OAuth de
   type *Application Web*, adresse de retour `https://<adresse de Setlines>/api/documents/callback`.
   Autorisations demandées : `drive` et `userinfo.email`.
2. Dans Setlines, *Réglages › Stockage › Fichiers des projets* : choisir Google Drive, le domaine
   Google Workspace (`mairie.fr`), l'identifiant et le secret du client. Seuls les comptes de ce
   domaine se relient.
3. Facultatif : le dossier racine, adresse du dossier copiée depuis Google Drive (un Drive partagé
   convient).

Seuls `accounts.google.com`, `oauth2.googleapis.com` et `www.googleapis.com` sont appelés. Un fichier
de plus de 5 Mo est envoyé par session de reprise ; un nom déjà présent est refusé (Drive accepterait
un doublon). Sans la licence, comme pour Microsoft 365, la source est ignorée sans rien effacer.

**Partage réseau au nom de chaque personne (1.0.8, Active Directory).** Le partage Windows relié
à un projet (`\\serveur\partage\dossier`) s'ouvre alors dans le panneau Fichiers : chacun y lit,
télécharge et dépose avec **ses propres droits Windows**. Setlines n'a aucun compte qui lit les
partages : à chaque ouverture, le navigateur présente le ticket Kerberos de la personne, et le
serveur s'en sert pour joindre le serveur de fichiers en son nom (délégation contrainte
« Kerberos uniquement », sans transition de protocole). Aucun ticket n'est gardé après la requête.

1. **Compte de service** dans l'annuaire, par exemple `svc-setlines`, mot de passe long et qui
   n'expire pas, sans aucun droit sur les partages. Lui donner le nom du service sous lequel les
   personnes ouvrent Setlines :
   `setspn -S HTTP/setlines.ad.exemple.fr AD\svc-setlines` (le nom de `SETLINE_PUBLIC_URL`, jamais
   une adresse IP).
   Dans l'onglet *Compte*, cocher **« Ce compte prend en charge le chiffrement Kerberos AES 128
   bits » et « … AES 256 bits »** (ou `Set-ADUser svc-setlines -KerberosEncryptionType
   AES128,AES256`) : sans cela, l'annuaire chiffre les tickets du service en RC4, que Setlines
   refuse, et chaque ouverture du partage répond « ticket refusé ».
2. **Délégation**, dans *Utilisateurs et ordinateurs Active Directory*, onglet *Délégation* du compte :
   « N'approuver cet utilisateur que pour la délégation aux services spécifiés », **« Utiliser
   Kerberos uniquement »**, puis ajouter le service `cifs` de **chaque serveur de fichiers** concerné.
   Jamais « Utiliser n'importe quel protocole d'authentification » ni « pour la délégation de tous
   les services » : Setlines refuse de s'en servir et l'aide le dit.
3. **Table de clés**, sur un contrôleur de domaine :
   `ktpass /princ HTTP/setlines.ad.exemple.fr@AD.EXEMPLE.FR /mapuser AD\svc-setlines /crypto AES256-SHA1 /ptype KRB5_NT_PRINCIPAL /pass * /out setlines.keytab`.
   La déposer dans le dossier `kerberos/` du kit, lisible du seul serveur
   (`sudo chown 10001 kerberos/setlines.keytab && sudo chmod 400 kerberos/setlines.keytab`). C'est un
   secret : jamais dans un courriel ni un ticket d'assistance. Seuls AES 128 et 256 sont admis.
4. **Réglages** dans `.env`, puis `docker compose up -d` :
   `SETLINE_KERBEROS_REALM=AD.EXEMPLE.FR`, `SETLINE_SMB_SERVERS=fichiers.ad.exemple.fr` (noms
   complets séparés par des virgules ; aucun autre serveur n'est joint) et, si le DNS du serveur ne
   les trouve pas, `SETLINE_KERBEROS_KDCS=dc1.ad.exemple.fr,dc2.ad.exemple.fr`. Le journal de l'API
   dit au démarrage ce qui manque ; avec `SETLINE_ENV=production`, un défaut bloque le démarrage.
5. **Navigateurs**, par stratégie de groupe : ajouter `https://setlines.ad.exemple.fr` aux sites
   de l'intranet local (Edge, Chrome : `AuthServerAllowlist` ; Firefox :
   `network.negotiate-auth.trusted-uris`). Sans ce réglage, le navigateur ne présente pas de ticket
   ou se rabat sur NTLM, que Setlines refuse : le panneau montre alors le chemin à copier.
6. Dans Setlines, *Réglages › Stockage › Partage réseau au nom de chaque personne* : activer. Chaque
   personne est reconnue par son **nom Windows** (`jdupont@AD.EXEMPLE.FR`) : saisi dans *Équipe et
   droits* (menu de la personne, « Nom Windows… »), repris de l'UPN de la connexion unique quand son
   domaine est celui de l'annuaire, ou à défaut son adresse si c'est son nom Windows. Un ticket
   d'une autre personne que celle connectée est refusé.

**Une connexion par ADFS ou OpenID Connect (Entra ID, Keycloak) ne fournit pas ce ticket** : elle
connecte la personne à Setlines, mais seul un poste du domaine, avec un navigateur réglé comme
ci-dessus, présente le ticket Kerberos qui ouvre le partage. Hors du domaine (télétravail sans VPN,
téléphone), le chemin reste à copier, comme avant. Les comptes « sensibles » et le groupe *Protected
Users* ne se délèguent pas : le panneau le dit. Invités et prestataires n'y ont jamais accès. Les
fichiers lus ou déposés ne sont ni gardés ni copiés par Setlines ; seul le dépôt est noté au
journal du projet. Vérifié avec Samba 4.19 en contrôleur de domaine ; un Windows Server reste la
référence de cette procédure.

**Assistants extérieurs (OAuth, 0.3.3).** Setlines est lui-même le serveur d'autorisation des
assistants (Claude, ChatGPT, Copilot, Open WebUI, LibreChat) : la connexion unique ne sert qu'à
connecter la personne, comme d'habitude. Guide : [brancher un assistant](brancher-un-assistant.md).
Trois points d'installation :

- **https obligatoire** : un `SETLINE_PUBLIC_URL` en `http://localhost` rend les assistants en
  ligne inutilisables (ils refusent une adresse non chiffrée et ne joignent pas le poste).
- **Frontal de l'organisation** devant Setlines : déclarez-le dans les options globales de `deploy/Caddyfile`
  (`servers { trusted_proxies static <plage du frontal> }`) pour
  que l'adresse du visiteur reste la bonne ; le filtre « réseaux autorisés » et les limites de débit
  en dépendent.
- **Couper l'API sur le serveur** : `SETLINE_API_ENABLED=false` ferme l'API, le serveur MCP et
  OAuth pour toutes les organisations, quels que soient leurs réglages.

## 10. Console Setlines (facultatif)

Le kit livre l'agent de la Console Setlines dans `agent/`, **désactivé** : sans action de votre
part, aucune donnée ne sort du serveur. Pour être prévenu ou assisté par l'éditeur, enrôlez-le avec
le code qu'il vous remet (`sudo python3 agent/setline-agent.py enroler <code> --console
https://console.setlines.fr`), puis accordez les portées voulues dans **Réglages › Hébergement**.
Chaque portée est révocable ; sans `operer`, rien ne se lance depuis la console. Détail :
`LISEZMOI.md`, section « Relier à la Console Setlines ».

## Serveur isolé (sans Internet)

Le kit d'installation fonctionne sans Internet : il contient toutes les images, dont celle de la
sauvegarde (`setline-backup`, PostgreSQL avec `openssl` déjà installé : rien n'est téléchargé au
démarrage ni à la première sauvegarde). Choisissez alors le certificat de l'organisation ou le
certificat interne : Let's Encrypt demande Internet.

<!-- depot -->
Depuis le dépôt, exportez les images sur une machine connectée :

```bash
docker save -o setline-images.tar ghcr.io/tamaris-labs/setline-api:VERSION \
  ghcr.io/tamaris-labs/setline-web:VERSION ghcr.io/tamaris-labs/setline-backup:VERSION \
  postgres:16.10-alpine caddy:2.10.2-alpine
```

puis `docker load -i setline-images.tar` sur le serveur, avant l'étape 4.
<!-- /depot -->

**Mettre à jour un serveur isolé** : apportez le zip de la nouvelle version (il contient ses
images et sa signature) et suivez l'étape 7 : la commande `mettre-a-jour-kit` ne télécharge rien.

La carte des sites charge son fond (Plan IGN par défaut) depuis les postes : sur un réseau fermé,
posez `SETLINE_MAP_TILES=` (repères sans fond) ou l'adresse d'un serveur de tuiles interne.

## Désinstaller

```bash
docker compose down -v   # supprime aussi la base et les documents : sauvegardez avant
```
