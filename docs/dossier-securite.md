# Setlines : dossier de sécurité

Ce dossier est destiné au responsable de la sécurité des systèmes d'information (RSSI) d'une
organisation qui installe le kit de Setlines sur ses propres serveurs. Il dit ce que fait
l'application, ce qu'elle ne fait pas, et ce qui revient à l'organisation. Il décrit la version
0.2.6 ; chaque affirmation vaut pour le code de cette version. Ce qui dépend de votre
hébergement ou de vos usages est dit comme tel.

Pour les autres sujets : installation ([`installation.md`](installation.md)), registre des
traitements et demandes des personnes ([`rgpd.md`](rgpd.md)), signalement d'une faille (§ 8).

## 1. Ce qui tourne sur le serveur

Le kit lance des conteneurs Docker avec Docker Compose. L'agent de la console, livré dans le kit,
n'est ni installé ni lancé tant que vous ne l'enrôlez pas (§ 2.3).

| Service | Image | Rôle | Toujours démarré |
|---|---|---|---|
| `db` | `postgres:16.10-alpine` | base de données | oui |
| `api` | `setline-api` (de l'éditeur) | application (FastAPI) | oui |
| `watch` | `setline-api` | veille quotidienne : alertes, résumés par courriel, purges | oui |
| `mailbox` | `setline-api` | relève de la boîte de réponses, si une boîte est réglée | oui (sans boîte réglée, ne fait rien) |
| `web` | `setline-web` (nginx 1.28.3) | interface et relais vers l'API | oui |
| `backup` | `setline-backup` (PostgreSQL et openssl) | sauvegarde quotidienne | oui |
| `caddy` | `caddy:2.10.2-alpine` | HTTPS devant `web` | profil `https` |
| `clamav` | `clamav/clamav:1.4.6` | analyse antivirus des fichiers déposés | profil `antivirus` (désactivé par défaut) |

Les données vivent dans des volumes Docker (`db-data`, `storage`, `caddy-data`, `clamav-db`) et
dans le dossier des sauvegardes de l'hôte (`SETLINE_BACKUP_PATH`, `/srv/setline-sauvegardes` par
défaut).

Le serveur de l'application est livré compilé en bytecode, sans fichier source Python, et le
contrôle en est fait à la construction du kit.

## 2. Flux réseau

### 2.1 Flux entrants

| Port | Service | Sens | Remarque |
|---|---|---|---|
| 443/TCP | `caddy` | postes de travail vers le serveur | HTTPS, avec le certificat choisi (`SETLINE_TLS`) |
| 80/TCP | `caddy` | postes vers le serveur | redirige vers HTTPS ; sert aussi à obtenir un certificat Let's Encrypt |
| 8080/TCP | `web` | local | publié sur `127.0.0.1` seulement par défaut (`SETLINE_BIND`) : Caddy, l'agent de la console et le dépannage |

Ne sont publiés ni la base (5432), ni l'API (8000), ni l'antivirus (3310) : ils ne sont joignables
que sur le réseau interne de Compose. Derrière votre propre reverse proxy installé sur une autre
machine, `SETLINE_BIND=0.0.0.0` ouvre le port 8080 : le filtrer vous revient alors.

Les adresses des postes sont lues dans l'en-tête `X-Forwarded-For` seulement quand il vient d'un
relais du réseau privé (RFC 1918 et boucle locale) ; un en-tête envoyé par un poste est ignoré.

### 2.2 Flux internes

