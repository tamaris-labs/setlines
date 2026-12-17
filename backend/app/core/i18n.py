# ruff: noqa: E501 (dictionnaire : un modèle par ligne, plus lisible que coupé)
"""Langue des textes composés par le serveur (lot LB, rc.21, #167).

L'interface traduit ses propres textes et les messages fixes du serveur (rc.20, D21). Restent
les textes que le serveur compose et qui partent sans passer par l'écran, ou avec des noms
dedans : notifications, résumé quotidien, courriels de connexion, d'invitation et de partage.

- `t(lang, modèle, **valeurs)` rend un modèle français (« Invitation : {meeting} ») dans la
  langue voulue ; le français est la clé, comme pour l'interface.
- `translate(texte, lang)` traduit un texte déjà composé en français (une notification gardée en
  base) en le reconnaissant d'après ses modèles : les notifications restent écrites en français
  et se lisent dans la langue de chacun, au centre de notifications comme dans les courriels.
- La langue d'une personne est celle de son compte ; à défaut, celle de l'écran qui fait la
  requête (en-tête `X-Setline-Lang`), puis le français.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from functools import cache

LANGS = ("fr", "en")

#: Langue de l'écran qui fait la requête (en-tête `X-Setline-Lang`), posée par `main.py`
REQUEST_LANG: ContextVar[str | None] = ContextVar("setline_request_lang", default=None)


def plural(n: int) -> str:
    """« s » au-delà de un : « 3 éléments », « 1 élément », jamais « élément(s) »."""
    return "s" if n > 1 else ""


def clean(value: str | None) -> str | None:
    return value if value in LANGS else None


def lang_of(user=None, *, fallback_to_request: bool = True) -> str:
    """Langue d'une personne : celle de son compte, sinon celle de l'écran, sinon le français.

    `fallback_to_request=False` pour quelqu'un d'autre que la personne qui fait la requête : on
    ne lui prête pas la langue de l'écran d'un autre."""
    account = clean(getattr(user, "language", None))
    if account:
        return account
    if fallback_to_request:
        return clean(REQUEST_LANG.get()) or "fr"
    return "fr"


#: Modèles français → anglais. Les valeurs entre accolades sont des noms (projet, personne,
#: séance) ou des dates, gardés tels quels.
EN: dict[str, str] = {
    # Champs cibles de l'import de planning (1.2.0, tri du 16/12) ; Nom, Début, Fin, Avancement,
    # Équipe et Responsable ont déjà leur anglais plus bas
    "Identifiant": "ID",
    "Niveau ou WBS": "Level or WBS",
    "Durée": "Duration",
    "Jalon": "Milestone",
    "Prédécesseurs": "Predecessors",
    "Début réel": "Actual start",
    "Fin réelle": "Actual end",
    # Compte rendu de l'import de planning, ligne par ligne (1.2.1, revue de code de la 1.2.0)
    "nom manquant": "name missing",
    "aucune date (début ou fin)": "no date (start or end)",
    "{field} illisible ({value})": "{field} unreadable ({value})",
    "prédécesseur illisible ({error}), liens ignorés": "unreadable predecessor ({error}), links ignored",
    "avancement {progress} ramené entre 0 et 100": "progress {progress} brought back between 0 and 100",
    "regroupement de niveau {level} retiré, ses tâches rejoignent la phase": "level {level} grouping removed, its tasks join the phase",
    "début déduit : fin moins 5 jours ouvrés": "start deduced: end minus 5 working days",
    "fin déduite : début plus 5 jours ouvrés": "end deduced: start plus 5 working days",
    "fin avant le début : fin ramenée au début": "end before start: end brought back to the start",
    "équipe « {team} » inconnue, laissée vide": "team “{team}” unknown, left empty",
    "prédécesseur {ref} introuvable, lien ignoré": "predecessor {ref} not found, link ignored",
    "décalée au {day} pour respecter ses prédécesseurs": "moved to {day} to respect its predecessors",
    "lien depuis « {name} » ignoré : il créait une boucle": "link from “{name}” ignored: it created a loop",
    "{name} n'a pas de rôle sur le projet : il lit ses tâches sans pouvoir les mettre à jour ; donnez-lui un rôle dans Équipe et droits": "{name} has no role on the project: they can read their tasks but not update them; give them a role in Team and rights",
    # Export des temps (1.0.6, constat 1.0.3)
    "Personne": "Person",
    "Tâche": "Task",
    "Jours": "Days",
    "Facturable": "Billable",
    "Commentaire": "Comment",
    "oui": "yes",
    "non": "no",
    # Type du temps (1.1.8)
    "Type": "Type",
    "normal": "normal",
    "astreinte": "on-call",
    "heures supplémentaires": "overtime",
    "intervention": "intervention",
    # --- Notifications : titres ---
    "D-{number} : {subject}": "D-{number}: {subject}",
    "D-{number} : nouvelle demande": "D-{number}: new request",
    "D-{number} : message de {name}": "D-{number}: message from {name}",
    "{name} dépose « {title} »": "{name} submits “{title}”",
    "demande {label}": "request {label}",
    "le projet est créé": "the project has been created",
    "Ce lien est valable une seule fois. Cliquez pour ouvrir votre session.": "This link works only once. Click to open your session.",
    "Cette page est ouverte par l'adresse {used}, mais Setlines est réglé sur {wanted} : après le clic, votre navigateur sera renvoyé vers cette autre adresse et bloqué. Ouvrez Setlines par cette dernière, ou demandez à votre administrateur de corriger SETLINE_PUBLIC_URL.": "This page was opened through {used}, but Setlines is set to {wanted}: after the click your browser would be sent to that other address and blocked. Open Setlines through that one, or ask your administrator to fix SETLINE_PUBLIC_URL.",
    "Se connecter": "Sign in",
    "Invitation : {meeting}": "Invitation: {meeting}",
    "Action confiée : {action}": "Action assigned: {action}",
    "Tâche confiée : {task}": "Task assigned: {task}",
    "{project} · par {person}, du {start} au {end}": "{project} · by {person}, from {start} to {end}",
    "Story bloquée : {story}": "Story blocked: {story}",
    "Compte rendu : {meeting}": "Minutes: {meeting}",
    "Action en retard : {action}": "Overdue action: {action}",
    "Date protégée menacée : {milestone}": "Protected date at risk: {milestone}",
    "Grosse mer : {project}": "Rough sea: {project}",
    "La météo du projet est en « grosse mer ».": "The project's weather is rough sea.",
    "La météo du projet est passée de « {before} » à « grosse mer » (par {person}).": "The project's weather went from '{before}' to 'rough sea' (by {person}).",
    "Arbitrage en retard : {question}": "Overdue decision: {question}",
    "Accord demandé : {project}": "Sponsor approval requested: {project}",
    "Fin reculée : {project}": "End date pushed back: {project}",
    "{days} jours après la référence, par {person}. Motif : {reason}": "{days} days after the baseline, by {person}. Reason: {reason}",
    "Arbitrage toujours attendu : {question}": "Decision still awaited: {question}",
    "Arbitrage en souffrance : {question}": "Decision long overdue: {question}",
    "Arbitrage remonté au niveau au-dessus : {question}": "Decision escalated to the level above: {question}",
    "Arbitrage à rendre : {question}": "Decision to make: {question}",
    "Arbitrage rendu : {option}": "Decision made: {option}",
    "Arbitrage renvoyé en instance : {question}": "Decision referred to a meeting: {question}",
    "{person} vous mentionne": "{person} mentioned you",
    "{person} écrit sur {label}": "{person} wrote on {label}",
    "{person} demande un point sur {label}": "{person} asks for a check-in on {label}",
    "Point demandé par {name}": "Check-in requested by {name}",
    "Échecs de connexion répétés sur le compte de {person}": "Repeated sign-in failures on {person}’s account",
    "Échecs de connexion inhabituels dans l'organisation": "Unusual sign-in failures in the organisation",
    # --- Notifications : textes ---
    "Votre demande « {title} » est maintenant {label}.": "Your request “{title}” is now {label}.",
    "Votre demande « {title} » est maintenant {label}.\n\n{comment}": "Your request “{title}” is now {label}.\n\n{comment}",
    "Votre demande « {title} » est devenue le projet « {project} », en préparation. Vous pouvez le suivre dans Setlines.": "Your request “{title}” has become the project “{project}”, in preparation. You can follow it in Setlines.",
    "Votre demande « {title} » est devenue le projet « {project} », en préparation. Vous en êtes le référent métier : vous suivez ce projet pour le métier, vous lisez son budget et écrivez dans ses échanges.": "Your request “{title}” has become the project “{project}”, in preparation. You are its business referent: you follow this project for the business, read its budget and write in its discussions.",
    "Votre demande « {title} » est devenue le projet « {project} », en préparation. Vous en êtes le référent métier : vous suivez ce projet pour le métier, vous écrivez dans ses échanges.": "Your request “{title}” has become the project “{project}”, in preparation. You are its business referent: you follow this project for the business and write in its discussions.",
    "Votre demande « {title} » est devenue le projet « {project} », en préparation. Vous le suivez en lecture.": "Your request “{title}” has become the project “{project}”, in preparation. You follow it read-only.",
    "{project} · {day} à {time} · {location}": "{project} · {day} at {time} · {location}",
    "{project} · {day} à {time}": "{project} · {day} at {time}",
    "{project} · échéance le {day}": "{project} · due {day}",
    "{project} · séance du {day}": "{project} · meeting of {day}",
    "{project} · échéance du {day}": "{project} · due {day}",
    "{project} · prévue le {day}, due le {due}": "{project} · planned for {day}, due {due}",
    "{project} · demandé par {person} · attendu le {day}": "{project} · requested by {person} · expected by {day}",
    "{project} · {person} n'a pas répondu, attendu le {day}": "{project} · {person} has not replied, expected by {day}",
    "{project} · attendu de {person} depuis le {day}, demandé par {requester}": "{project} · awaited from {person} since {day}, requested by {requester}",
    "{project} · sans réponse {days} jours après le {day}": "{project} · no reply {days} days after {day}",
    "{project} · demandé par {person} · pour le {day}": "{project} · requested by {person} · for {day}",
    "{project} · par {person} · {note}": "{project} · by {person} · {note}",
    "{project} · par {person}": "{project} · by {person}",
    "{count} échecs en moins de {minutes} minutes. Si ce n'est pas {person}, fermez ses sessions depuis Réglages › Sécurité.": "{count} failures in under {minutes} minutes. If it is not {person}, close their sessions from Settings › Security.",
    "{count} échecs en moins de {minutes} minutes. Le détail est dans Réglages › Sécurité.": "{count} failures in under {minutes} minutes. Details are in Settings › Security.",
    # Import de listes (0.2.2, rejeu du 18/11 : organisation anglaise)
    "Courriel invalide": "Invalid email",
    "Nom manquant": "Name missing",
    "Courriel en double": "Duplicate email",
    "Déjà membre": "Already a member",
    "Déjà membre, compte laissé tel quel (non appliqués : {list})": "Already a member, account left unchanged (not applied: {list})",
    # 0.2.6 (N24) : mise à jour et annulation d'un import de personnes
    "Déjà membre, rien à changer": "Already a member, nothing to change",
    "administrateur : rôle laissé tel quel": "administrator: role left unchanged",
    "fonction « {title} »": "job title “{title}”",
    "équipe « {team} » ajoutée": "team “{team}” added",
    "{name} : accès désactivé (une connexion a déjà eu lieu)": "{name}: access deactivated (already signed in)",
    "{name} : accès retiré": "{name}: access removed",
    "{name} : rôle, fonction et équipe d'avant rendus": "{name}: previous role, job title and team restored",
    "rôle": "role",
    "fonction": "job title",
    "équipe": "team",
    "lecteur": "reader",
    "contributeur": "contributor",
    "responsable": "manager",
    "pilote": "lead",
    "Rôle inconnu : lecteur, contributeur, responsable ou pilote": "Unknown role: reader, contributor, manager or lead",
    "rôle « {role} » sur toute l'organisation": "role “{role}” across the whole organisation",
    "équipe « {team} » inconnue, ignorée": "team “{team}” unknown, ignored",
    "Vous ne pouvez créer de projet dans aucun portefeuille": "You cannot create a project in any portfolio",
    "Portefeuille « {name} » inconnu ou non autorisé": "Portfolio “{name}” unknown or not allowed",
    "Direction « {name} » inconnue ou sans portefeuille autorisé": "Department “{name}” unknown or with no allowed portfolio",
    "Indiquez le portefeuille ou la direction": "Give the portfolio or the department",
    "Nom trop court": "Name too short",
    "Déjà dans ce portefeuille": "Already in this portfolio",
    "{label} illisible : « {value} » (jj/mm/aaaa attendu)": "{label} unreadable: “{value}” (dd/mm/yyyy or yyyy-mm-dd expected)",
    "La fin précède le début": "The end is before the start",
    "Statut inconnu : en préparation, en cours, suspendu, terminé ou arrêté": "Unknown status: in preparation, in progress, suspended, done or stopped",
    "Météo inconnue : calme, houle ou grosse mer": "Unknown weather: calm, swell or rough",
    "{label} illisible : « {value} » ({error}), montant positif attendu": "{label} unreadable: “{value}” ({error}), positive amount expected",
    "séparateurs incohérents": "inconsistent separators",
    "Avancement illisible : « {value} », un pourcentage attendu": "Progress unreadable: “{value}”, a percentage expected",
    "Avancement entre 0 et 100 % attendu, pas « {value} »": "Progress between 0 and 100% expected, not “{value}”",
    "dates absentes": "dates missing",
    "date de début absente": "start date missing",
    "date de fin absente": "end date missing",
    " · {absent} : du {start} au {end}": " · {absent}: from {start} to {end}",
    "Nom": "Name",
    "Courriel": "Email",
    "Fonction": "Job title",
    "Rôle": "Role",
    "Équipe": "Team",
    "Portefeuille": "Portfolio",
    "Direction": "Department",
    "Chef de projet": "Project manager",
    "Début": "Start",
    "Fin": "End",
    "Date de début": "Start date",
    "Date de fin": "End date",
    "Budget prévu": "Planned budget",
    "Engagé": "Committed",
    "Consommé": "Spent",
    "Avancement": "Progress",
    "Statut": "Status",
    "Météo": "Weather",
    "Objectif": "Objective",
    "Description et objectif": "Description and objective",
    # Projection d'un projet (verdict composé par le serveur)
    "Le projet tient son rythme.": "The project is keeping pace.",
    "Le projet avance moins vite que prévu.": "The project is progressing more slowly than planned.",
    "En retard sur le prévu à ce jour, mais à ce rythme la fin est tenue.": "Behind the plan to date, but at this pace the end date holds.",
    "Trop tôt pour projeter.": "Too early to project.",
    "Le travail a commencé avant la date prévue : rien à projeter encore.": "Work started before the planned date: nothing to project yet.",
    "À ce rythme, la fin glisse d'environ {weeks} semaines.": "At this pace, the end slips by about {weeks} weeks.",
    "Léger retard : à ce rythme, la fin glisse de {days} jours.": "Slightly behind: at this pace, the end slips by {days} days.",
    "{verdict} Le coût dérive : l'engagé dépasse la valeur produite.": "{verdict} Cost is drifting: committed exceeds earned value.",
    # Statuts d'une demande (valeurs de « demande {label} »)
    "déposée": "submitted",
    "en instruction": "under review",
    "à arbitrer": "awaiting a decision",
    "acceptée": "accepted",
    "refusée": "rejected",
    "en attente": "on hold",
    "retirée": "withdrawn",
    # --- Courriels ---
    "[Setlines] {title}": "[Setlines] {title}",
    "Répondez à ce courriel : votre réponse s'ajoute au fil.": "Reply to this email: your reply is added to the thread.",
    "Voici ce qui s'est passé dans Setlines depuis votre dernier résumé :": "Here is what happened in Setlines since your last summary:",
    "Réglez ce que vous recevez depuis le centre de notifications.": "Choose what you receive from the notification centre.",
    "[Setlines] Votre résumé : {count} nouveauté": "[Setlines] Your summary: {count} update",
    "[Setlines] Votre résumé : {count} nouveautés": "[Setlines] Your summary: {count} updates",
    "Connexion à Setlines": "Signing in to Setlines",
    "Bonjour {name},\n\nVotre organisation demande de vous connecter à Setlines avec « {provider} » : utilisez ce bouton sur la page de connexion.\n\nSi vous n'avez rien demandé, ignorez ce message.": "Hello {name},\n\nYour organisation asks you to sign in to Setlines with “{provider}”: use that button on the sign-in page.\n\nIf you did not ask for anything, ignore this message.",
    "Votre lien de connexion à Setlines": "Your Setlines sign-in link",
    "Bonjour {name},\n\nPour vous connecter à Setlines, ouvrez ce lien (valable {minutes} minutes, une seule fois) :\n\n{link}\n\nSi vous n'avez rien demandé, ignorez ce message.": "Hello {name},\n\nTo sign in to Setlines, open this link (valid for {minutes} minutes, once only):\n\n{link}\n\nIf you did not ask for anything, ignore this message.",
    "{inviter} vous invite sur le projet « {project} »": "{inviter} invites you to the project “{project}”",
    "Bonjour {name},\n\n{inviter} vous invite à suivre le projet « {project} » dans Setlines, jusqu'au {day}.\n\nPour vous connecter (lien valable {minutes} minutes) :\n{link}\n\nEnsuite, demandez un nouveau lien depuis la page de connexion avec votre adresse.": "Hello {name},\n\n{inviter} invites you to follow the project “{project}” in Setlines, until {day}.\n\nTo sign in (link valid for {minutes} minutes):\n{link}\n\nAfter that, ask for a new link from the sign-in page with your address.",
    "Bienvenue dans Setlines ({organisation})": "Welcome to Setlines ({organisation})",
    "Invitation à rejoindre « {organisation} »": "Invitation to join “{organisation}”",
    "Bonjour,\n\n« {organisation} » vous invite à rejoindre son espace dans Setlines. Rien ne vous y est ouvert sans votre accord : connectez-vous comme d'habitude, puis acceptez ou refusez l'invitation.\n\n{url}\n\nSi vous ne connaissez pas cette organisation, refusez-la.": "Hello,\n\n“{organisation}” invites you to join its Setlines workspace. Nothing is opened to you there without your agreement: sign in as usual, then accept or decline the invitation.\n\n{url}\n\nIf you do not know this organisation, decline it.",
    "Bonjour {name},\n\nVotre compte Setlines est ouvert. Pour vous connecter (lien valable {minutes} minutes, une seule fois) :\n{link}\n\nEnsuite, demandez un nouveau lien depuis la page de connexion avec votre adresse.": "Hello {name},\n\nYour Setlines account is open. To sign in (link valid for {minutes} minutes, once only):\n{link}\n\nAfter that, ask for a new link from the sign-in page with your address.",
    "{person} partage des documents avec vous": "{person} is sharing documents with you",
    "Bonjour {name},\n\n{person} vous donne accès au dossier « {folder} » du projet « {project} » jusqu'au {day}.\n\n{link}\n\nUn code vous sera envoyé à cette adresse pour l'ouvrir.": "Hello {name},\n\n{person} gives you access to the folder “{folder}” of the project “{project}” until {day}.\n\n{link}\n\nA code will be sent to this address to open it.",
    "Votre code d'accès aux documents partagés": "Your access code for the shared documents",
    "Votre code : {code}\n\nValable {minutes} minutes.": "Your code: {code}\n\nValid for {minutes} minutes.",
    # --- Hypothèses de l'Arbitrage et escalade des décisions (0.1.12, N30) ---
    "Capacité ajustée sur {months} mois (congés, renforts) : {teams} ; les autres mois gardent la capacité habituelle.": "Capacity adjusted over {months} months (leave, reinforcements): {teams}; the other months keep the usual capacity.",
    "Capacité identique chaque mois : aucun congé ni renfort saisi.": "Same capacity every month: no leave or reinforcement entered.",
    "de {a} à {b} % selon l'équipe": "from {a} to {b}% depending on the team",
    "Réserve pour l'activité courante déduite : {label}.": "Reserve for day-to-day work deducted: {label}.",
    "Maintenance et demandes récurrentes déduites chaque mois : {teams}.": "Maintenance and recurring requests deducted every month: {teams}.",
    "{n} projet(s) attendent la fin d'un autre (dépendances entre projets).": "{n} project(s) wait for another one to finish (dependencies between projects).",
    "Aucune dépendance entre projets déclarée : seuls les liens entre tâches comptent.": "No dependency between projects declared: only the links between tasks count.",
    "{n} projet(s) sans charge déclarée : ils gardent leurs dates et ne consomment pas de capacité.": "{n} project(s) with no declared workload: they keep their dates and use no capacity.",
    "Les tâches confiées à un prestataire ne consomment pas la capacité interne.": "Tasks assigned to a vendor do not use internal capacity.",
    "{n} projet(s) non visibles pour vous pèsent sur la capacité, sans que leurs dates soient montrées.": "{n} project(s) you cannot see weigh on capacity, without their dates being shown.",
    "Budget restant réparti par exercice au prorata de la charge placée ; sans charge, à parts égales sur la durée.": "Remaining budget spread by year in proportion to the workload placed; with no workload, in equal parts over the duration.",
    "{project} · {who} n'a pas répondu, attendu le {due}": "{project} · {who} has not replied, expected on {due}",
    "{project} · attendu de {who} depuis le {due}, demandé par {by} · {where}": "{project} · expected from {who} since {due}, requested by {by} · {where}",
    "{project} · sans réponse {n} jours après le {due} · {where} · le niveau au-dessus est prévenu": "{project} · no reply {n} days after {due} · {where} · the next level up has been told",
    "{project} · sans réponse {n} jours après le {due} · {where}": "{project} · no reply {n} days after {due} · {where}",
    "inscrit au Copil du {date}": "added to the steering committee of {date}",
    "à inscrire au prochain Copil": "to be added to the next steering committee",
    # --- Profils de la démonstration anglaise (lot SC, rc.21.1) ---
    "Administrateur": "Administrator",
    "Pilote": "Lead",
    "Responsable": "Manager",
    "Contributeur": "Contributor",
    "Lecteur": "Reader",
    "toute l'organisation": "the whole organisation",
    "portefeuille {name}": "{name} portfolio",
    "Lecteur · tous les projets ouverts": "Reader · all open projects",
    "Aucun projet": "No project",
    "Votre espace Setlines est prêt": "Your Setlines workspace is ready",
    "Bonjour {name},\n\nL'espace « {organisation} » vous attend sur Setlines. Vous en êtes l'administrateur.\n\nPour vous connecter (lien valable {minutes} minutes, une seule fois) :\n\n{link}\n\nEnsuite, demandez un nouveau lien depuis la page de connexion avec votre adresse.": "Hello {name},\n\nThe “{organisation}” workspace is waiting for you on Setlines. You are its administrator.\n\nTo sign in (link valid for {minutes} minutes, once only):\n\n{link}\n\nAfter that, ask for a new link from the sign-in page with your address.",
    "\n\nLes liens de connexion partent de l'adresse {sender} : ajoutez-la à vos expéditeurs autorisés, pour qu'ils n'arrivent pas dans les courriels indésirables.": "\n\nSign-in links come from {sender}: add it to your safe senders so they do not end up in junk mail.",
    # Agenda et contrôle de qualité (0.2.1, L3)
    "Jalon · {name}": "Milestone · {name}",
    "Jalon protégé · {name}": "Protected milestone · {name}",
    "Échéance · {name}": "Due · {name}",
    "Action · {name}": "Action · {name}",
    "Début · {name}": "Start · {name}",
    "Fin · {name}": "End · {name}",
    "Plan · {name}": "Plan · {name}",
    "Comité · {name}": "Committee · {name}",
    "Inter-sprint": "Inter-sprint",
    "Jalon du plan": "Plan milestone",
    "Copil": "Steering committee",
    "Coproj": "Project committee",
    "Point d'équipe": "Team check-in",
    "{kind} du {day}": "{kind} of {day}",
    "Aucune demande d'origine": "No originating request",
    "Aucun jalon après cette tâche dans le planning": "No milestone after this task in the schedule",
    "Aucune story liée": "No linked story",
    "Aucune décision enregistrée pour ce projet": "No decision recorded for this project",
    # Décisions rejouables (0.2.1, contre-vérification)
    "Planning exporté en PDF": "Schedule exported as PDF",
    "Planning exporté en image": "Schedule exported as an image",
    "Planning exporté en Excel": "Schedule exported to Excel",
    "Support d'instance exporté en PDF": "Meeting pack exported as PDF",
    "Support d'instance exporté en PowerPoint": "Meeting pack exported to PowerPoint",
    "Commandes et factures exportées en CSV": "Orders and invoices exported as CSV",
    "Dossier du projet exporté en PDF": "Project file exported as PDF",
    "Dossier du programme exporté en PDF": "Programme file exported as PDF",
    "Dossier de comité exporté en PDF": "Committee file exported as PDF",
    "Tableau de bord du portefeuille exporté en PDF": "Portfolio dashboard exported as PDF",
    # Journal : connexions et exports encore en français (vérification des profils, 1.1.3)
    "Connexion : {name}": "Sign-in: {name}",
    "Carte du portefeuille exportée en CSV": "Portfolio map exported as CSV",
    "Demandes exportées en CSV": "Requests exported as CSV",
    "Liste des projets exportée en CSV": "Project list exported as CSV",
    "Registre des décisions exporté en CSV": "Decision log exported as CSV",
    "Budget exporté en Excel": "Budget exported to Excel",
    "Budget du portefeuille exporté en Excel": "Portfolio budget exported to Excel",
    "Plan pluriannuel exporté en PDF": "Multi-year plan exported as PDF",
    "Plan pluriannuel exporté en PowerPoint": "Multi-year plan exported to PowerPoint",
    "Planning exporté pour MS Project": "Schedule exported for MS Project",
    "Comparaison de scénarios Arbitrage exportée en Excel": "Arbitrage scenario comparison exported to Excel",
    "Scénario Arbitrage en cours exporté en Excel (non enregistré)": "Current Arbitrage scenario exported to Excel (not saved)",
    "Dossier de comité exporté en Excel": "Committee file exported to Excel",
    "protégé · ": "protected · ",
    "{n} j de marge": "{n} d of slack",
    "dépassé de {n} j": "overrun by {n} d",
    "Prenez une tâche libre ou confiez la vôtre ; le reste de l'affectation revient au responsable du projet": "Take a free task or hand over your own; other assignments are up to the project manager",
    " et {n} autre(s)": " and {n} more",
    "{n} projet(s) depuis : {names}.": "{n} project(s) since: {names}.",
    "Aucun projet visible pour vous n'était planifié ce jour-là.": "No project visible to you was planned that day.",
    "Sur les {n} projets planifiés ce jour-là, {held} tiennent la date prévue": "Of the {n} projects planned that day, {held} hold their planned date",
    "Sur les {n} projets planifiés ce jour-là, {held} tient la date prévue": "Of the {n} projects planned that day, {held} holds its planned date",
    " (et {n} autre(s))": " (and {n} more)",
    "« {name} » a glissé de {weeks} semaine(s){more}": "“{name}” slipped by {weeks} week(s){more}",
    "{n} projets arrêtés ou suspendus depuis": "{n} projects stopped or suspended since",
    "{n} projet arrêté ou suspendu depuis": "{n} project stopped or suspended since",
    " Conflits sur dates protégées : {then} → {now}.": " Conflicts on protected dates: {then} → {now}.",
    " Conflits sur dates protégées inchangés ({n}).": " Conflicts on protected dates unchanged ({n}).",
    "Calcul changé": "Calculation changed",
    "Décision": "Decision",
    "Projet ajouté": "Project added",
    "Projet": "Project",
    "{n} arbitrage(s) validé(s) depuis, le dernier le {day}.": "{n} prioritisation(s) confirmed since, the latest on {day}.",
    "« {name} » arrêté depuis la décision.": "“{name}” stopped since the decision.",
    "« {name} » suspendu depuis la décision.": "“{name}” suspended since the decision.",
    "« {name} » terminé depuis la décision.": "“{name}” completed since the decision.",
    "Pas d'objectif : à quoi sert ce projet ?": "No objective: what is this project for?",
    "Pas de responsable désigné": "No manager appointed",
    "Dates de début ou de fin manquantes": "Start or end date missing",
    "La fin est avant le début": "The end is before the start",
    "Date de fin dépassée ({day}) à {progress} % : replanifier ou clore": "End date passed ({day}) at {progress}%: replan or close",
    "Avancement à 100 % : le projet peut être clos": "Progress at 100%: the project can be closed",
    "Démarré depuis plus de six semaines, avancement à 0 %": "Started more than six weeks ago, progress at 0%",
    "Aucune mise à jour depuis {n} jours : projet en tunnel ?": "No update for {n} days: is the project out of sight?",
    "Aucune météo renseignée": "No weather entered",
    "Pas de planning : les alertes de retard restent aveugles": "No schedule: delay alerts cannot see anything",
    "Des dépenses engagées sans budget prévu": "Committed spending with no planned budget",
    "Engagé supérieur au prévu (+{over} %)": "Committed above plan (+{over}%)",
    "Réalisé (factures) supérieur au prévu": "Actual (invoices) above plan",
    " et {n} autres": " and {n} more",
    "1 tâche échue non terminée : {names}": "1 overdue task not finished: {names}",
    "{n} tâches échues non terminées : {names}{more}": "{n} overdue tasks not finished: {names}{more}",
    "Jalon protégé « {name} » prévu après sa date due ({day})": "Protected milestone “{name}” planned after its due date ({day})",
    "Jalon « {name} » passé ({day}) et non coché": "Milestone “{name}” passed ({day}) and not ticked",
    # Passkeys (0.7.0)
    "Passkey ajoutée à votre compte": "Passkey added to your account",
    "Passkey retirée de votre compte": "Passkey removed from your account",
    "Une passkey « {key} » a été ajoutée à votre compte Setlines.": "A passkey “{key}” was added to your Setlines account.",
    "La passkey « {key} » a été retirée de votre compte Setlines.": "The passkey “{key}” was removed from your Setlines account.",
    "Bonjour {name},\n\n{what}\n\nSi vous n'êtes pas à l'origine de ce changement, ouvrez Setlines, retirez la passkey inconnue et fermez vos sessions dans « Mes sessions ».": "Hello {name},\n\n{what}\n\nIf you did not make this change, open Setlines, remove the unknown passkey and close your sessions in “My sessions”.",
}


MONTHS_EN = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def day_text(day, lang: str = "fr") -> str:
    """Une date lisible : 02/10/2026 en français, 2 Oct 2026 en anglais."""
    if lang == "en":
        return f"{day.day} {MONTHS_EN[day.month - 1]} {day.year}"
    return f"{day:%d/%m/%Y}"


def t(lang: str | None, template: str, **values) -> str:
    """Le modèle dans la langue voulue, rempli. Un modèle sans anglais reste en français."""
    text = EN.get(template, template) if lang == "en" else template
    return text.format(**values) if values else text


@cache
def _patterns() -> list[tuple[re.Pattern, str, str]]:
    """Modèles à valeurs, du plus précis (le plus de texte fixe) au moins précis."""
    out = []
    for fr, en in EN.items():
        if "{" not in fr:
            continue
        parts = re.split(r"(\{\w+\})", fr)
        fixed = sum(len(p) for p in parts if not p.startswith("{"))
        regex = "".join(
            f"(?P<{p[1:-1]}>.+?)" if p.startswith("{") and p.endswith("}") else re.escape(p)
            for p in parts
        )
        out.append((re.compile(f"^{regex}$", re.DOTALL), en, fr, fixed))
    out.sort(key=lambda x: -x[3])
    return [(p, en, fr) for p, en, fr, _ in out]


def translate(text: str | None, lang: str | None, keep: tuple[str, ...] = ()) -> str | None:
    """Un texte composé en français (d'après un modèle d'`EN`), dans la langue voulue.

    Les valeurs reconnues (un statut, un sujet) se traduisent à leur tour ; un nom propre ou un
    texte libre reste tel quel. Un texte qu'aucun modèle ne reconnaît reste en français. Les
    valeurs nommées dans `keep` ne se traduisent jamais : un nom saisi (une équipe « Durée »)
    garde sa forme même s'il ressemble à un libellé connu (relecture de la 1.2.1)."""
    if text is None or lang != "en":
        return text
    if text in EN:
        return EN[text]
    for pattern, en, _fr in _patterns():
        m = pattern.match(text)
        if m:
            values = {
                k: v if k in keep else EN.get(v) or (translate(v, lang) if " " in v else v)
                for k, v in m.groupdict().items()
            }
            return en.format(**values)
    return text
