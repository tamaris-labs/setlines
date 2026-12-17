# Manuel d'utilisation par profil

Ce manuel s'adresse aux personnes d'une organisation qui utilisent Setlines au quotidien, une fois
l'outil installé (voir [`installation.md`](installation.md)) et l'organisation décrite (voir
[`demarrage.md`](demarrage.md)). Il est découpé par profil : lisez l'introduction, puis la seule
section qui vous concerne.

Certains écrans décrits ici n'apparaissent pas selon la taille choisie par l'administration
(**Équipe**, **Structure** ou **Portefeuille**). La mention « (taille …) » dit à partir de quelle
taille ils sont disponibles.

## Introduction

### Comment savoir quel est mon profil

Votre profil est le **rôle** que l'administration vous a donné. Il détermine ce que vous voyez et
ce que vous pouvez faire. Trois indices :

- **Votre écran d'accueil et votre menu.** Depuis la 0.1.18, tout le monde arrive sur le même
  écran, le tableau de bord : il se nomme **Mon travail** pour un contributeur, **Tableau de bord**
  pour les autres, et une phrase y dit l'essentiel du jour. Le menu, lui, change : un lecteur a
  **Mes demandes** en deuxième, la direction a **Arbitrage**.
- **Le menu.** **Arbitrage** n'existe que pour qui peut arbitrer, et en taille Portefeuille. **Équipe et droits**,
  **Réglages** et **Retours** n'existent que pour l'administration.
- **La liste des personnes.** Dans **Équipe et droits**, l'administration voit le rôle de chacun.
  Si vous hésitez, demandez-le-lui.

Le rôle se donne sur un **périmètre** : toute l'organisation, une direction, un portefeuille ou
un seul projet. Vous pouvez être responsable de votre projet et lecteur des autres. Le rôle
effectif est le plus élevé de ceux que vous avez, dans la limite de votre type de compte (membre,
invité, prestataire).

Ce que l'application ne vous montre pas, elle ne le donne à personne à votre place : un projet
que vous ne pouvez pas lire est « introuvable », même par la recherche, et l'assistant intégré ne
voit que ce que vous voyez.

### Les cinq profils en un tableau

| | Lecteur | Contributeur | Responsable | Pilote | Administration |
|---|---|---|---|---|---|
| Consulter les projets de son périmètre | oui | oui | oui | oui, sur tout son périmètre | oui |
| Déposer une demande et la suivre | oui | oui | oui | oui | oui |
| Mettre à jour ses tâches et saisir ses temps | non | oui | oui | oui | oui |
| Modifier un projet (planning, jalons, météo) | non | non | oui, le sien | oui | oui |
| Voir les montants (budget, commandes) | non, sauf lecture de direction¹ | non | oui | oui | oui |
| Voir les risques | oui | oui | oui | oui | oui |

| Voir un projet en préparation | non | seulement s'il est de l'équipe | de son équipe | oui | oui |
| Créer un projet | non | non | non² | oui | oui |
| Lancer un projet | non | non | oui, le sien | oui | oui |
| Instruire les demandes | non | non | oui | oui | oui |
| Arbitrer entre les projets | non | non | non³ | oui | oui |
| Gérer personnes, droits, réglages | non | non | non | non | oui |

¹ *(0.1.9)* Un lecteur sur toute l'organisation, une direction ou un portefeuille (directeur
général, directeur financier, élu aux finances) lit les montants de ce périmètre et ses projets
restreints, sans rien modifier.

² *(0.2.1)* Un projet se crée par un pilote ou l'administration, ou par qui a un rôle de
responsable sur un portefeuille. Le responsable d'un projet le reçoit ainsi, ou d'une demande
acceptée ; il le monte et le lance ensuite.

³ *(1.1.3)* Le responsable d'un projet ouvre l'écran Arbitrage en lecture : il voit la
capacité et les projets de son périmètre (les autres sont comptés comme non visibles), sans
valider de scénario.

Deux types de compte complètent ce tableau. L'**invité** (assistance à maîtrise d'ouvrage, élu,
client, partenaire) a un rôle sur ses projets seulement, avec une date de fin d'accès. S'il ne
mène pas le projet (client en lecture, par exemple), il n'en lit ni les risques, ni les
commentaires de météo, ni les courriels de l'équipe *(0.2.1)*. Le **prestataire** ne voit que les
tâches de son entreprise, et, dans l'onglet **Fichiers**, les seuls dossiers que le responsable du
projet partage avec lui (menu du dossier, « Partager avec les prestataires du projet ») : il y lit et
y dépose, rien d'autre *(1.0.4)*. Ils ont un accueil externe et ne figurent pas dans ce manuel au-delà de
ces phrases.

### Ce qui est commun à tous

- **Palette de commandes** : **Ctrl+K** ouvre un projet ou un écran par son nom.
- **Codes** : chaque projet, tâche, story, risque, décision, action, épic, feature ou demande
  porte un code court (P-12, T-4, R-14, DC-3…), devant son titre ; **Copier** sur sa fiche le
  met dans le presse-papiers, et le taper dans **Ctrl+K** ouvre l'objet, si vous pouvez le lire.
- **Aide** : le menu **Aide** contient des articles courts, cherchables, et la liste **Premiers
  pas** propre à votre profil (seulement ce que vos droits permettent).
- **Envoyer un retour** : un bouton de la navigation signale une anomalie ou propose une
  évolution. Le retour part avec la page et le navigateur, rien de plus.
- **Météo d'un projet**, en état de la mer : **calme** (dans les temps), **houle** (à surveiller),
  **grosse mer** (en difficulté).
- **Jetons d'accès personnels** *(0.3.2)* : une fois autorisé par l'administration, **Mes
  sessions**, carte **API et assistants extérieurs** : créez un jeton (lecture, ou écriture en
  version Pro ; 90 jours au plus), affiché une seule fois, pour un outil ou l'assistant de votre
  choix (serveur MCP, exemple de configuration sur la carte). Il agit avec vos droits, rien de plus.
- **Brancher un assistant** *(0.3.3)* : dans l'assistant (Claude, ChatGPT, le Copilot de votre
  entreprise…), ajoutez l'adresse `https://<votre Setlines>/mcp` ; connectez-vous comme
  d'habitude, puis acceptez à l'écran **« Autoriser une application »**. Aucun jeton à copier ;
  l'accès se retire dans **Mes sessions**. Ce qui est permis dépend de la politique de votre
  organisation ([guide](brancher-un-assistant.md)).
