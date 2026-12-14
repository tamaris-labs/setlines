# Le plan de retour arrière

## À quoi il sert
Le plan de retour arrière décrit comment revenir à l'état stable précédent si une bascule ou un
changement échoue. Il se rédige avant l'intervention, pas pendant la panne. Sans lui, une équipe
fatiguée improvise sous pression.

## Ce qu'il contient
- Les conditions qui déclenchent le retour : critères de succès non atteints, durée dépassée,
  anomalie bloquante.
- Qui décide du retour, et jusqu'à quelle heure.
- Les étapes de retour, numérotées, avec leur durée.
- Les sauvegardes ou instantanés pris juste avant l'intervention.
- Le traitement des données saisies entre la bascule et le retour.
- Les vérifications qui confirment que l'état antérieur est rétabli.

## Le point de non-retour
Certaines opérations rendent le retour difficile : migration de schéma de base de données,
conversion de données, coupure d'un ancien système. Le plan identifie ce point. Avant lui, on
revient en arrière facilement. Après, on corrige en avant. La décision de franchir ce point est
explicite.

## Garder du temps
La fenêtre d'intervention inclut le temps du retour. Si l'opération dure quatre heures et le
retour deux, la fenêtre fait au moins six heures, plus une marge. Un retour qui ne tient pas
dans la fenêtre prolonge l'interruption du service.

## Tester le retour
Lors de la répétition, on teste aussi le retour arrière. C'est souvent l'étape la moins
préparée. Une restauration d'instantané ou de sauvegarde se chronomètre.

## Après un retour
Un retour arrière n'est pas un échec de l'équipe. C'est le plan qui fonctionne. On analyse la
cause, on corrige, on replanifie. Le projet note le décalage et ses conséquences.

## Signal d'alerte
Un dossier de bascule dont la section « retour arrière » tient en une ligne, ou renvoie à
« restaurer la sauvegarde » sans plus de détail, n'est pas prêt.

Sources : [1], [6]
