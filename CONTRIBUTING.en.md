# Contributing to Setlines

*[Version française](CONTRIBUTING.md)*

Thank you for your interest. Setlines is free software (EUPL 1.2), designed first for local
authorities. Discussions take place in French; an issue written in English gets an answer.

## Report, propose

- **A bug or an idea**: an issue, with the matching template. From the application, **Send
  feedback** attaches the page and the browser, nothing more.
- **A security vulnerability**: never in an issue. Write to contact@setlines.fr
  ([`SECURITY.en.md`](SECURITY.en.md)).
- **A significant change** (data model, main screen): open an issue first to discuss it, before
  writing the code.

## Code rules

- Interface, messages and documentation in French (with the English interface strings kept up
  to date); code, API and database in English.
- **Rights, with no exception**: every read or write goes through the rights context
  (`backend/app/core/auth.py`, `backend/app/core/access.py`). A project you cannot see is "not
  found"; amounts and risks are removed according to the role. The assistant has no access of
  its own: it acts with the identity of the person, through the same functions as the API.
- Every new route, or new assistant tool, has its test by profile
  (`backend/tests/test_rights.py`).
- Every organisation table carries `tenant_id` and its migration protects it
  (`rls.protect(op, "<table>")`, checked by `backend/tests/test_rls.py` on PostgreSQL).
- Personal data: export and erasure (`backend/app/core/privacy.py`) go through every table; a
  secret column is named `..._enc` (encrypted) or `..._hash`.
- Every change to the data model goes through an Alembic migration, reviewed.
- Interface: components from `frontend/src/components/ui/`, colours and sizes taken from the
  style tokens (`frontend/src/styles/tokens.css`) only.
- The core never imports the Pro version: it plugs in through `backend/app/core/extensions.py`
  and `frontend/src/lib/extensions.ts`, and the core works without it.

## Renaming the product

"Setlines" is a working name: to change it, edit the constant (`backend/app/core/produit.py`,
`frontend/src/lib/produit.ts`), then replace the word in the texts, as listed by the
`test_produit` tests.

## Check before the pull request

```bash
cd backend && ruff check . && ruff format --check . && python scripts/types.py && pytest -q
cd frontend && npm run lint && npm test && npm run build
```

The repository's CI runs the same checks.

## Contributor agreement

Contributions are accepted under the contributor licence agreement ([`CLA.md`](CLA.md), in
French): you keep your copyright and grant the publisher a licence that allows it to also offer
Setlines under a commercial licence; any version that contains your contribution remains
available under the EUPL. The pull request has a checkbox to accept it.