- **Au téléphone** *(0.3.2)* : l'action principale de l'écran flotte en bas à droite ; dans un
  projet ou dans Réglages, le sélecteur sous le titre ouvre « Aller à » pour changer de section.
- **Un seul bouton plein par écran** *(0.8.3)* : il propose ce qui vous attend, toujours à la même
  place (en-tête à l'ordinateur, bouton flottant au téléphone et à la tablette). D'abord
  **Décider · n**, qui ouvre l'arbitrage le plus pressé (n compte aussi ceux du collègue que vous
  remplacez), puis **Envoyer ma semaine** quand elle est due, puis **Donner la météo** d'un projet
  sans nouvelles ; sinon, la création propre à l'écran. Les autres gestes restent dans **…**.
- **« Ajouter… » en fin de liste** *(0.8.3)* : sous les projets, les demandes et les risques
  transverses, une ligne discrète ouvre la même saisie que le bouton de l'écran.
- **Sur une tablette en portrait** *(0.8.3)* : le cadre du téléphone reste (barre du bas, bouton
  flottant), le contenu passe sur deux colonnes.
- **Annuler** : la plupart des modifications se défont tout de suite avec **Annuler**. Ce qui est
  plus lourd (clore un projet, retirer un membre) demande une confirmation qui nomme ce que vous
  perdez.

### La carte du menu

Chaque ligne se lit « je vais dans ce menu pour… ». L'ordre est celui d'un pilote ; les autres
profils ont les mêmes entrées, rangées autrement, et le menu ne montre que ce que vos droits et
la taille choisie permettent. Le tableau « Écrans principaux » de votre profil donne le détail.

| Menu | Je vais dans ce menu pour… |
|---|---|
| **En haut du menu** | |
| ├─ Rechercher (Ctrl K) | retrouver un projet, un écran ou une action sans passer par le menu |
| ├─ Notifications | voir ce qui m'attend : alertes, décisions à rendre, messages non lus |
| └─ Mes échanges | reprendre mes fils de discussion, tous projets confondus |
| **Menu principal** | |
| ├─ Tableau de bord | commencer ma journée : l'état du portefeuille et ce qui demande mon attention ; pour qui exécute, il s'appelle « Mon travail » et montre ses tâches et sa semaine |
| ├─ Projets | parcourir le portefeuille, filtrer, ouvrir un projet ou en créer un ; choisir ses colonnes, enregistrer et partager une vue, exporter le tableau vers Excel (0.4.3) |
| ├─ Demandes | déposer une demande, ou instruire celles qui arrivent avant qu'elles deviennent des projets |
| ├─ Arbitrage | prioriser les projets qui se disputent la même capacité, comparer des scénarios et garder la trace de la décision |
| ├─ Plan pluriannuel | suivre le plan de mandat en collectivité, le plan stratégique en entreprise, année par année |
| └─ Planning | voir les plannings de tous mes projets sur une même frise, avec leurs jalons ; « Plusieurs projets » (0.4.1) : projets, phases et liens « attend la fin de » sur un même planning, en lecture, filtré sur un programme ou un portefeuille (0.4.2) |
| **Explorer** | |
| ├─ Panorama | prendre de la hauteur : le portefeuille en carte, en tableau ou par sites |
| ├─ Comités | préparer une instance, son ordre du jour et son support, puis consigner ses décisions |
| ├─ Équipes | voir la charge de chacun et la capacité de mes équipes ; « Par personne » (0.4.2) : la charge de chacun semaine par semaine, face à sa capacité, et son détail par projet |
| ├─ Agenda | voir les échéances, les jalons et les réunions à venir |
| ├─ Achats et marchés | suivre les marchés, les commandes et la sous-traitance liés aux projets |
| └─ Qualité des données | repérer les fiches incomplètes ou plus à jour, et les corriger |
| **Administration** | |
| ├─ Équipe et droits | inviter des personnes et régler qui voit quoi |
| ├─ Réglages | adapter l'outil à mon organisation : modules, référentiels, intégrations, assistant |
| ├─ Retours | lire et traiter les retours envoyés par les utilisateurs |
| └─ Plateforme | gérer les organisations hébergées (administration de la plateforme seulement) |
| **Dans un projet** (le menu laisse place à ses onglets) | |
| ├─ Synthèse | lire l'état du projet d'un coup d'œil : météo, jalons, points d'attention |
| ├─ Planning (Frise en Scrum) | construire et ajuster le calendrier du projet et ses dépendances |
| ├─ Travail | faire avancer les tâches, selon la méthode du projet |
| │  ├─ Kanban | déplacer les cartes d'une colonne à l'autre |
| │  ├─ Sprints | préparer, suivre et clore les sprints |
| │  └─ Lots | suivre les lots et les phases d'un projet par phases |
| ├─ Budget | suivre l'investissement et le fonctionnement, prévu et consommé |
| ├─ Gouvernance | tenir les risques, les décisions et les arbitrages du projet |
| ├─ Échanges | discuter du projet et retrouver ses documents |
| └─ Paramètres | changer la structure du projet : équipe, méthode, options |
| **Toujours à portée** | |
| ├─ Assistant | poser une question sur ce que je peux lire, avec l'aide d'un expert du métier |
| ├─ Aide | comprendre l'écran où je me trouve |
| └─ Favoris et récents | revenir en un clic aux endroits où je vais souvent |

---

## Lecteur

**Qui** : membre de l'organisation, élu interne en collectivité, demandeur. Il consulte et il
demande.

### Ce que le lecteur voit

- Les projets ouverts et ceux dont il fait partie de l'équipe.
- La météo, l'avancement, les jalons et les échanges de ces projets.
- **Ne voit pas** : les montants (sauf en lecture de direction, voir plus haut), dont le montant
  estimé des demandes *(0.2.1)*, la **Qualité des données** (absente de son menu), l'**Arbitrage**, les
  projets restreints ou confidentiels hors de son équipe, les projets **en préparation**. Les
  risques des projets qu'il lit lui restent visibles.

### Écrans principaux

| Écran | À quoi il sert |
|---|---|
| **Tableau de bord** | Votre accueil : une phrase dit l'essentiel, puis ce qui vous attend et l'état des projets que vous lisez |
| **Mes demandes** | Les demandes que vous avez déposées et leur suite |
| **Projets** | La liste des projets que vous pouvez lire ; un clic sur une ligne ouvre l'aperçu du projet sur le côté |
| **Panorama**, **Plan pluriannuel**, **Agenda**, **Achats et marchés** | Sous « Explorer », en lecture. Le Panorama montre le portefeuille en carte : surface selon le budget (ou le nombre de projets si les montants vous sont cachés), couleur selon la météo (Plan pluriannuel et Achats et marchés : taille Portefeuille) |

