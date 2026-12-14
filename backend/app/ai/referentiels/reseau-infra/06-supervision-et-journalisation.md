# Supervision et journalisation

## Deux besoins différents
- **Supervision** : savoir si un service fonctionne et s'il va cesser de fonctionner
  (disponibilité, saturation, température, expiration de certificat).
- **Journalisation** : garder la trace de ce qui s'est passé, pour comprendre un incident ou
  détecter une attaque.
Les deux sont prévus dans tout projet, avant la mise en production.

## Superviser utilement
- Superviser le service vu de l'utilisateur, pas seulement le serveur.
- Fixer des seuils d'alerte avant la panne : disque à 80 %, certificat à 30 jours de son
  expiration (valeurs d'exemple).
- Désigner qui reçoit l'alerte, aux heures ouvrées et hors heures ouvrées.
- Éviter l'excès d'alertes : une alerte ignorée est pire qu'une alerte absente.

## Journaliser
Repères issus des recommandations d'hygiène de l'ANSSI :
- synchroniser l'heure de toutes les machines sur une même source ;
- centraliser les journaux hors des machines surveillées ;
- définir qui les analyse et à quelle fréquence ;
- surveiller en priorité les accès aux comptes à privilèges et aux ressources sensibles.

## Les événements à traiter vite
L'ANSSI cite des événements qui méritent un traitement rapide : connexions hors des horaires
habituels, transferts massifs vers l'extérieur, tentatives répétées d'authentification,
utilisation de comptes inactifs. Leur détection est un objectif concret pour la supervision de
sécurité.

## Conservation
La durée de conservation des journaux concilie deux exigences : remonter assez loin pour
analyser une intrusion découverte tard, et respecter les règles de protection des données
personnelles. Durée à fixer avec le délégué à la protection des données (à vérifier selon les
textes applicables).

## Dans le portefeuille
Un projet est « prêt pour l'exploitation » seulement si sa supervision et sa journalisation
sont en place et testées. C'est un critère de fin de projet, pas une tâche facultative.

Sources : [2], [7]