Tous passent par le réseau interne de Compose : `web` vers `api` (HTTP, port 8000), `api`, `watch`
et `mailbox` vers `db` (PostgreSQL, 5432), `backup` vers `db`, `api` vers `clamav` (3310, si
l'antivirus est activé). Ce réseau n'est pas chiffré : il reste à l'intérieur de la machine.

### 2.3 Flux sortants

Le serveur n'appelle que les destinations ci-dessous, chacune seulement si la fonction
correspondante est réglée. Par défaut, aucune ne l'est, hormis le courriel nécessaire aux liens de
connexion et, côté poste, le fond de carte.

| Destination | Pour quoi | Protocole | Quand |
|---|---|---|---|
| Serveur de messagerie de l'organisation | liens de connexion, alertes, résumés | SMTP : STARTTLS (587, défaut), TLS direct (465) ; sans chiffrement acceptée seulement vers une adresse du réseau local | production : obligatoire |
| Boîte de l'organisation | relève des réponses aux mentions | IMAP sur TLS, certificat et nom vérifiés | seulement si l'administrateur règle une boîte |
| Let's Encrypt | certificat HTTPS | ports 80 et 443 depuis Internet | `SETLINE_TLS=letsencrypt` |
| Fournisseur de connexion unique | découverte, clés, jetons | HTTPS (hors réseau privé, HTTPS obligatoire) | seulement si l'administrateur configure la connexion unique |
| Stockage de l'organisation (Nextcloud, 1.0.2) | dossiers et fichiers des projets, jetons de chaque personne | HTTPS (WebDAV et OAuth 2.0), vers la seule adresse réglée par l'administrateur | seulement si l'administrateur choisit le stockage de l'organisation |
| Stockage Microsoft 365 (SharePoint et OneDrive, édition Pro, 1.0.3) | dossiers et fichiers des projets, jetons de chaque personne | HTTPS : `login.microsoftonline.com` (annuaire réglé par l'administrateur), `graph.microsoft.com`, et pour un fichier de plus de 4 Mo le seul `<org>.sharepoint.com` ou `<org>-my.sharepoint.com` réglé (adresse d'envoi vérifiée, sans jeton) | seulement si la licence le permet et que l'administrateur choisit Microsoft 365 ; permission déléguée `Files.ReadWrite.All` : Setlines n'atteint que ce que la personne connectée peut lire ou écrire, et seulement dans le dossier relié au projet (`Sites.Selected` possible plus tard, au suivi) |
| Fournisseur de l'assistant | questions des personnes | HTTPS : `api.anthropic.com`, ou l'adresse d'une API compatible OpenAI saisie par l'administrateur (modèle local possible) | seulement si `SETLINE_AI_PROVIDER` n'est pas `none` ; désactivé par défaut |
| Teams, Slack | notifications d'un canal | HTTPS vers `hooks.slack.com`, `*.webhook.office.com`, `*.logic.azure.com`, `*.api.powerplatform.com` seulement | seulement si un canal est créé |
| GitHub (`api.github.com`) | créer une issue à partir d'un retour | HTTPS | seulement si `SETLINE_GITHUB_TOKEN` et `SETLINE_GITHUB_REPO` sont renseignés (vides par défaut) |
| Signatures de l'antivirus (`database.clamav.net`) | mise à jour quotidienne | freshclam | seulement avec le profil `antivirus` |
| Console de l'éditeur | état, alertes, assistance | HTTPS sortant, initié par l'agent de l'hôte | seulement si vous enrôlez l'agent ; livré désactivé |

Autres points :

- **Fond de carte** : c'est le navigateur de chaque poste, non le serveur, qui charge les tuiles
  (Géoplateforme de l'IGN, `data.geopf.fr`, par défaut). La politique de contenu (CSP) n'ajoute
  que cette origine. `SETLINE_MAP_TILES=` (vide) supprime tout tiers.
- **Mises à jour** : Setlines ne contacte aucun service pour savoir si une version existe ni pour
  se mettre à jour. Le kit contient ses images ; une mise à jour se fait avec le zip de la
  nouvelle version, sans Internet (§ 8).
- **Appels vers une adresse saisie par une organisation** (connexion unique, assistant) : les
  adresses locales au lien (métadonnées des hébergeurs cloud) et non routables sont toujours
  refusées ; hors réseau privé, HTTPS seulement ; les redirections ne sont pas suivies. Le réseau
  privé est permis par défaut (annuaire interne, modèle local) et refusé quand le serveur héberge
  plusieurs organisations (`SETLINE_OUTBOUND_ALLOW_PRIVATE=false`). Limite connue : un nom dont la
  résolution change entre le contrôle et l'appel n'est pas couvert.
- **Stockage de l'organisation** (1.0.2) : Setlines lit et écrit au nom de la personne connectée
  (OAuth 2.0 avec PKCE, état à usage unique lié à la personne), jamais avec un compte de service.
  Les appels ne visent que l'hôte réglé ; un lien collé vers un autre hôte, avec identifiant, ou
  un lien public est refusé. Les jetons sont chiffrés au repos et retirés dès qu'un compte est
  désactivé ou effacé.
- **Autorités de certification internes** (1.0.2) : un certificat racine déposé dans le dossier
  `autorites/` du kit s'ajoute aux autorités publiques pour **tous** les appels sortants (connexion
  unique, stockage, assistant, canaux). N'y déposer que les autorités de l'organisation ; un
  fichier illisible est ignoré et signalé au journal.
- **Console de l'éditeur** : l'agent vient à la console en HTTPS sortant ; la console ne se
  connecte jamais à la machine, et aucun port ni accès SSH n'est à ouvrir. Chaque portée
  (observer, alerter, assister, opérer) s'accorde dans Réglages, Hébergement, et se retire. Sans
  portée accordée par l'administrateur, rien n'est possible.
- **Assistant** : il agit avec l'identité de la personne qui pose la question ; le contexte
  transmis au fournisseur est construit à chaque question à partir de ce que cette personne peut
  lire. Setlines ne garde pas le texte des questions. La recherche web des experts, exécutée chez
  Anthropic, est désactivée par défaut (`SETLINE_AI_WEB_SEARCH=false`).

## 3. Comptes techniques

| Compte | Où | Privilèges | Mot de passe |
|---|---|---|---|
| `setline` (PostgreSQL) | base | propriétaire des tables : migrations au démarrage de l'API et restauration ; superutilisateur de l'image PostgreSQL | `POSTGRES_PASSWORD` |
| `setline_api` (PostgreSQL) | base | sans privilège (ni superutilisateur, ni contournement du cloisonnement, ni création de base ou de rôle) ; membre du rôle `setline_app`, soumis au RLS ; utilisé par l'API, la veille et la relève des courriels | `POSTGRES_APP_PASSWORD` |
| `setline_backup` (PostgreSQL) | base | lecture seule (`pg_read_all_data`), sans contournement du cloisonnement ; la sauvegarde lit en accès système par un réglage de session | `POSTGRES_BACKUP_PASSWORD` |
| `setline` (utilisateur système du conteneur `api`) | conteneur | non privilégié, UID 10001, sans interpréteur de connexion ; le conteneur démarre en root le temps de rendre le stockage à cet utilisateur, puis lui passe la main | aucun |
| Administrateur de l'application | application | le premier administrateur est créé au démarrage à partir de `SETLINE_ADMIN_EMAIL` ; l'éditeur ne crée aucun compte | aucun (lien de connexion) |

À chaque démarrage, l'API crée les deux logins `setline_api` et `setline_backup` (ou leur remet le
mot de passe de `.env`), puis oublie le compte propriétaire. Elle refuse de démarrer connectée à
la base avec un compte superutilisateur ou qui contourne le cloisonnement, sauf en développement.