Les **Comités** sont réservés à la direction (un rôle sur toute l'organisation ou sur une direction) et aux pilotes *(règle redite en 0.5.3)* : qui ne lit que quelques projets ne les voit pas, même s'il en lit un inscrit à l'ordre du jour ; il suit la séance par le lien que donne qui la tient.

### Gestes courants

1. **Retrouver un projet** : **Projets**, ou **Ctrl+K** et les premières lettres de son nom.
2. **Lire l'état d'un projet** : ouvrez-le. La **Synthèse** dit l'état en une phrase, montre la
   ligne de vie (jalons, décisions, aujourd'hui, fin projetée), puis ce qui coince et la suite ;
   « Toute la fiche » se déplie dessous. **Gouvernance** donne l'équipe et l'historique.
3. **Déposer une demande** : **Mes demandes**, **Déposer une demande**. Décrivez le besoin en
   quelques lignes, puis **Déposer la demande**.
4. **Suivre sa demande** : ouvrez-la depuis **Mes demandes**. Son état, l'historique et les
   questions de l'instructeur y figurent ; répondez dans **Échanges et pièces jointes**.
5. **Retirer une demande** devenue sans objet : dans la demande, **Retirer ma demande**.
6. **Lire un échange** : l'onglet **Échanges** de la fiche ; un lecteur lit, il n'écrit pas.
7. **Poser une question sur ce qu'on voit** : l'assistant (voir plus bas) répond sur les projets
   que vous pouvez lire.
8. **Rendre un accord qui vous est demandé** *(0.2.1)* : commanditaire d'un projet ou lecture de
   direction (DGS, élu), un arbitrage peut vous être adressé (un écart à accepter, par exemple).
   Il arrive dans **À traiter** ; **Décider**, choisissez, **Trancher**. C'est le seul geste
   d'écriture d'un lecteur : il ne modifie rien d'autre (voir aussi le geste 9).
9. **Demander un point** *(0.3.0)* : élu ou DGS, commanditaire ou dirigeant qui suit un projet
   sans le modifier : sur la fiche, **Demander un point**, quelques mots, **Envoyer**. Le message
   entre aux échanges du projet (que vous pouvez aussi commenter) et le responsable est prévenu.
10. **Être prévenu d'une grosse mer** *(0.3.0)* : **Notifications**, « Alertes météo » : une
   direction, ou tout ce que vous lisez, et le seuil (grosse mer, ou houle et grosse mer).
   L'alerte part dès que la météo d'un projet que vous lisez franchit ce seuil.

---

## Contributeur

**Qui** : membre d'une équipe projet. Il fait avancer ce qui lui est confié.

### Ce que le contributeur voit

- Ses tâches, celles de ses projets, et les projets ouverts.
- Il met à jour l'avancement, saisit ses temps, commente, dépose des fichiers.
- **Ne voit pas** : les montants (budget, commandes, factures), l'**Arbitrage**, les projets
  restreints ou confidentiels hors de son équipe. Un projet **en préparation** n'est visible que
  s'il fait partie de son équipe.

### Écrans principaux

| Écran | À quoi il sert |
|---|---|
| **Mon travail** | Vos tâches du jour, **Mes tâches** et **Ma semaine** (vos temps jour par jour) ; au téléphone, une journée à l'écran, et « Envoyer ma semaine » quand le projet demande des temps validés (0.4.3) |
| **Projets** | Les projets de votre périmètre |
| **Planning** | Le Gantt ; pour un projet en Scrum, la **Frise** |
| **Agenda** | Échéances et jalons |
| **Demandes** | Les demandes de l'organisation, à lire et à compléter |

Dans un projet, les onglets sont **Synthèse**, **Planning** (ou **Frise**), **Travail** (Kanban,
Lots ou Sprints selon la méthode ; Sprints : taille Structure ou Portefeuille), **Gouvernance** et **Échanges**.

Les **Comités** sont réservés à la direction (un rôle sur toute l'organisation ou sur une direction) et aux pilotes *(règle redite en 0.5.3)* : qui ne lit que quelques projets ne les voit pas, même s'il en lit un inscrit à l'ordre du jour ; il suit la séance par le lien que donne qui la tient.

Au téléphone *(0.2.4)*, si vous avez une demande en cours (déposée, en instruction, à arbitrer ou
en attente), **Demandes** prend le troisième bouton de la barre du bas, pour la suivre sans
chercher. Même chose pour le responsable de projet.

### Gestes courants

1. **Voir ce que j'ai à faire** : **Mon travail**. Les tâches en retard ou proches de l'échéance
   y sont en tête.
2. **Mettre à jour une tâche** : ouvrez-la, réglez l'**Avancement**, ou déplacez sa carte dans le
   Kanban (une colonne, un glissement). **Prendre la tâche suivante** prend une
   carte libre ou l'une des vôtres, jamais celle d'un collègue, et vous l'affecte.
3. **Prendre ou confier une tâche** : sur la fiche, **Affectée à** propose de prendre une tâche
   libre, ou de confier la vôtre à un collègue qui a un rôle sur le projet ; il est prévenu.
   Répartir le travail des autres reste au responsable du projet ou de l'équipe.
4. **Saisir son temps** : sur la fiche de la tâche, panneau **Temps passés**, à la demi-journée
   (un appui : ½ journée, deux : la journée). Indiquer le **reste à faire** fait monter
   l'avancement (jamais baisser : un recul se corrige sur la tâche). **Ma semaine** (dans **Mon travail**) reprend tout, jour par jour.
   Un samedi, un dimanche, un férié ou un jour de fermeture demande un **type** (astreinte, heures
   supplémentaires ; « intervention » pour un prestataire) : dans **Ma semaine**, ouvrir **Week-end**.
5. **Répondre à une question** : un message qui vous mentionne arrive dans les notifications ;
   **Répondre** l'ajoute au fil de la tâche ou du projet.
6. **Mentionner quelqu'un** : dans **Échanges et documents**, tapez `@` ; seules les personnes
   qui voient l'élément sont proposées, et elles sont prévenues.
7. **Joindre un document** : glissez le fichier dans le fil, ou **Déposer un fichier** dans le
   panneau des documents du projet.
8. **Déposer une demande** : **Demandes**, **Déposer une demande**.
9. **Proposer une story** *(0.2.1)* (projet en Scrum) : **Backlog**, champ **Nouvelle story**
   (« En tant que…, je veux… ») puis **Ajouter**. Elle
   attend que le responsable ou le Product Owner la planifie ; vous ne modifiez pas les stories
   des autres.
10. **Signaler un blocage** : commentez la tâche en mentionnant votre responsable. La météo, les
   météo et budget restent à lui.
11. **Avancer plusieurs tâches d'un coup** *(0.8.0)* : dans **Mon travail**, **Sélectionner**,
   cochez vos tâches, puis **Passer à 100 %** ou **Remettre à 0 %** ; **Annuler** défait le lot.
   Décaler des dates ou mettre à la corbeille reste au responsable : ces tâches-là sont refusées,
   avec la raison.

---

## Responsable de projet

**Qui** : le Responsable du projet (cheffe ou chef de projet). Il conduit son projet de bout en bout.

### Ce que le responsable voit

- Tout ce qui concerne ses projets, y compris les **montants** (budget, commandes, factures) et
  les **risques**.
- Les projets **en préparation** dont il est de l'équipe : ils n'entrent ni dans les totaux du
  portefeuille ni dans les indicateurs.
- **Ne voit pas** : les projets restreints ou confidentiels hors de son équipe. Il ne valide pas
  d'arbitrage entre projets (c'est le rôle du pilote) ; s'il mène une équipe, il ouvre
  l'**Arbitrage** pour lire et simuler. Il n'administre pas l'organisation.

### Écrans principaux

| Écran | À quoi il sert |
|---|---|
| **Tableau de bord** | Ce qui vous attend, ce qui inquiète, votre périmètre ; **Arbitrages à rendre** si on vous en a adressé |
| **Projets** | Vos projets ; **Nouveau projet** pour en créer un |
| **Planning**, **Agenda** | Gantt et échéances |
| **Demandes** | Instruire les demandes qui vous reviennent |

Onglets du projet : **Synthèse**, **Planning** (**Frise** en Scrum), **Travail**, **Budget**,
**Gouvernance** (risques, équipe, instances, bénéfices), **Échanges**, **Paramètres**. **Budget**
et **Paramètres** n'apparaissent qu'à qui peut voir les montants ou modifier le projet. Les
instances et les bénéfices attendus demandent la taille Structure ou Portefeuille.

Les **Comités** sont réservés à la direction (un rôle sur toute l'organisation ou sur une direction) et aux pilotes *(règle redite en 0.5.3)* : qui ne lit que quelques projets ne les voit pas, même s'il en lit un inscrit à l'ordre du jour ; il suit la séance par le lien que donne qui la tient.

Un **programme** (groupe de projets) montre dans son onglet **Planning** la frise de ses
sous-projets *(0.1.16)* : une barre par sous-projet, couleur de sa météo, sa référence en
pointillés, ses jalons protégés en losanges (rouge : menacé). Un clic sur un nom ouvre son
planning. Un sous-projet confidentiel n'y figure pas ; la frise dit combien sont cachés.

Un programme se crée aussi directement *(0.8.2)* : **Nouveau projet**, « Un programme » ; il naît
vide, puis reçoit ses projets par le **+** du bloc **Sous-projets** (un nouveau projet, ou un
projet existant que l'on peut modifier). Un projet sans travail propre se convertit par
**Convertir en programme…** du menu **…** ; un programme vide n'entre dans aucun total.
En entreprise, **Demander un arbitrage** propose aussi **Une demande d'investissement** à qui voit
les montants : montant demandé, question, recommandation, et trois réponses fixes (engager,
différer, refuser), adressée au comité d'investissement *(0.8.2)*.

### Gestes courants

1. **Recevoir et monter un projet** : un pilote ou l'administration le crée et vous en nomme
   responsable, ou une demande acceptée crée un projet en préparation (**Créer le projet**).
   Responsable d'un portefeuille, vous créez vous-même : **Projets**, **Nouveau projet** *(0.2.1 :
   sans rôle sur un portefeuille, l'écran le dit)*. **Le monter d'abord** le prépare sans qu'il
   compte encore : fiche, équipe, jalons et budget se montent librement.
   *(1.0.2)* Si l'organisation garde ses fichiers dans Nextcloud, l'onglet **Échanges** propose
   **Nouveau dossier** (créé chez Nextcloud) ou de relier un dossier existant en collant son
   adresse ; chacun l'ouvre avec son propre compte Nextcloud, relié une fois. *(1.0.3)* Même chose
   en version Pro avec SharePoint ou OneDrive, chacun avec son compte Microsoft 365.
2. **Lancer le projet** : le bandeau de la **Synthèse** (ou l'onglet **Paramètres**) propose
   **Lancer le projet**. Cela fige sa **référence** : début, fin, budget prévu et jalons. Le
   projet entre alors dans les totaux. Un projet lancé ne revient pas en préparation. Un
   arbitrage validé qui le planifie le lance aussi.
3. **Dire le motif d'un écart à la référence** : une fois le projet lancé, changer son début,
   sa fin, son budget prévu ou la date d'un jalon de la référence reste possible mais demande un
   **motif** court. Il est demandé une fois par enregistrement, d'où que vienne le changement
   (fiche, Gantt, Kanban, import). Le journal garde l'écart et le motif, sans montant ; la
   fiche montre la référence à côté de la valeur actuelle (**Écart à la référence**).
4. **Tenir le planning** : onglet **Planning**. Déplacez ou allongez une barre, ajoutez des
   tâches et des liens, ajoutez les jalons. *(1.2.0)* Une tâche qui n'a qu'une date limite : case
   **Échéance seule** sur sa fiche, elle tient sur son échéance. Pour reprendre un fichier
   existant, **Importer un planning** (Excel, CSV ou MS Project en XML) : l'application propose la
   correspondance des
   colonnes et montre un aperçu avant de créer les tâches. *(0.4.0)* Avec **Tableur**, la colonne
   Préd. accepte les quatre liens de MS Project (« 3DD+2j », « 4FF ») ; **Colonnes** ajoute pour
   vous % achevé, reste, charge, équipe et, projet lancé, écart et dates réelles ; Ctrl ou Maj et
   un clic sur plusieurs noms les décale ensemble ; **Exporter › MS Project (XML)** rend le
   planning sans aucun montant.
5. **Donner la météo** : sur la **Synthèse**, choisissez calme, houle ou grosse mer et ajoutez
   un commentaire court. Un projet sans mise à jour depuis 30 jours est signalé comme
   possiblement « en tunnel ».
6. **Suivre le budget** : onglet **Budget**. Le prévu (investissement et fonctionnement, ou
   CAPEX et OPEX, par exercice), l'engagé (commandes) et le réalisé (factures) y sont côte à côte
   (budget détaillé : taille Portefeuille). Une facture ne peut pas dépasser sa commande. Chaque
   ligne dit son **disponible** ; une commande qui le dépasse est signalée dès la saisie, ou refusée
   si l'organisation a choisi « bloquer ». La commande porte son exercice, la facture compte à sa
   date ; **Exporter le budget (Excel)** emporte lignes, commandes et factures. Un programme a son
   onglet Budget, la somme de ses sous-projets. **Importer un fichier** (menu « … » de l'onglet,
   0.5.1) : téléchargez le modèle, remplissez lignes, commandes et factures, essayez à blanc, puis
   confirmez ; un réimport met à jour sans doubler. Pilote ou administration : l'**AP** d'un
   programme (ou son **enveloppe pluriannuelle** en entreprise) et ses **reports** de crédits
   d'un exercice au suivant, avec un motif.
   Fournisseurs, partenaires et marchés sont dans **Achats et marchés** (taille Portefeuille).
7. **Suivre les risques** : onglet **Gouvernance**, **Ajouter un risque**. Les risques élevés
   sont comptés sur l'onglet.
8. **Préparer et tenir un Copil** (taille Structure ou Portefeuille) : onglet **Gouvernance**, **Nouvelle séance**. Le support se
   prépare à partir du projet ; figez-le avant la séance. Pendant la séance (**Tenir la
   séance**), notez décisions et actions ; **Valider le compte rendu** l'envoie aux
   participants, et les actions à leurs porteurs.
9. **Demander une décision sans attendre le Copil** : panneau **Arbitrages** de la fiche. Posez
   la question à une personne qui peut lire le projet, avec deux à quatre options, leur impact
   et votre recommandation.
10. **Inviter quelqu'un** : **Paramètres**, équipe : ajoutez une personne de l'organisation, ou
    **Inviter un extérieur** (partenaire, prestataire) avec une date de fin d'accès.
11. **Instruire une demande** : **Demandes**, ouvrez-la, répondez au demandeur, notez-la selon
    les critères (notation des demandes : taille Portefeuille) ; si elle est acceptée, **Créer le
    projet**.
12. **Remettre le projet sur papier** *(0.2.2)* : sur la **Synthèse**, **Fiche d'une page (PDF)**
    pour un point rapide, ou **Dossier projet (PDF)** pour le dossier complet : identité, état et
    projection, sous-projets d'un programme, jalons, budget, risques ouverts, gouvernance, équipe,
13. **Mettre les recettes en face des dépenses** *(0.3.0)* : panneau **Budget et achats**, onglet
    **Recettes et subventions** : subvention (aide en entreprise), recette ou participation, son
    financeur, son exercice et son état (attendu, acquis, encaissé). Le reste à charge (prévu
    moins acquis) s'affiche en tête. Qui ne voit pas les montants ne voit pas cet onglet.
14. **Faire d'un projet un modèle** *(0.3.1)* : onglet **Planning**, **Enregistrer comme modèle**.
    Phases, tâches, jalons, durées en jours ouvrés et liens sont proposés à toute l'organisation
    à la création d'un projet, sans personne, montant ni avancement. Un projet confidentiel ne
    devient pas un modèle.
15. **Relier le projet au dépôt de code** *(0.3.1, Pro, si l'administration l'a activé)* :
    **Rapports** du projet agile, carte **Dépôt de code**, **Relier à un dépôt**. Un commit, une
    demande de fusion ou un ticket qui cite le code d'une tâche (T-45, *1.2.0* ; les anciennes
    références `SL-…` restent reconnues) s'affiche sur la tâche ; **Relire le dépôt** pour mettre à
    jour.
16. **Cocher la conformité** *(0.5.3, taille Structure ou Portefeuille)* : bloc **Conformité** de
    la fiche (onglet Synthèse) ; chaque point est **À faire**, **Fait** ou **Sans objet** (une
    phrase de motif), avec au besoin un document du projet. Au lancement et à la clôture, les
    points obligatoires manquants sont rappelés ; en mode bloquer, le passage attend qu'ils soient
    faits. Un référent conformité (RSSI, DPO) coche de même sur les projets qu'il lit.
17. **Suivre une demande** *(0.5.3)* : sur sa fiche, le **Fil de la demande** réunit statuts,
    décisions et messages ; **Écrire** prévient le demandeur et l'instruction.
18. **Reprendre un projet depuis un autre outil** *(0.6.3)* : **Importer un planning** accepte
    l'export CSV de Jira, de Redmine ou d'OpenProject tel quel ; **Contrôler avant d'importer**
    dit ce qui sera importé, rejeté ou corrigé, rien n'est écrit avant **Importer**. Pour un projet
    agile, **Importer un backlog** dans le backlog reprend un export de Jira, Linear ou GitHub en
    stories ; les assignés sont rapprochés des membres, jamais un compte n'est créé.
19. **Suivre une epic Jira** *(0.6.3, version Pro)* : sur la fiche d'une tâche, bloc **Jira**,
    indiquez la clé de l'epic (par exemple PORT-12) ; la tâche montre ses tickets à faire, en
    cours et terminés, relus chaque nuit ou par **Actualiser**. Tous ceux qui lisent le projet
    voient ce décompte, jamais le texte des tickets.

---

## Pilote

**Qui** : direction, bureau des projets. Le pilote arbitre.

### Ce que le pilote voit

- Tout son périmètre, avec les **montants** et les **risques**, y compris les projets restreints
  au-dessus desquels il se trouve et les projets **en préparation**.
- Un projet **confidentiel** s'affiche pour lui comme une ligne « Projet confidentiel » : il
  voit **combien, jamais quoi**. Le budget de la ligne s'affiche et compte dans les totaux ; ni
  nom, ni objectif, ni responsable, ni météo, ni avancement, ni dates, ni risques. L'assistant
  suit la même règle. Pour que le pilote voie tout, le projet se règle « restreint ».
- Peut valider un arbitrage s'il pilote toute l'organisation.

### Écrans principaux

| Écran | À quoi il sert |
|---|---|
| **Tableau de bord** | Votre accueil, « Le point du jour » : une phrase d'état, puis **Ma journée** (à traiter, les retards d'abord), **Mon portefeuille** (projets par direction, où regarder, projets à surveiller) et **Mes équipes** (charge demandée) |
| **Projets** | La liste complète de votre périmètre ; un clic sur une ligne ouvre l'aperçu du projet sur le côté, ↑ ↓ passent au voisin |
| **Panorama** | Sous « Explorer » : le portefeuille en carte, en tableau ou par sites ; « Regrouper par » range par organisation, thème, type, méthode, équipe, météo ou exercice |
| **Comités** | Sous « Explorer » : le dossier d'un comité de portefeuille ; **Présenter** le projette en plein écran, un projet par page |
| **Demandes** | Les idées et besoins, avant qu'ils deviennent des projets |
| **Arbitrage** | La priorité entre projets qui se disputent la même capacité (taille Portefeuille) |
| **Plan pluriannuel** | Le plan de mandat en collectivité, le plan stratégique en entreprise (taille Portefeuille) |
| **Planning** | Les plannings de tous vos projets |
| **Agenda**, **Achats et marchés**, **Qualité des données** | Sous « Explorer » (Achats et marchés : taille Portefeuille ; Qualité des données : taille Structure ou Portefeuille) |

### Gestes courants

1. **Lire le portefeuille** : le **Tableau de bord**, onglet **Mon portefeuille**, pour l'essentiel ;
   le **Panorama** pour explorer. Changez « Regrouper par » ; **puis par** ajoute un second regroupement qui
   subdivise chaque groupe.
2. **Traiter les demandes** : **Demandes**, ouvrez une demande, notez-la selon les critères
   (taille Portefeuille), puis acceptez-la (**Créer le projet**) ou refusez-la en disant pourquoi. Le demandeur est prévenu.
3. **Arbitrer** (taille Portefeuille) : **Arbitrage** place les projets dans la capacité des équipes, mois par mois.
   Changez un rang, suspendez un projet, ajoutez une demande : les conflits et les dates
   bougent. Un clic sur un mois de la grille de charge ajuste la capacité d'une équipe (congés,
   renfort).
4. **Comparer des options** : **Enregistrer…** garde un scénario. Cochez-en jusqu'à trois pour
   les comparer au plan validé, puis ouvrez l'**Atelier de décision**.
5. **Valider un arbitrage** : **Valider** fige une référence (le « plan de référence »). Elle
   sert ensuite de base aux écarts. L'application nomme le plan qu'elle remplace.
6. **Rendre un arbitrage demandé** : **Arbitrages à rendre**, sur le **Tableau de bord**.
   Tranchez (la réponse entre au registre des décisions) ou renvoyez en instance : la question
   s'inscrit à l'ordre du jour du prochain Copil.
7. **Suivre le plan pluriannuel** (taille Portefeuille) : **Plan pluriannuel**, jalons du mandat
   ou du plan stratégique, et bilan de mi-mandat ou de mi-parcours.
8. **Contrôler la qualité des données** (taille Structure ou Portefeuille) : **Qualité des
   données** liste ce qui manque ou se
   contredit (pas de responsable, dates dépassées, jalons passés non cochés, engagé au-delà du
   prévu). Chaque constat dit où le corriger.
9. **Exporter** pour un comité : le menu **Exporter** d'un écran produit un PDF, un PowerPoint
   ou un CSV. Chaque export est tracé au journal.
10. **Tenir les décisions d'un comité** *(0.5.3)* : dans **Décisions prises**, chaque décision
    entre aussitôt au registre du projet et se corrige en la remplaçant ; **Insérer les décisions
    prises** les reprend dans le compte rendu. En séance, la destinataire d'un arbitrage en
    attente le rend avec **Rendre l'arbitrage** ; si l'option des instances est activée, un
    arbitrage adressé à l'instance du comité se rend **au nom de l'instance**.
11. **Envoyer chaque mois le tableau de bord aux élus** *(0.6.3, version Pro)* : **Réglages ›
    Discussions, canaux et courriel**, carte **Envois mensuels**, **Programmer un envoi** : le tableau de bord (de
    l'organisation ou d'une direction) ou le dossier d'un projet, le jour du mois, les
    destinataires parmi les membres. Chacun reçoit un PDF fait avec ses propres droits ;
    **M'envoyer un essai** le montre avant le premier envoi.
12. **Demander un point sur plusieurs projets** *(0.8.0)* : **Projets**, **Sélectionner**, cochez
    les projets (Maj et clic pour un intervalle), **Demander un point** : un seul message, au fil de
    chaque projet, et leurs responsables prévenus ; **Exporter la sélection (CSV)** emporte ces
    lignes seules.

### Direction et décideur

L'application ne crée pas de profil « décideur » à part : la direction, ce sont les pilotes et
l'administration. Leur menu s'ouvre sur le **Tableau de bord**, puis **Projets**, **Demandes**,
**Arbitrage**, **Plan pluriannuel** (ces deux écrans en taille Portefeuille) et **Planning** ; le
**Panorama** et les **Comités** sont sous « Explorer ». Un élu, un dirigeant ou une direction qui ne fait que consulter se voit plutôt
donner le rôle de lecteur, ou celui d'invité avec date de fin si la personne est extérieure à
l'organisation.
*(0.3.0)* Un lecteur de direction (élu, DGS) ou un commanditaire peut commenter et **Demander
un point** (geste 9 du lecteur), poser ses **alertes météo** (geste 10), et le pilote remet le
**Tableau de bord (PDF)** d'une page depuis **Projets**. Le commanditaire d'un programme lit tous
ses sous-projets, restreints et confidentiels compris : la page du programme le lui rappelle.
*(0.5.2)* Le **Tableau de bord (PDF)** est ouvert à tout membre de l'organisation, depuis
**Projets** : un dirigeant lecteur qui n'a pas accès aux comités le tire lui-même, avec ce qu'il
peut lire. En séance, il **suit le comité au téléphone** depuis l'adresse que donne qui le tient ;
les décisions notées en séance entrent aussitôt au registre de chaque projet. Les projets en
cours portent une **note** (fiche, grille et Panorama) que seuls les pilotes et l'administration
donnent. Démonstration d'Orvane : Bertrand Roche, directeur administratif et financier, lecteur
de toute l'organisation.

---

## Administration

**Qui** : la personne qui configure l'organisation. Elle voit tout, sauf ce que son équipe
réserve : un projet confidentiel reste visible de son seul équipe.

### Écrans principaux

En plus du menu de la direction :

| Écran | À quoi il sert |
|---|---|
| **Équipe et droits** | Les personnes, leurs rôles, le compteur de sièges, le journal de toute l'organisation, les sessions |
| **Réglages** | La configuration, en onglets |
| **Retours** | Les retours des utilisateurs, à traiter |

Onglets de **Réglages** : **Référentiels** (directions, portefeuilles, équipes et capacités,
types, thèmes, étiquettes), **Fonctions**, **Démarrer avec l'IA**, **Intelligence artificielle**,
**Connexion unique**, **Discussions, canaux et courriel**, **Sécurité**, **Données et RGPD**,
et **Hébergement** quand l'installation appartient à l'organisation (sur ses serveurs).

### Gestes courants

1. **Décrire l'organisation** : **Réglages**, **Référentiels**. Saisissez directions,
   portefeuilles, et pour chaque équipe ses jours disponibles par mois et sa réserve pour
   l'imprévu : c'est ce qui permet à **Arbitrage** de dire si le plan tient (équipes et capacités :
   taille Structure ou Portefeuille ; Arbitrage : taille Portefeuille). Tout se renomme
   ensuite. Réglez aussi le **type d'organisation** (secteur public ou secteur privé) : il
   choisit le vocabulaire, investissement et fonctionnement ou CAPEX et OPEX, TTC ou HT.
2. **Choisir les fonctions affichées** : **Réglages**, **Fonctions**. Choisissez l'usage
   d'abord (**Projets**, **Pilotage seul** ou **Complet**), puis la taille (**Équipe**,
   **Structure** ou **Portefeuille**). Masquer une fonction la retire des menus, de l'aide et de
   la recherche, sans supprimer de données ni changer de droits.
3. **Inviter des personnes** : **Équipe et droits**, ajoutez la personne ; elle reçoit un lien de
   connexion par courriel, valable 20 minutes, sans mot de passe. Un invité (assistance,
   élu, client, partenaire) reçoit une date de fin d'accès.
   Pour beaucoup de personnes à la fois, **Importer des personnes** (Excel ou CSV) : la case **Mettre
   à jour les personnes déjà là** change leur rôle sur l'organisation, leur fonction et leur équipe
   (ajoutée), jamais le rôle d'un administrateur. **Annuler cet import**, juste après, ou **Annuler
   le dernier import** dans les actions de l'écran, pendant sept jours : les personnes ajoutées
   perdent l'accès (désactivées si elles se sont déjà connectées), les personnes mises à jour
   retrouvent rôle, fonction et équipes d'avant *(0.2.6)*.
4. **Donner un rôle** : toujours sur un périmètre (organisation, direction, portefeuille ou
   projet), à une personne ou à une équipe. Donnez le rôle le plus bas qui suffit.
5. **Régler la visibilité d'un projet** : ouvert, restreint ou confidentiel, dans les
   **Paramètres** du projet. Un projet restreint n'est visible que de son équipe et des
   pilotes au-dessus ; un confidentiel, de son seul équipe.
6. **Retirer l'accès d'une personne qui part** : **Équipe et droits**, **Désactiver**, puis
   **Fermer ses sessions**. Ses projets restent, ses droits disparaissent.
7. **Régler la sécurité et la connexion** : **Réglages**, **Sécurité** (double facteur des
   administrateurs, sessions) et **Connexion unique** si l'organisation a un annuaire. Le double
   facteur est exigé pour administrer en production ; sur une installation d'essai, il est
   facultatif et un bandeau le rappelle *(0.2.3)*.
   Trois réglages de cette carte vont plus loin, tous désactivés par défaut *(0.2.6)* :
   - **Exiger aussi de toute l'organisation** (sous le double facteur des administrateurs) : chaque
     personne sans double facteur le met en place à sa connexion suivante, avant tout autre écran
     (seule la déconnexion reste possible). Les sessions en cours ne changent pas avant cette
     connexion ; la connexion unique et la démonstration en sont dispensées. Il faut que le serveur
     ait sa clé de chiffrement (`SETLINE_SECRET_KEY`), sinon le réglage est refusé. Le changement est
     inscrit au journal.
   - **Fichiers à macros** : le dépôt refuse les documents qui portent des macros (Office,
     OpenDocument, y compris dans une archive). Les fichiers déjà déposés ne changent pas ; chaque
     refus est inscrit au journal. Ce contrôle ne dépend pas de l'antivirus.
   - **Accès accompagné** : pour être aidé sur vos données, vous donnez à une personne nommée de
     l'assistance (nom, courriel, lecteur ou contributeur, de une heure à sept jours) un compte
     ordinaire de l'organisation. Il se ferme seul à l'heure dite, ou tout de suite par **Retirer**.
     Tant qu'il est ouvert, un bandeau le rappelle aux administrateurs ; l'octroi, le retrait et
     les actions de la personne sont au journal. Aucun courriel n'est envoyé : la personne demande
     son lien de connexion avec l'adresse saisie. Les projets confidentiels lui restent masqués selon
     son rôle.
8. **Régler l'assistant** : **Réglages**, **Intelligence artificielle** : choix du fournisseur,
   ou d'un modèle hébergé en interne, et désactivation possible. L'assistant agit avec
   l'identité de la personne et ne lit que ce qu'elle lit.
9. **Répondre aux demandes de données personnelles** : **Réglages**, **Données et RGPD**, et
   **Équipe et droits** pour exporter ou effacer les données d'une personne. Le modèle de
   registre est joint au kit (`RGPD.md`).
10. **Lire le journal** : **Équipe et droits**, journal de l'organisation (qui a fait quoi, y
    compris les exports et les écarts à la référence).
