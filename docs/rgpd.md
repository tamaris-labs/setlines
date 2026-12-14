# Setlines et le RGPD

Ce document aide l'organisation à inscrire Setlines dans son **registre des activités de
traitement** et à répondre aux demandes des personnes. À relire avec votre délégué à la
protection des données (DPO) : il décrit l'outil, il ne remplace pas son avis.

## Qui est responsable de quoi

| Situation | Responsable de traitement | Sous-traitant |
|---|---|---|
| Setlines installé sur vos serveurs | L'organisation | Aucun pour Setlines (l'éditeur n'a pas accès aux données) |
| Setlines hébergé par l'éditeur | L'organisation | L'éditeur, et son hébergeur. Contrat de sous-traitance : à demander à l'éditeur |
| Assistant IA activé | L'organisation | Le fournisseur d'IA choisi, pour les questions posées |

## Fiche de registre (modèle)

**Nom du traitement** : pilotage des projets et du portefeuille de projets (Setlines).

**Finalités** :

- suivre les projets de l'organisation : planning, charge, budget, risques, décisions ;
- arbitrer le portefeuille ;
- préparer et tracer les instances de pilotage (comités de pilotage, comités de projet) ;
- échanger sur les projets avec les personnes et les prestataires concernés.

**Base légale** : exécution d'une mission d'intérêt public (article 6.1.e) pour une
collectivité ; intérêt légitime (article 6.1.f) pour un organisme privé.

**Personnes concernées** :

- personnes de l'organisation (agents en collectivité, salariés en entreprise) ;
- élus participant aux instances, en collectivité ;
- personnes des entreprises prestataires invitées sur leurs tâches.

**Catégories de données** :

- identité professionnelle : nom, adresse électronique professionnelle, fonction ;
- rôle dans les projets et équipe ;
- contributions : commentaires, documents, décisions, comptes rendus, demandes ;
- charge planifiée et disponibilité, en jours ;
- données de connexion : date, adresse IP, navigateur ;
- enregistrements audio des séances, si l'organisation les utilise.

Aucune donnée sensible au sens de l'article 9 n'est attendue. Une consigne aux utilisateurs le
rappelle : ne pas en déposer dans les commentaires et documents.

**Destinataires** :

- les personnes de l'organisation, selon leurs droits sur chaque projet ;
- les prestataires, pour leurs seules tâches ;
- l'administration de l'outil.

