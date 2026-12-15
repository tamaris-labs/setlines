# Setlines : kit d'installation

Ce kit installe Setlines sur un serveur de votre collectivité, sans accès à Internet si besoin.
Il contient les images prêtes à l'emploi : aucune compilation, aucun téléchargement de code.

| Fichier | Contenu |
|---|---|
| `installer.sh` | L'installation guidée : vérifie le kit, pose les questions, écrit `.env`, démarre en HTTPS ; relancée, passe d'essai en production |
| `diagnostic.sh` | L'état de l'installation dans un fichier à joindre à une demande d'aide, sans aucun secret |
| `PREPARER-SERVEUR.md` | Préparer la machine avant l'installation, et la fiche pour votre prestataire |
| `images.tar.gz` | Images Docker de Setlines, de PostgreSQL et de Caddy |
| `docker-compose.yml`, `Caddyfile` | Les services : base, application, veille, sauvegarde, HTTPS |
| `.env.example` | Les réglages, commentés |
| `certs/` | Le certificat de votre organisation, si vous en fournissez un |
| `backup.sh`, `restore.sh`, `restore-instance.sh`, `backup-loop.sh`, `copy-backups.sh` | Sauvegarde quotidienne et restauration |
| `perfs.py` | Temps de réponse lus dans le journal : médiane, p95, Apdex, écrans lents (voir `GUIDE-INSTALLATION.md`, « Dimensionner ») |
| `GUIDE-INSTALLATION.md` | Le guide complet : prérequis, HTTPS, sauvegardes, mises à jour |
| `GUIDE-DEMARRAGE.md` | La prise en main en 30 minutes |
| `MANUEL-PAR-PROFIL.md` | Le manuel d'utilisation : ce que fait et voit chaque profil, geste par geste |
| `RGPD.md` | Fiche de registre modèle et réponses aux demandes des personnes |
| `DOSSIER-SECURITE.md` | Le dossier de sécurité pour votre RSSI : flux réseau, comptes, chiffrement, authentification, journaux, sauvegardes, part de l'organisation |
| `LICENCE-EUPL.txt` (socle) ou `LICENCE-EVALUATION.md` (version Pro) | Les conditions d'utilisation de ce kit |
| `COMPOSANTS-TIERS.md` | Les logiciels libres inclus et leurs licences |
| `agent/` | Agent de la Console Setlines, **désactivé** : rien ne l'installe ni ne le lance |
| `VERSIONS.md` | Les notes de cette version : nouveautés, corrections, points d'attention |
| `VERSION`, `MANIFESTE` | Ce qui doit tourner après installation : version, commit, schéma de base, images et leurs empreintes |
| `SHA256SUMS`, `SHA256SUMS.sig` | Empreintes des fichiers, et leur signature par l'éditeur |

## Vérifier le kit

### Ce que garantit la signature

L'éditeur signe chaque kit avec une clé privée **Ed25519** qu'il est seul à détenir. Deux
signatures, deux contrôles :

| Signature | Ce qu'elle couvre | Qui la vérifie |
|---|---|---|
| `setline-kit-VERSION.zip.sig`, à côté du zip | le zip entier, tel que l'éditeur l'a publié | vous, avant de l'ouvrir |
| `SHA256SUMS.sig`, dans le kit | la liste des empreintes de chaque fichier | `installer.sh`, à chaque lancement |

Une signature valide prouve que le fichier n'a pas changé depuis sa signature par l'éditeur. Elle
ne dit rien du contenu : lisez `VERSIONS.md` pour savoir ce que la version change.

### Avant d'ouvrir le zip

Procurez-vous la clé publique de l'éditeur (`cle-editeur.pem`) **par un autre canal que le kit** :
la page de la version, ou l'éditeur lui-même (`contact@setlines.fr`). Puis :

```bash
openssl pkeyutl -verify -pubin -inkey cle-editeur.pem -rawin \
  -in setline-kit-VERSION.zip -sigfile setline-kit-VERSION.zip.sig
```