11. **Sauvegardes** : elles se font au niveau du serveur, tous les jours, par le kit
    (`backup.sh`, `restore.sh`). Leur mise en place, la copie hors du serveur et la
    restauration sont décrites dans `GUIDE-INSTALLATION.md`. Faites un essai de restauration
    avant de saisir des données réelles. **Phrase des sauvegardes** *(0.2.3)* : **Réglages**,
    **Sécurité**, **Afficher la phrase**, puis **J'ai rangé la phrase** une fois copiée dans un
    coffre, à part du serveur. Sans elle, les sauvegardes d'un serveur perdu sont illisibles ; en
    production, un rappel reste affiché tant que ce n'est pas confirmé.
12. **Vérifier le courriel** *(0.2.3)* : **Réglages**, **Discussions, canaux et courriel**,
    **Envoyer un courriel d'essai**. La carte dit le serveur, le mode de connexion et l'adresse
    d'expédition ; un échec s'affiche en clair. Faites ajouter cette adresse aux expéditeurs
    autorisés de votre messagerie, pour que les liens de connexion n'arrivent pas en courriels
    indésirables.
13. **Traiter les retours** : **Retours** liste ceux des utilisateurs, à qualifier et à
    traiter.
14. **Essayer avec un jeu d'exemple** *(0.2.5, organisation d'essai seulement)* : **Réglages**,
    **Données et RGPD**, carte **Données de l'essai**. Dans une organisation vide, choisissez un
    jeu fictif (service numérique, commune, commune enrichie, petite commune, métropole,
    entreprise en français ou en anglais, artisan) et **Charger le jeu**. **Repartir de zéro…**
    vide ensuite toute l'organisation, ce que vous y avez ajouté compris, et peut recharger un
    autre jeu : retapez le nom de l'organisation, téléchargez l'export d'abord si vous voulez
    garder une trace. Restent les réglages, les vraies personnes et leurs rôles sur
    l'organisation ; l'opération est écrite au journal. La carte n'existe pas en production.
