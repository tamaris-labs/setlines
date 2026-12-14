# Getting started with Setlines in 30 minutes

*[Version française](demarrage.md)*

For the administrator of an organisation, once Setlines is installed (see
[`installation.en.md`](installation.en.md)) or the space has been created by the vendor. At the end of these 30
minutes, your organisation is described, two or three colleagues are invited and your first
projects have a schedule. The rest is learned by using it.

**Before you start: three settings.** Setlines adapts to your organisation through three
settings, which this guide returns to step by step. The **usage** (Settings, **Features** tab):
**Projects**, **Steering only** or **Full**. The **size** (same tab): **Team**,
**Structure** or **Portfolio**. The **organisation type** (Settings, **Reference data** tab):
public sector or private sector. Some screens mentioned below do not appear in every size: the
note "(size …)" says from which size they are available.

**To have at hand**: a phone with an authentication app (Microsoft
Authenticator, Google Authenticator, FreeOTP…), because two-factor authentication is required to administer
in production (optional on a trial installation, which announces it with a banner); and the
mail relay (SMTP) in service, because each person receives their sign-in link by
email. Without it, the links are only written to the server log.

A "Getting started" list follows you in the application, and every screen has its help
(**Help** menu, or **Ctrl+K** to find anything).

## 0 to 5 minutes: sign in and check

1. Open the Setlines address and enter your email address. The sign-in link
   arrives by email; it opens a "Sign in" page, works once and stays valid
   20 minutes. No password.
2. Enable two-factor authentication when Setlines asks for it (in production, Settings and Team and
   rights stay closed without it): scan the code, enter the six-digit code, keep the
   ten backup codes.
   So that everyone has their own, **Settings**, **Security**, **Require it from the whole
   organisation** (off by default): everyone sets it up at their next sign-in.
3. **Check the email**: Settings, **Discussions, channels and email** tab, **Send a test
   email**. You receive it: your colleagues' sign-in links will go out too.
   Have the sending address added to the allowed senders of your mail system.
4. **Store the backup passphrase** (installation on your own servers): Settings, **Security** tab,
   **Show the passphrase**, then **I have stored the passphrase** once it has been copied into a
   vault, separate from the server. Without it, the backups of a lost server are unreadable. In
   production, a reminder stays displayed until this is done.
5. The guided tour is offered: it presents the vocabulary in one minute.

**A trial organisation?** You can fill it with a fictional sample set to see the
screens in action before putting your projects in: Settings, **Data and GDPR** tab, **Trial
data** card. Sets offered: digital service, municipality, enriched municipality (inclusion, responsible
digital, AI, mapping), small municipality (Territorial suite), metropolis, company (in
French or English), craftsperson. **Start from scratch** then empties the organisation (organisation name
to retype, export offered beforehand); the settings and the real people remain.
This card exists only on a trial organisation, never in production.

| Screen | Role |
|---|---|
| **Planning** | Gantt and schedules |
| **Prioritisation** | Priorities and capacity (Portfolio size) |
| **Requests** | Incoming needs |
| **Team and permissions** | People and rights |
| **Settings** | Configuration |

A project's weather is read as sea state:

| State | Meaning |
|---|---|
| calm | all is well |
| swell | to watch |
| rough | in difficulty |

## 5 to 10 minutes: describe the organisation

**Settings**, **Reference data** tab. Enter only what you need right
away, everything can be renamed afterwards:

- **Departments and services**: for example "Information systems", "Technical
  services" or, in a company, "Sales department";
- **Portfolios**: the sets of projects arbitrated together, for example "Digital
  2027" or "Offer 2027";
- **Teams and capacities** (Structure or Portfolio size): days available per month and
  reserve for the unexpected. This is what lets Prioritisation (Portfolio size) say whether the
  plan holds;
- **Types** and **themes**: optional at the start.

**Faster**: the **Start with AI** tab proposes all this from a few
lines describing your organisation (if an AI assistant is configured). You validate line
by line.

**Features** (tab of the same name): first choose the **usage**, **Projects**, **Steering
only** or **Full**, then the **size** that fits you. **Team** for a small team
(projects, schedule, Kanban, risks, My work, time spent, discussions, simple requests).
**Structure** for several services: it adds the bodies and committees, data quality, the teams and
capacities, the sprints and the expected benefits. **Portfolio** for
everything, including Prioritisation, the multi-year plan, procurement, the detailed budget and request
scoring. Nothing is deleted when you change usage or size. When installed by the kit, the organisation
asks you for its size (**Team** suggested) and its sector (**public** by default) at the top of your
first steps (0.6.0); when created from the console, its size is preselected (Portfolio for a
local authority, Team for a company);
an advanced feature is then offered when the need appears, and you can decline it. The
features of the **Pro version** (0.6.0) are listed separately, greyed out without a licence; with the Pro
kit, the "Pro version" card of the same tab receives the licence file supplied by the vendor,
checked before being accepted (help article "Pro version and licence").

