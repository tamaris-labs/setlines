# Démarrer avec Setlines en 30 minutes
<!-- depot -->

*[English version](demarrage.en.md)*
<!-- /depot -->

Pour l'administrateur ou l'administratrice d'une organisation, une fois Setlines installé (voir
[`installation.md`](installation.md)) ou l'espace créé par l'éditeur. À la fin de ces 30
minutes, votre organisation est décrite, deux ou trois collègues sont invités et vos premiers
projets ont un planning. Le reste s'apprend en s'en servant.

**Avant de commencer : trois réglages.** Setlines s'adapte à votre organisation par trois
réglages, que ce guide reprend au fil des étapes. L'**usage** (Réglages, onglet **Fonctions**) :
**Projets**, **Pilotage seul** ou **Complet**. La **taille** (même onglet) : **Équipe**,
**Structure** ou **Portefeuille**. Le **type d'organisation** (Réglages, onglet
**Référentiels**) : secteur public ou secteur privé. Certains écrans cités plus bas n'apparaissent
pas dans toutes les tailles : la mention « (taille …) » dit à partir de quelle taille ils sont
disponibles.

**À avoir sous la main** : un téléphone avec une application d'authentification (Microsoft
Authenticator, Google Authenticator, FreeOTP…), car le double facteur est exigé pour administrer
en production (facultatif sur une installation d'essai, qui l'annonce par un bandeau) ; et le
relais de messagerie (SMTP) en service, car chaque personne reçoit son lien de connexion par
courriel. Sans lui, les liens ne s'écrivent qu'au journal du serveur.

Une liste « Pour bien démarrer » vous suit dans l'application, et chaque écran a son aide
(menu **Aide**, ou **Ctrl+K** pour tout retrouver).

## 0 à 5 minutes : se connecter et vérifier

1. Ouvrez l'adresse de Setlines et saisissez votre adresse électronique. Le lien de connexion
   arrive par courriel ; il ouvre une page « Se connecter », sert une fois et reste valable
   20 minutes. Pas de mot de passe.
2. Activez le double facteur quand Setlines le demande (en production, Réglages et Équipe et
   droits restent fermés sans lui) : scannez le code, saisissez le code à six chiffres, gardez les
   dix codes de secours.
   Pour que tout le monde ait le sien, **Réglages**, **Sécurité**, **Exiger aussi de toute
   l'organisation** (désactivé par défaut) : chacun le met en place à sa connexion suivante.
3. **Vérifiez le courriel** : Réglages, onglet **Discussions, canaux et courriel**, **Envoyer un
   courriel d'essai**. Vous le recevez : les liens de connexion de vos collègues partiront aussi.
   Faites ajouter l'adresse d'expédition aux expéditeurs autorisés de votre messagerie.
4. **Rangez la phrase des sauvegardes** (installation sur vos serveurs) : Réglages, onglet
   **Sécurité**, **Afficher la phrase**, puis **J'ai rangé la phrase** une fois copiée dans un
   coffre, à part du serveur. Sans elle, les sauvegardes d'un serveur perdu sont illisibles. En
   production, un rappel reste affiché tant que ce n'est pas fait.
5. La visite guidée se propose : elle présente le vocabulaire en une minute.

**Une organisation d'essai ?** Vous pouvez la remplir d'un jeu d'exemple fictif pour voir les
écrans vivre avant d'y mettre vos projets : Réglages, onglet **Données et RGPD**, carte **Données
de l'essai**. Jeux proposés : service numérique, commune, commune enrichie (inclusion, numérique
responsable, IA, cartographie), petite commune (Suite territoriale), métropole, entreprise (en
français ou en anglais), artisan. **Repartir de zéro** vide ensuite l'organisation (nom de
l'organisation à retaper, export proposé avant) ; restent les réglages et les vraies personnes.
Cette carte n'existe que sur une organisation d'essai, jamais en production.

| Écran | Rôle |
|---|---|
| **Planning** | Gantt et plannings |
| **Arbitrage** | Priorités et capacité (taille Portefeuille) |
| **Demandes** | Besoins entrants |
| **Équipe et droits** | Personnes et droits |
| **Réglages** | Paramétrage |

La météo d'un projet se lit en état de la mer :

| État | Signification |
|---|---|
| calme | tout va bien |
| houle | à surveiller |
| grosse mer | en difficulté |

## 5 à 10 minutes : décrire l'organisation

**Réglages**, onglet **Référentiels**. Saisissez seulement ce dont vous avez
besoin tout de suite, tout se renomme ensuite :

- **Directions et services** : par exemple « Systèmes d'information », « Services
  techniques » ou, en entreprise, « Direction commerciale » ;
