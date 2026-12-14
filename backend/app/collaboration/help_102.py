"""Aide de la 1.0.2 : fichiers des projets dans le stockage de l'organisation (Microsoft 365 en
1.0.3)."""

from typing import Any

HELP_102: list[dict[str, Any]] = [
    {
        "id": "stockage",
        "title": "Fichiers du projet dans le stockage de l'organisation",
        "tags": "stockage fichiers documents dossier nextcloud sharepoint onedrive microsoft 365 "
        "relier compte samba partage réseau chemin pièces jointes owncloud webdav google drive",
        "body": "Quand l'organisation garde ses fichiers dans **Nextcloud**, **ownCloud**, un "
        "**serveur WebDAV**, ou, en version Pro, dans **SharePoint et OneDrive** ou **Google "
        "Drive**, l'onglet **Échanges** du projet montre son "
        "dossier : déposez un fichier, créez un sous-dossier, ouvrez un document chez la source. "
        "Setlines agit **à votre nom** : reliez une fois votre compte (**Relier mon compte**, "
        "dans le projet ou dans **Mes sessions** ; pour un serveur WebDAV, avec votre identifiant "
        "et un mot de passe d'application), et vous n'y voyez que ce que la source vous "
        "permet de voir. Rien n'est recopié ; les pièces jointes des tâches "
        "vont dans le sous-dossier « Tâches ». Le responsable du projet crée le dossier ou relie "
        "un dossier existant en collant son lien. Un **partage réseau** se note aussi : son "
        "chemin se copie en un clic. **Délier mon compte**, dans Mes sessions, retire à Setlines "
        "tout accès en votre nom.",
        "link": "#/mes-sessions",
    },
    {
        "id": "stockage-reglage",
        "title": "Choisir où vivent les fichiers des projets",
        "tags": "stockage nextcloud owncloud webdav google drive workspace sharepoint onedrive "
        "microsoft 365 entra oauth client réglage "
        "fichiers dossier racine administration",
        "body": "Réglages, onglet **Stockage**, bloc **Fichiers des projets** : dans"
        " Setlines (par défaut), dans le Nextcloud, l'ownCloud ou le serveur WebDAV de "
        "l'organisation, ou, en version Pro, dans son Microsoft 365 ou son Google Drive. Dans "
        "Nextcloud ou ownCloud, Administration › Sécurité, ajoutez un client OAuth 2.0 "
        "avec l'adresse de retour indiquée, puis reportez son identifiant et "
        "son secret. Pour Microsoft 365, inscrivez dans Entra ID une application dédiée (même "
        "adresse de retour, autorisations déléguées Files.ReadWrite.All, User.Read et "
        "offline_access), puis reportez l'annuaire, l'identifiant et le secret. Pour Google "
        "Drive, créez dans la console Google Cloud un client OAuth interne (même adresse de "
        "retour, API Google Drive), puis reportez le domaine Google Workspace, l'identifiant et "
        "le secret. Un serveur WebDAV ne demande que l'adresse du dossier commun, en https : "
        "chacun y entre son mot de passe d'application. Un "
        "**dossier racine** facultatif reçoit le dossier de chaque nouveau projet. "
        "Les fichiers déjà dans Setlines restent lisibles, et revenir à Setlines n'efface rien.",
        "admin_only": True,
    },
]
