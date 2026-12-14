# Supervision du réseau

## Deux métiers voisins
La supervision d'exploitation vérifie que le réseau fonctionne : disponibilité des liens, charge, erreurs,
température des équipements. La supervision de sécurité cherche les signes d'attaque. Elles partagent des
sources, mais pas les mêmes règles ni les mêmes destinataires. L'ANSSI publie une collection sur la seconde
et des recommandations sur la journalisation.

## Ce qu'on surveille d'abord
- les liens opérateurs et les liens entre sites, avec un seuil d'alerte sur la saturation ;
- les équipements de cœur, les pare-feu et les contrôleurs de bornes ;
- les services dont tout dépend : résolution de noms, distribution d'adresses, authentification ;
- l'état des alimentations secourues des locaux techniques.

## Des alertes utiles
Trop d'alertes tuent l'alerte : chacune doit appeler une action et avoir un destinataire. Les seuils se
règlent pendant les premières semaines. Un tableau de disponibilité par site, partagé avec les métiers,
objective les débats sur la qualité du service.

## La collecte
Les équipements envoient leurs journaux et leurs mesures vers des serveurs centraux, horodatés par une
source de temps commune. Les protocoles de supervision anciens et non chiffrés sont à remplacer, ou
cantonnés à la zone d'administration.

## Dans un projet
- raccorder chaque nouvel équipement à la supervision avant sa mise en service, comme critère de recette ;
- définir qui reçoit les alertes la nuit et le week-end, et ce qu'il peut faire ;
- garder un historique de charge suffisant pour dimensionner le prochain renouvellement ;
- prévoir les licences de l'outil de supervision dans le coût complet du projet.

Sources : [17], [18]