- **Portefeuilles** : les ensembles de projets arbitrés ensemble, par exemple « Numérique
  2027 » ou « Offre 2027 » ;
- **Équipes et capacités** (taille Structure ou Portefeuille) : jours disponibles par mois et
  réserve pour l'imprévu. C'est ce qui permet à l'Arbitrage (taille Portefeuille) de dire si le
  plan tient ;
- **Types** et **thèmes** : facultatifs au départ.

**Plus vite** : l'onglet **Démarrer avec l'IA** propose tout cela à partir de quelques
lignes qui décrivent votre organisation (si un assistant IA est réglé). Vous validez ligne
par ligne.

**Fonctions** (onglet du même nom) : choisissez d'abord l'**usage**, **Projets**, **Pilotage
seul** ou **Complet**, puis la **taille** qui vous ressemble. **Équipe** pour une petite équipe
(projets, planning, Kanban, risques, Mon travail, temps passés, échanges, demandes simples).
**Structure** pour plusieurs services : elle ajoute les instances et comités, la qualité des
données, les équipes et capacités, les sprints et les bénéfices attendus. **Portefeuille** pour
tout, dont l'Arbitrage, le Plan pluriannuel, les achats, le budget détaillé et la notation des
demandes. Rien n'est supprimé en changeant d'usage ou de taille. Installée par le kit, l'organisation
vous demande sa taille (**Équipe** proposée) et son secteur (**public** par défaut) en tête de vos
premiers pas (0.6.0) ; créée depuis la console, sa taille est présélectionnée (Portefeuille pour une
collectivité, Équipe pour une entreprise) ;
une fonction avancée se propose ensuite quand le besoin apparaît, et vous pouvez la refuser. Les
fonctions de la **version Pro** (0.6.0) sont listées à part, grisées sans licence ; avec le kit
Pro, la carte « Version Pro » du même onglet reçoit le fichier de licence remis par l'éditeur,
vérifié avant d'être pris (article d'aide « Version Pro et licence »).

**Calendrier ouvré** (Réglages › Fonctions › Planning détaillé) : métropole ou Alsace-Moselle, et vos jours non
travaillés ; les durées du Gantt se comptent en jours ouvrés.

**Gantt multi-projets** (Réglages › Fonctions, 0.4.1) : plusieurs projets et leurs liens sur un même
planning, en lecture ; masqué en taille Équipe, affiché dès trois projets planifiés, liés ou non
(0.4.2) ; un programme ou un portefeuille ouvre son propre planning (0.4.2).

**Charge par personne** (Équipes › Par personne, 0.4.2) : la charge de chacun semaine par semaine,
face à sa capacité ; une tâche se partage entre plusieurs personnes, chacune avec son pourcentage
(fiche de la tâche). Le seuil d'alerte (100 % par défaut) se règle dans Réglages ; le calendrier
d'une personne (quotité, jours travaillés) se règle depuis son détail. L'alerte et les
trois chiffres par équipe viennent avec l'Arbitrage (taille Portefeuille).

**Temps validés** (fiche du projet, 0.4.3) : là où la saisie des temps est obligatoire, la case « Temps validés par le responsable » fait envoyer à chacun sa semaine ; le responsable du projet la valide ou la renvoie depuis « Temps à valider ». Coupée par défaut.

**Compétences** (Réglages › Fonctions, 0.4.3) : une liste de l'organisation, partie d'une liste de départ publique ou entreprise, tenue par le PMO et l'administration ; chacun porte les siennes, une tâche en demande une, et « Capacité et besoin » dit mois par mois celles qui manquent, sans nommer personne. Masqué en tailles Équipe et Structure.

**Import des absences** (Équipes, Pro, 0.4.3) : un fichier CSV ou iCal exporté du SIRH, lu en aperçu puis importé, ou un flux iCal relu chaque nuit ; seules les dates passent, jamais le motif.

**Vues** (Projets, 0.4.3) : colonnes au choix, vues enregistrées et partagées par le PMO ou l'administration, export Excel ; le tableau de bord prend les cartes « Ma charge », « Équipes en surcharge » et « Temps à valider ».

**Contrôle des crédits** (Réglages, avec le budget détaillé, 0.5.0) : « avertir » d'office ; une commande qui dépasse le disponible de sa ligne le dit dès la saisie. « Bloquer » la refuse, sans passe-outre : il faut augmenter la ligne ou réduire la commande. « Ne rien contrôler » coupe le message.

