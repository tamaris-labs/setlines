# Installing Setlines on your organisation's server

*[Version française](installation.md)*

This guide is for the person or team installing Setlines on the organisation's infrastructure
(the IT department, the IT service or the contractor). Allow about one
hour, backup included. To get to grips with the tool once installed, see
[`demarrage.en.md`](demarrage.en.md).

## 1. What you need

| | Minimum (up to about 1,000 registered users) | Recommended (more than 1,000 registered users) |
|---|---|---|
| Server | 64-bit Linux (Debian 12, Ubuntu 24.04 or 26.04) | same |
| CPU, memory | 2 vCPU, 4 GB | 4 vCPU, 8 GB |
| Disk | 20 GB, plus the uploaded documents | 50 GB |
| Software | Docker Engine 24 or later, with Docker Compose v2; OpenSSL 3; `unzip` (missing from a base Ubuntu: `sudo apt install unzip`) | same |

Preparing the machine (Docker rights, ports, name, time), and the sheet to hand to a contractor:
[`preparer-serveur.md`](preparer-serveur.md).

### Sizing by number of people

Measurements from 1.0.5 (the vendor's performance and architecture audit),
on 2, 4 and 6 cores, scaled to a virtual server twice as slow per core as the measuring machine,
and compared with the measurement on a 0.1.16 VPS (4 vCPU: 150 active people under
0.5 s). An **active** person works in the tool: a screen or an entry every 20 to 40
seconds. A **very active** person goes on without a pause, every 3 to 10 seconds, as in
a committee when everyone opens the same screen. In general, 10 to 20% of registered users are active at the same
time.

| People active at the same time | or very active | Registered users, order of magnitude | Server | Tuning |
|---|---|---|---|---|
| up to 100 | 50 | 500 to 1,000 | 2 vCPU, 4 GB | none |
| up to 200 (150 measured on a VPS in 0.1.16) | 75 | 1,000 to 2,000 | 4 vCPU, 8 GB | none |
| up to 300 | 100 | 1,500 to 3,000 | 6 vCPU, 8 to 12 GB | none |
| up to 400 (projection, not measured) | 130 | 2,000 to 4,000 | 8 vCPU, 16 GB | none |

These are orders of magnitude: the 4 vCPU row is measured on a VPS, the 2 and 6 vCPU rows
on the measuring machine, the 8 vCPU row is a projection. On the measuring machine, there was no error up to 600 active people on 6 cores; what slows down
first is everyone arriving within the same minute, after which the response time comes back under 0.3 s.

- **API processes**: chosen at startup (`SETLINE_WORKERS=auto`), one per core left to the
  container (8 at most), bounded by memory (250 MB each, half left for the rest). The
  100 PostgreSQL connections are shared between them (`SETLINE_DB_POOL_SIZE=auto`: 16 requests at
  a time per process up to 4 processes, 10 at 6, 6 at 8). At startup, the API log writes
  the number chosen and what bounded it (memory, ceiling, or a pool set in `.env`). A
  number written in `.env` takes precedence; with `SETLINE_DB_POOL_SIZE` set, it then bounds the processes (16:
  4 at most).
- **Database cache** (`SETLINE_PG_SHARED_BUFFERS`, 128 MB by default): a quarter of the memory
  left to the database, as soon as the database exceeds a few hundred MB; pointless before.
- **Portfolio size**: the portfolio views re-read all the tasks of the
  organisation. In 0.1.15, with 1,300 more tasks, 150 active people went from 0.45 s to
  1.3 s at p95, without errors. 0.1.16 lightens them (50 very active people on 2,600 tasks: p95
  0.49 s, p99 1.7 s instead of 4.1 s).
- **Several instances on the same server**: add up their active people.
- **Monitoring**: `docker compose logs --no-log-prefix --since 1h web | python3 perfs.py` gives the
  median, the p95, the Apdex (satisfaction from 0 to 1; 0.94 and above: excellent; 0.85: good) and the
  slowest screens.

You also need:

- **a name** for the application, for example `setline.ma-commune.fr`, resolved by your DNS
  (internal or public). For a trial, the server's IP address is enough;
- **an HTTPS certificate**: Setlines is served over HTTPS everywhere, even in trial (step 4). Three
  sources: Let's Encrypt (public name reachable from the Internet), your
  organisation's certificate, or an internal certificate created by the server;
- **an SMTP account** to send the sign-in links. Without it, the API refuses to start,
  unless you explicitly choose `SETLINE_LINKS_IN_LOG=true` (evaluation, refused in production): the links
  are then written to the log, and anyone who reads that log can sign in in place of
  the people;
- **a backup location** outside the server (network share, VM backup).

Setlines calls no external service, except those you decide to enable:

- the AI assistant, if you configure one;
- the Teams or Slack channels, if you declare any;
- sending feedback to GitHub, if you provide a token.

## 2. Getting Setlines

**With the installation kit** (usual case): the kit is the file `setline-kit-VERSION.zip`
("setline", no s), which contains ready-to-use images. Download it from the release page of the
repository ("Download the kit" button on setlines.fr), or get it from the publisher. **Do not take
the "Source code" archives** of that page: they hold the sources without the images, and their
`deploy/kit/installer.sh` refuses to install ("SHA256SUMS absent").

From the server, if it has Internet access (replace `VERSION`, for example `1.1.9`):

```bash
wget https://github.com/tamaris-labs/setlines/releases/download/vVERSION/setline-kit-VERSION.zip \
     https://github.com/tamaris-labs/setlines/releases/download/vVERSION/setline-kit-VERSION.zip.sha256
sha256sum -c setline-kit-VERSION.zip.sha256    # must answer "OK"
```

Otherwise, download these two files on a workstation and copy them to the server (`scp`, USB key):
the server does not need Internet access. Then:

```bash
unzip setline-kit-VERSION.zip && cd setline-kit-VERSION
sudo sh installer.sh
```

Without `unzip` on the server: `sudo apt install unzip`, or
`python3 -m zipfile -e setline-kit-VERSION.zip .` which does the same.

The **guided installation** checks the kit's signature and integrity, copies it to
`/srv/setline-kit`, loads the images, then asks its questions (the example is shown before each
entry): trial or production, the address, the HTTPS certificate, the administrator and the organisation,
the email. It writes `.env` with the generated secrets, starts Setlines, checks that the
certificate is served under the right name, and gives the address to open. Steps 3 and 4 below
detail what it sets; there is nothing to do by hand.

Messages at the start of the installation, and their real cause:

| Message | Cause, remedy |
|---|---|
| « Docker refuse l'accès à l'utilisateur … » (Docker denies access to the user …) | The user is not in the `docker` group: `sudo sh installer.sh` |
| « Docker Compose v2 est requis » (Docker Compose v2 is required) | The `docker-compose-plugin` package is missing |
| « OpenSSL 3 est requis pour vérifier la signature » (OpenSSL 3 is required to verify the signature) | Server too old (Ubuntu 20.04, Debian 11): the kit is not at fault |
| « Signature du kit invalide » (Invalid kit signature) | The kit has been modified since it was signed: ask the vendor for another one |
| « Setlines est déjà installé dans /srv/setline-kit » (Setlines is already installed in /srv/setline-kit) | This is an update: step 7 |

<!-- depot -->
**From the repository** (access to the code):

```bash
git clone https://github.com/tamaris-labs/setlines.git
cd setlines/deploy
```

The images are then built on site (`docker compose build`) or pulled from
`ghcr.io/tamaris-labs`. Steps 3 and 4 are done by hand.
<!-- /depot -->

## 3. Configuring the installation

The kit does it for you (`sudo sh installer.sh`). To do it by hand, or to understand
a setting:

```bash
cp .env.example .env
chmod 600 .env
openssl rand -base64 32   # to paste into POSTGRES_PASSWORD
openssl rand -base64 48   # to paste into SETLINE_SECRET_KEY
openssl rand -base64 32   # to paste into BACKUP_PASSPHRASE
openssl rand -hex 20      # to paste into POSTGRES_APP_PASSWORD
openssl rand -hex 20      # to paste into POSTGRES_BACKUP_PASSWORD
```

Then open `.env` and fill in at least (the mandatory fields are empty; the example is
in a comment, and an example value left in place blocks startup):

- `SETLINE_ENV`: `evaluation` (trial, fictional data) or `production`;
- `SETLINE_DOMAIN`, `SETLINE_TLS`, `SETLINE_PUBLIC_URL`: the name served over HTTPS, the certificate
  source, and the `https://` address of that same name (step 4);
- `SETLINE_ADMIN_EMAIL`, `SETLINE_ADMIN_NAME`: the first administrator;
- `SETLINE_ORGANISATION`: the organisation's name, as it will be displayed. Its type (public
  sector by default, or private sector) is then set in Settings, Reference data tab;
