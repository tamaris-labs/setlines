# Fichiers des projets dans ownCloud ou un serveur WebDAV (1.0.7)

Pour l'administration de l'organisation et son service informatique. Même principe que Nextcloud :
les fichiers de chaque projet restent sur le serveur de l'organisation, **lus et écrits au nom de
chaque personne**, sans copie et sans compte qui verrait tout. Fonction du socle, sans licence.

## ownCloud (OAuth 2.0)

Vérifié avec ownCloud Server 10.15 (vérification rejouée dans un conteneur par l'éditeur).

1. Dans ownCloud, installer l'application **OAuth 2**, puis *Paramètres › Administration ›
   Sécurité* : ajouter un client nommé « Setlines », URL de redirection
   `https://<votre setlines>/api/documents/callback` ; noter l'identifiant et le secret.
2. Dans Setlines, *Réglages › Stockage* : choisir **ownCloud**, l'adresse du serveur (en https),
   l'identifiant et le secret ; cocher la case, puis enregistrer.
3. Chacun relie son compte dans Mes sessions ou depuis un projet.

Les dossiers se relient en collant l'adresse ouverte dans ownCloud
(`…/index.php/apps/files/?dir=/Projets&fileid=…`) ; un dossier partagé avec la personne convient.

## Serveur WebDAV (NAS, serveur de fichiers)

Pour un serveur qui parle WebDAV sans OAuth (NAS Synology ou QNAP, Apache `mod_dav`, nginx…).

1. Publier en **https** un dossier commun, par exemple `https://nas.mairie.fr/webdav/Projets` :
   Setlines refuse une adresse en http et tout dossier hors de celle-ci.
2. Dans Setlines, *Réglages › Stockage* : choisir **WebDAV** et coller cette adresse. Aucun client
   à déclarer.
3. Chacun relie son compte dans Mes sessions avec son **identifiant** et un **mot de passe
   d'application** créé pour Setlines quand le serveur le permet (sinon son mot de passe). Setlines
   le vérifie aussitôt auprès du serveur, le garde chiffré, ne le réaffiche jamais et ne l'écrit pas
   au journal. Un mot de passe changé ou retiré délie le compte à la première lecture refusée.

Les dossiers se relient par leur adresse WebDAV, sous l'adresse déclarée
(`https://nas.mairie.fr/webdav/Projets/Voirie/`). Les droits sont ceux du serveur : chacun ne voit
que ce que son compte peut lire.

## Ce que Setlines garde

Pour ownCloud, les jetons chiffrés de chaque personne et le nom de son compte ; pour WebDAV, son
identifiant et son mot de passe d'application, chiffrés ensemble. Pour chaque projet, la référence
du dossier relié, son nom et son adresse d'ouverture. Ni contenu, ni liste de fichiers. Seul le
serveur déclaré est appelé.
