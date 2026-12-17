# Codes d'erreur stables de l'API

Produit par `backend/scripts/codes_erreur.py` depuis le registre gelé `backend/app/core/error_codes.py` (0.8.1). Tout refus de l'API répond `{"detail": "texte", "code": "…", "field": "…"}` : un client teste le `code`, qui ne change plus, plutôt que le texte, qui peut être reformulé. Un refus sans code propre porte celui de son statut (`not_found`, `forbidden`, `conflict`, `invalid`…) ; une saisie invalide, `validation.failed` ; une erreur du serveur, `server_error`.

| Code | Texte (français) | Texte (anglais) |
| --- | --- | --- |
| `absence.not_found` | Absence introuvable | Absence not found |
| `absence_import.headers_invalid` | En-têtes attendus : courriel, début, fin (facultatifs : demi-journée, identifiant) | Expected headers: email, start, end (optional: half day, identifier) |
| `absence_import.too_long` | Fichier trop long : 5 000 absences au plus par import. Découpez-le. | File too long: 5,000 absences at most per import. Split it. |
| `access.end_invalid` | Choisissez une date entre aujourd'hui et un an | Choose a date between today and one year from now |
| `access.end_past` | La fin d'accès doit être dans le futur | The access end date must be in the future |
| `access.members_only` | Jamais pour un invité ni un prestataire : réservé aux membres de l'organisation | Never for a guest or a contractor: members of the organisation only |
| `access.not_found` | Accès introuvable | Access not found |
| `action.edit_forbidden` | Le porteur coche son action ; le responsable du projet la modifie | The owner ticks their action; the project manager edits it |
| `action.not_found` | Action introuvable | Action not found |
| `action.owner_no_access` | Le porteur n'a pas accès au projet | The owner doesn’t have access to the project |
| `admin.keep_one` | Il faut garder au moins un administrateur | You must keep at least one administrator |
| `admin.last_one` | Dernier administrateur : nommez-en un autre | Last administrator: appoint another one |
| `agile.cards_revealed` | Les cartes sont déjà retournées | The cards have already been revealed |
| `agile.end_before_start` | La fin précède le début | The end is before the start |
| `agile.facilitator_restarts_round` | L'animateur relance le tour | The facilitator restarts the round |
| `agile.facilitator_reveals_cards` | L'animateur retourne les cartes | The facilitator reveals the cards |
| `agile.level_subtasks` | Un seul niveau de sous-tâches | Only one level of subtasks |
| `agile.nobody_voted_yet` | Personne n'a encore voté | Nobody has voted yet |
| `agile.not_found` | Introuvable | Not found |
| `agile.person_outside_team` | Personne hors de l'équipe | Person outside the team |
| `agile.read_only_role` | Votre rôle sur ce projet permet de consulter, pas de faire avancer | Your role on this project lets you view, not update progress |
| `agile.remove_what_wrote` | On retire ce qu'on a écrit | You can only remove what you wrote |
| `agile.sprint_closed` | Ce sprint est clos | This sprint is closed |
| `agile.story_or_task` | Indiquer une story ou une tâche, pas les deux | Specify a story or a task, not both |
| `agile_scale.off` | Agile à l'échelle est coupé dans cette organisation : l'administration le montre dans les réglages de l'organisation (taille Portefeuille, ou module montré) | Agile at scale is turned off in this organisation: an administrator shows it in the organisation settings (Portfolio size, or module shown) |
| `ai.base_url_missing` | Indiquez l'adresse de l'API compatible OpenAI (par exemple http://localhost:11434/v1) | Enter the address of the OpenAI-compatible API (for example http://localhost:11434/v1) |
| `ai.expert_file_invalid` | Ce fichier n'est pas un expert Setlines | This file is not a Setlines expert |
| `ai.expert_name_missing` | Nom de l'expert manquant | Expert name missing |
| `ai.file_too_large` | Fichier trop volumineux | File too large |
| `ai.no_note_convert` | Aucune note à transformer | No note to convert |
| `ai.not_configured` | L'IA n'est pas configurée pour votre organisation : l'administration peut l'activer dans les réglages | AI is not configured for your organisation: administration can enable it in settings |
| `ai.proposal_unreadable` | La proposition de l'IA est illisible : réessayez | The AI’s proposal is unreadable: try again |
| `ai.trial_quota_reached` | Limite de questions de cet essai atteinte pour ce mois : contactez l'équipe Setlines, ou renseignez votre propre clé dans le paramétrage | Question limit for this trial reached for this month: contact the Setlines team, or enter your own key in the configuration |
| `ai.web_search_off` | La recherche web n'est pas activée pour votre organisation, ou demande un expert | Web search is not enabled for your organisation, or requires an expert |
| `alert.not_found` | Alerte introuvable | Alert not found |
| `amendment.empty` | Un avenant change le montant maximum, la fin du marché, ou les deux | An amendment changes the maximum amount, the contract end, or both |
| `amendment.needed` | Sans cet avenant, le marché serait dépassé par ce qui est déjà engagé | Without this amendment, the contract would be exceeded by what is already committed |
| `amendment.not_found` | Avenant introuvable | Amendment not found |
| `amendment.not_latest` | Seul le dernier avenant se retire, pour garder la numérotation | Only the latest amendment can be removed, to keep the numbering |
| `antivirus.memory_low` | Mémoire disponible trop basse pour démarrer l'antivirus (environ 1,3 Go). Confirmez pour le démarrer quand même. | Available memory is too low to start the antivirus (about 1.3 GB). Confirm to start it anyway. |
| `antivirus.not_managed` | L'antivirus de ce serveur ne se règle pas depuis la console | This server’s antivirus can’t be configured from the console |
| `antivirus.request_pending` | Une demande est déjà en cours : attendez qu'elle aboutisse | A request is already in progress: wait for it to finish |
| `antivirus.scan_failed` | Analyse antivirus indisponible : le fichier n'a pas été déposé. Réessayez dans quelques minutes ; si cela persiste, prévenez l'administration. | Antivirus scan unavailable: the file was not uploaded. Try again in a few minutes; if it persists, tell administration. |
| `antivirus.unavailable` | L'antivirus n'est pas disponible sur ce serveur | The antivirus is not available on this server |
| `api.network_forbidden` | Appel hors des réseaux permis | Call from outside the allowed networks |
| `api.rate_limited` | Trop d'appels : réessayez | Too many calls: try again |
| `application.not_found` | Application introuvable | Application not found |
| `application_redirect_address.unknown` | Application ou adresse de retour inconnue | Unknown application or redirect address |
| `arbitrage.choose_proposed_options` | Choisissez une des options proposées | Choose one of the proposed options |
| `arbitrage.confirm_leads_only` | Valider un arbitrage est réservé aux pilotes de toute l'organisation | Confirming a prioritisation is restricted to leads across the whole organisation |
| `arbitrage.inserted_projects_missing` | Créez d'abord les projets insérés (Nouveau projet), puis validez l'arbitrage | First create the inserted projects (New project), then confirm the prioritisation |
| `arbitrage.lead_roles_only` | L’arbitrage est réservé à qui pilote un portefeuille ou l’organisation, ou mène une équipe | Prioritisation is restricted to those who lead a portfolio, the organisation or a team |
| `arbitrage.leads_only` | L’arbitrage est réservé à qui pilote un portefeuille ou l’organisation | Prioritisation is restricted to those who lead a portfolio or the organisation |
| `arbitrage.project_team_only` | Les arbitrages de ce projet sont réservés à son équipe et à ceux qui en suivent les risques | This project's decisions are reserved for its team and for those who follow its risks |
| `arbitrage.recipient_makes_decision` | Seul le destinataire rend cet arbitrage | Only the recipient makes this decision |
| `arbitrage.reinforcement_team_unknown` | Équipe du renfort inconnue | Reinforcement team unknown |
| `arbitrage.slowdown_simulated` | Le ralentissement est une simulation : décalez les dates du projet ou suspendez-le, puis validez l'arbitrage | The slowdown is a simulation: shift the project’s dates or suspend it, then confirm the prioritisation |
| `arbitrage.they_recipient` | C'est déjà le destinataire | They are already the recipient |
| `assistant.demo_reserved_testers` | L'assistant de la démonstration est réservé aux testeurs invités | The demo assistant is reserved for invited testers |
| `assisted_access.already_member` | Cette personne fait déjà partie de l'organisation : un accès accompagné reste distinct | This person is already part of the organisation: an assisted access stays separate |
| `assisted_access.not_found` | Accès accompagné introuvable | Assisted access not found |
| `assisted_access.role_invalid` | Rôle d'un accès accompagné : lecteur ou contributeur | Role of an assisted access: reader or contributor |
| `audio.format_unsupported` | Format audio non reconnu (webm, ogg, mp3, m4a, wav) | Unrecognised audio format (webm, ogg, mp3, m4a, wav) |
| `auth.admin_2fa_required` | Double facteur requis pour administrer l'organisation : activez-le dans « Mes sessions », ou reconnectez-vous avec votre code | Two-factor authentication is required to administer the organisation: turn it on in “My sessions”, or sign in again with your code |
| `auth.link_expired` | Connexion expirée : demandez un nouveau lien | Sign-in expired: request a new link |
| `auth.second_factor_required` | Second facteur requis : saisissez le code de votre application | Second factor required: enter the code from your authenticator app |
| `auth.too_many_attempts` | Trop de tentatives : réessayez dans quelques minutes | Too many attempts: try again in a few minutes |
| `auth.too_many_codes` | Trop de codes erronés : réessayez dans quelques minutes | Too many wrong codes: try again in a few minutes |
| `auth.too_many_requests` | Trop de demandes de connexion : réessayez dans quelques minutes | Too many sign-in requests: try again in a few minutes |
| `backlog.manager_only` | Seul le responsable organise le backlog ; vous faites avancer les stories | Only the manager organises the backlog; you move stories forward |
| `backlog_import.format_unsupported` | Format non pris en charge : déposez l'export CSV de Jira, Linear ou GitHub | Unsupported format: drop the CSV export from Jira, Linear or GitHub |
| `backlog_import.members_only` | La reprise d'un backlog est réservée aux membres de l'organisation | Importing a backlog is reserved for members of the organisation |
| `backup_codes.renew_from_2fa` | Les codes de secours se renouvellent depuis le double facteur | Backup codes are renewed from two-factor authentication |
| `backup_phrase.none_to_confirm` | Aucune phrase de sauvegarde à confirmer | No backup phrase to confirm |
| `backup_phrase.none_to_show` | Aucune phrase de sauvegarde à montrer | No backup phrase to show |
| `base_expert.unknown` | Expert de base inconnu | Unknown base expert |
| `baseline.at_launch` | Projet en préparation : sa référence se pose au lancement | Project in preparation: its baseline is set at launch |
| `baseline.project_closed` | Projet terminé : sa référence ne bouge plus | Project closed: its baseline no longer changes |
| `baseline.reason_missing` | Indiquez le motif : le projet est lancé, sa référence est figée | Give the reason: the project has been launched, its baseline is frozen |
| `benefit.amounts_hidden` | Montants réservés aux responsables, aux pilotes et à la direction | Amounts restricted to managers, leads and senior management |
| `benefit.contractor_hidden` | Les bénéfices du projet ne sont pas ouverts aux prestataires | The project's benefits are not open to contractors |
| `benefit.measured_on_project` | La valeur obtenue se mesure sur le projet, une fois la demande lancée | The value achieved is measured on the project, once the request has been launched |
| `benefit.not_found` | Bénéfice introuvable | Benefit not found |
| `body.arbitrations_off` | Les arbitrages adressés à une instance ne sont pas activés dans cette organisation | Arbitrations addressed to a body are not enabled in this organisation |
| `body.arbitrations_pending` | Des arbitrages attendent la séance de cette instance : rendez-les avant de la retirer ou de couper l'option | Arbitrations are waiting for this body's session: give them before removing the body or turning the option off |
| `body.name_duplicate` | Deux instances ont le même nom | Two bodies have the same name |
| `body.unknown` | Instance inconnue | Unknown body |
| `budget.amounts_hidden` | Les montants de ce projet ne sont pas visibles pour votre rôle | This project's amounts are not visible to your role |
| `budget.detailed_off` | Le budget détaillé n'est pas activé pour votre organisation | The detailed budget is not enabled for your organisation |
| `budget.empty_funding_label` | Libellé du financement vide | Empty funding label |
| `budget.export_empty` | Aucun budget détaillé à exporter | No detailed budget to export |
| `budget.managers_only` | Réservé aux responsables de projet, aux pilotes et à l'administration | Reserved for project managers, leads and administration |
| `budget.programme_on_subprojects` | Le budget d'un programme se saisit sur ses sous-projets | A programme’s budget is entered on its sub-projects |
| `budget.project_not_programme` | Ce projet n'est pas un programme | This project is not a programme |
| `budget.reserved_leads_administration` | Réservé aux pilotes et à l'administration | Reserved for leads and administration |
| `budget.year_duplicate` | Un exercice apparaît deux fois | A financial year appears twice |
| `budget_import.empty` | Le fichier ne contient aucune ligne | The file contains no rows |
| `budget_import.no_sheet` | Aucune feuille « Lignes », « Commandes » ou « Factures » : partez du modèle | No “Lignes”, “Commandes” or “Factures” sheet: start from the template |
| `budget_import.too_long` | Fichier trop long : 5 000 lignes au plus | File too long: 5,000 rows at most |
| `budget_import.workbook_too_large` | Classeur trop volumineux une fois ouvert | Workbook too large once opened |
| `budget_import.xlsx_expected` | Déposez un fichier Excel (.xlsx) | Drop an Excel file (.xlsx) |
| `budget_line.not_found` | Ligne de budget introuvable | Budget line not found |
| `budget_line.other_project` | Ligne de budget d'un autre projet | Budget line belongs to another project |
| `cadence.start_missing` | Cadence sans date de début | The cadence has no start date |
| `calendar.feed_off` | Votre organisation n'autorise pas l'abonnement aux agendas | Your organisation does not allow calendar subscriptions |
| `calendar.not_found` | Agenda introuvable | Calendar not found |
| `calendar.period_too_long` | Période trop longue : deux mois au plus | Period too long: two months at most |
| `capacity.month_past` | Un mois passé ne se réajuste pas | A past month cannot be readjusted |
| `capacity.org_leads_only` | Ajuster la capacité d'un mois est réservé aux pilotes de toute l'organisation | Adjusting a month’s capacity is restricted to leads across the whole organisation |
| `card.unknown` | Carte inconnue | Unknown card |
| `carry_over.not_found` | Report introuvable | Carry-over not found |
| `channel.not_found` | Canal introuvable | Channel not found |
| `channel.org_only` | « Nouveau projet » concerne le canal d'organisation | “New project” applies to the organisation channel |
| `channel.project_confidential` | Projet confidentiel : aucune nouvelle n'en sort vers un canal | Confidential project: no news from it goes out to a channel |
| `checklist.not_found` | Check-list introuvable | Checklist not found |
| `collaboration.action_task` | Cette action a déjà sa tâche | This action already has its task |
| `collaboration.author_edits_message` | Seul l'auteur modifie son message | Only the author edits their message |
| `collaboration.choose_tool` | Choisissez l'outil | Choose the tool |
| `collaboration.client_identifier_required` | L'identifiant du client est nécessaire | The client identifier is required |
| `collaboration.confirmation_code_required` | Code de confirmation requis | Confirmation code required |
| `collaboration.empty_file` | Fichier vide | Empty file |
| `collaboration.empty_message` | Message vide | Empty message |
| `collaboration.file_missing_storage` | Fichier absent du stockage | File missing from storage |
| `collaboration.file_not_image` | Ce fichier n'est pas une image | This file is not an image |
| `collaboration.folder_name_missing` | Nom du dossier manquant | Folder name missing |
| `collaboration.folder_not_shared` | Dossier non partagé avec les prestataires du projet | Folder not shared with the project's contractors |
| `collaboration.github_unreachable` | GitHub injoignable | GitHub unreachable |
| `collaboration.google_workspace_domain` | Domaine Google Workspace attendu, par exemple mairie.fr | Google Workspace domain expected, for example city.gov |
| `collaboration.https_address_expected` | Adresse en https attendue | An https address is expected |
| `collaboration.incorrect_expired_code` | Code incorrect ou expiré | Incorrect or expired code |
| `collaboration.invalid_email_address` | Adresse électronique invalide | Invalid email address |
| `collaboration.password_required` | Mot de passe à renseigner | Password required |
| `collaboration.save_mailbox_first` | Enregistrez d'abord la boîte | Save the mailbox first |
| `collaboration.setlines_folder_storage` | Un dossier de Setlines ou du stockage, l'un des deux | A Setlines folder or a storage folder, one of the two |
| `collaboration.share_read` | Ce partage est en lecture seule | This share is read-only |
| `collaboration.storage_linked_through` | Ce stockage se relie par sa propre page de connexion | This storage is linked through its own sign-in page |
| `collaboration.username_password_refused` | Identifiant ou mot de passe refusé | Username or password refused |
| `collaboration.webdav_password_refused` | Identifiant ou mot de passe refusé par le serveur WebDAV | Username or password refused by the WebDAV server |
| `column.unknown` | Colonne inconnue | Unknown column |
| `column_mapping.unknown` | Colonne inconnue dans la correspondance | Unknown column in the mapping |
| `committee.edit_forbidden` | Ce comité se modifie par son auteur, l'administration ou un pilote de tous ses projets | This committee can be changed by its author, the administration or a lead of all its projects |
| `committee.held` | Ce comité est tenu : une décision s'inscrit désormais au registre du projet | This committee has been held: a decision is now entered in the project register |
| `committee.management_only` | Les comités sont réservés à la direction et aux pilotes | Committees are restricted to management and leads |
| `committee.not_found` | Comité introuvable | Committee not found |
| `committee.prepare_leads_only` | Préparer un comité est réservé aux pilotes | Preparing a committee is restricted to leads |
| `company.unknown` | Entreprise inconnue | Unknown company |
| `compliance.check_forbidden` | Le responsable du projet ou un référent conformité coche les points | The project manager or a compliance referent checks the points |
| `compliance.choose_document_project` | Choisissez un document de ce projet | Choose a document from this project |
| `compliance.choose_template` | Choisissez un modèle | Choose a template |
| `compliance.reason_missing` | Dites en une phrase pourquoi ce point ne s'applique pas | Say in one sentence why this point does not apply |
| `compliance.types_missing` | Choisissez au moins un type de projet | Choose at least one project type |
| `compliance_point.not_found` | Point de conformité introuvable | Compliance point not found |
| `contract.leads_only` | Les marchés sont tenus par les pilotes et l'administration | Contracts are kept by leads and administration |
| `contract.maximum_below_committed` | Le maximum ne peut pas descendre sous ce qui est déjà engagé | The maximum cannot go below what is already committed |
| `contract.maximum_negative` | Le maximum doit rester positif | The maximum must stay positive |
| `contract.no_maximum` | Ce marché n'a pas de maximum : son montant ne se modifie pas par avenant | This contract has no maximum: its amount cannot be changed by amendment |
| `contract.other_supplier` | Ce marché est passé avec un autre fournisseur | This contract was awarded to a different supplier |
| `core.access_expired_removed` | Accès expiré ou retiré | Access expired or removed |
| `core.administrator` | Réservé à l'administrateur | Administrator only |
| `core.api_closed_server` | API fermée sur ce serveur | API closed on this server |
| `core.assisted_access_ended` | Accès accompagné terminé | Assisted access ended |
| `core.cant_delete_yourself` | On ne s'efface pas soi-même | You can’t delete yourself |
| `core.name_doesnt_match` | Le nom ne correspond pas | The name doesn’t match |
| `core.organisation_members` | Réservé aux membres de l'organisation | Organisation members only |
| `core.organisation_suspended` | Organisation suspendue | Organisation suspended |
| `core.origin` | Requête refusée : elle vient d'un autre site | Request refused: it comes from another site |
| `core.sign_required` | Connexion requise | Sign-in required |
| `criteria.duplicate_key` | Deux critères ont la même clé | Two criteria have the same key |
| `criterion.unknown` | Critère inconnu | Unknown criterion |
| `dataset.none` | Aucun jeu d'exemple dans cette organisation | No sample data set in this organisation |
| `dataset.not_empty` | Cette organisation a déjà des données : un jeu ne se charge que si elle est vide | This organisation already has data: a data set can only be loaded when it’s empty |
| `dataset.org_not_empty` | L'organisation a déjà des données : repartez de zéro pour charger un jeu | The organisation already has data: start again from scratch to load a dataset |
| `date.out_of_range` | Date hors de la plage permise | Date outside the allowed range |
| `dates.end_before_start` | La fin ne peut pas précéder le début | The end cannot be before the start |
| `decision.confirmed` | Une décision validée ne se modifie pas : prenez une décision qui la remplace | A confirmed decision can’t be edited: make a new decision that replaces it |
| `decision.not_found` | Décision introuvable | Decision not found |
| `decision.project_not_managed` | Une décision s'inscrit au registre d'un projet du comité que vous faites avancer | A decision is recorded in the log of a committee project you are in charge of |
| `decision_replace.not_found` | Décision à remplacer introuvable | Decision to replace not found |
| `decision_request.body_session_only` | Cet arbitrage est adressé à une instance : il se rend en séance | This arbitration is addressed to a body: it is given in session |
| `decision_request.committee_holder_only` | Seul qui tient le comité et fait avancer le projet le rend | Only whoever holds the committee and moves the project forward gives it |
| `decision_request.committee_session_only` | Cet arbitrage se rend en séance d'un comité de son instance où le projet est inscrit | This arbitration is given in session of a committee of its body where the project is listed |
| `decision_request.due_past` | L'échéance ne peut pas être passée | The due date cannot be in the past |
| `decision_request.not_pending` | Cet arbitrage n'est plus en attente | This prioritisation is no longer pending |
| `decision_request.recipient_missing` | Adressez l'arbitrage à une personne ou à une instance | Address the arbitration to a person or to a body |
| `decision_request.recipient_no_access` | Le destinataire n'a pas accès au projet | The recipient doesn’t have access to the project |
| `decision_request.redirect_forbidden` | Le demandeur ou le responsable du projet change le destinataire | The requester or the project manager changes the recipient |
| `decision_request.self_recipient` | Un arbitrage se demande à une autre personne | A prioritisation is requested from someone else |
| `decision_request.session_only` | Cet arbitrage se rend en séance, au nom de son instance | This arbitration is given in session, in the name of its body |
| `decision_request.withdraw_forbidden` | Le demandeur ou le responsable du projet retire la demande | The requester or the project manager withdraws the request |
| `delivery.milestone_invalid` | La livraison doit être un jalon du projet | The delivery must be a milestone of the project |
| `demonstration.accounts_reset` | Démonstration : les comptes y sont remis à zéro chaque nuit | Demo: accounts are reset every night |
| `demonstration.api_closed` | Démonstration : l'API et les assistants extérieurs y sont fermés | Demo: the API and external assistants are closed here |
| `demonstration.dataset_fixed` | La démonstration publique a son propre jeu | The public demo has its own data set |
| `demonstration.invitation_only` | Démonstration sur invitation : ouvrez votre lien | Demo by invitation: open your link |
| `demonstration.model_unknown` | Modèle hors de la liste de la démonstration | Model not in the demo list |
| `demonstration.reset_confirm` | La remise à zéro efface tout ce qui a été fait dans la démonstration depuis la nuit. Confirmez. | The reset erases everything done in the demo since last night. Please confirm. |
| `demonstration.style_in_menu` | Démonstration : choisissez votre style dans le menu du compte (« Affichage ») | Demo: choose your style from the account menu (“Display”) |
| `demonstration.try_setting` | Démonstration : passez par « Essayer un réglage », dans le menu du compte | Demo: use “Try a setting”, in the account menu |
| `department.not_found` | Direction introuvable | Department not found |
| `department_portfolio.not_found` | Direction ou portefeuille introuvable | Department or portfolio not found |
| `dependency.ends_invalid` | Un lien relie deux tâches ou jalons | A link connects two tasks or milestones |
| `dependency.manager_only` | Seul le responsable du projet modifie les liens | Only the project manager edits the links |
| `dependency.not_found` | Dépendance introuvable | Dependency not found |
| `deputy.not_member` | Le suppléant est un membre de l'organisation | The deputy must be a member of the organisation |
| `deputy.self` | Une personne ne se remplace pas elle-même | A person cannot stand in for themselves |
| `directory_group.admin_confirm` | Ce groupe donnerait l'administration de l'organisation : confirmez-le | This group would give administration of the organisation: please confirm |
| `directory_group.target_missing` | Reliez le groupe à un rôle ou à une équipe | Link the group to a role or a team |
| `discussions.demo_locked` | Démonstration partagée : le réglage des discussions n'y change pas | Shared demo: the discussions setting can’t be changed here |
| `discussions.internal_only` | Discussions internes : aucun outil n'est délégué | Internal discussions: no tool is delegated |
| `document.delete_forbidden` | L'auteur ou le responsable retire un document | The author or the manager removes a document |
| `document.not_found` | Document introuvable | Document not found |
| `document.version_outdated` | Ce n'est plus la dernière version | This is no longer the latest version |
| `domain.other_organisation` | Cette adresse est déjà rattachée à une autre organisation | This address is already linked to another organisation |
| `domain.unknown` | Domaine inconnu | Unknown domain |
| `envelope.leads_only` | Les AP et enveloppes sont tenues par les pilotes et l'administration | Programme authorisations and envelopes are kept by pilots and administrators |
| `envelope.none` | Aucune AP ni enveloppe sur ce projet | No programme authorisation or envelope on this project |
| `envelope.programme_only` | L'enveloppe pluriannuelle se porte sur un programme | A multi-year envelope applies to a programme |
| `epic.not_found` | Épic introuvable | Epic not found |
| `epic_project.unknown` | Épic inconnu dans ce projet | Unknown epic in this project |
| `expert.not_found` | Expert introuvable | Expert not found |
| `expired_directory_token.unknown` | Jeton d'annuaire inconnu ou expiré | Unknown or expired directory token |
| `export.auditor_forbidden` | L'auditeur n'exporte pas les données | The auditor does not export data |
| `favourite.not_found` | Favori introuvable | Favourite not found |
| `feature.not_found` | Feature introuvable | Feature not found |
| `feature.other_increment` | Les deux features sont du même incrément | Both features must be in the same increment |
| `feature.self_dependency` | Une feature ne dépend pas d'elle-même | A feature does not depend on itself |
| `feature_programme.unknown` | Feature inconnue dans ce programme | Unknown feature in this programme |
| `feedback.not_found` | Retour introuvable | Feedback not found |
| `file.missing_in_storage` | Le fichier n'est plus au stockage | The file is no longer in storage |
| `file.not_found` | Fichier introuvable | File not found |
| `folder.into_itself` | Un dossier ne se range pas en lui-même | A folder can’t be moved into itself |
| `folder.not_found` | Dossier introuvable | Folder not found |
| `funding.not_found` | Financement introuvable | Funding not found |
| `github.not_configured` | GitHub n'est pas configuré : renseignez SETLINE_GITHUB_TOKEN et SETLINE_GITHUB_REPO | GitHub isn’t configured: set SETLINE_GITHUB_TOKEN and SETLINE_GITHUB_REPO |
| `governance.audio_deleted` | L'audio a été supprimé | The audio has been deleted |
| `governance.decision_empty` | La décision est vide | The decision is empty |
| `governance.decision_replaced` | Cette décision est déjà remplacée | This decision has already been replaced |
| `governance.material_locked` | Le support est déjà figé | The material is already locked |
| `governance.minutes_confirmed` | Le compte rendu est validé | The minutes are confirmed |
| `governance.name_body` | Nommez l'instance | Name the body |
| `governance.no_subscription` | Aucun abonnement | No subscription |
| `group.ccas_single` | Commune et CCAS : un seul membre, le CCAS | Town and social action centre: a single member, the centre |
| `group.lead_is_member` | La tête du groupe n'en est pas membre | The group's lead cannot be one of its members |
| `group.licence_missing` | La licence de la tête n'ouvre pas ce module | The lead organisation's licence does not include this module |
| `idempotency.key_reused` | Clé d'idempotence déjà employée pour une autre requête | Idempotency key already used for another request |
| `idempotency.key_too_long` | Clé d'idempotence trop longue | Idempotency key too long |
| `identity.10_passkeys_most` | 10 passkeys au plus | 10 passkeys at most |
| `identity.demo_sign_disabled` | Connexion de démonstration désactivée | Demo sign-in disabled |
| `identity.demonstration_closed` | Démonstration : fermé | Demonstration: closed |
| `identity.demonstration_invitation` | Démonstration sur invitation | Demonstration by invitation |
| `identity.group_linked` | Ce groupe est déjà relié | This group is already linked |
| `identity.incorrect_code` | Code incorrect | Incorrect code |
| `identity.invalid_authorisation_request` | Demande d'autorisation invalide | Invalid authorisation request |
| `identity.invalid_email` | Courriel invalide | Invalid email |
| `identity.invalid_pkce_challenge` | Défi PKCE invalide | Invalid PKCE challenge |
| `identity.management_token_expected` | Jeton de gestion attendu | Management token expected |
| `identity.no_passkey_account` | Aucune passkey pour ce compte | No passkey for this account |
| `identity.passkey_registered` | Cette passkey est déjà enregistrée | This passkey is already registered |
| `identity.reserved_signed_session` | Réservé à une session ouverte | Reserved for a signed-in session |
| `image.format_unsupported` | Seules les images PNG, JPEG, GIF ou WebP s'insèrent dans le texte | Only PNG, JPEG, GIF or WebP images can go in the text |
| `import.file_too_heavy` | Fichier trop lourd : 5 Mo au plus | File too large: 5 MB maximum |
| `import.first_line_subtask` | La première ligne ne peut être une sous-tâche | The first line can’t be a subtask |
| `import.not_found` | Import introuvable | Import not found |
| `import.unreadable_excel` | Fichier Excel illisible : enregistrez-le au format .xlsx | Unreadable Excel file: save it in .xlsx format |
| `increment.demo_outside` | La démonstration se tient pendant l'incrément | The demo takes place during the increment |
| `increment.dependencies_frozen` | Cet incrément est clôturé : ses dépendances sont figées | This increment is closed: its dependencies are frozen |
| `increment.not_found` | Incrément introuvable | Increment not found |
| `increment.objectives_frozen` | Cet incrément est clôturé : ses objectifs sont figés | This increment is closed: its objectives are frozen |
| `increment.review_not_open` | Le bilan s'ouvre à la clôture de l'incrément | The review opens when the increment is closed |
| `increment.start_missing` | Indiquez le début du premier incrément | Give the start of the first increment |
| `integrations.off` | Les liens avec les outils sont coupés | Links with tools are switched off |
| `invitation.not_found` | Invitation introuvable | Invitation not found |
| `invoice.not_found` | Facture introuvable | Invoice not found |
| `item.not_found` | Élément introuvable | Item not found |
| `jira.demo_locked` | Démonstration : le lien avec Jira est déjà réglé, sur des données fictives | Demo: the Jira link is already set up, on fictitious data |
| `jira.email_missing` | Jira Cloud : indiquez le courriel du compte qui porte le jeton | Jira Cloud: enter the email of the account that holds the token |
| `jira.epic_key_invalid` | Clé d'epic attendue, par exemple PORT-12 | Epic key expected, for example PORT-12 |
| `jira_site.not_found` | Site Jira introuvable | Jira site not found |
| `label.not_found` | Étiquette introuvable | Label not found |
| `label.unknown` | Étiquette inconnue | Unknown label |
| `link.neither_managed` | Vous ne faites avancer aucun des deux | You do not work on either of the two |
| `link.not_found` | Correspondance introuvable | Link not found |
| `link.self` | Un objet n'est pas relié à lui-même | An item cannot be linked to itself |
| `link_item.not_found` | Élément du lien introuvable | Link item not found |
| `mailing.not_found` | Envoi introuvable | Mailing not found |
| `mailing.recipient_unknown` | Destinataire inconnu : seuls les membres de l'organisation reçoivent un envoi | Unknown recipient: only members of the organisation receive a mailing |
| `maintenance.too_long` | Une maintenance dure 14 jours au plus | A maintenance lasts 14 days at most |
| `management.decision_no_effect` | Décision sans effet sur cette portée | This decision has no effect on this scope |
| `management.scopes_fixed` | Portées fixées par la configuration de l'installation | Scopes are set by the installation’s configuration |
| `management.token_expired` | Jeton de gestion expiré : créez-en un autre dans Réglages › Hébergement | Management token expired: create a new one in Settings › Hosting |
| `management_token.unknown` | Jeton de gestion inconnu | Unknown management token |
| `margin.computed` | La marge réalisée de ce projet se calcule : chiffre d'affaires − achats − temps | The actual margin of this project is computed: revenue − purchases − time |
| `margin.manager_only` | Le mode de marge se choisit par le responsable du projet | The margin mode is chosen by the project manager |
| `meeting.manager_only` | Seul le responsable du projet prépare et tient ses instances | Only the project manager prepares and holds its meetings |
| `meeting.minutes_confirmed` | Le compte rendu est validé : la séance ne change plus | The minutes are confirmed: the meeting can no longer change |
| `meeting.not_found` | Séance introuvable | Meeting not found |
| `meeting.participant_no_access` | Un participant n'a pas accès aux instances du projet : donnez-lui d'abord un rôle, ou ajoutez-le comme invité extérieur (nom seul) | A participant doesn’t have access to the project’s committees: give them a role first, or add them as an external guest (name only) |
| `meeting_link.template_invalid` | Modèle de lien : une adresse https://, avec au plus les variables {emails}, {topic}, {url} | Link template: an https:// address, with at most the variables {emails}, {topic}, {url} |
| `meeting_link.template_missing` | Le modèle de lien n'est pas réglé | The link template isn’t set |
| `member.add_from_admin` | Les membres de l'organisation s'ajoutent depuis l'administration | Organisation members are added from the administration area |
| `message.delete_forbidden` | L'auteur ou le responsable du projet retire un message | The author or the project manager removes a message |
| `message.not_found` | Message introuvable | Message not found |
| `milestone.not_found` | Jalon introuvable | Milestone not found |
| `milestone.unknown` | Jalon ou tâche inconnu dans ce projet | Unknown milestone or task in this project |
| `module.unknown` | Module inconnu | Unknown module |
| `network_folder.file_expected` | Fichier attendu | File expected |
| `network_folder.members_only` | Le dossier réseau est réservé aux membres de l'organisation | The network folder is reserved for members of the organisation |
| `network_folder.name_taken` | Ce nom Windows est déjà celui d'un autre membre | This Windows name already belongs to another member |
| `network_folder.path_too_deep` | Chemin trop profond | Path too deep |
| `network_folder.server_not_ready` | Le serveur n'est pas réglé pour le dossier réseau : voir le guide d'installation | The server is not set up for the network folder: see the installation guide |
| `network_folder.unlinked` | Aucun chemin réseau relié à ce projet | No network path linked to this project |
| `note.not_found` | Note introuvable | Note not found |
| `notice.dates_invalid` | Dates du bandeau invalides (14 jours au plus) | Invalid banner dates (14 days at most) |
| `notification.no_thread` | Cette notification n'a pas de fil où répondre | This notification has no thread to reply in |
| `notification.not_found` | Notification introuvable | Notification not found |
| `oauth_app.already_allowed` | Application déclarée par l'organisation : déjà permise | Application declared by the organisation: already allowed |
| `oauth_client.block_instead` | Application enregistrée seule : bloquez-la plutôt | Self-registered application: block it instead |
| `oauth_client.remove_instead` | Application déclarée par l'organisation : retirez-la | Application declared by the organisation: remove it |
| `object.not_found` | Objet introuvable | Item not found |
| `object_link.not_found` | Lien introuvable | Link not found |
| `objective.not_found` | Objectif introuvable | Objective not found |
| `objective.value_manager_only` | Le responsable du programme donne la valeur des objectifs | The programme manager sets the value of objectives |
| `operations.not_managed` | L'exploitation ne se pilote pas depuis la console ici | Operations are not run from the console on this server |
| `operations.request_not_written` | La demande n'a pas pu être écrite sur le serveur | The request couldn’t be written to the server |
| `order.cancel_invoiced` | Commande déjà facturée : soldez-la plutôt que l'annuler | Order already invoiced: close it rather than cancel it |
| `order.closed` | Commande soldée : rouvrez-la d'abord | Order closed: reopen it first |
| `order.closed_or_cancelled` | Commande soldée ou annulée : rouvrez-la | Order closed or cancelled: reopen it |
| `order.delete_invoiced` | Commande facturée : elle ne se supprime pas, elle se solde | Invoiced order: it cannot be deleted, it is closed |
| `order.not_found` | Commande introuvable | Order not found |
| `org_unit.own_parent` | Un élément ne peut pas être son parent | An item can’t be its own parent |
| `organisation.cant_remove_yourself` | Vous ne pouvez pas vous retirer vous-même | You can’t remove yourself |
| `organisation.duplicate_card` | Carte en double | Duplicate card |
| `organisation.give_organisation_name` | Donnez un nom à l'organisation | Give the organisation a name |
| `organisation.labels_managed_managers` | Les étiquettes sont gérées par les responsables | Labels are managed by managers |
| `organisation.not_found` | Organisation introuvable | Organisation not found |
| `organisation.organisation_name_exists` | Une organisation porte déjà ce nom | An organisation with this name already exists |
| `organisation.suspend_first` | Suspendez d'abord l'organisation, puis exportez ses données | Suspend the organisation first, then export its data |
| `organisation.tasks_assigned` | Seules des tâches se confient | Only tasks can be assigned |
| `organisation.trial_organisations` | Réservé à une organisation d'essai | Trial organisations only |
| `organisation.unexpected_settings` | Réglages inattendus | Unexpected settings |
| `organisation.unknown` | Organisation inconnue | Unknown organisation |
| `participant.not_found` | Participant introuvable | Participant not found |
| `passkey.challenge_expired` | Le défi a expiré : recommencez | The challenge has expired: start again |
| `passkey.demo_off` | Les passkeys ne s'appliquent pas à la démonstration | Passkeys do not apply to the demonstration |
| `passkey.https_required` | Les passkeys demandent une adresse publique en https (SETLINE_PUBLIC_URL) | Passkeys need an https public address (SETLINE_PUBLIC_URL) |
| `passkey.limit_reached` | 10 passkeys au plus : retirez-en une avant d'en ajouter | 10 passkeys at most: remove one before adding another |
| `passkey.not_found` | Passkey introuvable | Passkey not found |
| `passkey.refused` | Passkey refusée | Passkey refused |
| `passkey.second_factor_first` | Pour modifier vos passkeys, reconnectez-vous avec votre second facteur (code ou passkey) : cette session ne l'a pas passé | To change your passkeys, sign in again with your second factor (code or passkey): this session has not passed it |
| `people_import.columns_missing` | Colonnes « Nom » et « Courriel » attendues sur la première ligne | “Name” and “Email” columns are expected on the first row |
| `people_import.role_unknown` | Rôle par défaut inconnu : lecteur, contributeur, responsable ou pilote | Unknown default role: reader, contributor, manager or lead |
| `person.choose_other` | Choisissez une autre personne de l'organisation | Choose another person in the organisation |
| `person.not_found` | Personne introuvable | Person not found |
| `person.unknown` | Personne inconnue | Unknown person |
| `phase.dates_from_tasks` | Une phase couvre ses tâches : déplacez ses tâches | A phase covers its tasks: move its tasks instead |
| `phase.parent_invalid` | Le parent doit être une phase du projet | The parent must be a phase of the project |
| `plan.manager_only` | Seul le responsable du projet organise son planning | Only the project manager organises its plan |
| `plan.none` | Ce projet n'a pas encore de planning détaillé | This project has no detailed plan yet |
| `plan.progress_only` | Votre rôle permet de mettre à jour l'avancement, pas le planning | Your role lets you update progress, not the plan |
| `plan.restore_limit` | 400 tâches au plus à remettre | 400 tasks at most to restore |
| `plan.scrum_no_phase` | Un projet Scrum n'a pas de phases : posez des jalons de livraison entre les sprints | A Scrum project has no phases: set delivery milestones between sprints |
| `plan.window_invalid` | Fenêtre de dates invalide (trois ans au plus) | Invalid date window (three years at most) |
| `plan_import.plan_exists` | Ce projet a déjà un planning : importez dans un nouveau projet | This project already has a plan: import into a new project |
| `planning.invalid_import_settings` | Paramètres d'import invalides | Invalid import settings |
| `planning.number_days_expected` | Nombre de jours attendu | Number of days expected |
| `planning.person_appears_twice` | Une personne figure deux fois | A person appears twice |
| `planning.person_expected` | Personne attendue | Person expected |
| `planning.phase_no_parent` | Une phase n'a pas de parent | A phase has no parent |
| `planning.progress_expected` | Avancement attendu | Progress expected |
| `planning.specify_project_create` | Indiquez le projet à créer | Specify the project to create |
| `planning.task_progress` | Seule une tâche a un avancement | Only a task has progress |
| `planning.template_name` | Un modèle porte déjà ce nom | A template already has this name |
| `planning_item.not_found` | Élément du planning introuvable | Planning item not found |
| `platform.console_read_audit` | Console en lecture seule pour l'audit | Console read-only for the audit |
| `platform.maintenance_over` | Cette maintenance est finie | This maintenance is already over |
| `point.not_found` | Point introuvable | Item not found |
| `point.unknown` | Point inconnu | Unknown point |
| `portfolio.dependency_exists` | Cette dépendance existe déjà | This dependency already exists |
| `portfolio.read_project` | Lecture seule sur ce projet | Read-only on this project |
| `portfolio.sites_managed_managers` | Les sites sont gérés par les responsables | Sites are managed by managers |
| `portfolio.thirty_views_most` | Trente vues au plus | Thirty views at most |
| `portfolio.twenty_alerts_most` | Vingt alertes au plus | Twenty alerts at most |
| `prioritisation.not_found` | Arbitrage introuvable | Prioritisation not found |
| `pro.absence_ended` | Cette absence est terminée | This absence has ended |
| `pro.change_not_allowed` | Modification non permise | Change not allowed |
| `pro.choose_least_event` | Choisissez au moins un événement | Choose at least one event |
| `pro.choose_project` | Choisissez le projet | Choose the project |
| `pro.directory_token_expected` | Jeton d'annuaire attendu | Directory token expected |
| `pro.empty_name` | Nom vide | Empty name |
| `pro.external_reference_received` | Référence externe déjà reçue | External reference already received |
| `pro.feature_not_enabled` | Fonction non activée | Feature not enabled |
| `pro.invitation_declined` | Seule une invitation se refuse | Only an invitation can be declined |
| `pro.invitation_must_renewed` | Invitation à renouveler | The invitation must be renewed |
| `pro.iteration_not_increment` | Cette itération n'est pas dans l'incrément | This iteration is not in the increment |
| `pro.nothing_remove` | Rien à retirer | Nothing to remove |
| `pro.portfolio_admin_only` | Réservé à l'administration et au pilotage du portefeuille | Reserved for administration and portfolio management |
| `pro.read` | Lecture seule | Read only |
| `pro.reserved_project_manager` | Réservé au responsable du projet | Reserved for the project manager |
| `pro.skill_exists` | Cette compétence existe déjà | This skill already exists |
| `profile.unknown` | Profil inconnu | Unknown profile |
| `programme.not_found` | Programme introuvable | Programme not found |
| `programme.person_cannot_read` | Cette personne ne lit pas le programme | This person cannot read the programme |
| `programme.team_outside_cadence` | Cette équipe ne suit pas la cadence du programme | This team does not follow the programme cadence |
| `project.already_launched` | Un projet lancé ne revient pas en préparation | A launched project does not go back to preparation |
| `project.amounts_hidden` | Vous ne voyez pas les montants de ce projet | You can’t see this project’s amounts |
| `project.archive_open` | Seul un projet terminé ou arrêté s'archive | Only a completed or stopped project can be archived |
| `project.closed_read_only` | Projet terminé ou arrêté : lecture seule. Rouvrez-le pour le modifier | Project completed or stopped: read only. Reopen it to change it |
| `project.committed_from_orders` | L'engagé est la somme des commandes : modifiez-les dans le panneau Budget | The committed amount is the sum of the orders: edit them in the Budget panel |
| `project.create_forbidden` | Vous ne pouvez pas créer de projet dans ce portefeuille | You cannot create a project in this portfolio |
| `project.create_nowhere` | Vous ne pouvez créer de projet dans aucun portefeuille : créez un sous-projet sous un programme, ou proposez le projet par une demande | You cannot create a project in any portfolio: create a sub-project under a programme, or propose the project through a request |
| `project.dates_from_plan` | Dates et avancement sont calculés à partir du planning : modifiez le Gantt | Dates and progress are calculated from the plan: edit the Gantt |
| `project.end_before_start` | La fin prévue ne peut pas précéder le début | The planned end can’t be before the start |
| `project.in_preparation` | Ce projet est en préparation : lancez-le par « Lancer le projet » | This project is in preparation: launch it with “Launch the project” |
| `project.method_admin_only` | Changer la méthode d'un projet est réservé à l'administrateur | Only the administrator can change a project’s method |
| `project.not_agile` | Ce projet n'est pas un projet agile : il n'a pas de backlog | This project is not an agile project: it has no backlog |
| `project.not_found` | Projet introuvable | Project not found |
| `project.person_not_contributor` | Cette personne ne contribue pas au projet | This person doesn’t contribute to the project |
| `project.plan_exists` | Ce projet a déjà un planning : modifiez-le dans le Gantt | This project already has a plan: edit it in the Gantt |
| `project.planned_from_lines` | Le prévu est la somme des lignes de budget : modifiez-les dans le panneau Budget | The planned amount is the sum of the budget lines: edit them in the Budget panel |
| `project.reopen_forbidden` | Seuls le pilote du portefeuille et l'administration rouvrent un projet | Only the portfolio lead and administrators reopen a project |
| `project.self_lockout` | Vous perdriez l'accès à ce projet : ajoutez-vous d'abord à son équipe | You would lose access to this project: add yourself to its team first |
| `project.vendor_no_access` | Réservé à l’équipe du projet : un prestataire n’y a pas accès | Reserved for the project team: a contractor has no access |
| `project_dependency.cycle` | Un projet ne dépend ni de lui-même, ni de ses sous-projets, ni de son programme | A project can’t depend on itself, its sub-projects or its programme |
| `project_dependency.manager_only` | Seul le responsable du projet déclare ce qu'il attend | Only the project manager declares what it waits for |
| `project_dependency.remove_forbidden` | Seul le responsable du projet qui attend retire la dépendance | Only the manager of the waiting project removes the dependency |
| `project_import.column_missing` | Colonne « Projet » attendue sur la première ligne | A “Project” column is expected on the first row |
| `project_item.not_found` | Élément introuvable dans ce projet | Item not found in this project |
| `project_type.unknown` | Type de projet inconnu | Unknown project type |
| `project_view.unknown` | Vue de projet inconnue | Unknown project view |
| `projects.choose_portfolio` | Choisissez un portefeuille | Choose a portfolio |
| `projects.give_reason_reopening` | Indiquez le motif de la réouverture | Give the reason for reopening |
| `projects.project_launched` | Ce projet est déjà lancé | This project has already been launched |
| `projects.project_not_closed` | Ce projet n'est pas clos | This project is not closed |
| `projects.reserved_project_team` | Réservé à l’équipe du projet | Reserved for the project team |
| `public_contract.not_found` | Marché introuvable | Public contract not found |
| `public_contract.unknown` | Marché inconnu | Unknown public contract |
| `ranking.top_level_only` | Seuls les projets de premier niveau sont classés | Only top-level projects are ranked |
| `rate.not_found` | Taux introuvable | Rate not found |
| `rating.forbidden` | Un projet se note par qui le pilote ou l'administration | A project is rated by whoever leads it or by the administration |
| `rating.members_only` | La notation des projets est réservée à l'organisation | Project ratings are reserved for the organisation |
| `rating.programme` | Un programme se lit par ses projets, il ne se note pas | A programme is read through its projects; it is not rated |
| `recording.not_found` | Enregistrement introuvable | Recording not found |
| `renewal.end_missing` | Une reconduction porte une nouvelle fin | A renewal carries a new end date |
| `renewal.end_too_early` | La reconduction doit prolonger le marché au-delà de sa fin actuelle | The renewal must extend the contract beyond its current end |
| `reply_address.unknown` | Adresse de réponse inconnue | Unknown reply address |
| `repository.demo_locked` | Démonstration : le lien avec un dépôt de code est déjà réglé, sur des données fictives | Demonstration: the code repository link is already set up, with fictitious data |
| `repository.none` | Ce projet n'est relié à aucun dépôt actif | This project is not linked to any active repository |
| `repository.not_found` | Dépôt introuvable | Repository not found |
| `repository.off` | Le lien avec le dépôt de code est coupé | The code repository link is turned off |
| `request.convert_forbidden` | Seule une demande acceptée, sans projet, devient un projet | Only an accepted request without a project can become a project |
| `request.if_match_invalid` | En-tête If-Match illisible | Unreadable If-Match header |
| `request.incomplete` | Complétez d'abord la demande : la pastille « à compléter » nomme ce qui manque (Direction, échéance souhaitée ou bénéfice attendu) | Complete the request first: the “to complete” badge names what is missing (department, desired date or expected benefit) |
| `request.manager_not_member` | Le responsable doit être membre de l'organisation | The project manager must be a member of the organisation |
| `request.not_found` | Demande introuvable | Request not found |
| `request.portfolio_missing` | Choisissez le portefeuille qui portera le projet avant d'accepter | Choose the portfolio that will carry the project before accepting |
| `request.under_review` | La demande est en instruction : seul l'instructeur peut la modifier | The request is under review: only the reviewer can edit it |
| `requests.explain_decision_requester` | Expliquez la décision au demandeur | Explain the decision to the requester |
| `requests.ongoing_project_rated` | Seul un projet en cours se note | Only an ongoing project can be rated |
| `requests.status_not_allowed` | Statut non autorisé | Status not allowed |
| `resource.unknown` | Ressource inconnue | Unknown resource |
| `resources.absence_overlaps_declared` | Cette absence chevauche une absence déjà déclarée | This absence overlaps one already declared |
| `resources.no_time_future` | Pas de temps dans le futur | No time in the future |
| `resources.say_why_returning` | Dites pourquoi vous la renvoyez | Say why you are returning it |
| `resources.upcoming_week` | Semaine à venir | Upcoming week |
| `resources.week_handled` | Semaine déjà traitée | Week already handled |
| `retention_period.unknown` | Durée de conservation inconnue | Unknown retention period |
| `review.project_open` | Le bilan s'écrit à la clôture : passez d'abord le projet à « Terminé » ou « Arrêté » | The review is written at close: first set the project to “Done” or “Stopped” |
| `risk.not_found` | Risque introuvable | Risk not found |
| `risk.oversight_only` | Réservé au pilotage de la direction ou du portefeuille, et à l'administration | Restricted to department or portfolio oversight, and to administration |
| `risk.owner_cross_hidden` | Le porteur ne voit pas ce risque transverse | The owner can’t see this cross-project risk |
| `risk.owner_no_access` | Le porteur ne voit pas les risques du projet | The owner can’t see the project’s risks |
| `role.above_own` | Vous ne pouvez pas donner un rôle supérieur au vôtre | You cannot give a role higher than your own |
| `role.inherited` | Ce rôle n'est pas donné sur ce projet : retirez-le à sa source | This role is not granted on this project: remove it at its source |
| `role.project_only` | Invités et prestataires n'ont de rôle que projet par projet | Guests and contractors only have project-by-project roles |
| `round.not_found` | Tour introuvable | Round not found |
| `scenario.compare_limit` | Trois scénarios comparés au plus | At most three scenarios can be compared |
| `scenario.delete_forbidden` | Seul son auteur ou un pilote de l'organisation le supprime | Only its author or an organisation lead can delete it |
| `scenario.limit_reached` | 100 scénarios gardés au plus : supprimez les plus anciens | Maximum of 100 scenarios kept: delete the oldest ones |
| `scenario.not_found` | Scénario introuvable | Scenario not found |
| `scope.unknown` | Portée inconnue | Unknown scope |
| `scoring.criteria_count` | Entre 1 et 12 critères | Between 1 and 12 criteria |
| `scoring.score_range` | Les notes vont de 0 à 5 | Scores range from 0 to 5 |
| `screen.unknown` | Écran inconnu | Unknown screen |
| `search.criteria_missing` | Précisez un mot, une personne ou une période | Specify a word, a person or a period |
| `session.not_found` | Session introuvable | Session not found |
| `session.own` | C'est votre session : fermez-la par « Se déconnecter » | This is your own session: close it with “Sign out” |
| `settings.module_required` | Gardez au moins le pilotage ou la gestion de projets | Keep at least oversight or project management |
| `share.expired` | Ce partage n'existe pas ou a expiré | This share doesn’t exist or has expired |
| `share.not_found` | Partage introuvable | Share not found |
| `share.too_many_attempts` | Trop de codes erronés pour ce partage : réessayez dans une heure | Too many wrong codes for this share: try again in an hour |
| `share.too_many_codes` | Trop de demandes de code : réessayez dans une heure | Too many code requests: try again in an hour |
| `site.not_found` | Site introuvable | Site not found |
| `site.unknown` | Site inconnu | Unknown site |
| `skill.not_found` | Compétence introuvable | Skill not found |
| `skill.pmo_only` | La liste des compétences est tenue par le PMO et l'administration | The skills list is kept by the PMO and the administration |
| `skill.team_leads_only` | Réservé au PMO, à l'administration et aux responsables d'équipe | Reserved to the PMO, the administration and team leads |
| `skill.unknown` | Compétence inconnue | Unknown skill |
| `sponsor.not_member` | Le commanditaire doit être membre de l'organisation | The sponsor must be a member of the organisation |
| `sprint.carry_over_target` | Les stories non finies vont à un sprint planifié de ce projet, ou au backlog | Unfinished stories go to a planned sprint of this project, or to the backlog |
| `sprint.delete_started` | Seul un sprint pas encore démarré se supprime | Only a sprint that hasn’t started can be deleted |
| `sprint.not_found` | Sprint introuvable | Sprint not found |
| `sprint.realign_started` | Seul un sprint prévu, pas encore commencé, se recale | Only a planned sprint that has not started can be realigned |
| `sprint.unknown` | Sprint inconnu | Unknown sprint |
| `sso.auto_domains_missing` | Pour créer les comptes à la première connexion, indiquez les domaines acceptés | To create accounts at first sign-in, specify the accepted domains |
| `sso.company_missing` | Pour créer des prestataires, choisissez leur entreprise | To create contractors, choose their company |
| `sso.domains_missing` | Pour rendre la connexion unique obligatoire, indiquez les domaines concernés | To make single sign-on mandatory, specify the domains concerned |
| `sso.other_organisation` | Connectez-vous à cette organisation : la connexion unique ne vaut que pour la sienne | Sign in to this organisation: single sign-on only applies to its own |
| `status.unknown` | État inconnu | Unknown status |
| `step.unknown` | Étape inconnue | Unknown step |
| `storage.account_not_linked` | Reliez d'abord votre compte au stockage de l'entreprise | Link your account to the organisation's storage first |
| `storage.client_secret_required` | Le secret du client est nécessaire | The client secret is required |
| `storage.connection_expired` | Connexion au stockage expirée : reliez votre compte | Storage connection expired: link your account |
| `storage.enable_first` | Activez d'abord le stockage de l'entreprise | Turn on the organisation's storage first |
| `storage.entra_directory_expected` | Annuaire Entra attendu : son identifiant ou son domaine | Entra directory expected: its ID or its domain |
| `storage.folder_denied` | Vous n'avez pas accès à ce dossier dans le stockage | You do not have access to this folder in the storage |
| `storage.link_account_first` | Reliez d'abord votre compte (Mes sessions) | Link your account first (My sessions) |
| `storage.no_folder_linked` | Aucun dossier relié à ce projet | No folder linked to this project |
| `storage.no_root_folder` | Aucun dossier racine choisi par l'administration : reliez un dossier existant | No root folder chosen by the administration: link an existing folder |
| `storage.not_a_folder` | Cette adresse n'est pas un dossier | This address is not a folder |
| `storage.not_enabled` | Les fichiers de l'organisation vivent dans Setlines | The organisation's files live in Setlines |
| `storage.sharepoint_address_expected` | Adresse attendue : https://<organisation>.sharepoint.com | Expected address: https://<organisation>.sharepoint.com |
| `storage.smb_path_invalid` | Chemin attendu : \\serveur\partage\dossier | Expected path: \\server\share\folder |
| `story.assign_self_only` | Vous pouvez prendre une story pour vous, pas la confier | You can take a story for yourself, not assign it |
| `story.not_found` | Story introuvable | Story not found |
| `story.take_first` | Prenez la story pour la décrire, l'étiqueter ou la dater | Take the story to describe, label or date it |
| `strategic_plan.name_too_short` | Nom du plan trop court | Plan name too short |
| `subcontracting.not_found` | Sous-traitance introuvable | Subcontracting not found |
| `subtask.parent_invalid` | Seule une tâche devient sous-tâche d'une tâche | Only a task can become a subtask of a task |
| `supplier.not_found` | Fournisseur introuvable | Supplier not found |
| `supplier.unknown` | Fournisseur inconnu | Unknown supplier |
| `task.assign_forbidden` | Prenez une tâche libre ou confiez la vôtre ; le reste de l'affectation revient au responsable du projet | Take a free task or hand over yours; other assignments are up to the project manager |
| `task.assign_self_only` | Vous pouvez prendre une tâche pour vous, pas la confier | You can take a task for yourself, not assign it |
| `task.assignee_no_role` | Confiez la tâche à une personne qui a un rôle sur le projet | Assign the task to someone who has a role on the project |
| `task.assignee_not_member` | Affectez la tâche à un membre de l'équipe | Assign the task to a team member |
| `task.not_found` | Tâche introuvable | Task not found |
| `task.other_company` | Cet élément n'est pas confié à votre entreprise | This item is not assigned to your company |
| `task.own_parent` | Une tâche ne se contient pas | A task can’t contain itself |
| `task.parent_invalid` | Le parent doit être une tâche du même projet | The parent must be a task in the same project |
| `task_project.unknown` | Tâche inconnue dans ce projet | Unknown task in this project |
| `team.contractor_hidden` | L'équipe du projet n'est pas partagée avec les prestataires | The project team is not shared with contractors |
| `team.lead_only` | Réservé au responsable de l'équipe et à l'administrateur | Reserved for the team lead and the administrator |
| `team.lead_removal_admin` | Seul l'administrateur retire un responsable d'équipe | Only the administrator can remove a team lead |
| `team.not_found` | Équipe introuvable | Team not found |
| `team.unknown` | Équipe inconnue | Unknown team |
| `team_member.not_found` | Personne introuvable dans l'équipe | Person not found in the team |
| `template.delete_forbidden` | Seul son auteur ou l'administration supprime ce modèle | Only its author or the administration can delete this template |
| `template.limit_reached` | Trop de modèles : supprimez-en d'abord | Too many templates: delete some first |
| `template.not_found` | Modèle introuvable | Template not found |
| `template.plan_too_large` | Planning trop gros pour devenir un modèle | Plan too large to become a template |
| `template.project_confidential` | Un projet confidentiel ne devient pas un modèle | A confidential project does not become a template |
| `template.unknown` | Modèle inconnu | Unknown template |
| `theme.unknown` | Thème inconnu | Unknown theme |
| `thread.not_found` | Fil introuvable | Thread not found |
| `thread.read_only` | Vos droits permettent de lire ce fil, pas d'y écrire | Your rights let you read this thread, not write in it |
| `timesheet.approve_manager_only` | Seul le responsable du projet valide les temps | Only the project manager approves time |
| `timesheet.contributors_only` | Les temps passés sont réservés aux contributeurs et au-dessus | Time spent is reserved for contributors and above |
| `timesheet.entry_forbidden` | Saisie du temps non permise | Time entry not allowed |
| `timesheet.kind_working_day` | Le type d'intervention ne se saisit qu'un jour non travaillé | The type of intervention is only entered on a non-working day |
| `timesheet.nothing_to_send` | Rien à envoyer : aucun temps cette semaine sur un projet à temps validés, ou semaine déjà envoyée | Nothing to send: no time this week on a project with approved time, or week already sent |
| `timesheet.project_forbidden` | Vos droits sur ce projet ne permettent pas de saisir des temps | Your rights on this project do not allow entering time |
| `timesheet.vendor_kind` | Un prestataire saisit une intervention, pas une astreinte ni des heures supplémentaires | A contractor enters an intervention, not on-call time or overtime |
| `timesheet.week_locked` | Semaine envoyée ou validée : ce temps ne se modifie plus. Demandez au responsable du projet de vous la renvoyer | Week sent or approved: this time can no longer be changed. Ask the project manager to return it to you |
| `timesheet.weekend` | Ce jour n'est pas travaillé dans votre organisation : indiquez le type d'intervention | This day is not a working day in your organisation: give the type of intervention |
| `token.missing` | Jeton d'accès requis (Authorization: Bearer …) | Access token required (Authorization: Bearer …) |
| `token.networks_missing` | Outil interne sans OAuth : l'administration doit d'abord déclarer les réseaux | Internal tool without OAuth: the administrator must first declare the networks |
| `token.not_found` | Jeton introuvable | Token not found |
| `token.read_only` | Votre organisation n'autorise que la lecture pour ces jetons | Your organisation only allows reading with these tokens |
| `token.unknown` | Jeton inconnu, révoqué ou expiré | Unknown, revoked or expired token |
| `training.demo_off` | Démonstration : les comptes de formation se créent dans une organisation réelle | Demonstration: training accounts are created in a real organisation |
| `training.project_missing` | Choisissez un projet d'entraînement : un stagiaire contributeur ou responsable n'écrit que dans ce projet | Choose a training project: a contributor or manager trainee writes only in that project |
| `training_account.not_found` | Compte de formation introuvable | Training account not found |
| `training_session.not_found` | Session de formation introuvable | Training session not found |
| `trash.parent_deleted` | Restauration impossible : l'élément dont il dépendait a été supprimé depuis. Restaurez-le d'abord. | Can’t restore: the item it depended on has since been deleted. Restore that first. |
| `trash_item.not_found` | Élément introuvable dans la corbeille | Item not found in the bin |
| `trial.is_demo` | Une démonstration n'est pas une organisation d'essai | A demonstration is not a trial organisation |
| `two_factor.already_on` | Le double facteur est déjà actif : désactivez-le d'abord | Two-factor authentication is already on: turn it off first |
| `two_factor.demo_off` | Le double facteur ne s'applique pas à la démonstration | Two-factor authentication doesn’t apply to the demo |
| `two_factor.key_missing` | Commencez par afficher une nouvelle clé | Start by displaying a new key |
| `two_factor.no_secret_key` | Le serveur n'a pas de clé de chiffrement (SETLINE_SECRET_KEY) : le double facteur ne peut pas être exigé | The server has no encryption key (SETLINE_SECRET_KEY): two-factor authentication cannot be required |
| `two_factor.off` | Le double facteur n'est pas actif | Two-factor authentication isn’t on |
| `two_factor.passkey_first` | Pour activer l'application, reconnectez-vous avec votre passkey : cette session n'a pas passé le second facteur | To turn on the app, sign in again with your passkey: this session has not passed the second factor |
| `two_factor.required_by_org` | Votre organisation exige le double facteur : activez-le pour continuer (application d'authentification sur votre téléphone) | Your organisation requires two-factor authentication: turn it on to continue (authenticator app on your phone) |
| `view.not_found` | Vue introuvable | View not found |
| `view.shared_locked` | Une vue partagée se modifie par le PMO ou l'administration ; gardez-en une copie | A shared view is changed by the PMO or the administration; keep a copy of it |
| `view.shared_pmo_only` | Les vues partagées sont créées par le PMO ou l'administration | Shared views are created by the PMO or the administration |
| `webhook.not_found` | Webhook introuvable | Webhook not found |
| `week.not_found` | Semaine introuvable | Week not found |
| `work_package.nested` | Un lot ne se range pas dans un lot | A work package can’t be placed inside a work package |
| `work_package.unknown` | Lot inconnu dans ce projet | Unknown work package in this project |
| `workload.person_lead_only` | Réservé au responsable de l'équipe de la personne, au PMO et à l'administrateur | Reserved for the person's team lead, the PMO and the administrator |
