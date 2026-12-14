# Interconnexion des sites distants

## Le besoin
Mairie annexe, médiathèque, école, centre technique, agence : chaque site distant a besoin d'atteindre les
applications centrales ou hébergées. Le choix se fait entre des liens opérateurs privés et des tunnels
chiffrés sur Internet, ou un mélange des deux selon l'importance du site.

## Protéger les flux
Sur un lien qui traverse Internet, les échanges entre sites passent par un tunnel chiffré. L'ANSSI publie une
note sur IPsec, qui recommande des produits évalués, des algorithmes robustes et une gestion rigoureuse des
clés et certificats. Un lien privé d'opérateur n'est pas chiffré pour autant : la question se pose aussi.

## Les choix d'architecture
- en étoile vers le site central, simple à filtrer, mais dépendant de ce site ;
- avec une sortie Internet locale, plus rapide pour les services en ligne, mais chaque site devient un point
  d'entrée à protéger ;
- avec une gestion centralisée des équipements de site, qui facilite les changements mais concentre le risque
  sur la console d'administration.

## Le dimensionnement
Il part des usages : applications hébergées, visioconférence, sauvegardes, caméras. Les pointes comptent plus
que la moyenne. Un petit site avec un seul lien a besoin d'un mode dégradé connu, par exemple une connexion
mobile de secours.

## Dans un projet
- classer les sites par criticité, et en déduire le niveau de garantie de chacun ;
- lister les sites dont les liens arrivent à échéance pour regrouper les commandes ;
- prévoir la bascule site par site, en heures creuses, avec un retour arrière ;
- tenir à jour le plan des liens, de leurs numéros de contrat et des contacts de l'opérateur.

Sources : [6], [12]