`Signature Verified Successfully` : le zip est celui de l'éditeur. Tout autre message : ne
l'ouvrez pas et prévenez l'éditeur. Un lien de téléchargement remis par l'éditeur donne aussi
l'empreinte SHA-256 du zip ; `sha256sum setline-kit-VERSION.zip` doit donner la même.

### À l'installation

`installer.sh` vérifie la signature de `SHA256SUMS` puis l'empreinte de chaque fichier, et
**refuse** un kit non signé, modifié, ou auquel un fichier a été ajouté. Cette seconde
vérification se fait avec la clé que porte le kit lui-même : elle détecte une altération, pas un
kit entièrement contrefait, d'où la première. Pour revérifier sans rien installer :
`sh installer.sh --verifier`.

Un kit de test, construit sans la clé de l'éditeur, est refusé ; il ne s'installe qu'en le
déclarant (`SETLINE_KIT_NON_SIGNE=1 sh installer.sh`). Ne le faites jamais pour un kit reçu.

Après installation, `MANIFESTE` dit ce qui doit tourner : `docker image inspect` sur le serveur
doit donner les identifiants et empreintes qu'il liste.

## Installer

**Avant** : un serveur Linux préparé (Ubuntu 24.04 ou 26.04, Debian 12), avec Docker
Engine 24 ou plus et Docker Compose v2, OpenSSL 3, `unzip` (`sudo apt install unzip`), 2 Go libres,
l'heure juste. Le détail, et une
fiche à remettre à votre prestataire : `PREPARER-SERVEUR.md`.

```bash
unzip setline-kit-VERSION.zip && cd setline-kit-VERSION
sudo sh installer.sh
```

L'installation guidée vérifie le kit, le copie dans `/srv/setline-kit` (le dossier où la mise à
jour et l'agent le trouvent), charge les images, puis pose ses questions, l'exemple montré avant
chaque saisie :

1. **essai ou production**. Essai : données fictives, sans obligation ; on passe en production
   plus tard en relançant `sudo sh installer.sh`, sans perdre les données ;
2. **l'adresse** : le nom (ou l'adresse IP) par lequel les postes ouvriront Setlines ;
3. **le certificat HTTPS** : deux questions (ce nom est-il joignable depuis Internet ? votre
   organisation fournit-elle un certificat ?), puis seulement les choix qui marchent, l'un
   conseillé :
   - **Let's Encrypt** : gratuit, reconnu partout ; le nom doit être public et les ports 80 et
     443 ouverts depuis Internet. L'installation le vérifie avant, et se replie sur un autre
     choix si le certificat n'arrive pas ;
   - **le certificat de votre organisation** : déposez `cert.pem` (avec les intermédiaires) et
     `key.pem` (sans phrase) dans `certs/`. L'installation vérifie le nom, la date et la clé ;
     une alerte prévient un mois avant l'expiration ;
   - **un certificat interne**, créé par le serveur, valable aussi pour une adresse IP : installez
     `certs/autorite-setlines.crt` sur les postes (stratégie de groupe) pour supprimer
     l'avertissement du navigateur ;
4. **l'administrateur** (courriel, nom) et **l'organisation** ;
5. **le courriel** : serveur d'envoi, port, connexion (STARTTLS, TLS direct sur 465, ou relais
   interne sans chiffrement), identifiant. En essai, sans serveur d'envoi, le lien de connexion
   s'écrit dans le journal :
   `cd /srv/setline-kit && sudo docker compose logs api | grep verify`.

Elle écrit `.env` (secrets générés), démarre Setlines, contrôle le certificat, puis donne
l'adresse à ouvrir. Les sauvegardes vont dans `/srv/setline-sauvegardes`, hors du dossier du kit.