- `POSTGRES_PASSWORD`, `SETLINE_SECRET_KEY`, `BACKUP_PASSPHRASE`, `POSTGRES_APP_PASSWORD`,
  `POSTGRES_BACKUP_PASSWORD`: the values generated above (without `BACKUP_PASSPHRASE`, no
  backup is made; see "Database accounts" below);
- `SETLINE_SMTP_*`: your outgoing mail server, and `SETLINE_SMTP_SECURITY`: `starttls` (port 587,
  default), `ssl` (direct TLS, port 465) or `aucun` (internal relay, port 25). For an evaluation
  without email, `SETLINE_LINKS_IN_LOG=true`. A password copied from a Windows file or workstation
  may keep an invisible trailing carriage return: sending then fails
  (`SMTPAuthenticationError` in the API log). Remove it, then restart the API:
  `sed -i "s/\r'\$/'/; s/\r\$//" .env && docker compose up -d api` (real kit trial, 1.1.9);
- `SETLINE_BACKUP_PATH`: the backup folder, outside the kit folder
  (`/srv/setline-sauvegardes` by default), so that it survives updates.

**Microsoft 365 (OAuth 2.0)**: Microsoft refuses sending by username and password
(SMTP AUTH) from the end of December 2026. Setlines then presents itself with an application
token (0.6.0):

