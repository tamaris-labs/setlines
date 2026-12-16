# Textes publiés aux organisations

Lot SB de la rc.21.1 (#172, décision D2) : la feuille de route et le journal de sécurité que
l'Aide montre à toutes les organisations viennent d'ici, et non plus d'une saisie dans la console.
Ces fichiers sont livrés avec l'image du serveur : chaque publication les met donc à jour, sur la
démo, sur l'essai et dans le kit d'installation.

- `feuille-de-route.md` (et `.en.md`) : une ligne par élément ; État vaut `En cours`, `Prévu`
  ou `Livré` (`In progress`, `Planned`, `Released` en anglais). Les lignes `En cours` et `Prévu`
  d'abord, puis les lignes `Livré` de la plus récente à la plus ancienne : une version publiée
  s'insère en tête des lignes `Livré` (test : `tests/test_published.py`).
- `securite.md` (et `.en.md`) : une ligne par mesure ; Nature vaut `Sécurité`, `Conformité` ou
  `Mise à jour`. Date au format AAAA-MM-JJ, ou `—`. Aucun détail exploitable par un attaquant.

Ce sont des textes publics : rien d'interne (pas d'issue, pas de nom, pas de chemin du serveur).
Chaque version qui change une ligne la met à jour avec ses notes de version.