Le cloisonnement en base protège d'une erreur de filtre dans le code, pas d'une injection SQL :
c'est le login sans privilège qui borne les effets d'une injection, la défense contre l'injection
elle-même restant dans le code (requêtes paramétrées).

Les mots de passe de la base, la clé de l'application et la phrase des sauvegardes sont générés
par `installer.sh` et écrits dans `.env`, dont les droits sont `600`. Ce que Docker ou l'hôte
accorde à un administrateur système (accès au socket Docker, lecture des volumes) revient à votre
gestion des accès à la machine.

L'agent de la console est un script Python lancé par systemd sur l'hôte, seulement si vous
l'enrôlez. Son unité systemd active `NoNewPrivileges`. Il n'exécute que des actions d'une liste
fermée, liées chacune à un script livré avec la version et à son empreinte SHA-256, jamais une
commande libre ; ses requêtes sont signées (HMAC-SHA256).

## 4. Chiffrement

### 4.1 En transit

- **Postes vers le serveur** : HTTPS par Caddy, avec le certificat choisi par `SETLINE_TLS` :
  Let's Encrypt, certificat de l'organisation (`certs/cert.pem`, `certs/key.pem`), ou certificat
  interne créé par Caddy (l'autorité à installer sur les postes est exportée par `installer.sh`).
  Un mode `local` (HTTP sur la machine seulement, `localhost`) existe pour le dépannage : le
  démarrage le refuse pour toute autre adresse. L'en-tête `Strict-Transport-Security`
  (`max-age=31536000`) est envoyé avec Let's Encrypt et avec le certificat de l'organisation, pas
  avec le certificat interne.
- **Cookie de session** : `HttpOnly`, `SameSite=Lax`, `Secure` (`SETLINE_COOKIE_SECURE=true`
  dans le kit). Une adresse en HTTPS avec ce réglage à `false` est signalée au démarrage.
- **Concordance** : l'API refuse de démarrer si `SETLINE_PUBLIC_URL`, `SETLINE_DOMAIN` et
  `SETLINE_TLS` ne concordent pas.
- **Certificat de l'organisation** : l'échéance est relevée chaque jour ; une alerte est écrite au
  journal un mois avant.
- **Courriel** : STARTTLS ou TLS direct ; le mode sans chiffrement n'est accepté que vers une
  adresse du réseau local. **IMAP** : TLS, certificat et nom vérifiés.
- **Entre conteneurs** : non chiffré (réseau interne de la machine, § 2.2).
- **En-têtes** : politique de contenu stricte (`default-src 'self'`, pas de script extérieur,
  `frame-ancestors 'none'`, `object-src 'none'`), `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Permissions-Policy`. Les fichiers
  déposés sont servis avec `nosniff` et une politique `sandbox`.

### 4.2 Au repos

| Donnée | Protection |
|---|---|
| Secrets enregistrés en base : clé du fournisseur d'assistant, secret de la connexion unique, adresse des webhooks Teams et Slack, mot de passe de la boîte de réponses, clé du second facteur | Chiffrés par Fernet (AES-128-CBC et HMAC-SHA256) avec une clé dérivée de `SETLINE_SECRET_KEY` par SHA-256. Ces colonnes se nomment `…_enc`. Aucune dérivation lente : la clé doit être longue et aléatoire (32 caractères au moins ; une clé plus courte est signalée, et bloque le démarrage en production) |
| Codes de secours du second facteur, jetons de session, jetons de lien de connexion | Seule leur empreinte SHA-256 est gardée (colonnes `…_hash`) |
| Mot de passe SMTP du serveur, clé d'assistant par défaut, phrase des sauvegardes | Dans `.env` (droits `600`), jamais en base ; la phrase n'est ni exportée ni journalisée |
| Base et documents sur le disque | **Non chiffrés par Setlines** : le chiffrement du disque ou du volume revient à l'organisation (§ 11) |
| Sauvegardes | Chiffrées (§ 9) |

Les colonnes `…_enc` et `…_hash` sont exclues de tous les exports. Il n'y a aucun mot de passe de
personne à stocker : la connexion se fait par lien à usage unique ou par connexion unique.

`SETLINE_SECRET_KEY` doit être conservée dans votre coffre, avec la phrase des sauvegardes : sans
elle, les secrets chiffrés en base ne se relisent plus après une restauration.

## 5. Authentification

### 5.1 Connexion

- **Lien de connexion** : un courriel contient un lien à usage unique (jeton de 32 octets
  aléatoires, empreinte seule en base), valable 20 minutes (`SETLINE_LOGIN_LINK_MINUTES`). Le lien
  ouvre une page « Se connecter » : une passerelle de messagerie qui analyse les liens ne le
  consomme donc pas. La réponse à une demande est la même que l'adresse soit connue ou non.
  Sans serveur de messagerie, le lien serait écrit au journal : le serveur refuse alors de démarrer
  tant que cela n'est pas déclaré (`SETLINE_LINKS_IN_LOG=true`), et la production le refuse.
- **Connexion unique (SSO)** : OpenID Connect (Entra ID, ProConnect, tout fournisseur conforme),
  flux « code d'autorisation » avec PKCE, état et nonce à usage unique ; le jeton d'identité est
  vérifié (signature, émetteur, audience, nonce, expiration). La personne est reconnue par
  l'identifiant stable du fournisseur ; la première liaison par l'adresse n'a lieu que si
  l'adresse est garantie. La création de compte à la première connexion est un choix de
  l'administrateur, limité aux domaines qu'il indique, et ne donne que le rôle de lecture des
  projets ouverts. La connexion unique peut être rendue obligatoire pour des domaines : les liens
  par courriel sont alors supprimés pour ces adresses.
- **Assistants extérieurs (OAuth, 0.3.3)** : Setlines est le serveur d'autorisation des assistants
  branchés sur `/mcp` (OAuth 2.1, PKCE S256 obligatoire, adresses de retour exactes, audience
  limitée à l'instance). La personne se connecte comme ci-dessus puis consent ; l'accès dure
  30 minutes (15 en écriture), son renouvellement 7 jours au plus, avec détection du rejeu qui
  retire tout l'accès. Codes et accès ne sont gardés que par leur empreinte. La politique de
  l'organisation (« Interdit » par défaut) borne tout : applications permises ou bloquées,
  lecture seule, projets confidentiels exclus, réseaux autorisés ; `SETLINE_API_ENABLED=false`
  ferme l'ensemble pour l'installation. L'assistant n'a jamais d'autres droits que ceux de la
  personne.
- **Désactivation d'une personne** : elle ne peut plus se connecter, et ses sessions ouvertes
  cessent de donner accès dès la requête suivante (« Accès expiré ou retiré »). Une session ouverte par la connexion unique n'est pas liée à votre annuaire : la
  désactivation dans Setlines est le moyen de la couper.

### 5.2 Second facteur

- Application d'authentification (TOTP, RFC 6238 : six chiffres, 30 secondes, un pas de
  tolérance, un code ne sert qu'une fois). Enrôlement par clé ou QR code, vérification d'un
  premier code, dix codes de secours à usage unique. Chaque personne peut l'activer pour elle-même.
- **Administrateurs** : en production, le second facteur est exigé par défaut pour l'administration
  d'une organisation qui ne passe pas par la connexion unique : tant que la session n'a pas passé
  le second facteur, les routes d'administration sont refusées, le reste de l'application restant
  ouvert. L'administrateur peut retirer cette exigence dans les Réglages ; le changement est
  inscrit au journal. En installation d'évaluation (`SETLINE_ENV` autre que `production`), il est
  proposé, non exigé. Il exige que `SETLINE_SECRET_KEY` soit définie.
- Une personne qui l'a activé se voit demander le code à chaque connexion par lien. Une session en
  attente du code ne dure que dix minutes et n'ouvre rien d'autre que sa saisie.
- Jamais pour une session ouverte par connexion unique (le fournisseur porte son propre second
  facteur), ni dans une organisation ou un serveur de démonstration.

- **Double facteur pour toute l'organisation** : un réglage de l'organisation (Réglages,
  Sécurité, « Exiger aussi de toute l'organisation »), **désactivé par défaut** et réglé par
  l'administrateur. Une fois activé, toute personne qui n'a pas de second facteur le pose à sa
  connexion suivante : jusque-là, sa session n'ouvre que cette mise en place et la déconnexion.
  Les sessions déjà ouvertes continuent jusqu'à la connexion suivante. Les connexions par
  connexion unique et les organisations de démonstration en sont exemptées ; le réglage demande
  la clé de chiffrement du serveur (`SETLINE_SECRET_KEY`). Le changement est inscrit au journal.

### 5.3 Sessions et limites

| Élément | Valeur | Réglage |
|---|---|---|
| Durée maximale d'une session | 30 jours | `SETLINE_SESSION_DAYS` |
| Fermeture après inactivité | 12 heures | `SETLINE_SESSION_IDLE_HOURS` (`0` : jamais) |
| Validité d'un lien de connexion | 20 minutes, une fois | `SETLINE_LOGIN_LINK_MINUTES` |
| Session en attente du second facteur | 10 minutes | fixe |
| Demandes de lien de connexion | 30 par heure et par adresse IP ; 5 par 10 minutes et par adresse de courriel | fixe |
| Codes de second facteur erronés | 5 par 10 minutes et par compte | fixe |
| Alerte de rafale d'échecs | à partir de 5 échecs pour un compte ou 20 pour l'organisation en 15 minutes : les administrateurs sont prévenus, une fois par fenêtre | fixe |

Les limites sont comptées en mémoire puis dans la base, donc valables pour tous les processus. Le
frontal Caddy du kit ne porte pas de limitation de débit supplémentaire : celle-ci revient à votre
reverse proxy si vous en voulez une.

Chaque personne voit ses sessions ouvertes et peut fermer les autres ; l'administration voit
celles de l'organisation et peut en révoquer. Les sessions expirées sont effacées chaque nuit.

## 6. Droits et cloisonnement des organisations

- **Droits** : toute lecture ou écriture passe par le contexte de droits de la personne connectée.
  Un projet invisible est « introuvable » ; les montants et les risques sont retirés selon le rôle.
  Les assistants n'ont aucun accès propre : ils agissent avec l'identité de la personne, par les
  mêmes fonctions que l'API. Des tests de droits par profil sont rejoués par la CI.
- **Cloisonnement dans la base (RLS)** : toute table qui porte l'identifiant d'organisation
  (`tenant_id`) est protégée par une politique PostgreSQL (`ENABLE` et `FORCE ROW LEVEL SECURITY`).
  Chaque requête applicative est posée sur l'organisation de la session. Un test de la CI vérifie
  qu'aucune table n'est oubliée, avec le login de l'API.
- **Codes lisibles** (P-12, T-4, R-14…, depuis la 0.8.4) : calculés à la lecture de l'objet,
  ils ne s'affichent qu'à qui le lit ; un projet confidentiel n'en montre pas. La recherche par
  code passe par les mêmes contrôles que la lecture : un objet invisible répond exactement comme
  un code qui n'existe pas. Un code ne sert jamais d'adresse, les routes restent par identifiant.
  **Risque accepté** : les numéros se suivent dans l'organisation, donc deux codes vus donnent un
  ordre de grandeur de son activité, sans rien dire du contenu (comme les demandes D- depuis la
  0.1) ; des identifiants par projet (KOD-12) le supprimeraient, au Backlog.
- **Invitation en attente** (relecture sécurité 1.0.4, choix du propriétaire le 11/12) : une
  invitation en attente se montre et se gère comme une personne neuve, mais les écrans qui
  demandent un membre actif (planning, affectations, mise en équipe) la refusent. Quelqu'un qui
  gère déjà les personnes de l'organisation peut donc savoir qu'une invitation n'a pas encore été
  acceptée ; rien ne sort de l'organisation. **Risque accepté**, à revoir avant d'héberger
  plusieurs clients sur une même installation (toute invitation en attente jusqu'à la première
  connexion, 4 à 6 h, ou acceptation partout, 8 à 12 h).
- Ce cloisonnement vaut aussi pour les installations qui hébergent plusieurs organisations. Dans
  une installation à une seule organisation (le cas d'une collectivité), il reste une seconde
  barrière contre une erreur de filtre.
- **Fichiers déposés** : type, taille (25 Mo par défaut, `SETLINE_ATTACHMENT_MAX_MB`) et quota
  contrôlés au dépôt. Avec le profil `antivirus` et l'option activée par l'administrateur
  (désactivée par défaut), chaque fichier déposé est analysé par ClamAV avant d'être écrit ; un
  fichier infecté est refusé et inscrit au journal ; un service injoignable refuse aussi le dépôt.

- **Fichiers à macros** : les extensions à macros (`.docm`, `.xlsm`, `.pptm` et apparentées) ne
  sont jamais acceptées au dépôt (liste fermée des types acceptés). Un réglage de l'organisation,
  « Fichiers à macros » (Réglages, Sécurité), **désactivé par défaut** et réglé par
  l'administrateur, lit en plus le contenu des formats acceptés qui peuvent en porter : projet VBA
  dans un document Office (`.docx`, `.xlsx`, `.pptx`, `.doc`, `.xls`, `.ppt`), macros d'un document
  OpenDocument, fichier à macros dans une archive `.zip`. Un fichier qui en porte est refusé et le
  refus inscrit au journal. Le contrôle ne lit que la structure du fichier, n'exécute rien et ne
  dépend pas de l'antivirus ; les fichiers déjà déposés ne sont pas touchés.

## 6 bis. Accès accompagné temporaire

L'éditeur n'a aucun accès propre aux données d'une organisation. Pour être aidé sur ses données,
l'administrateur de l'organisation peut ouvrir un **accès accompagné** (Réglages, Sécurité) :

- **jamais par défaut** : rien n'existe tant que l'administrateur ne l'accorde pas ;
- un **compte ordinaire** de l'organisation, pour une personne nommée (nom, courriel), avec le rôle
  lecteur ou contributeur sur toute l'organisation, jamais administrateur ; il passe par les mêmes
  droits que tout le monde (projets confidentiels masqués selon le rôle, double facteur de
  l'organisation s'il est exigé) ;
- **limité dans le temps** : d'une heure à sept jours ; à la fin, ses sessions ne valent plus et la
  connexion est refusée ; l'administrateur peut le **retirer** avant (sessions fermées sur-le-champ,
  rôle retiré) ;
- **tracé** : l'octroi et le retrait entrent au journal de l'organisation, et chacune de ses
  actions y figure à son nom ; tant qu'un accès est ouvert, les administrateurs le voient en tête
  de l'application ;
- aucun courriel n'est envoyé : la personne demande son lien de connexion avec l'adresse saisie.

## 7. Journaux

| Journal | Contenu | Où | Conservation |
|---|---|---|---|
| Journal des connexions | réussites, échecs (dont codes de second facteur erronés), déconnexions, sessions révoquées ; nom, méthode, adresse IP, navigateur | base, consultable par l'administrateur (Réglages, Sécurité) | un an, puis effacé chaque nuit |
| Journal des actions | qui a modifié quoi et quand ; auteur et type de compte ; réglages de sécurité, exports, effacements | base, par organisation | tant que l'organisation existe ; le nom d'une personne effacée y est remplacé |
| Sessions | adresse IP et navigateur de chaque session | base | 30 jours au plus, effacées à l'expiration |
| Tentatives de connexion (limites) | empreinte seule de l'adresse ou du courriel | base | un jour |
| Journal d'accès du serveur web | adresse du poste, date, méthode, chemin sans les paramètres, code de réponse, durée | sortie du conteneur `web` (journal Docker) | selon la configuration Docker de l'hôte |
| Journaux des conteneurs (API, veille, sauvegarde) | démarrage, avertissements de configuration, erreurs, résultat des sauvegardes | journal Docker | selon la configuration Docker de l'hôte |

Les questions posées aux assistants ne sont pas conservées : le journal note qu'une question a été
posée et les outils utilisés, sans son texte.

Le kit ne règle ni la rotation ni la durée de conservation des journaux Docker : elles reviennent
à la configuration du démon Docker de l'hôte. Il n'existe pas encore d'export du journal des
actions ni d'envoi vers un système de supervision (syslog) : le journal se consulte dans
l'application, et les journaux des conteneurs se collectent avec les outils de l'hôte.

Les durées affichées dans Réglages, Données et RGPD sont celles qu'applique Setlines.

## 8. Vulnérabilités et mises à jour

**Dépendances**

- Les dépendances Python sont figées avec leur empreinte (`pip-compile --generate-hashes`) et
  installées avec `--require-hashes`, à la construction de l'image comme en CI. Le front est
  construit avec `npm ci` sur un verrou (`package-lock.json`).
- La CI vérifie que les paquets installés sont identiques au verrou.
- La CI lance `pip-audit` (API) et `npm audit` (interface, paquets livrés) à chaque passage. Leurs
  résultats sont **signalés sans bloquer** la livraison.
- Les images tierces sont figées par version (`postgres:16.10-alpine`, `caddy:2.10.2-alpine`,
  `clamav/clamav:1.4.6`, `nginx:1.28.3-alpine`, `python:3.12.16-slim`). Le fichier `MANIFESTE` du
  kit donne l'identifiant et l'empreinte du registre de chaque image livrée.
- Il n'est pas établi ici que les images tierces soient exemptes de vulnérabilités connues au jour
  où vous installez : le contrôle de l'hôte et de ses images revient à votre politique de
  patchs (§ 11).

**Kit et chaîne de livraison**

- Chaque kit est signé par l'éditeur (Ed25519). Deux signatures : celle du zip (à vérifier avant
  de l'ouvrir, avec la clé publique obtenue par un autre canal que le kit) et celle de la liste des
  empreintes `SHA256SUMS`, que `installer.sh` vérifie à chaque lancement avant d'empreinter chaque
  fichier. Un kit non signé, modifié, ou auquel un fichier a été ajouté, est refusé. Un kit de test
  non signé ne s'installe qu'en le déclarant.
- La publication est refusée si la clé de signature est absente.
- Le serveur est livré sans fichier source Python.
- Un test de la CI construit, installe et démarre le kit comme chez un client, et y joue le
  parcours de démarrage dans un navigateur.

**Mises à jour**

- Une mise à jour se fait avec le zip de la nouvelle version : la commande vérifie sa signature,
  fait une sauvegarde, met à jour sur place sans toucher à `.env` ni aux sauvegardes, contrôle la
  version servie et revient en arrière en cas d'échec. Aucun accès à Internet n'est nécessaire.
- Seule la dernière version publiée reçoit les correctifs.
- **Signalement d'une faille** : `contact@setlines.fr`, objet « Sécurité ». Accusé de réception
  sous 5 jours ouvrés ; évaluation et calendrier sous 15 jours ouvrés ; une faille grave est
  corrigée en priorité. Les détenteurs d'un kit sont prévenus de la version qui corrige.
- Le système de l'hôte, Docker, et les correctifs des images de base livrées entre deux versions
  de Setlines relèvent de l'organisation.

## 9. Sauvegardes

| Point | Valeur |
|---|---|
| Fréquence | une fois par jour, à 2 h heure de Paris (`BACKUP_HOUR`) ; une sauvegarde immédiate se lance à la demande |
| Contenu | la base (`pg_dump`), les documents déposés, et le fichier `.env` (donc la clé de l'application) |
| Chiffrement | AES-256-CBC avec dérivation PBKDF2 (200 000 itérations, sel), par `openssl`, avec `BACKUP_PASSPHRASE` (12 caractères au moins). Sans phrase, **aucune sauvegarde n'est faite** (un essai jetable peut déclarer l'archive en clair) |
| Vérification | l'archive est relue (déchiffrée et listée) dès qu'elle est écrite ; une archive illisible est retirée et la sauvegarde échoue |
| Intégrité | le chiffrement n'authentifie pas l'archive (pas de signature ni de mode authentifié) ; la relecture détecte une archive illisible, non une altération volontaire |
| Conservation | 30 jours (`BACKUP_KEEP_DAYS`), dans `SETLINE_BACKUP_PATH`, droits `600` |
| Copie hors du serveur | **non faite par le kit** : à votre charge (§ 11) |
| Restauration | `restore.sh`, en une seule transaction ; une archive d'une version antérieure se restaure sur une version plus récente ; sur un serveur neuf, la phrase suffit à retrouver `.env` |

**Objectifs de reprise.** Ce sont des ordres de grandeur issus du fonctionnement, non des
engagements, car ils dépendent de votre serveur et de votre copie externe :

- **RPO** : au plus environ 24 heures de données, la sauvegarde étant quotidienne. À la baisse
  pour une mise à jour, qui sauvegarde avant d'agir.
- **RTO** : la restauration elle-même est courte. Une restauration éprouvée par l'éditeur sur une
  machine vierge simulée, avec le kit publié et la seule phrase des sauvegardes, a pris 3 min 40 s
  (9 novembre 2026, base de l'essai, volumétrie modeste, saisie de la phrase comprise). À cela
  s'ajoutent la remise en état de la machine et l'accès à la copie externe.

La restauration, la sauvegarde et la relecture sont rejouées par la CI à chaque changement du kit.
Testez une restauration au moins une fois par an sur un serveur de recette.

## 10. Données personnelles (RGPD)

Le détail, un modèle de fiche de registre et les réponses aux demandes des personnes sont dans
[`rgpd.md`](rgpd.md). En résumé :

- **Responsabilité** : installé sur vos serveurs, Setlines est traité par votre organisation,
  responsable de traitement ; l'éditeur n'a aucun accès à vos données et n'est pas sous-traitant
  de Setlines. Un assistant activé ajoute le fournisseur choisi comme sous-traitant pour les
  questions posées.
- **Données** : identité professionnelle, rôle, contributions, charge planifiée, données de
  connexion (date, adresse IP, navigateur) et, si vous les utilisez, enregistrements audio des
  séances. Aucune donnée sensible au sens de l'article 9 n'est attendue.
- **Accès et portabilité** : la personne exporte ses données (menu du compte, « Mes données »),
  l'administration aussi (fichier JSON). L'export de l'organisation produit une archive ZIP
  (JSON, classeur Excel, documents). Les colonnes secrètes en sont exclues.
- **Effacement** : l'administration efface les données d'une personne ; son nom est remplacé par
  « Personne supprimée » partout, par identifiant et par nom. Les comptes d'invités et de
  prestataires peuvent être effacés après inactivité si l'organisation l'active.
- **Transferts hors Union européenne** : aucun par Setlines. Avec un assistant, voir où le
  fournisseur traite les questions.
- **Violation de données** : la notification à la CNIL sous 72 heures (article 33) relève du
  responsable de traitement, donc de l'organisation.

## 11. Ce qui revient à l'organisation

| Sujet | À votre charge |
|---|---|
| Système et hôte | mises à jour du système et de Docker ; durcissement de la machine ; accès administrateur à l'hôte, au socket Docker et aux volumes |
| Chiffrement au repos | chiffrement du disque ou des volumes (base, documents, sauvegardes) |
| Réseau | filtrage : n'ouvrir que 443 (et 80 si Let's Encrypt ou la redirection) vers les postes, et 22 pour l'administration ; sorties autorisées vers les destinations du § 2.3 que vous utilisez |
| Certificat | choix et renouvellement du certificat de l'organisation, ou installation de l'autorité interne sur les postes |
| Sauvegardes | copie externe des archives, test de restauration annuel, conservation de `SETLINE_SECRET_KEY` et de `BACKUP_PASSPHRASE` dans un coffre |
| Journaux | rotation, durée de conservation, collecte et supervision des journaux Docker |
| Messagerie | serveur d'envoi, expéditeur autorisé (SPF, DKIM), sécurité de la boîte de réponses |
| Annuaire et accès | cycle de vie des comptes (la désactivation dans Setlines coupe les sessions), second facteur du fournisseur de connexion unique |
| Données | registre des traitements, information des personnes, de leurs représentants si besoin, et notification d'une violation |
| Choix d'un fournisseur d'assistant | décision de l'activer, contrat et lieu de traitement avec ce fournisseur |
| Vérification du kit | contrôle de la signature du zip avec la clé publique obtenue par un autre canal |
