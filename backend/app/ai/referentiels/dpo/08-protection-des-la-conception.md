# Protection des données dès la conception

## Le principe
Le RGPD demande d'intégrer la protection des données dans la conception d'un service et de choisir des
réglages protecteurs par défaut. La CNIL publie un guide destiné aux équipes de développement, qui traduit
ce principe en choix concrets d'architecture et de fonctionnalités.

## La minimisation
Ne collecter que ce qui sert à la finalité. Si l'année de naissance suffit, le formulaire ne permet pas de
saisir le jour et le mois. Chaque champ se justifie ; un champ « au cas où » est une charge et un risque.
Les zones de commentaire libre sont encadrées, car on y retrouve des informations sensibles.

## Pseudonymiser et anonymiser
Pseudonymiser remplace l'identité par un code, mais la personne reste identifiable pour qui détient la
clé : les données restent personnelles. Anonymiser rend toute réidentification impossible, ce qui est
exigeant, surtout avec des données détaillées ou croisées. Pour des statistiques ou des essais, l'une ou
l'autre réduit fortement le risque.

## Les données de test
La CNIL recommande d'éviter les données réelles en développement et en recette, et de privilégier des jeux
fictifs. Une copie de la base de production dans un environnement d'essai moins protégé est une source
classique de fuite.

## Dans un projet
- relire chaque écran de saisie avec le DPO avant le développement ;
- prévoir dès la conception l'extraction, la correction et la suppression des données d'une personne ;
- choisir les réglages par défaut les plus protecteurs, partage et visibilité compris ;
- exiger au marché un environnement de recette alimenté par des données fictives ou pseudonymisées.

Sources : [9], [10], [11]
