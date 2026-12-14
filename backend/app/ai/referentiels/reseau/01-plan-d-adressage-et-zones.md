# Plan d'adressage et zones du réseau

## Partir des usages
Avant de parler matériel, un projet réseau liste ses usages : postes, serveurs, téléphonie, visiteurs,
objets connectés, équipements du bâtiment. Chacun a sa sensibilité, ses flux et son volume. Ce tableau
décide du découpage en zones, et il se relit avec les responsables métier et la sécurité.

## Découper en zones
Une zone regroupe ce qui a le même niveau de confiance. Sur un réseau à plat, un poste compromis atteint
tout le reste. Le découpage limite cette propagation, à condition que les échanges entre zones soient
filtrés : un réseau virtuel seul sépare, il ne contrôle rien.

## Le plan d'adressage
Il est écrit avant le déploiement, avec de la réserve pour la croissance, et il suit le découpage en
zones. Un plan lisible simplifie le filtrage et la supervision. Il se tient à jour : un plan faux coûte
plus cher qu'aucun plan, car on s'y fie.

## Ce qui manque souvent au planning
- l'inventaire de l'existant et des équipements qu'on oublie (imprimantes, badgeuses, caméras) ;
- la matrice des flux, validée par les applications ;
- la coexistence de l'ancien et du nouveau plan pendant la migration ;
- une date de fin pour chaque exception.

Sources : [6], [10]
