# Filtrage et pare-feu

## Le principe
La note de l'ANSSI repose sur un principe simple : ce qui n'est pas explicitement autorisé est interdit.
Chaque règle dit sa source, sa destination, son service et sa raison d'être.

## Une politique lisible
Un modèle ordonné facilite la relecture : protéger d'abord le pare-feu lui-même, puis les flux autorisés,
et finir par un refus général journalisé. Une règle sans porteur ni justification finit par ne plus être
supprimée par personne.

## Nettoyer ce qui a dérivé
Une politique dont on ne comprend plus le contenu est un risque en soi. L'ANSSI consacre une note à son
assainissement. Les signes : règles en double, règles jamais utilisées, autorisations trop larges,
exceptions sans date de fin.

## Dans un projet
- le nouveau service apporte sa matrice de flux, au lieu d'une demande d'ouverture de dernière minute ;
- les demandes d'ouverture ont un délai, à prévoir au planning ;
- la recette vérifie aussi ce qui doit rester fermé ;
- le remplacement d'un pare-feu est une bascule, avec son plan de retour arrière.

Sources : [1], [2]