15. **Former des personnes** *(0.3.1)* : **Réglages**, **Données et RGPD**, **Formation**.
    Nommez la session, le nombre de comptes par profil et, dès qu'un stagiaire écrit
    (contributeur ou responsable), le projet d'entraînement : il n'écrit que là. Les liens de
    connexion ne s'affichent qu'une fois ; **Terminer la session** efface les comptes et leurs
    données personnelles.
16. **Régler la taille et le calendrier** *(0.3.1)* : **Réglages**, **Fonctions** : taille
    (Équipe, Structure, Portefeuille), fonctions proposées, modules **Pro** ; **Planning détaillé** :
. **Ouvrir l'API et les assistants extérieurs** *(0.3.2)* : **Réglages**, **API et
    assistants** (1.0.8), carte **API et assistants extérieurs** : ouvrez l'API (depuis la 0.3.3, une politique autre qu'« Interdit »)
    (jamais en démonstration), puis autorisez chaque personne jusqu'à une date (un an au plus ;
    jamais un invité ni un prestataire). Le journal d'usage montre chaque appel, refus compris ;
    un jeton se révoque d'ici. L'écriture (action, commentaire, demande) relève de la version Pro.
. **Choisir ce que l'organisation autorise** *(0.3.3)* : même carte, **politique** : « Interdit »
    (par défaut), « Outils de l'entreprise seulement » (déclarez les applications permises ; un
    « outil interne sans OAuth » peut garder un jeton personnel en lecture seule, 30 jours au plus)
    ou « Outils externes permis » (bloquez au besoin une application). Réglages communs : lecture
    seule imposée, projets confidentiels exclus, durée maximale, réseaux autorisés. Les accès
    accordés s'affichent ici et se retirent ([guide](brancher-un-assistant.md)).