**Marge calculée** (projet client, 0.5.0) : le responsable du projet choisit, dans « Client et rentabilité », la marge saisie ou calculée (chiffre d'affaires − achats − temps valorisés au taux d'équipe). Sur un projet à temps validés, seules les semaines validées coûtent.

**Budget importé et pluriannuel** (onglet Budget, avec le budget détaillé, 0.5.1) : le menu « … » donne le modèle Excel (lignes, commandes, factures, reliées par leur référence) ; l'import s'essaie à blanc puis se confirme, et un réimport met à jour sans doubler. Les pilotes et l'administration portent l'AP d'un programme entier (ou son enveloppe pluriannuelle en entreprise) et reportent, avec un motif, les crédits non consommés d'un exercice au suivant. Le samedi et le dimanche paraissent dans « Ma semaine » si le calendrier ouvré de l'organisation les travaille (Réglages › Fonctions › Planning détaillé), ou si un temps y est déjà saisi.

**Comités et décision** (0.5.2) : avec la gouvernance, un comité se tient à l'écran (« Présenter ») : une page d'ouverture, puis un projet par écran, où « Noter une décision » l'inscrit aussitôt au registre du projet ; « Suivre au téléphone » donne l'adresse de la séance. Dans l'atelier de décision, chaque option dit sur quoi reposent ses chiffres (« chiffres partiels » sous 80 %) ; « Remplacer par… » met une demande à la place d'un projet. Avec la notation, les critères des demandes servent aussi à noter les projets en cours (bloc « Notation » de la fiche, colonne Score de la grille).

**Fil des demandes et conformité** (0.5.3) : la fiche d'une demande réunit dans un seul « Fil de la demande » son dépôt, ses statuts, ses décisions et les messages, avec un seul champ « Écrire ». En taille Structure et Portefeuille, **Réglages › Conformité** règle les check-lists des projets (modèles proposés selon le secteur : AIPD, homologation, RGPD, ISO 27001, NIS 2), leur porte (lancement ou clôture), leur mode (avertir ou bloquer) et les référents qui cochent ; le même onglet porte le statut NIS 2 de l'organisation, qui propose la check-list et le modèle de projet « Mise en conformité NIS 2 » à une entité essentielle ou importante. Une décision saisie dans « Décisions prises » entre aussitôt au registre du projet ; en séance, la destinataire d'un arbitrage le rend depuis la présentation. Option **Instances de décision** (Réglages › Fonctions, coupée par défaut) : un arbitrage adressé au bureau ou au comité de direction se rend en séance, au nom de l'instance.

**Type d'organisation**, en bas de l'onglet Référentiels : il règle le vocabulaire budgétaire
et celui du plan.

- secteur public : investissement et fonctionnement, montants TTC, élus, plan de mandat ;
- secteur privé : CAPEX et OPEX, montants HT, projets clients, chiffre d'affaires et marge,
  plan stratégique.

## 10 à 15 minutes : inviter les premières personnes

**Équipe et droits**, **Ajouter un membre** : nom, adresse, et un rôle sur toute
l'organisation si besoin. Une adresse déjà inscrite dans une autre organisation du serveur reçoit
une invitation à accepter ; elle se montre « Invitation envoyée », sous le nom saisi, comme une
personne neuve, jusqu'à ce qu'elle se connecte ou accepte *(1.0.4)*.

| Rôle | Ce qu'il permet |
|---|---|
| Administrateur | Tout, paramétrage compris |
| Pilote | Arbitre le portefeuille (écran Arbitrage) et tient les marchés (taille Portefeuille) |
| Responsable | Pilote un projet : planning, budget, instances (budget détaillé : taille Portefeuille ; instances : taille Structure ou Portefeuille) |
| Contributeur | Met à jour l'avancement de ses tâches |
| Lecteur | Voit les projets ouverts, sans les montants |

La plupart des droits se donnent **projet par projet**, depuis l'onglet **Paramètres** de la fiche, section Équipe et droits.
Les prestataires s'invitent depuis la fiche projet (**Inviter un extérieur**) : ils ne voient
que leurs tâches.

Commencez petit : vous-même, un ou deux chefs de projet, un pilote. Les autres viendront
quand leurs projets seront dedans.

**Connexion unique** (facultatif) : Réglages, onglet **Connexion unique**, pour
Microsoft Entra ID, ProConnect ou tout fournisseur OpenID Connect. Le bouton de vérification
dit si le réglage est bon avant de l'ouvrir à tous.

## 15 à 25 minutes : les premiers projets

Deux façons, au choix :

**Créer** : **Portefeuille**, **Nouveau projet** (Take-off). Choisissez un modèle (cycle en V,
travaux, Scrum, Kanban), un portefeuille, des dates : le planning de départ est construit,
avec ses phases et ses jalons.

