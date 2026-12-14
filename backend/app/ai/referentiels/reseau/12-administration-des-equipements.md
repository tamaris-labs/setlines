# Administration sécurisée des équipements réseau

## Le risque
Qui prend la main sur l'administration d'un pare-feu, d'un routeur ou d'un contrôleur de bornes contrôle
tout le réseau. L'ANSSI consacre un guide à l'administration sécurisée des systèmes d'information, qui
s'applique aussi aux équipements réseau.

## Les principes
- un réseau d'administration séparé, ou au moins une zone dédiée, d'où seules les interfaces
  d'administration sont joignables ;
- des postes d'administration dédiés, qui ne servent ni à naviguer sur Internet ni à lire la messagerie ;
- des comptes nominatifs, avec une authentification forte, plutôt qu'un compte commun dont le mot de passe
  circule ;
- des protocoles chiffrés seulement ;
- la traçabilité des connexions et des changements, envoyée vers un serveur de journaux protégé.

## Les comptes par défaut
Un équipement livré avec un compte et un mot de passe d'usine reste une cause d'incident fréquente. Leur
changement fait partie de l'installation, et la recette le vérifie.

## Les prestataires et l'infogérance
Un infogérant administre souvent à distance. Son accès suit les mêmes règles : point d'entrée dédié,
comptes nominatifs, traces consultables par l'organisation. Le contrat précise qui détient les mots de passe
et les configurations en fin de marché.

## Dans un projet
- prévoir la zone d'administration dès la conception de l'architecture, pas après la mise en service ;
- livrer un inventaire des comptes de chaque équipement, avec leur titulaire ;
- garder une copie des configurations hors de l'équipement, et la tenir à jour ;
- définir la procédure d'accès d'urgence si l'annuaire central est indisponible.

Sources : [16]
