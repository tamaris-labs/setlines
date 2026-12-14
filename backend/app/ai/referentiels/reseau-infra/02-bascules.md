# Préparer et conduire une bascule

## Ce qu'est une bascule
Une bascule fait passer un service d'un état à un autre : ancien serveur vers nouveau,
ancienne application vers nouvelle, site principal vers site de secours. C'est le moment le plus
risqué d'un projet d'infrastructure. Elle se prépare comme une opération à part entière.

## Le dossier de bascule
- Périmètre exact : services, utilisateurs, sites touchés.
- Date, heure, durée d'interruption prévue et annoncée.
- Étapes numérotées, avec leur responsable et leur durée estimée.
- Critères de succès vérifiables à chaque étape.
- Point de non-retour : l'étape après laquelle revenir en arrière coûte plus cher que corriger.
- Plan de retour arrière complet (voir la fiche dédiée).
- Liste des contacts : équipe, prestataires, référents métier, astreinte.

## Choisir le moment
On évite les périodes à forte activité : paie, clôture budgétaire, élections, inscriptions
scolaires. Une bascule de fin de semaine laisse du temps pour corriger, mais exige une équipe
disponible et un prestataire joignable.

## Répéter
Une répétition sur un environnement de test mesure les durées réelles. Elle révèle les étapes
oubliées. La migration de données, en particulier, se teste avec un volume réaliste.

## Pendant la bascule
Une personne coordonne et tient une main courante horodatée. Chaque étape est validée avant la
suivante. Toute déviation du plan est décidée par le coordinateur, pas improvisée.

## Après la bascule
- Vérification par des utilisateurs métier, sur des cas réels.
- Surveillance renforcée pendant quelques jours.
- Ancien système conservé en lecture le temps prévu, puis décommissionné proprement.
- Retour d'expérience court, consigné dans le projet.

## Communication
Les utilisateurs sont prévenus à l'avance, puis informés de la fin ou du report. Un message
clair évite une avalanche d'appels au support.

Sources : [6]