**Working calendar** (Settings › Features › Detailed planning): mainland France or Alsace-Moselle, and your non-working
days; Gantt durations are counted in working days.

**Multi-project Gantt** (Settings › Features, 0.4.1): several projects and their links on a single
schedule, read-only; hidden in Team size, shown from three scheduled projects, linked or not
(0.4.2); a programme or a portfolio opens its own schedule (0.4.2).

**Load per person** (Teams › By person, 0.4.2): everyone's load week by week,
against their capacity; a task is shared between several people, each with their percentage
(task sheet). The alert threshold (100% by default) is set in Settings; a person's calendar
(part-time rate, days worked) is set from their detail page. The alert and the
three figures per team come with Prioritisation (Portfolio size).

**Validated time** (project sheet, 0.4.3): where time entry is mandatory, the "Time validated by the manager" box makes everyone submit their week; the project manager validates it or sends it back from "Time to validate". Off by default.

**Skills** (Settings › Features, 0.4.3): an organisation-wide list, started from a public or company starter list, maintained by the PMO and the administration; everyone carries their own, a task requires one, and "Capacity and need" says month by month which ones are missing, without naming anyone. Hidden in Team and Structure sizes.

**Absence import** (Teams, Pro, 0.4.3): a CSV or iCal file exported from the HR system, read as a preview then imported, or an iCal feed re-read every night; only the dates come through, never the reason.

**Views** (Projects, 0.4.3): columns of your choice, views saved and shared by the PMO or the administration, Excel export; the dashboard gets the "My load", "Overloaded teams" and "Time to validate" cards.

**Credit control** (Settings, with the detailed budget, 0.5.0): "warn" by default; an order that exceeds the available amount of its line says so as soon as it is entered. "Block" refuses it, with no override: the line must be increased or the order reduced. "Do not control" turns the message off.

**Calculated margin** (client project, 0.5.0): the project manager chooses, in "Client and profitability", the entered or calculated margin (revenue − purchases − time valued at the team rate). On a project with validated time, only validated weeks cost.

**Imported and multi-year budget** (Budget tab, with the detailed budget, 0.5.1): the "…" menu gives the Excel template (lines, orders, invoices, linked by their reference); the import is tried as a dry run then confirmed, and a re-import updates without duplicating. Leads and the administration carry the multi-year programme authorisation (AP) of a whole programme (or its multi-year envelope in a company) and carry over, with a reason, the unspent credits of one financial year to the next. Saturday and Sunday appear in "My week" if the organisation's working calendar treats them as working days (Settings › Features › Detailed planning), or if time has already been entered there.

**Committees and decisions** (0.5.2): with governance, a committee is held on screen ("Present"): an opening page, then one project per screen, where "Record a decision" immediately enters it in the project register; "Follow on the phone" gives the address of the session. In the decision workshop, each option says what its figures rest on ("partial figures" below 80%); "Replace with…" puts a request in place of a project. With scoring, the request criteria also serve to score ongoing projects ("Scoring" block of the sheet, Score column of the grid).

**Request thread and compliance** (0.5.3): a request's sheet gathers in a single "Request thread" its submission, its statuses, its decisions and the messages, with a single "Write" field. In Structure and Portfolio size, **Settings › Compliance** sets the project checklists (templates offered by sector: DPIA, accreditation, GDPR, ISO 27001, NIS 2), their gate (launch or closure), their mode (warn or block) and the referents who tick them; the same tab holds the organisation's NIS 2 status, which offers the checklist and the "NIS 2 compliance" project template to an essential or important entity. A decision entered in "Decisions made" immediately enters the project register; in session, the addressee of an arbitration makes it from the presentation. **Decision bodies** option (Settings › Features, off by default): an arbitration addressed to the board or the management committee is made in session, in the name of the body.

**Organisation type**, at the bottom of the Reference data tab: it sets the budget vocabulary
and that of the plan.

- public sector: investment and operating, amounts including VAT, elected officials, term-of-office plan;
- private sector: CAPEX and OPEX, amounts excluding VAT, client projects, revenue and margin,
  strategic plan.

## 10 to 15 minutes: invite the first people

**Team and permissions**, **Add a member**: name, address, and a role over the whole
organisation if needed. An address already registered in another organisation on the server receives
an invitation to accept; it appears as "Invitation sent", under the name entered, like a new
person, until they sign in or accept *(1.0.4)*.