**Passer en production** : `cd /srv/setline-kit && sudo sh installer.sh`, choix 1. Un serveur
d'envoi devient obligatoire, et l'installation vous fait confirmer que la clé de l'application
(`SETLINE_SECRET_KEY`) et la phrase des sauvegardes (`BACKUP_PASSPHRASE`) sont dans votre coffre
de mots de passe : sans elles, aucune restauration sur un autre serveur. L'administrateur active
ensuite son double facteur (application d'authentification sur téléphone).

**Sans terminal** (script de déploiement) : les réponses se donnent dans l'environnement, sous le
nom du réglage (`sh installer.sh --aide`). Les options ont aussi un nom anglais depuis la 1.1.4 :
`--verify` (`--verifier`), `--no-start` (`--sans-demarrer`), `--non-interactive`
(`--sans-question`), `--help` (`--aide`). Les anciens noms des scripts (`restaurer.sh`,
`copie-sauvegardes.sh`, `clamav/demarrer.sh`) restent des relais jusqu'à la 1.1.6 au moins.

**Dépannage sur la machine seulement** : `SETLINE_TLS=local` sert Setlines en HTTP sur
`http://localhost:8080`, jamais en production.

## Mettre à jour

Avec le zip d'une nouvelle version, sur le serveur :

```bash
cd /srv/setline-kit
sudo python3 agent/setline-agent.py mettre-a-jour-kit /chemin/setline-kit-NOUVELLE.zip
```

La commande vérifie la signature du zip, fait une sauvegarde, met à jour le kit sur place sans
toucher à `.env` ni aux sauvegardes, redémarre, contrôle, et revient en arrière si quelque chose
échoue. L'agent n'a pas besoin d'être relié à la console pour cela. Les nouveautés et points
d'attention de chaque version sont dans `VERSIONS.md`.

**Depuis la 0.2.2 ou avant**, l'agent installé ne connaît pas encore cette commande : prenez
celui du nouveau zip, en lui indiquant le dossier de votre installation actuelle (`--kit`). Vos
réglages et vos sauvegardes restent où ils sont.

```bash
unzip -o setline-kit-NOUVELLE.zip 'setline-kit-NOUVELLE/agent/*' -d /tmp
sudo python3 /tmp/setline-kit-NOUVELLE/agent/setline-agent.py mettre-a-jour-kit \
  /chemin/setline-kit-NOUVELLE.zip --kit /dossier/de/votre/installation
```

Une installation antérieure garde son mode d'accès (HTTP derrière votre reverse proxy, ou
Let's Encrypt). Pour passer au HTTPS du kit (certificat interne ou de votre organisation) :
`cd /dossier/de/votre/installation && sudo sh installer.sh`, choix 2.

## En cas de difficulté

```bash
cd /srv/setline-kit && sudo sh diagnostic.sh
```

Le fichier produit (`diagnostic-AAAAMMJJ-HHMM.txt`) rassemble version, état des services, santé,
certificat, sauvegardes, espace disque et derniers avertissements, **sans aucun secret** (ni mot
de passe, ni clé, ni jeton ; courriels masqués). Relisez-le, puis joignez-le à votre message.

## Relier à la Console Setlines (facultatif)

Par défaut, rien ne sort de votre serveur : l'agent du dossier `agent/` n'est ni installé ni
lancé, et la connexion de gestion de Setlines n'accorde aucune portée. Si vous voulez être prévenu
ou assisté par l'éditeur :

```bash
sudo python3 agent/setline-agent.py enroler <code> --console https://console.setlines.fr
```

Le code (usage unique, une heure) vous est remis par l'éditeur. L'agent vient à la console en
HTTPS sortant : aucun port à ouvrir, aucun accès SSH donné. Ensuite, dans Setlines, **Réglages ›
Hébergement** : vous accordez ou refusez chaque portée (observer, alerter, assister, operer), et
le journal garde chaque demande et chaque action. Sans la portée `operer`, la console ne peut
lancer ni sauvegarde ni redémarrage.

Couper l'agent ne casse rien : `sudo systemctl disable --now setline-agent`. Retirer toute
connexion : **Réglages › Hébergement › Retirer le jeton**, ou videz `SETLINE_MANAGEMENT_TOKEN`
dans `.env`, puis `docker compose up -d`.

Si votre installation héberge **plusieurs organisations**, aucune n'accorde pour les autres :
l'écran Hébergement disparaît et les portées se fixent dans `.env`
(`SETLINE_MANAGEMENT_SCOPES=observer,alerter`, par exemple), par qui exploite le serveur.

## Contact

contact@setlines.fr : questions, anomalies, demandes d'évolution. Dans l'application, le
bouton **Envoyer un retour** prépare un message avec la page concernée.