1. in the Entra admin centre, **register an application** ("App
   registrations", single tenant); note the tenant ID and the application ID,
   then create a **client secret** (note its expiry date);
2. in "API permissions", add **Office 365 Exchange Online › Application
   permissions › `SMTP.SendAsApp`**, then "Grant admin consent";
3. in Exchange Online (PowerShell), declare the application and **authorise the sending mailbox**:
   `New-ServicePrincipal -AppId <application> -ObjectId <enterprise application object>`,
   then `Add-MailboxPermission -Identity projets@ma-commune.fr -User <objet> -AccessRights FullAccess`;
4. in `.env`:

   ```
   SETLINE_SMTP_HOST=smtp.office365.com
   SETLINE_SMTP_PORT=587
   SETLINE_SMTP_SECURITY=starttls
   SETLINE_SMTP_AUTH=oauth2
   SETLINE_SMTP_USER=projets@ma-commune.fr
   SETLINE_SMTP_OAUTH_TENANT=<tenant ID>
   SETLINE_SMTP_OAUTH_CLIENT_ID=<application ID>
   SETLINE_SMTP_OAUTH_CLIENT_SECRET=<client secret>
   SETLINE_SMTP_FROM=Setlines <projets@ma-commune.fr>
   ```

   then `docker compose up -d` and the test email (Settings, or
   `docker compose exec api python -m app.identity.mailtest vous@ma-commune.fr`), which says in plain terms
   when a tenant, an application or a mailbox is refused. The server must reach
   `login.microsoftonline.com` and `smtp.office365.com` (port 587): `sh diagnostic.sh` checks this.
   Remember to renew the secret before it expires.

**Without an Entra application**: the Microsoft 365 administrator can also re-enable
SMTP AUTH for the sending mailbox only (Microsoft 365 admin centre › Users ›
the mailbox › Mail › "Manage email apps" › tick "Authenticated SMTP",
or `Set-CASMailbox -Identity projets@ma-commune.fr -SmtpClientAuthenticationDisabled $false`).
Microsoft announces that this re-enabling remains possible until the second half of 2027.

A value containing spaces, `#` or `$` is written between apostrophes (`'mot de$passe'`): without them,
Docker Compose would silently truncate it.

**Adding an administrator, or regaining access**: put another address in
`SETLINE_ADMIN_EMAIL` and restart (`docker compose up -d`); this account is created as administrator,
the others stay.

Optional: `SETLINE_MAP_TILES`, the background of the sites map. By default `ign` (IGN Plan,
a public service of the Géoplateforme); `osm` for OpenStreetMap; an `https://…/{z}/{x}/{y}` address
for your own server; empty for no background. Each person's browser loads the
tiles directly: their origin, and only that, is added to the security policy (CSP)
when the interface starts. No other third-party domain is ever allowed.

### Database accounts

Three PostgreSQL accounts, each limited to its purpose (rc.26):

| Account | Password | Used for |
|---|---|---|
| `setline` | `POSTGRES_PASSWORD` | table owner: migrations at API startup, restore |
| `setline_api` | `POSTGRES_APP_PASSWORD` | the API, the watch service and the email collection: no privilege, subject to organisation separation |
| `setline_backup` | `POSTGRES_BACKUP_PASSWORD` | the backup: read-only |

At each startup, the API creates `setline_api` and `setline_backup` (or gives them the password
from `.env` again), then forgets the owner account. It refuses to start if it is connected
as a superuser, unless declared as development (`SETLINE_ENV=development`).

Separation in the database (RLS) protects against a **filter mistake** in the code: a query
that forgets the organisation sees nothing from another one. It does not protect against **SQL
injection**: the setting that lifts the separation for system processing can be set by any session.
What bounds an injection is this unprivileged login (no superuser, no creation of
tables or roles, no reading of the server's files); the defence against injection itself
remains the code (parameterised queries, no SQL concatenation).

**Sessions and sign-in links**: a session lasts at most 30 days (`SETLINE_SESSION_DAYS`)
and closes after 12 hours without activity (`SETLINE_SESSION_IDLE_HOURS`, 0 to never
close it). A sign-in link is valid for 20 minutes, once only (`SETLINE_LOGIN_LINK_MINUTES`); it
opens a "Sign in" page, so that a mail gateway that scans links does not
consume it. A session opened through single sign-on is not tied to the directory: also deactivate
the person in Setlines (Team and permissions), which closes their sessions immediately.

**Keep `SETLINE_SECRET_KEY` and `BACKUP_PASSPHRASE` in your password vault.**
Without them, a restore on another server loses the stored secrets (AI key, SSO) and
the encrypted backups are unreadable.

## 4. Starting

```bash
docker compose up -d
```

**HTTPS everywhere, even in trial.** Caddy, included in the kit, serves Setlines over HTTPS on port
443 (port 80 redirects); `COMPOSE_PROFILES=https` in `.env` starts it with the rest. The
certificate depends on `SETLINE_TLS`:

| `SETLINE_TLS` | When | What you need |
|---|---|---|
| `letsencrypt` | the name is public and the server reachable from the Internet | public DNS pointing to the server, ports 80 and 443 open; renewed automatically |
| `client` | your organisation has its own certificate authority, or buys its certificates | `certs/cert.pem` (with the intermediates) and `certs/key.pem` (no passphrase), under the exact name of `SETLINE_DOMAIN` |
| `interne` | internal server with no other certificate, or an IP address | nothing; installing `certs/autorite-setlines.crt` on the workstations removes the browser warning |
| `local` | troubleshooting on the machine only | HTTP on `http://localhost:8080`, refused in production |

The name entered (`SETLINE_DOMAIN`), that of the certificate and `SETLINE_PUBLIC_URL`
(`https://` followed by that name) must match: otherwise the API refuses to start, saying
which one differs. A public name served only internally requires the organisation's
certificate or the internal certificate (Let's Encrypt must reach the server).

- **Let's Encrypt**: the guided installation checks beforehand (name resolved to a public address,
  ports free), then afterwards (certificate served); if it does not arrive, it falls back to another
  choice.
- **Organisation certificate**: the installation checks the name, the date and the key. The backup
  service reads its expiry every day; one month before, an alert is written in the
  logs (`backup`, then `api` at startup) and in the diagnostic. To replace it: drop
  the new files into `certs/`, then `docker compose restart caddy`.
- **Internal certificate**: Caddy creates an authority specific to the server (in its volume) and
  automatically renewed certificates. The installation exports the authority to
  `certs/autorite-setlines.crt`, to be deployed on the workstations as a trusted authority
  (group policy on Windows). Also valid for an IP address. On a workstation, by hand: Windows,
  `certutil -user -addstore Root autorite-setlines.crt` (the person's account; a window asks for
  confirmation); macOS, `sudo security add-trusted-cert -d -r trustRoot -k
  /Library/Keychains/System.keychain autorite-setlines.crt`; Debian or Ubuntu, copy the file into
  `/usr/local/share/ca-certificates/` then `sudo update-ca-certificates`. To check from a
  workstation without installing anything: `curl --cacert autorite-setlines.crt
  https://ADDRESS/api/health` (on Windows, add `--ssl-no-revoke`: the internal authority publishes
  no revocation list).
- **HSTS** (the browser then refuses HTTP for this name): only with Let's Encrypt or the
  organisation's certificate, never with the internal certificate.

**Behind your own reverse proxy** (nginx, HAProxy, F5…): Setlines also listens in HTTP on
`127.0.0.1:8080`, for Caddy, the console agent and troubleshooting. For a reverse proxy
on another machine to reach it, set `SETLINE_BIND=0.0.0.0`, remove `https` from
`COMPOSE_PROFILES` and leave `SETLINE_TLS` empty; your proxy carries the certificate and forwards
`X-Forwarded-For`.

**Antivirus for uploaded files** (optional): ClamAV, as a separate service on the stack's
internal network. It needs about 1.3 GB more memory (allow 2 GB free) and an
outbound connection to the Internet for the daily signature update. Set
`SETLINE_CLAMAV_HOST=clamav` in `.env`, then:

```bash
sed -i 's/^COMPOSE_PROFILES=.*/COMPOSE_PROFILES=https,antivirus/' .env
docker compose up -d
```

The first startup loads the signatures (one to two minutes). Scanning then stays
**disabled** for the organisation until the administration has enabled it in
Settings · Security. Once enabled, an infected file is refused and noted in the log; if the service
does not respond, the upload is refused with "try again" (« réessayez »).

**Trial on the internal network**: as in production, over HTTPS, with the internal certificate
(`SETLINE_TLS=interne`) and the machine's IP address or name. Plain HTTP is no longer
offered outside the machine itself: in trial too, passwords and sign-in links
would travel in clear text.

**Going from trial to production**, without losing the data: `cd /srv/setline-kit && sudo sh
installer.sh`, choice 1. The installation reuses the answers given (you can change address or
certificate along the way), requires an outgoing mail server, removes the sign-in links from the log, and
has you confirm that `SETLINE_SECRET_KEY` and `BACKUP_PASSPHRASE` are stored in the vault (it can
show them once so you can copy them). Backups left in the kit folder are
offered for moving to `/srv/setline-sauvegardes`. In trial, storing these two secrets is
advised, not required.

At first startup, the database is created, and so are the organisation and its administrator.
Check:

```bash
docker compose ps                  # all services "healthy" or "running"
docker compose logs api | grep -i "installation\|setline"
curl -s http://127.0.0.1:8080/api/health
```

The API log reports what is missing: SMTP absent, non-secure cookie behind HTTPS,
key too short. A dangerous setting blocks startup: example values left in
`.env`, a public address that does not match the name served over HTTPS, a demonstration login
open on a database that contains real data. In production (`SETLINE_ENV=production`),
any warning blocks.

## 5. First sign-in

Open the public address and enter the administrator's address: the link arrives by
email. Without SMTP, it is in the log (from the kit folder, `/srv/setline-kit`, or
`setlines/deploy` for an installation from the repository):

```bash
docker compose logs api | grep "auth/verify?token="
```

The [`demarrage.en.md`](demarrage.en.md) guide takes over.

## 6. Backups

The `backup` service backs up every night, at `BACKUP_HOUR` (2 a.m. by default), the database and the
uploaded documents, into `SETLINE_BACKUP_PATH`. Archives are kept `BACKUP_KEEP_DAYS`
days (30 by default) and always encrypted with `BACKUP_PASSPHRASE` (AES-256): without this
passphrase, the service refuses to back up and writes this in its log. **Copy this folder off the
server**: the kit does it itself since 1.0.7 (below), or your usual backup
tool. For a throwaway trial only, `BACKUP_ALLOW_PLAINTEXT=true` allows clear-text
archives (never copied off the server).

**Off-server copy (1.0.7).** The installation asks where to copy the archives: an **S3** bucket
(OVH, Scaleway, AWS, on-site MinIO…, over https), an **SFTP** server, or no copy. After each
successful backup, the `backup` service copies the encrypted archives there (`setline-*.tar.enc`, never
a clear-text archive) with rclone, without rewriting those already copied, and removes there those older
than `SETLINE_COPIE_JOURS` days (90 by default). A missed copy is retried every hour.
The copy key is readable by whoever takes the server: enable **versioning** or **object
lock** on the bucket (a retention of at least 30 days), so that it cannot erase
the copies already made. On SFTP, a backup of the remote server plays the same role.

- **S3**: `SETLINE_COPIE=s3`, then `SETLINE_COPIE_S3_ENDPOINT`, `_REGION`, `_BUCKET`,
  `_ACCESS_KEY` and `_SECRET_KEY`; a key limited to this bucket is enough.
- **SFTP**: `SETLINE_COPIE=sftp`, then `SETLINE_COPIE_SFTP_HOST`, `_PORT`, `_USER` and `_PATH`.
  The installation creates a key in `copie/cle` (its public part is to be added to the
  server account) and notes the server's fingerprint in `copie/known_hosts`, after having it confirmed.
  In an installation without questions, drop `copie/known_hosts` beforehand.

The installation makes a first test and warns if it fails. The status of the last copy (date,
number of archives, error) is written to `etat/copie.json` in the backup folder; the agent
reports it to the console, which flags a copy never made, more than 26 h late or failing. To
set it up afterwards: the variables above in `.env`, then `docker compose up -d backup`.

Since 1.0.6, the archive is written as a stream (no intermediate copy of the documents and no clear-text
archive on disk): you need roughly twice the size of the database plus that of the documents
as free space in `SETLINE_BACKUP_PATH`. Otherwise, the backup is refused without writing anything, with
the missing space stated in the service log. Archives from previous versions remain
restorable.

Immediate backup (before an update, for example):

```bash
docker compose exec backup sh /deploy/backup.sh
```

### Restoring

The restore **replaces** the database and the documents with those of the archive.

```bash
docker compose stop api watch mailbox web
docker compose exec backup sh /deploy/restore.sh /backups/setline-AAAAMMJJ-HHMMSS.tar.enc
docker compose run --rm api python -m app.core.rls   # application role rights (another server)
docker compose up -d
```

After the restore, the attachments recorded in the database whose file is missing from storage are
counted and listed (they would answer "not found"): nothing is erased.

Each encrypted archive also contains the installation's `.env` file, and it is re-read
(decrypted and listed) as soon as it is written: an unreadable archive is removed and the backup
fails. On a new server, the `BACKUP_PASSPHRASE` passphrase, kept in the vault, is enough to recover
the configuration, application key included (without it, the stored second factors and AI
keys would be lost):

```bash
BACKUP_PASSPHRASE='…' sh restore.sh --env sauvegardes/setline-AAAAMMJJ-HHMMSS.tar.enc > .env
chmod 600 .env
```

Then start Setlines once (step 4) to create the database, then restore as above.
CI plays this path at every change to the kit, up to an administrator signing in with
their second factor. Test a restore at least once a year, on an acceptance server:
a backup that has never been restored is not a backup.

An archive from an earlier version restores onto a more recent version (since
0.1.4): the database is emptied then reloaded in a single transaction, and the application brings it back to
the schema of its version at startup. Before 0.1.4, a constraint added since the archive
blocked the restore. It then stopped without changing anything.

Timed acceptance test by the vendor, without sending anything to anyone (0.1.4):
the latest archive of the trial, taken from the off-VPS copy, is restored with the published kit
in a separate Docker project on a workstation, then erased. On 9 November 2026: the night's archive
(schema 0.1.1) on kit 0.1.3, **3 min 40 s** including typing the passphrase. The numbers
of organisations, projects and people are identical to those of the online trial.

## 7. Updating

**With the kit**: a single procedure, on the server, with the zip of the new version.

```bash
cd /srv/setline-kit
sudo python3 agent/setline-agent.py mettre-a-jour-kit /chemin/setline-kit-NOUVELLE.zip
```

The command checks the zip's signature, makes a backup, replaces the kit's files in
place without touching `.env` or the backups, loads the images, restarts, checks the version
served, and rolls back if anything fails. It needs neither the Internet nor the
console. New features and points of attention are in `VERSIONS.md`, included in the kit.

From 0.2.2 or earlier, the installed agent does not yet know this command: take the one from the
new zip (`LISEZMOI.md`, "Mettre à jour" (Updating)).

Database changes are applied automatically at API startup. To roll back
by hand, restore the backup made before the update, with the previous version.

**Core or Pro version** (0.6.0): two kits per version, signed with the same key.
`setline-kit-<version>.zip` is the core, under the EUPL licence; `setline-kit-pro-<version>.zip`
adds the Pro features, which are opened by a licence dropped in Settings › Features. The Pro
kit and its licence are not on the public page: the publisher provides them
([setlines.fr, Contact page](https://setlines.fr/en/contact.html?objet=commercial), "Request a
presentation or the Pro version").
Going from core to Pro: backup first (mandatory), then the same `mettre-a-jour-kit`
command with the Pro zip; the database receives the tables of the Pro version, nothing in the core
changes. Going back to the core: only by restoring the backup made before the switch, with
the core kit of the same version (the Pro tables cannot be removed by hand).

**Switching to Pro from the console** (1.0.6), for an instance monitored by the platform
console:

1. issue the licence for the instance's address (Prospects › Pro licences), or check that it
   is valid;
2. on the machine's sheet, "Instance update", edition "Switch to Pro": the
   console offers the Pro kits of the instance's version or more recent ones, and the licences
   issued for its address (read by the agent);
3. the agent (version 9 at least) backs up, installs the Pro kit, restarts and checks the version
   served; on failure, it rolls back;
4. then drop the licence in Settings › Features to open the Pro features.

The console re-checks the licence each time the zip is handed over: revoked or expired in the meantime, nothing is
handed over. The switch is played end to end by the vendor at each version (core installed,
switched to Pro of the same version, licence dropped, subsequent updates).

<!-- depot -->
**From the repository** (images pulled from the registry, access required):

```bash
docker compose exec backup sh /deploy/backup.sh     # back up first
sed -i "s/^SETLINE_VERSION=.*/SETLINE_VERSION=NOUVELLE/" .env   # target published version
docker compose pull
docker compose up -d
docker compose up -d --no-deps --force-recreate backup   # picks up the updated backup scripts
```

The notes for each version are published on GitHub.
<!-- /depot -->

## 8. Operations

| Need | Command |
|---|---|
| Service status | `docker compose ps` |
| API log | `docker compose logs -f api` |
| Installed version | `curl -s http://127.0.0.1:8080/api/health` |
| Diagnostic to attach to a help request, with no secret | `sudo sh diagnostic.sh` (kit) |
| Go from trial to production, change certificate | `sudo sh installer.sh` (kit) |
| Restart | `docker compose restart` |
| Stop | `docker compose down` (the data stays in the volumes) |

Monitoring can query `/api/health`: `{"status":"ok","database":"ok"}` when all is
well.

Since 0.8.1, the API writes **one JSON line per request**: identifier, method, route without
its values (`/api/projects/{project_id}`), status, stable error code, duration in ms and
organisation, without person, IP address or content. Each response carries the
`X-Request-ID` header, which the body of a 500 error repeats: a person who reports an error
gives this identifier, and `docker compose logs api | grep <identifier>` finds the request. The
number of errors per day and per code can be read through the management connection (scope
`observer`, `GET /api/management/errors`).

**Security, what Setlines does:**

- separation of organisations in the database (RLS);
- security headers and strict CSP, no call to a third-party domain;
- sign-in log kept for one year;
- rate limiting of link requests.

**What is up to you:**

- encryption of the server's disk;
- operating system and Docker updates;
- the external copy of the backups;
- network filtering: only the HTTPS port is useful to users.

The detail for your CISO (network flows, technical accounts, encryption, logs, backups,
the organisation's share) is in the [security file](dossier-securite.md).
The kit contains it under the name `DOSSIER-SECURITE.md`. Two organisation settings are described there:
two-factor authentication required of the whole organisation (Settings, Security), which requires
`SETLINE_SECRET_KEY` to be defined and kept in the vault, and the refusal of macro-enabled files.

## 9. Single sign-on and integrations

Once signed in, the administrator sets up from **Settings**:

- single sign-on (Microsoft Entra ID, ProConnect or any OpenID Connect provider: ADFS, Keycloak…);
- the Teams and Slack channels;
- email replies;
- the AI assistant.

None of these integrations is mandatory.

**Single sign-on.** At first sign-in, Setlines links the person to their identity at the
provider (their stable identifier), provided the address is guaranteed: "email_verified"
sent, ProConnect, or user principal name (UPN) from a specific Entra directory. After that, it is this
identifier that counts, not the address. An internal directory that does not send "email_verified"
is declared trusted in its setting. The "single sign-on mandatory" box removes the email
links for the domains indicated; the demonstration keeps them, and so does the acceptance test with
`SETLINE_SSO_BYPASS=true` (not to be left on in production).

**Email replies.** For a person to reply to a mention email and have their
reply added to the thread, set up in the "Teams, Slack and email" tab a mailbox
the organisation already has (for example `setlines@exemple.fr`): IMAP server, port (993), username,
password, folder (INBOX), then "Test the connection". The `mailbox` service collects it every
minute; with no mailbox set up, it does nothing. Prerequisites: IMAP over TLS with a valid certificate
(no clear-text connection), `SETLINE_SECRET_KEY` defined (the password is encrypted), and a
server that accepts "+" addresses (`setlines+…@exemple.fr`); failing that, the object reference
`[ref:…]` is enough. Messages read are filed in `Setlines/traités` or
`Setlines/rejetés`. Gmail: enable two-step verification and create an application
password. Microsoft 365 no longer accepts IMAP by password: OAuth connection is
not yet supported. The `SETLINE_INBOUND_DOMAIN` relay (subdomain, MX) remains possible.

**Outbound calls.** The server never calls reserved addresses (cloud provider
metadata). A directory or an AI model on the internal network remains possible
(`SETLINE_OUTBOUND_ALLOW_PRIVATE=true`, the default setting); a server hosting several
organisations sets it to `false`.
Destinations an organisation can add from the application, to open on the firewall if it
uses them: the code repository (GitLab, GitHub, Gitea) and, in Pro since 0.6.3, the Jira site
(`<site>.atlassian.net` or the internal Jira Server or Data Center, over HTTPS, read-only
calls). The "Test" button in the setting says whether the site responds from the server.

**Active Directory only.** Setlines does not connect directly to the directory (LDAP):
it would see the passwords go by. Three paths, all over OpenID Connect:

1. **ADFS** (Windows Server 2016 and later): in the ADFS console, an "application group"
   of type "server application", with the return address given by Setlines' single sign-on
   setting; the issuer is `https://<adfs-server>/adfs`. Copy the identifier and the
   secret into Setlines, then tick "This provider guarantees email addresses" if ADFS does not send
   "email_verified".
   Three settings on the ADFS side (1.0.2): a claim rule that sends the email address
   (LDAP attribute "E-Mail-Addresses" to "email", or the UPN if it is the person's address);
   a "groups" rule only if Setlines must read the groups; and, if the ADFS certificate
   comes from the organisation's internal authority, its root certificate (`.pem` or `.crt`) in the
   kit's `autorites/` folder, read when the API starts. Setlines refuses a token without a
   key identifier (`kid`) as soon as ADFS publishes several signing keys.
2. **Keycloak in front of the directory** (Keycloak LDAP federation): Setlines connects to Keycloak
   as to any OpenID Connect provider (`https://<keycloak>/realms/<realm>`). This is the
   most common path without Microsoft 365.
3. **Synchronisation to Entra ID** (Entra Connect), when the organisation already has Microsoft 365:
   Setlines then connects to Entra ID.

**File storage in Nextcloud, ownCloud or a WebDAV server (1.0.2, 1.0.7).** Each organisation chooses where the
files of its projects live: in Setlines, or in its Nextcloud. Setlines reads and writes each project's
folder in the name of the signed-in person (OAuth 2.0), never with a service account:
everyone sees there only what Nextcloud allows them to see, and nothing is copied.

1. In Nextcloud, *Administration › Security › OAuth 2.0 clients*: add a client named
   "Setlines" with the redirect address `https://<Setlines address>/api/documents/callback`.
2. In Setlines, *Settings › Storage › Project files*: the Nextcloud address (over
   HTTPS), the client's identifier and secret, then tick "Project files in Nextcloud".
3. Optional: the root folder where Setlines creates the folder of each new project (link
   copied from Nextcloud, linked with the administrator's account).

Everyone then links their account in *My sessions* or from a project's Exchanges tab. Files
already uploaded to Setlines remain readable; going back to Setlines erases nothing. A Nextcloud
server whose certificate comes from an internal authority needs its root certificate in
`autorites/`, like ADFS. A departure (account deactivated or erased) immediately removes the person's
tokens. A **Samba network share** can also be linked to a project: its path is kept and copied in
one click; with Active Directory, it can also be opened in the panel in the name of each person
(1.0.8, below).

**ownCloud (1.0.7)**: same path, verified with ownCloud Server 10.15. In ownCloud,
*Settings › Administration › Security*, OAuth 2 application: add a client with the same
redirect address, then choose "ownCloud" in *Settings › Storage*.

**WebDAV server (1.0.7)**: for a NAS or a file server without OAuth. Choose "WebDAV"
and give the WebDAV address of the shared folder, over HTTPS (`https://nas.exemple.fr/webdav/Projets`).
There is no client to declare: everyone enters, in *My sessions*, their identifier and an **application
password** specific to Setlines (to create on the server when it allows it). Setlines checks it,
keeps it encrypted, never shows it and does not write it to the log; a password refused
later unlinks the account. Only folders under the declared address can be linked.

**SharePoint and OneDrive (Pro edition, 1.0.3).** Same path as Nextcloud, through Microsoft Graph,
if the licence opens "Project files in SharePoint and OneDrive":

1. In Entra ID, *App registrations*: a dedicated "Setlines" application, redirect address
   (Web) `https://<Setlines address>/api/documents/callback`, a client secret, and the
   delegated permissions `Files.ReadWrite.All`, `User.Read` and `offline_access`. Setlines
   reaches only what the signed-in person can read or write, and only in the folder
   linked to the project; administrator consent can be given once for all.
2. In Setlines, *Settings › Storage › Project files*: choose
   Microsoft 365, the organisation's SharePoint address (`https://<organisation>.sharepoint.com`,
   not that of the OneDrives), the directory (identifier or domain), the application's identifier and secret.
3. Optional: the root folder, link copied from SharePoint or OneDrive.

Only `login.microsoftonline.com`, `graph.microsoft.com` and, for a file over 4 MB, the
organisation's SharePoint hosts are called. Without the licence, the source is ignored without erasing anything
and the files live in Setlines; everything comes back with the licence.

**Google Drive (Pro edition, 1.0.7).** Same path, through the Google Drive API, if the licence opens
"Project files in Google Drive". Never a service account: everyone acts with their own
Google Workspace account.

1. In the organisation's Google Cloud console: a dedicated project, the Google Drive API enabled, an
   **internal** consent screen (organisation accounts only) and an OAuth client of
   type *Web application*, redirect address `https://<Setlines address>/api/documents/callback`.
   Permissions requested: `drive` and `userinfo.email`.
2. In Setlines, *Settings › Storage › Project files*: choose Google Drive, the Google Workspace
   domain (`mairie.fr`), the client's identifier and secret. Only accounts of this
   domain can link.
3. Optional: the root folder, folder address copied from Google Drive (a shared drive
   works).

Only `accounts.google.com`, `oauth2.googleapis.com` and `www.googleapis.com` are called. A file
over 5 MB is sent through a resumable session; a name already present is refused (Drive would accept
a duplicate). Without the licence, as for Microsoft 365, the source is ignored without erasing anything.

**Network share in the name of each person (1.0.8, Active Directory).** The Windows share linked
to a project (`\\serveur\partage\dossier`) then opens in the Files panel: everyone reads,
downloads and uploads there with **their own Windows rights**. Setlines has no account that reads the
shares: at each opening, the browser presents the person's Kerberos ticket, and the
server uses it to reach the file server in their name (constrained delegation
"Kerberos only", without protocol transition). No ticket is kept after the request.

1. **Service account** in the directory, for example `svc-setlines`, with a long password that does not
   expire, with no rights on the shares. Give it the name of the service under which
   people open Setlines:
   `setspn -S HTTP/setlines.ad.exemple.fr AD\svc-setlines` (the name in `SETLINE_PUBLIC_URL`, never
   an IP address).
   In the *Account* tab, tick **"This account supports Kerberos AES 128 bit encryption" and "… AES 256 bit
   encryption"** (or `Set-ADUser svc-setlines -KerberosEncryptionType
   AES128,AES256`): without this, the directory encrypts the service's tickets in RC4, which Setlines
   refuses, and each opening of the share answers "ticket refused".
2. **Delegation**, in *Active Directory Users and Computers*, the account's *Delegation* tab:
   "Trust this user for delegation to specified services only", **"Use
   Kerberos only"**, then add the `cifs` service of **each file server** concerned.
   Never "Use any authentication protocol" nor "Trust this user for delegation to any
   service": Setlines refuses to use them and the help says so.
3. **Key table**, on a domain controller:
   `ktpass /princ HTTP/setlines.ad.exemple.fr@AD.EXEMPLE.FR /mapuser AD\svc-setlines /crypto AES256-SHA1 /ptype KRB5_NT_PRINCIPAL /pass * /out setlines.keytab`.
   Drop it in the kit's `kerberos/` folder, readable by the server only
   (`sudo chown 10001 kerberos/setlines.keytab && sudo chmod 400 kerberos/setlines.keytab`). It is a
   secret: never in an email or a support ticket. Only AES 128 and 256 are accepted.
4. **Settings** in `.env`, then `docker compose up -d`:
   `SETLINE_KERBEROS_REALM=AD.EXEMPLE.FR`, `SETLINE_SMB_SERVERS=fichiers.ad.exemple.fr` (fully
   qualified names separated by commas; no other server is reached) and, if the server's DNS does not
   find them, `SETLINE_KERBEROS_KDCS=dc1.ad.exemple.fr,dc2.ad.exemple.fr`. The API log
   says at startup what is missing; with `SETLINE_ENV=production`, a fault blocks startup.
5. **Browsers**, by group policy: add `https://setlines.ad.exemple.fr` to the local intranet
   sites (Edge, Chrome: `AuthServerAllowlist`; Firefox:
   `network.negotiate-auth.trusted-uris`). Without this setting, the browser does not present a ticket
   or falls back to NTLM, which Setlines refuses: the panel then shows the path to copy.
6. In Setlines, *Settings › Storage › Network share in the name of each person*: enable. Each
   person is recognised by their **Windows name** (`jdupont@AD.EXEMPLE.FR`): entered in *Team and
   rights* (the person's menu, "Windows name…"), taken from the single sign-on UPN when its
   domain is that of the directory, or failing that their address if it is their Windows name. A ticket
   from a person other than the one signed in is refused.

**A sign-in through ADFS or OpenID Connect (Entra ID, Keycloak) does not provide this ticket**: it
signs the person in to Setlines, but only a domain workstation, with a browser set up as
above, presents the Kerberos ticket that opens the share. Outside the domain (remote work without VPN,
phone), the path remains to be copied, as before. "Sensitive" accounts and the *Protected
Users* group cannot be delegated: the panel says so. Guests and contractors never have access to it. The
files read or uploaded are neither kept nor copied by Setlines; only the upload is noted in the
project log. Verified with Samba 4.19 as a domain controller; a Windows Server remains the
reference for this procedure.

**External assistants (OAuth, 0.3.3).** Setlines is itself the authorisation server for
assistants (Claude, ChatGPT, Copilot, Open WebUI, LibreChat): single sign-on is used only to
sign the person in, as usual. Guide: [connecting an assistant](brancher-un-assistant.md).
Three installation points:

- **https mandatory**: a `SETLINE_PUBLIC_URL` in `http://localhost` makes online assistants
  unusable (they refuse an unencrypted address and cannot reach the workstation).
- **Organisation front end** in front of Setlines: declare it in the global options of `deploy/Caddyfile`
  (`servers { trusted_proxies static <front end range> }`) so
  that the visitor's address stays correct; the "allowed networks" filter and the rate limits
  depend on it.
- **Cut off the API on the server**: `SETLINE_API_ENABLED=false` closes the API, the MCP server and
  OAuth for all organisations, whatever their settings.

## 10. Setlines Console (optional)

The kit ships the Setlines Console agent in `agent/`, **disabled**: without action on
your part, no data leaves the server. To be alerted or assisted by the vendor, enrol it with
the code the vendor gives you (`sudo python3 agent/setline-agent.py enroler <code> --console
https://console.setlines.fr`), then grant the scopes you want in **Settings › Hosting**.
Each scope can be revoked; without `operer`, nothing is launched from the console. Detail:
`LISEZMOI.md`, section "Relier à la Console Setlines" (Linking to the Setlines Console).

## Isolated server (no Internet)

The installation kit works without Internet: it contains all the images, including the backup one
(`setline-backup`, PostgreSQL with `openssl` already installed: nothing is downloaded at
startup or at the first backup). Then choose the organisation's certificate or the internal
certificate: Let's Encrypt requires the Internet.

<!-- depot -->
From the repository, export the images on a connected machine:

```bash
docker save -o setline-images.tar ghcr.io/tamaris-labs/setline-api:VERSION \
  ghcr.io/tamaris-labs/setline-web:VERSION ghcr.io/tamaris-labs/setline-backup:VERSION \
  postgres:16.10-alpine caddy:2.10.2-alpine
```

then `docker load -i setline-images.tar` on the server, before step 4.
<!-- /depot -->

**Updating an isolated server**: bring the zip of the new version (it contains its
images and its signature) and follow step 7: the `mettre-a-jour-kit` command downloads nothing.

The sites map loads its background (IGN Plan by default) from the workstations: on a closed network,
set `SETLINE_MAP_TILES=` (markers without background) or the address of an internal tile server.

## Uninstalling

```bash
docker compose down -v   # also deletes the database and the documents: back up first
```