| Role | What it allows |
|---|---|
| Administrator | Everything, configuration included |
| Lead | Arbitrates the portfolio (Prioritisation screen) and runs the contracts (Portfolio size) |
| Manager | Leads a project: schedule, budget, bodies (detailed budget: Portfolio size; bodies: Structure or Portfolio size) |
| Contributor | Updates the progress of their tasks |
| Reader | Sees open projects, without the amounts |

Most rights are given **project by project**, from the project sheet's **Settings** tab, Team and permissions section.
Contractors are invited from the project sheet (**Invite an external person**): they see
only their tasks.

Start small: yourself, one or two project managers, a steering lead. The others will come
when their projects are in.

**Single sign-on** (optional): Settings, **Single sign-on** tab, for
Microsoft Entra ID, ProConnect or any OpenID Connect provider. The check button
says whether the setting is right before you open it to everyone.

## 15 to 25 minutes: the first projects

Two ways, your choice:

**Create**: **Portfolio**, **New project** (Take-off). Choose a template (V-cycle,
construction, Scrum, Kanban), a portfolio, dates: the starting schedule is built,
with its phases and milestones.

**Take over what exists**: **Import** from the portfolio.

- **Excel or CSV**: one row per task; only the name and a date are mandatory.
- **MS Project**: File › Save As › XML Format, then drop the .xml file.
  Phases, tasks, milestones, links, progress and resources are brought in.

The import report says what was brought in, corrected or discarded.

**People in bulk**: **Team and permissions**, **Import people** (Excel or CSV). If the import
does not suit, **Cancel this import** undoes it immediately, and **Cancel the last import** (screen
actions) undoes it for seven days.

Then, on each project's sheet:

1. **Description and objective** in one or two sentences, and the **manager**;
2. the **protected dates**: contractual or regulatory, the ones that must not
   slip. Setlines warns you when the schedule threatens them;
3. a first **weather** rating, with a word of comment;
4. the **budget** if you track it here: planned lines, orders, invoices (detailed budget,
   Portfolio size).

## 25 to 30 minutes: the rhythm

- **My dashboard**: what everyone opens in the morning (their projects, their deadlines, their
  actions).
- **Committees** (Structure or Portfolio size), on the project sheet: prepare the next steering committee. The agenda
  fills in with the weather, milestones and risks. Decisions and actions
  (RAID) are followed from one session to the next.
- **Prioritisation** (Portfolio size): change a rank, shift a project, and see the effect on the teams'
  load before deciding.
- **Data quality** (Structure or Portfolio size): what is missing or contradictory, for example:

  - a project with no update for weeks (in a tunnel);
  - an end date that has passed;
  - a protected date under threat.

  Worth looking at every week at the start.

## The first week

- [ ] Each manager updates the weather of their projects.
- [ ] A first committee is held with Setlines on screen.
- [ ] Team capacities are checked in Prioritisation (Portfolio size).
- [ ] Pending requests are entered in the Requests screen.
- [ ] A well-built project is saved as a template (Planning, "Save as
      template") to launch the next ones.
- [ ] To train the teams: Settings, Data and GDPR, **Training** (trainee accounts,
      on a practice project as soon as they write, erased at the end of the session).
- [ ] If the documents live in the organisation's Nextcloud or ownCloud: Settings,
      **Storage**, **Project files** (OAuth client to declare on the server, procedure
      in the installation guide); everyone then links their account in My sessions *(1.0.2, 1.0.7)*.
      On a WebDAV server (a NAS, for example): only the address of the shared folder, and
      everyone enters their application password in My sessions *(1.0.7)*.
- [ ] In the Pro version, if they live in SharePoint or OneDrive: same block, Microsoft 365
      (dedicated application to register in Entra ID) *(1.0.3)*; in Google Drive: internal OAuth
      client of the Google Cloud console *(1.0.7)*; procedures in the installation guide.
- [ ] The first backup is copied off the server (the kit does it to S3 or SFTP if it was set up
      that way at installation *(1.0.7)*), and a restore is tried (installation on
      your own servers).

## If something goes wrong

- **Help** in the application; **Send feedback** (at the bottom of the menu) to report a
  bug or suggest an improvement: the feedback goes with the page and the browser, nothing
  more.
- A person does not receive their link: check their address in Team and permissions, then the SMTP
  setting (the API log says whether sending failed).
- A person leaves the organisation: Team and permissions, **Deactivate**, then ⋯ › **Close their
  sessions**. Their projects stay, their rights disappear.

## Going further

- [Manual by profile](manuel-par-profil.md): what each profile sees and does (reader,
  contributor, project manager, steering lead, administration), step by step.