. **Régler la conformité** *(0.5.3)* : **Réglages › Conformité** (taille Structure ou
    Portefeuille) : ajoutez une check-list depuis un modèle proposé ou créez la vôtre (points,
    porte, mode avertir ou bloquer, portée), désignez les types de projets numériques et les
    référents conformité, et indiquez le **statut NIS 2** de l'organisation.
. **Nommer les instances de décision** *(0.5.3, option coupée par défaut)* : **Réglages ›
    Fonctions**, carte **Instances de décision** : activez l'option et nommez le bureau ou le
    comité de direction ; un comité se rattache ensuite à son instance. Une instance qui a des
    arbitrages en attente reste active.
. **Relier Jira** *(0.6.3, version Pro)* : **Réglages › Fonctions**, bloc **Dépôt de code et Jira** (1.0.8), carte **Jira** : déclarez le
    site (Jira Cloud, Server ou Data Center), le compte et son jeton d'API, gardés chiffrés, puis
    **Tester**. Les responsables de projet relient ensuite une epic à une tâche. Le serveur doit
    pouvoir joindre le site ([installation](installation.md), « Appels sortants »).

---

## L'aide intégrée

Dans l'application : menu **Aide** (**Ctrl+K** ouvre les projets et les écrans, pas les
articles). Chaque article est court, et la recherche porte sur le titre, les mots-clés et le
texte. Les réglages d'administration ne s'affichent qu'à l'administration, l'arbitrage qu'à qui
peut simuler, et l'article d'une fonction masquée disparaît avec elle.

