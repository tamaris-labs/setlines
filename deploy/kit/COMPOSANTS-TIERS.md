# Composants tiers inclus dans Setlines

Setlines inclut des composants libres, chacun sous sa propre licence, inchangés :

- Serveur (Python) : FastAPI, Starlette, Pydantic (MIT), SQLAlchemy, Alembic (MIT),
  Uvicorn, httpx, pypdf (BSD-3-Clause), psycopg (LGPL-3.0, utilisé comme bibliothèque, non
  modifié), cryptography (Apache-2.0 ou BSD-3-Clause), python-multipart (Apache-2.0),
  openpyxl, python-docx, PyJWT (MIT), tzdata (Apache-2.0), segno (BSD-3-Clause).
- Interface (JavaScript) : React, TanStack Query, Radix UI, Tailwind CSS et une centaine de
  modules sous licences MIT, ISC, 0BSD, Apache-2.0 ; DOMPurify (MPL-2.0 ou Apache-2.0) ;
  JSZip (MIT ou GPL-3.0, retenue : MIT) ; pako (MIT et Zlib).
- Polices : Inter, Inter Tight, JetBrains Mono, Newsreader, sous licence SIL Open Font
  License 1.1, distribuées par Fontsource.
- Exploitation : PostgreSQL (licence PostgreSQL), nginx (BSD-2-Clause), Caddy (Apache-2.0).
- Antivirus facultatif (profil « antivirus », non inclus dans le kit, téléchargé à l'activation) :
  ClamAV (GPL-2.0), image officielle `clamav/clamav`, exécutée comme service séparé.

Le texte de chaque licence est fourni par chaque composant ; les images Docker de PostgreSQL et
de Caddy sont les images officielles, inchangées.

Le code source de psycopg (LGPL-3.0) est disponible sur https://github.com/psycopg/psycopg et
sur PyPI ; le titulaire des droits de Setlines le fournit aussi sur simple demande, pendant au
moins trois ans après la remise du kit.

Service tiers actif par défaut : le fond de la carte des sites, que le navigateur de chaque
personne charge auprès du Plan IGN (Géoplateforme de l'Institut national de l'information
géographique et forestière, service public). Il reçoit l'adresse IP du poste et la zone de la
carte affichée, aucune donnée saisie ; il se remplace ou se retire (`SETLINE_MAP_TILES`, guide
d'installation).