**Reprendre l'existant** : **Importer** depuis le portefeuille.

- **Excel ou CSV** : une ligne par tâche ; seuls le nom et une date sont obligatoires.
- **MS Project** : Fichier › Enregistrer sous › Format XML, puis déposez le fichier .xml.
  Phases, tâches, jalons, liens, avancement et ressources sont repris.

Le rapport d'import dit ce qui a été repris, corrigé ou écarté.

**Les personnes en nombre** : **Équipe et droits**, **Importer des personnes** (Excel ou CSV). Si l'import
ne convient pas, **Annuler cet import** le défait aussitôt, et **Annuler le dernier import** (actions de
l'écran) le défait pendant sept jours.

Puis, sur la fiche de chaque projet :

1. **Description et objectif** en une ou deux phrases, et le **responsable** ;
2. les **dates protégées** : contractuelles ou réglementaires, celles qui ne doivent pas
   glisser. Setlines prévient quand le planning les menace ;
3. une première **météo**, avec un mot de commentaire ;
4. le **budget** si vous le suivez ici : lignes prévues, commandes, factures (budget détaillé,
   taille Portefeuille).

## 25 à 30 minutes : le rythme

- **Mon tableau de bord** : ce que chacun ouvre le matin (ses projets, ses échéances, ses
  actions).
- **Instances** (taille Structure ou Portefeuille), sur la fiche projet : préparez le prochain comité de pilotage. L'ordre du
  jour se remplit avec la météo, les jalons et les risques. Les décisions et actions
  (RIDA) sont suivies d'une séance à l'autre.
- **Arbitrage** (taille Portefeuille) : changez un rang, décalez un projet, et voyez l'effet sur la charge
  des équipes avant de décider.
- **Qualité des données** (taille Structure ou Portefeuille) : ce qui manque ou se contredit, par exemple :

  - un projet sans mise à jour depuis des semaines (en tunnel) ;
  - une date de fin dépassée ;
  - une date protégée menacée.

  À regarder chaque semaine au début.

## La première semaine

- [ ] Chaque responsable met à jour la météo de ses projets.
- [ ] Un premier comité se tient avec Setlines à l'écran.
- [ ] Les capacités des équipes sont vérifiées dans l'Arbitrage (taille Portefeuille).
- [ ] Les demandes en attente sont déposées dans l'écran Demandes.
- [ ] Un projet bien construit est enregistré comme modèle (Planning, « Enregistrer comme
      modèle ») pour lancer les suivants.
- [ ] Pour former les équipes : Réglages, Données et RGPD, **Formation** (comptes de stagiaires,
      sur un projet d'entraînement dès qu'ils écrivent, effacés en fin de session).
- [ ] Si les documents vivent dans le Nextcloud ou l'ownCloud de l'organisation : Réglages,
      **Stockage**, **Fichiers des projets** (client OAuth à déclarer sur le serveur, procédure
      dans l'installation) ; chacun relie ensuite son compte dans Mes sessions *(1.0.2, 1.0.7)*.
      Sur un serveur WebDAV (un NAS, par exemple) : seulement l'adresse du dossier commun, et
      chacun entre son mot de passe d'application dans Mes sessions *(1.0.7)*.
- [ ] En version Pro, s'ils vivent dans SharePoint ou OneDrive : même bloc, Microsoft 365
      (application dédiée à inscrire dans Entra ID) *(1.0.3)* ; dans Google Drive : client OAuth
      interne de la console Google Cloud *(1.0.7)* ; procédures dans l'installation.
- [ ] La première sauvegarde est copiée hors du serveur (le kit le fait vers S3 ou SFTP s'il a été
      réglé ainsi à l'installation *(1.0.7)*), et une restauration est essayée (installation sur
      vos serveurs).

## En cas de souci

- **Aide** dans l'application ; **Envoyer un retour** (en bas du menu) pour signaler une
  anomalie ou proposer une évolution : le retour part avec la page et le navigateur, rien de
  plus.
- Une personne ne reçoit pas son lien : vérifiez son adresse dans Équipe et droits, puis le réglage
  SMTP (le journal de l'API dit si l'envoi a échoué).
- Une personne quitte l'organisation : Équipe et droits, **Désactiver**, puis ⋯ › **Fermer ses
  sessions**. Ses projets restent, ses droits disparaissent.

## Pour aller plus loin

- [Manuel par profil](manuel-par-profil.md) : ce que voit et fait chaque profil (lecteur,
  contributeur, responsable de projet, pilote, administration), geste par geste.
