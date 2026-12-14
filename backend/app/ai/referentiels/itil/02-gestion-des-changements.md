# Maîtriser les changements

## Pourquoi
Une grande part des incidents en production suit une modification : mise à jour, nouvelle
règle de pare-feu, changement de configuration. Maîtriser les changements, c'est réduire ces
incidents sans bloquer l'évolution du système.

## Trois types de changements
Les pratiques de type ITIL distinguent en général :
- **Standard** : courant, à faible risque, déjà décrit. Il est pré-autorisé. Exemple : créer un
  compte, appliquer un correctif mensuel selon la procédure habituelle.
- **Normal** : il demande une évaluation et une autorisation au cas par cas.
- **Urgent** : il corrige un incident grave ou une faille. Il suit un circuit court, mais il est
  tracé et revu après coup.

## La demande de changement
Une demande utile répond à quelques questions :
- quoi, pourquoi, quand, par qui ?
- quels services et quels utilisateurs sont touchés ?
- quel risque, et quelle interruption ?
- comment on vérifie le succès ?
- comment on revient en arrière ?

## Évaluer le risque
Le niveau d'examen dépend du risque, pas de la taille technique. Un petit changement sur un
composant central (annuaire, cœur de réseau) mérite plus d'attention qu'un gros changement sur
un service isolé.

## Le planning des changements
Un calendrier partagé montre les changements prévus. Il évite deux interventions simultanées
sur des composants liés. Il signale les périodes de gel : paie, élections, clôture.

## Revoir après coup
Un changement qui a provoqué un incident fait l'objet d'une revue courte : qu'est-ce qui a
manqué dans l'évaluation ? Le résultat améliore la procédure ou la liste des changements
standard.

## Ne pas tout bloquer
Un processus trop lourd pousse à le contourner. Le but est d'élargir peu à peu la liste des
changements standard, pour réserver l'examen aux cas à risque.

Sources : [1], [2]