**Transferts hors de l'Union européenne** : aucun par Setlines. Si un assistant IA est
activé, vérifiez où le fournisseur traite les questions (et choisissez de préférence un
fournisseur ou un modèle hébergé dans l'Union).

**Durées de conservation** : celles appliquées par Setlines sont affichées dans Réglages
, onglet Données et RGPD.

| Données | Conservation |
|---|---|
| Projets, plannings, budgets, décisions, échanges, documents | Tant que l'organisation les garde (règles d'archivage de l'organisation) |
| Comptes | Jusqu'à leur effacement par l'administration ; comptes externes (invités, prestataires) effacés après inactivité si l'organisation l'a activé (Données et RGPD, 0.1.2) |
| Journal des actions (qui a modifié quoi, et quand) | Tant que l'organisation existe ; le nom d'une personne effacée y est remplacé |
| Journal des connexions | Un an, effacement automatique |
| Sessions | 30 jours au plus, fermées après 12 heures sans activité |
| Jetons d'accès personnels à l'API (0.3.2) | 90 jours au plus, révocables à tout moment ; seule leur empreinte est gardée, jamais le jeton |
| Journal d'usage de l'API et du serveur MCP (0.3.2) | Un an, effacement automatique ; il note la route ou l'outil, l'heure et un refus éventuel, jamais le contenu échangé |
| Accès accordés à un assistant par OAuth (0.3.3) | Accès de 30 minutes au plus (15 en écriture), renouvelés 7 jours au plus ; retirés par la personne ou l'administration ; seule leur empreinte est gardée ; les applications enregistrées seules et jamais autorisées sont effacées après 7 jours |
| Enregistrements audio des séances | À la validation du compte rendu, ou 30 ou 90 jours |
| Questions aux assistants IA | Non conservées par Setlines ; le journal note qu'une question a été posée et les outils utilisés, sans son texte |

**Mesures de sécurité** :

- droits par projet et par rôle, appliqués aussi aux assistants IA ;
- cloisonnement des organisations dans la base (RLS) ;
- connexion sans mot de passe (lien à usage unique) ou SSO ;
- journal des connexions ;
- sessions visibles et révocables ;
- en-têtes de sécurité et politique de contenu stricte ;
- secrets chiffrés en base ;
- sauvegardes chiffrées.

Côté organisation :

- chiffrement du disque ;
- mises à jour ;
- copie externe des sauvegardes (le kit la fait vers S3 ou SFTP depuis la 1.0.7, si elle
  est choisie à l'installation).

Le [dossier de sécurité](dossier-securite.md) détaille ces mesures pour le RSSI : flux, chiffrement,
journaux, sauvegardes.

**Accès accompagné** : l'éditeur n'a aucun accès aux données d'une organisation. Pour être aidé sur
vos données, l'administrateur peut ouvrir un accès temporaire à une personne nommée de l'assistance
(Réglages, Sécurité) : un compte ordinaire de l'organisation, lecteur ou contributeur, de une heure
à sept jours. Cette personne voit ce que son rôle lui permet de voir, rien de plus : les projets
confidentiels lui restent masqués. Elle est une personne concernée comme les autres : ses actions
sont inscrites au journal à son nom, et l'octroi comme le retrait aussi. L'accès se ferme seul, ou
tout de suite sur décision de l'administrateur. Il n'est jamais ouvert par défaut.

## Répondre aux demandes des personnes

| Demande | Dans Setlines |
|---|---|
| Accès, portabilité | La personne : menu du compte, **Mes données**. L'administration : Équipe et droits, ⋯ sur la ligne, **Exporter ses données** (fichier JSON) |
| Rectification | La personne corrige son nom et sa fonction ; l'administration corrige le reste |
| Effacement | Équipe et droits, ⋯, **Effacer ses données** : compte, accès, notifications et jetons d’API supprimés ; nom remplacé par « Personne supprimée » partout. Le journal des connexions est conservé jusqu'à sa purge (un an), pour la sécurité |
| Limitation | Désactiver la personne (Équipe et droits) : elle ne peut plus se connecter, ses données restent |

L'effacement ne retire pas les décisions et comptes rendus eux-mêmes : ils relèvent de
l'archivage de l'organisation. Seul le nom de la personne y est remplacé.

## Réversibilité

Réglages, onglet Données et RGPD, **Télécharger l'export** produit une archive
ZIP :

- toutes les données en JSON ;
- un classeur Excel lisible ;
- les documents déposés.

Le format est ouvert et documenté dans le fichier `LISEZMOI.txt` de l'archive. En hébergement
par l'éditeur, l'export est remis à l'organisation avant toute suppression de son espace.

## Équipes et absences (0.1.8)

La page Équipes montre le travail d'une équipe tel que les projets le décrivent déjà : aucune
donnée nouvelle sur les personnes, sauf les **absences**. Une absence ne porte qu'une période et,
le cas échéant, une demi-journée : **aucun motif**. Elle est déclarée par la personne, son
responsable d'équipe ou l'administration, et visible d'elles seules ; elle part avec l'export de
la personne et s'efface avec elle.

Garde-fous contre le suivi individuel : totaux et graphiques toujours à l'échelle de l'équipe ;
regroupement par personne réservé aux membres de l'équipe, sans compteur ni total par personne ;
pas de filtre par personne ; export nominatif réservé au responsable et inscrit au journal ; le
total des temps saisis d'une équipe de moins de trois personnes n'est pas montré hors de l'équipe.

Un dispositif qui permet de suivre l'activité des personnes relève de l'information-consultation
des représentants du personnel (comité social et économique, article L2312-38 du code du travail ;
comité social territorial en collectivité). L'organisation qui active le module Équipes l'inscrit
dans sa fiche de registre et en informe ses instances.

## Charge par personne (0.4.2)

La 0.4.2 montre la charge de chaque personne, semaine par semaine, tous projets confondus, et
ajoute deux données sur elle : son **calendrier** (quotité et jours travaillés, facultatifs) et ses
**affectations** aux tâches, chacune avec un pourcentage. Toutes deux partent avec son export et
s'effacent avec elle.

La charge nominative n'est vue que par la personne, le responsable d'une de ses équipes, le PMO et
l'administration ; le chef de projet ne voit que les personnes de ses projets, et ses seuls
projets par leur nom. Un projet que le lecteur ne lit pas compte sans nom (« Autres
engagements ») : la charge reste juste sans rien révéler. Le calendrier se règle par le
responsable d'équipe, le PMO ou l'administration. Ni l'API publique ni les assistants branchés ne
lisent la charge par personne : ils ne reçoivent que des chiffres par équipe et par mois.

Cette vue rapproche le module Équipes d'un suivi individuel de l'activité : l'organisation qui
l'utilise le mentionne dans sa fiche de registre et l'inclut dans l'information de ses instances
(paragraphe précédent).

## Compétences, temps validés, absences importées et vues (0.4.3)

La 0.4.3 ajoute quatre données sur une personne, chacune dans son export :

- ses **compétences** (niveau facultatif), saisies par elle, le PMO ou l'administration ; la
  capacité par compétence ne se lit qu'en agrégat, jamais nominative ; elles s'effacent avec elle ;
- ses **semaines de temps** envoyées, validées ou renvoyées (avec le motif du renvoi) : à
  l'effacement, elles restent **anonymisées**, comme ses temps, pour que le coût du projet reste
  juste ;
- ses **absences importées** du SIRH (fichier ou flux iCal) : seules les dates passent, **jamais
  le motif** ; l'adresse du flux, qui porte souvent un jeton, est chiffrée et ne se relit que
  masquée ;
- ses **vues enregistrées** de la liste des projets : les vues personnelles s'effacent avec elle,
  les vues partagées restent à l'organisation.

La validation des temps est un contrôle de l'activité par le responsable du projet : l'organisation
qui l'active sur un projet le mentionne dans sa fiche de registre, comme la charge par personne.

## Reprise, Jira et envois mensuels (0.6.3)

Un fichier repris d'un autre outil (Jira, Redmine, OpenProject, backlog CSV) est lu en mémoire puis
jeté, jamais gardé ; un assigné est rapproché d'un membre existant par son courriel ou son nom,
sinon gardé en texte comme responsable (l'effacement d'une personne retrouve ce nom) ; aucun compte
n'est créé. **Jira** (Pro) : le compte et le jeton du site sont chiffrés (`…_enc`, exclus de
l'export) ; Setlines ne lit que la catégorie d'état des tickets d'une epic, jamais leur texte ni les
personnes. **Envois mensuels** (Pro) : les destinataires sont des membres (`user_id`) ; l'effacement
d'une personne la retire des envois ; chaque PDF est fait avec ses droits et n'est pas gardé ; le
compte rendu d'un envoi ne contient que des nombres, aucune adresse.

## Stockage des fichiers dans Nextcloud (1.0.2)

Quand l'organisation garde ses fichiers dans Nextcloud, Setlines garde pour chaque personne qui
relie son compte : le nom de son compte Nextcloud et ses jetons OAuth, chiffrés (`…_enc`, exclus de
l'export). Les jetons sont supprimés quand la personne délie son compte (Mes sessions), quand son
compte est désactivé ou révoqué, et à l'effacement ; l'état d'une connexion en cours (dix minutes)
n'est jamais exporté. Un dossier relié garde le nom de qui l'a relié : l'effacement le remplace.
Les fichiers restent dans Nextcloud, sous ses droits ; Setlines n'en garde aucune copie.

Mêmes règles pour **SharePoint et OneDrive** (version Pro, 1.0.3) : Setlines garde pour chaque
personne qui relie son compte Microsoft 365 son nom de compte (`userPrincipalName`, à défaut son
adresse) et ses jetons, chiffrés, exclus de l'export, supprimés aux mêmes moments ; changer de
serveur, d'annuaire ou de type de stockage efface comptes et liens. Les fichiers restent chez
Microsoft, sous ses droits.

**ownCloud et Google Drive** (1.0.7, Google en version Pro) : mêmes règles. Pour Google, le nom de
compte est l'adresse Google Workspace, acceptée seulement dans le domaine déclaré. **Serveur
WebDAV** (1.0.7) : à la place des jetons, Setlines garde l'identifiant et le mot de passe
d'application que la personne a saisis, chiffrés ensemble (`access_token_enc`), exclus de l'export,
jamais renvoyés à l'interface ni écrits au journal, supprimés aux mêmes moments.

**Copie des sauvegardes hors du serveur** (kit, 1.0.7) : les archives copiées vers S3 ou SFTP sont
chiffrées avant de quitter le serveur ; elles contiennent les mêmes données que les sauvegardes et
suivent leur durée de garde (`SETLINE_COPIE_JOURS`). Le lieu de copie est choisi par l'organisation,
qui en est responsable comme de ses autres sauvegardes.

## Groupes de mutualisation (0.6.4)

Un groupe d'organisations (Pro) garde son nom, ses organisations, l'état du consentement de chaque
membre, qui a décidé et quand, et la date de la dernière lecture du panorama. Aucune donnée de
projet n'est copiée : le panorama est lu à la demande, membre par membre, dans son cloisonnement.
Ces données s'effacent avec le groupe ou à la suppression de l'organisation.

## Fil des demandes et conformité (0.5.3)

Le **fil d'une demande** reprend ses anciens commentaires comme messages, avec leur auteur et leur
date : ils sortent dans l'export de l'organisation avec les autres messages, et l'effacement d'une
personne les retrouve (`user_id` et nom). Un **point de conformité** coché garde le nom de qui l'a
coché et la date (« Conformité des projets » dans l'export) ; la pièce rattachée est un lien vers
un document du projet, jamais une copie. Les **référents conformité** sont des membres désignés par
l'administration, sans donnée nouvelle. Une **instance de décision** n'est pas une personne : une
décision rendue en son nom porte le nom de l'instance au registre, et le journal garde, comme pour
tout geste, qui l'a saisie. L'assistant lit l'état de conformité sans auteur ni pièce.

## Notes des projets (0.5.2)

Une **note de projet** garde le nom de qui l'a donnée et la date, comme une note de demande : elle
sort dans l'export de l'organisation (« Notes des projets ») et l'effacement d'une personne retrouve
ce nom (`user_id` et nom). L'assistant la lit sans son auteur ; un prestataire et un invité ne la
voient pas. Une **décision notée en séance** porte le nom de son auteur comme toute décision du
registre. L'export Excel du scénario en cours est produit à la demande, jamais gardé.

*(1.0.4)* **Invitation à accepter** : l'appartenance garde le nom saisi par l'administration
(`invited_name`), la date de l'invitation et l'attente de l'accord ; l'organisation ne voit que ce
nom jusqu'à l'accord, l'export de la personne par l'administration aussi, et l'effacement efface ce
nom comme celui du compte (sauf s'il désigne une autre personne de l'organisation). Un refus retire
l'appartenance, ses rôles et ses équipes ; le journal garde « Invitation refusée » et le nom saisi,
sans identifiant de compte.

## Budget importé et reports de crédits (0.5.1)

Aucune donnée nouvelle sur une personne. Le **fichier Excel importé** est lu en mémoire puis jeté,
jamais gardé ; le modèle ne porte aucune colonne de contact ni de nom de personne. Un **report de
crédits** garde le nom de qui l'a fait, comme les autres gestes du budget : il sort dans l'export
de l'organisation (« Reports de crédits ») et l'effacement d'une personne retrouve ce nom.
