# Identités, accès et authentification multifacteur

## Pourquoi c'est central
Un compte volé donne à l'attaquant les droits de son titulaire, sans bruit. Les comptes d'administration
sont la cible principale. L'ANSSI consacre un guide à l'authentification multifacteur et aux mots de passe,
et un autre à l'administration sécurisée.

## L'authentification
- l'authentification multifacteur en priorité sur les accès distants, la messagerie en ligne et les comptes
  d'administration ;
- des facteurs de possession (clé physique, application) plutôt que le seul code reçu par SMS ;
- des phrases de passe longues, sans longueur maximale imposée, et un coffre-fort de mots de passe ;
- un renouvellement immédiat des secrets en cas de compromission suspectée.

## Le cycle de vie des comptes
L'arrivée, la mobilité et le départ d'une personne déclenchent l'ouverture, la modification et la
fermeture de ses accès. Les ressources humaines informent la DSI de chaque mouvement, prestataires compris.
Une revue périodique des droits, avec les responsables métier, retire ce qui ne sert plus.

## L'administration
Des comptes d'administration distincts des comptes de bureautique, utilisés depuis des postes dédiés, avec
des droits limités au périmètre de chacun. Aucun compte partagé : chaque action doit pouvoir être attribuée.

## Dans un projet
- raccorder la nouvelle application à l'annuaire central plutôt que de créer une base de comptes de plus ;
- exiger au marché la prise en charge de l'authentification multifacteur et de la fédération d'identité ;
- définir les profils de droits avec le métier avant la recette ;
- prévoir la reprise et le nettoyage des comptes existants.

Sources : [15], [16]
