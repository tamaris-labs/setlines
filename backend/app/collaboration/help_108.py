"""Aide de la 1.0.8 : partage réseau Windows ouvert au nom de chaque personne."""

from typing import Any

HELP_108: list[dict[str, Any]] = [
    {
        "id": "partage-reseau",
        "title": "Ouvrir le partage réseau du projet",
        "tags": "partage réseau samba windows dossier serveur de fichiers kerberos chemin "
        "télécharger déposer droits",
        "body": "Quand l'organisation l'a activé, le **partage réseau** relié au projet s'ouvre "
        "dans l'onglet **Échanges** : parcourez ses dossiers, téléchargez un fichier, déposez-en "
        "un. Setlines l'ouvre **avec vos droits Windows** : vous n'y voyez que ce que Windows "
        "vous permet de voir, et un fichier existant n'est jamais remplacé. Il faut ouvrir "
        "Setlines depuis un **poste du domaine** : c'est votre session Windows qui présente votre "
        "identité. Se connecter à Setlines par ADFS ou par la connexion unique de l'organisation "
        "ne suffit pas. Hors du domaine (télétravail sans VPN, téléphone), ou si votre compte ne "
        "permet pas la délégation, le chemin reste à copier en un clic.",
    },
    {
        "id": "partage-reseau-reglage",
        "title": "Partage réseau au nom de chaque personne",
        "tags": "partage réseau samba windows active directory kerberos délégation keytab "
        "setspn ktpass nom windows réglage administration",
        "body": "Réglages, onglet **Stockage**, bloc **Partage réseau au nom de chaque "
        "personne**. Le serveur doit d'abord être réglé par votre service informatique : un "
        "compte de service sans aucun droit sur les partages, une délégation **« Kerberos "
        "uniquement »** vers les seuls serveurs de fichiers déclarés, sa table de clés, et les "
        "navigateurs qui comptent Setlines parmi les sites de l'intranet (guide d'installation). "
        "Chaque membre est reconnu par son **nom Windows** : saisi dans Équipe et droits (menu de "
        "la personne, « Nom Windows… »), repris de la connexion unique quand son UPN est dans le "
        "domaine, ou son adresse si c'est son nom Windows. Une connexion par ADFS ou OpenID "
        "Connect ne fournit pas le ticket Windows : seul un poste du domaine le présente. "
        "Invités et prestataires n'y ont jamais accès.",
        "admin_only": True,
    },
]
