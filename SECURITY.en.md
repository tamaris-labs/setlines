# Setlines security

*[Version française](SECURITY.md)*

Setlines comes in two editions built from the same code: the **core**, under the EUPL 1.2
licence, and the **Pro version**. This policy applies to both.

## Reporting a vulnerability

Write to **contact@setlines.fr**, subject "Sécurité" (security). Do not publish the details
elsewhere (issue, forum, social network) before the fix. Please give:

- the version and the edition (application footer, or the kit's `VERSION` and `MANIFESTE`
  files) and the instance concerned (demo, trial, kit installed on your premises);
- what you observed and how to reproduce it;
- what it allows: reading or writing beyond your rights, access from one organisation to
  another, etc.

Use only your own accounts and test data. Do not try to read, change or delete other people's
data, or to degrade the service (denial of service, mass sending).

## What happens next

- Acknowledgement within **5 working days**.
- Assessment and fix schedule within 15 working days; a **critical vulnerability is fixed within
  30 days**, in a version published as soon as it is ready.
- Security fixes are published **on the same day for the core and the Pro version**: a fix in
  public sources would reveal the flaw to the others.
- Kit holders are told which version fixes it, and what to do.
- A **public advisory** is published after the fix, in agreement with you; your name is given if
  you wish.
- An actively exploited vulnerability is reported to the authorities within the deadlines of the
  European Cyber Resilience Act (reporting obligation in force since 11 September 2026).

## Supported versions

- **Core**: the latest published version receives the fixes. Update your kit before reporting
  ([`docs/installation.en.md`](docs/installation.en.md), "Updating").
- **Pro version**: at least **five years of security fixes**, on the latest version; moving to
  the latest version is free during that period. The end date is announced at purchase and
  written in the licence ("security updates until...", Settings › Features, "Pro version" card);
  notice is given as it approaches.

## Checking a kit

Every kit, core or Pro, is signed by the publisher (Ed25519, same key): see the kit's
`LISEZMOI.md`, "Vérifier le kit" (checking the kit). Do not install a kit whose signature does
not verify, and report it. A Pro version licence is also signed and checked on site, with no
Internet connection: a modified file is refused.
