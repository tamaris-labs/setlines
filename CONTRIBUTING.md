# Contribuer à Setlines

*[English version](CONTRIBUTING.en.md)*

Merci de votre intérêt. Setlines est un logiciel libre (EUPL 1.2), conçu d'abord pour les
collectivités. Les échanges se font en français ; une issue en anglais reçoit une réponse.

## Signaler, proposer

- **Une anomalie ou une idée** : une issue, avec le modèle qui convient. Depuis l'application,
  **Envoyer un retour** joint la page et le navigateur, rien de plus.
- **Une faille de sécurité** : jamais dans une issue. Écrivez à contact@setlines.fr
  ([`SECURITY.md`](SECURITY.md)).
- **Une évolution importante** (modèle de données, écran principal) : ouvrez d'abord une issue
  pour en discuter, avant d'écrire le code.

## Règles du code

- Interface, messages et documentation en français ; code, API et base de données en anglais.
- **Droits, sans exception** : toute lecture ou écriture passe par le contexte de droits
  (`backend/app/core/auth.py`, `backend/app/core/access.py`). Un projet invisible est
  « introuvable », montants et risques sont retirés selon le rôle. L'assistant n'a aucun accès
  propre : il agit avec l'identité de la personne, par les mêmes fonctions que l'API.
- Toute nouvelle route, ou tout nouvel outil d'assistant, a son test par profil
  (`backend/tests/test_rights.py`).
- Chaque table d'organisation porte `tenant_id` et sa migration la protège
  (`rls.protect(op, "<table>")`, vérifié par `backend/tests/test_rls.py` sur PostgreSQL).
- Données personnelles : l'export et l'effacement (`backend/app/core/privacy.py`) parcourent
  toutes les tables ; une colonne secrète se nomme `…_enc` (chiffrée) ou `…_hash`.
- Toute évolution du modèle passe par une migration Alembic, relue.
- Interface : composants de `frontend/src/components/ui/`, couleurs et tailles tirées des jetons
  de style (`frontend/src/styles/tokens.css`) seulement.
- Le socle n'importe jamais la version Pro : elle se branche par `backend/app/core/extensions.py`
  et `frontend/src/lib/extensions.ts`, et le socle fonctionne sans elle.

## Renommer le produit

« Setlines » est un nom d'usage : pour le changer, modifier la constante (`backend/app/core/produit.py`,
`frontend/src/lib/produit.ts`), puis remplacer le mot dans les textes, liste donnée par les tests `test_produit`.

## Vérifier avant la demande de fusion

```bash
cd backend && ruff check . && ruff format --check . && python scripts/types.py && pytest -q
cd frontend && npm run lint && npm test && npm run build
```

La CI du dépôt joue les mêmes contrôles.

## Contrat de contribution

Les contributions sont acceptées selon le contrat de licence de contributeur
([`CLA.md`](CLA.md)) : vous gardez vos droits d'auteur et accordez à l'éditeur une licence qui lui
permet de proposer aussi Setlines sous licence commerciale ; toute version qui contient votre
contribution reste disponible sous l'EUPL. La demande de fusion porte une case à cocher pour
l'accepter.
