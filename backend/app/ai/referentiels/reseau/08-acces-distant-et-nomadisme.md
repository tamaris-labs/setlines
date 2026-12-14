# Accès distant et nomadisme

## Un point d'entrée très visé
Le télétravail et les déplacements ouvrent le système d'information depuis l'extérieur. Les passerelles
d'accès distant figurent régulièrement parmi les équipements dont les failles sont exploitées. L'ANSSI
consacre un guide au nomadisme numérique, qui traite de l'ouverture aux accès distants, des flux qu'elle
crée et de la maîtrise des postes utilisés.

## Les recommandations qui reviennent
- un poste fourni et géré par l'organisation, au disque chiffré, plutôt qu'un équipement personnel ;
- un tunnel chiffré vers une passerelle de l'organisation, de préférence IPsec, établi automatiquement et
  que l'utilisateur ne peut pas couper ;
- tout le trafic du poste dans le tunnel, plutôt qu'un partage entre tunnel et Internet direct ;
- une authentification multifacteur pour ouvrir l'accès ;
- un point d'entrée distinct pour les administrateurs, séparé de celui des autres utilisateurs.

## La passerelle elle-même
Elle est exposée en permanence : mises à jour appliquées sans attendre, interface d'administration
inaccessible depuis Internet, journaux collectés et surveillés. Les produits évalués ou qualifiés par
l'ANSSI sont à privilégier.

## Les prestataires
Un éditeur ou un mainteneur qui intervient à distance passe par un accès nominatif, ouvert pour la durée de
l'intervention, tracé, puis refermé. Un logiciel de prise de main installé à demeure sur un serveur est un
risque à proscrire.

## Dans un projet
- dimensionner la passerelle pour un jour de télétravail massif, grève ou intempérie ;
- prévoir la distribution des postes, des moyens d'authentification et un support les premiers jours ;
- essayer l'accès depuis une connexion domestique ordinaire avant la généralisation ;
- inscrire la revue des accès des prestataires au calendrier d'exploitation.

Sources : [11], [12]