| Pour savoir comment | Article |
|---|---|
| Se repérer | Bien démarrer avec Setlines ; Favoris, récents et navigation dans un projet |
| Donner la météo | Donner la météo d'un projet |
| Lire une fiche | La fiche projet ; Où changer la fiche, l'équipe ou la corbeille d'un projet ? |
| Monter un projet puis le lancer | Monter un projet avant de le lancer |
| Changer une date ou un budget après lancement | Changer les dates ou le budget d'un projet lancé |
| Planifier | Modifier un planning (Gantt) ; Suivre en Kanban ; Sprints, backlog et poker ; Importer un planning Excel, CSV ou MS Project |
| Saisir son temps | Saisir son temps passé |
| Le budget | Budget, commandes et factures |
| Les instances | Préparer et tenir un Copil |
| Décider hors instance | Demander une décision à un supérieur sans attendre le Copil |
| Déposer une idée | Déposer une demande |
| Arbitrer | Arbitrer entre les projets ; Lire la carte du portefeuille ; Lire le plan de mandat ou le plan stratégique |
| Qui voit quoi | Qui voit quoi ? ; Inviter quelqu'un sur un projet |
| Échanger | Échanges et documents ; Documents du projet et partage avec un externe |
| Contrôler ses données | Vérifier ses données |
| Exporter | Exporter (PDF, PowerPoint, CSV) |
| Pourquoi on vous demande de confirmer | Pourquoi l'application demande-t-elle de confirmer ? |
| Données personnelles et sécurité | Mes données, export et RGPD ; Sessions et journal des connexions |
| Choisir les fonctions affichées | Projets, Pilotage seul ou Complet : choisir les fonctions affichées |
| Utiliser l'assistant | L'assistant IA |

### L'assistant

L'assistant répond sur vos projets, rédige (relance, compte rendu, synthèse), explique les
projections et propose des créations que vous validez. Il ne modifie rien sans votre validation.
Il ne voit que ce que votre profil vous montre : un lecteur n'obtient pas de montants par son
intermédiaire. Si l'administration l'a désactivé, il n'apparaît pas.

### Quand ça ne marche pas comme prévu

- Un écran dit qu'il est fermé à votre profil : c'est voulu, l'écran le dit au lieu de s'afficher
  vide. Demandez à l'administration si votre rôle doit changer.
- Une erreur indique d'attendre quelques secondes : trop de demandes sont parties de la même
  connexion ; recommencez après le délai indiqué.
- Une anomalie ou une idée : **Envoyer un retour**, en bas du menu.
