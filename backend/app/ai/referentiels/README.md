# Référentiels des experts

Livrés avec Setlines, absents de l'interface, non modifiables par l'organisation. L'assistant n'en reçoit jamais le tout : seulement
les passages trouvés pour la question (`app/ai/knowledge.py`).

## Règles

- **Des synthèses, jamais des copies.** ITIL, le PMBOK, les normes ISO et les livres sont
  protégés, et ces fichiers partent chez les clients dans le kit. On reformule entièrement, on
  cite la source ; aucune citation de plus de quelques mots.
- **Sources ouvertes d'abord** : ANSSI, DINUM, CNIL, Cour des comptes, Légifrance, CNIL,
  economie.gouv.fr (commande publique), service-public.fr, cybermalveillance.gouv.fr, ENISA.
- **Repères généraux, jamais des faits sur une organisation.** Aucune donnée de Setlines ici.
- **Chiffres datés** : un seuil, un délai ou un texte en vigueur porte sa date de vérification.
- **Relecture par le propriétaire avant usage** chez un client (ligne « Relu » de `sources.md`).

## Format

- Un dossier par expert, au nom de sa clé : `dsi`, `reseau-infra` (l'expert Infrastructure), `rssi`…
- Une fiche par sujet : `NN-sujet.md` (`01-portefeuille.md`), 150 à 400 mots.
- Première ligne : `# Titre de la fiche`. Puis des sections `## …` courtes : chaque section est
  un passage autonome, compréhensible seul (c'est l'unité renvoyée à l'assistant).
- Dernière ligne : `Sources : [1], [3]`, renvoyant à `sources.md`.
- `sources.md` : `# Sources`, la date de fraîcheur (`Fraîcheur : AAAA-MM`), la ligne
  `Relu : non` (ou la date de relecture), puis une liste numérotée `[n] Auteur, titre, adresse,
  consulté le AAAA-MM-JJ`.

`tests/test_referentiels.py` vérifie ce format.
