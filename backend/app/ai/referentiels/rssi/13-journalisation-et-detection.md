# Journalisation et détection des attaques

## À quoi servent les journaux
Sans traces, on ne sait ni détecter une intrusion, ni en mesurer l'étendue, ni prouver ce qui s'est passé.
L'ANSSI publie des recommandations pour l'architecture d'un système de journalisation (2022) et une
collection sur la supervision de sécurité.

## Quoi collecter en premier
- les authentifications, surtout celles des comptes d'administration ;
- les équipements de bordure : pare-feu, passerelle de messagerie, accès distant ;
- l'annuaire et les serveurs critiques ;
- les services exposés sur Internet.

Les horloges sont synchronisées, sinon les événements ne se recoupent pas. Les journaux sont centralisés,
protégés contre la modification, et conservés selon une durée définie avec le DPO, car ils contiennent des
données personnelles.

## De la collecte à la détection
Collecter ne suffit pas : il faut des règles de détection, quelqu'un pour regarder les alertes et une
procédure pour y répondre. Pour une petite structure, un service de supervision externalisé est souvent plus
réaliste qu'une équipe interne. Le guide de pilotage de l'ANSSI conseille de partir des scénarios de menace à
détecter, et non de tout collecter.

## Dans un projet
- exiger au marché des journaux exportables, horodatés et documentés ;
- raccorder la nouvelle application à la collecte centrale avant la mise en service ;
- dimensionner le stockage et la durée de conservation ;
- définir qui reçoit les alertes en dehors des heures de bureau.

## Signal d'alerte
Des journaux qui existent mais que personne ne consulte, ou qui sont écrasés au bout de quelques jours.

Sources : [22], [23]
