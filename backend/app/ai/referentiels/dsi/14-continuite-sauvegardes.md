# Continuité, reprise d'activité et sauvegardes

## Continuité et reprise : deux plans distincts

Le plan de continuité d'activité dit comment les services essentiels continuent pendant une crise, y compris en mode dégradé, sans informatique. Le plan de reprise informatique dit comment et en combien de temps les systèmes reviennent. Le premier appartient à la direction et aux métiers. Le second appartient au DSI. Les deux se construisent ensemble.

## Fixer les objectifs avec les métiers

Pour chaque service essentiel, deux chiffres. La durée maximale d'interruption acceptable (RTO). La perte de données maximale acceptable (RPO). En collectivité, l'état civil, la paie, l'action sociale, les services techniques d'astreinte et la communication de crise reviennent souvent en tête. Ces objectifs dimensionnent les sauvegardes et le budget.

## Les fondamentaux de la sauvegarde selon l'ANSSI

L'ANSSI a publié en 2023 un guide sur les fondamentaux de la sauvegarde. Idées principales : la règle 3-2-1 (trois copies, deux supports différents, une copie hors ligne) ; une copie hors ligne ou non modifiable, car les attaquants visent les sauvegardes en premier ; des sauvegardes isolées du domaine d'administration courant ; des restaurations testées régulièrement selon une procédure écrite.

## Tester, sinon rien

Une sauvegarde jamais restaurée n'est pas une sauvegarde. Planifier au moins une restauration complète d'une application critique par an, et des restaurations partielles plus souvent. Mesurer le temps réel de restauration et le comparer à l'objectif. Présenter l'écart en comité.

## Se préparer à la crise cyber

L'ANSSI propose des guides pour anticiper et gérer une crise d'origine cyber, y compris sa communication. Préparer : annuaire de crise hors système d'information, procédures papier, contacts du CSIRT régional et de l'ANSSI, contrat d'assistance, modèles de messages aux agents, aux usagers et aux élus. Un exercice annuel, même sur table, révèle l'essentiel des manques.

Sources : [4], [5]
