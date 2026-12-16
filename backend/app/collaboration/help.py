"""Aide en ligne et premiers pas (lot L10).

- Articles d'aide courts, cherchables sans IA (recherche plein texte tolérante aux accents) ;
  l'assistant s'en sert aussi comme source.
- Premiers pas : une liste d'étapes adaptée au profil, cochée automatiquement d'après le journal
  (ce que la personne a déjà fait) ou à la main ; l'état est propre à chaque personne.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.arbitrage.arbitrage import can_read_peak, can_simulate
from app.collaboration.help_more import MORE
from app.collaboration.help_steps import STEPS, Step
from app.core.auth import Context, Ctx
from app.models import AccountType, ActivityLog

router = APIRouter(prefix="/api")


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    tags: str
    body: str
    link: str | None = None
    members_only: bool = False
    #: Module (lot V) dont dépend l'article : masqué avec lui (app/organisation/modules.py)
    module: str | None = None
    #: Réglage réservé à l'administration : l'aide ne le montre pas aux autres (0.1.2)
    admin_only: bool = False
    #: Texte en taille Équipe, sans arbitrage ni comité (0.2.5, relevé de la 0.2.1)
    team_body: str | None = None


DEMARRER_EQUIPE = (
    "Setlines réunit vos projets, leurs plannings et le travail de l'équipe. Chacun arrive "
    "sur son tableau de bord (Mon travail pour un contributeur) ; le reste est sous "
    "**Explorer**. La palette **Ctrl+K** ouvre n'importe quel projet ou écran. Chaque écran "
    "porte le nom de sa fonction : Planning, Mon travail, Sprints…"
)
ESSAI_EQUIPE = (
    "Une heure suffit pour juger sur vos propres projets. **1. Régler** (administration) : "
    "Réglages, onglet **Fonctions** : secteur public ou privé, usage et taille. **2. "
    "Importer** : vos personnes et votre liste de projets depuis un fichier Excel ou CSV, puis "
    "le planning d'un projet depuis Excel ou MS Project. **3. Suivre** : donnez la météo de "
    "deux ou trois projets. **4. Inviter** : deux collègues, qui retrouvent leurs tâches dans "
    "Mon travail. À chaque étape, **Envoyer un retour** (navigation ou Ctrl+K) : ce qui "
    "manque, ce qui gêne, ce qui plaît. Chaque retour est lu."
)


ARTICLES: list[Article] = [
    Article(
        "demarrer",
        "Bien démarrer avec Setlines",
        "début accueil prise en main navigation",
        "Setlines réunit le portefeuille, les plannings, les instances et l'arbitrage. Chacun "
        "arrive sur son tableau de bord (Mon travail pour un contributeur) ; le reste est sous "
        "**Explorer**, dont le Panorama (carte, tableau, sites). La palette **Ctrl+K** ouvre "
        "n'importe quel projet ou écran, même absent du menu. Chaque écran porte le nom de sa "
        "fonction : Planning, Arbitrage, Panorama…",
        "#/tableau-de-bord",
        team_body=DEMARRER_EQUIPE,
    ),
    Article(
        "essai",
        "Essayer Setlines avec vos projets",
        "essai évaluation découvrir tester par où commencer premier jour retour avis",
        "Une heure suffit pour juger sur vos propres projets. **1. Régler** (administration) : "
        "Réglages, onglet "
        "**Fonctions** : secteur public ou privé, usage (Projets, Pilotage seul, Complet) et "
        "taille. **2. Importer** : vos personnes et votre liste de projets depuis un fichier "
        "Excel ou CSV, puis le planning d'un projet depuis Excel ou MS Project. **3. Suivre** : "
        "donnez la météo de deux ou trois projets et regardez le Panorama. **4. Inviter** : "
        "deux collègues, qui retrouvent leurs tâches dans Mon travail. **5. Décider** (Pilotage "
        "seul ou Complet) : un scénario dans l'Arbitrage, puis un comité. À chaque étape, "
        "**Envoyer un retour** (navigation ou Ctrl+K) : ce qui manque, ce qui gêne, ce qui "
        "plaît. Chaque retour est lu.",
        members_only=True,
        team_body=ESSAI_EQUIPE,
    ),
    Article(
        "meteo",
        "Donner la météo d'un projet",
        "météo état calme houle grosse mer tunnel mise à jour",
        "La météo dit en un geste comment va le projet : **calme** (tout va bien), **houle** "
        "(vigilance) ou **grosse mer** (difficulté sérieuse). Depuis la fiche projet, choisissez "
        "l'état et ajoutez un commentaire court. Un projet sans mise à jour depuis 30 jours est "
        "signalé comme possiblement « en tunnel ».",
    ),
    Article(
        "fiche",
        "La fiche projet",
        "fiche projet objectif responsable jalons risques budget",
        "La fiche rassemble l'objectif, le responsable, les dates, le budget, les jalons et les "
        "risques. Les jalons **protégés** ont une date due : s'ils glissent au-delà, ils passent "
        "en rouge partout. Les montants et les risques n'apparaissent qu'aux rôles qui ont le "
        "droit de les voir. L'objectif, lui, est lu par tous ceux qui voient le projet : n'y "
        "écrivez pas un montant qui doit rester réservé.",
    ),
    Article(
        "planning",
        "Modifier un planning (Gantt)",
        "gantt planning tâche dépendance glisser décaler reprogrammer programme frise sous-projets",
        "Dans Planning, faites glisser une barre pour la déplacer, son bord pour changer "
        "sa durée. Les dépendances décalent automatiquement les tâches suivantes. Les phases "
        "suivent leurs tâches. Un contributeur ne met à jour que l'avancement ; le responsable "
        "modifie tout. Exportez le planning en PDF, PNG, Excel ou MS Project (XML) depuis le "
        "menu Exporter. Le planning "
        "d'un programme montre d'abord la frise de ses sous-projets : leurs dates, la couleur "
        "de leur météo, leur référence en pointillés et leurs jalons protégés ; un clic ouvre "
        "le leur.",
        "#/planning",
        module="planning",
    ),
    Article(
        "kanban",
        "Suivre en Kanban",
        "kanban colonnes cartes flux",
        "La vue Kanban d'un projet range ses tâches par colonne. Les colonnes sont liées à des "
        "étapes : déplacer une carte met à jour son avancement. Le responsable du projet choisit "
        "les colonnes.",
        module="work",
    ),
    Article(
        "agile",
        "Sprints, backlog et poker",
        "agile scrum sprint backlog story points vélocité rétrospective review poker lull",
        "Un projet agile a un backlog priorisé, des sprints et des stories estimées en points ; "
        "Definition of Ready et Definition of Done se cochent story par story. Planification "
        "réunit les sprints à venir, l’inter-sprint (pause entre deux sprints) et la capacité ; "
        "Rapports, les métriques et les sprints clos. La review prépare un support, la rétro "
        "recueille Garder / Arrêter / Commencer, et le planning poker se joue à plusieurs.",
        module="sprints",
    ),
    Article(
        "instances",
        "Préparer et tenir un Copil",
        "copil coproj instance séance réunion compte rendu rida décision action",
        "Depuis la fiche, l'onglet Gouvernance › Instances crée une séance (Copil, Coproj). "
        "Le support se "
        "prépare tout seul à partir du projet ; figez-le avant la séance. Pendant la séance, "
        "notez les décisions et les actions (RIDA) ; à la clôture, le compte rendu part aux "
        "participants et les actions à leurs porteurs.",
        module="instances",
    ),
    Article(
        "plan",
        "Lire le plan de mandat ou le plan stratégique",
        "plan mandat stratégique pluriannuel roadmap trimestre phare structurant préprojet",
        "Plan pluriannuel montre les années du plan : en haut les projets phares, "
        "visibles des "
        "habitants ou des clients ; en dessous les projets internes et structurants. Les "
        "préprojets (demandes ouvertes) sont hachurés. L'échelle s'élargit avec "
        "l'éloignement : trimestres pour l'année en cours et la suivante, puis semestres, puis "
        "années. Chaque ligne porte une confiance de planification, calculée, qui dit combien ses "
        "dates sont sûres (rien à voir avec l'engagé financier des commandes). Barre pleine : "
        "acté (planning détaillé et arbitrage validé) ; bords estompés : planifié ; hachures : "
        "envisagé. Le budget se lit par exercice. On place un projet dans le "
        "plan depuis sa fiche ; l'administrateur règle le nom et la période dans Réglages.",
        "#/plan",
        members_only=True,
        module="plan",
    ),
    Article(
        "demandes",
        "Déposer une demande",
        "demande idée besoin expression priorisation lineup score",
        "Demandes recueille les idées et expressions de besoin. Chacun peut déposer ; "
        "les pilotes instruisent, notent selon les critères et transforment une demande retenue "
        "en projet, ou la passent dans l’arbitrage pour en mesurer l'effet.",
        "#/demandes",
        members_only=True,
    ),
    Article(
        "peak",
        "Arbitrer entre les projets",
        "peak arbitrage capacité charge scénario simulation baseline conflit priorisation "
        "congés renfort dépendance comparer",
        "Arbitrage place les projets dans la capacité des équipes, mois par mois. "
        "Changez un rang, suspendez ou ajoutez une demande, et voyez les conflits et les dates "
        "bouger. Validez pour figer le plan de référence : il sert à mesurer les écarts. Un clic "
        "sur un mois de la grille de charge ajuste la capacité de l'équipe (congés, renfort). "
        "Un projet qui en attend un autre (panneau Dépendances de sa fiche) est placé après "
        "lui. « Enregistrer… » garde un scénario : rouvrez-le, ou cochez-en jusqu'à trois pour "
        "les comparer au plan validé.",
        "#/peak",
        members_only=True,
        module="peak",
    ),
    Article(
        "arbitrages",
        "Demander une décision à un supérieur sans attendre le Copil",
        "décision supérieur hiérarchique hors copil pilote directeur dgs élu option recommandation",
        "Depuis la fiche d'un projet que vous pilotez, le panneau Arbitrages pose une question à "
        "une personne qui peut lire le projet : deux à quatre options, leur impact (délai, coût, "
        "charge), votre recommandation et une échéance. Le destinataire est prévenu et retrouve la "
        "demande dans Arbitrages à rendre, sur son tableau de bord. Il tranche (la réponse entre "
        "au registre des décisions, hors instance) ou renvoie en instance : la question s'inscrit "
        "à l'ordre du jour du prochain Copil. Tant qu'elle attend, vous pouvez la retirer. « "
        "Décider · n », en tête du tableau de bord et de la fiche, ouvre la plus pressée.",
        members_only=True,
        module="instances",  # le panneau Arbitrages suit les instances (P10)
    ),
    Article(
        "carte",
        "Lire la carte du portefeuille",
        "spot carte treemap indicateurs tableau regrouper lentille méthode équipe exercice",
        "Le Panorama montre le portefeuille en surfaces : la taille suit le "
        "budget (ou le "
        "nombre de projets si vous ne voyez pas tous les montants), la couleur suit la météo. "
        "« Regrouper par » range les projets par organisation, thème, type, méthode, équipe "
        "principale, météo ou exercice ; « puis par » ajoute un second regroupement qui "
        "subdivise chaque groupe.",
        "#/carte",
        members_only=True,
        module="map",
    ),
    Article(
        "droits",
        "Qui voit quoi ?",
        "droits rôle lecteur contributeur responsable pilote administration confidentiel "
        "prestataire invité",
        "Les rôles : lecteur, contributeur (met à jour l'avancement), responsable (modifie le "
        "projet), pilote (portefeuille et arbitrage), administration. Un projet restreint est "
        "visible de son équipe et des pilotes au-dessus ; un projet confidentiel, de son équipe "
        "seule (les pilotes y voient une ligne masquée, comptée dans les totaux). Un lecteur sur "
        "une direction ou toute l'organisation lit aussi les montants. Un prestataire ne voit "
        "que ses tâches. "
        "Les assistants IA appliquent exactement les mêmes règles que les écrans.",
    ),
    Article(
        "parametres-projet",
        "Où changer la fiche, l'équipe ou la corbeille d'un projet ?",
        "paramètres projet fiche nom méthode statut visibilité type responsable équipe droits "
        "membre corbeille icône sites",
        "La page d'un projet sert à le conduire : météo, avancement, jalons, budget, risques, "
        "échanges. Ce qui le **définit** est rangé à part, dans l'onglet **Paramètres** : la "
        "fiche (nom, méthode, statut, visibilité, type, responsable, sites), l'équipe et ses "
        "droits, la corbeille. Il n'apparaît qu'à qui peut modifier le projet ou son équipe ; "
        "les autres membres voient l'équipe dans la Gouvernance.",
    ),
    Article(
        "preparation",
        "Monter un projet avant de le lancer",
        "préparation brouillon lancer lancement référence demande acceptée arbitrage totaux",
        "Un projet **en préparation** se monte librement : fiche, équipe, jalons, budget. Il "
        "n'entre ni dans les totaux du portefeuille ni dans les indicateurs, et seuls son équipe, "
        "les pilotes et l'administration le voient. Une demande acceptée crée un projet en "
        "préparation ; à la création, cochez « Le monter d'abord ». **Lancer le projet** (bandeau "
        "de la synthèse, ou Paramètres) fige sa **référence** : début, fin, budget prévu, jalons. "
        "Un arbitrage validé qui le planifie le lance aussi. Un projet lancé ne revient pas en "
        "préparation ; un projet en préparation peut être arrêté.",
    ),
    Article(
        "liens-et-colonnes",
        "Liens, dates réelles et colonnes du tableur",
        "lien début début fin fin décalage DD FF DF FD prédécesseur date réelle colonnes "
        "tableur sélection plusieurs décaler ensemble ms project xml",
        "Avec le **Tableur**, la colonne Préd. accepte les quatre liens de MS Project : « 3 » "
        "(fin-début), « 3DD » (début-début), « 3FF » (fin-fin), « 3DF » (début-fin), avec un "
        "décalage en jours ouvrés : « 3DD+2j », « 4FD-1j ». Une boucle est refusée. Le menu "
        "**Colonnes** ajoute pour vous seul % achevé, reste, charge, équipe et, une fois la "
        "référence figée, l'écart, les dates de référence ou les dates réelles ; « Rétablir » "
        "revient aux six colonnes. Projet lancé, quand l'avancement quitte 0 % ou atteint "
        "100 %, le début ou "
        "la fin réels sont proposés au jour même ; ils restent modifiables. Ctrl, Cmd ou Maj et "
        "un clic sur des noms les choisissent : les flèches ou la barre d'actions les décalent "
        "ensemble, en un seul envoi. Rien de tout cela au téléphone.",
        "#/planning",
        module="planning",
    ),
    Article(
        "modele-planning",
        "Appliquer un modèle de planning",
        "modèle gabarit appliquer phases planning vide démarrer jalons",
        "Un projet sans planning propose des **modèles** dans son onglet Planning (Par "
        "phases, Scrum, Projet simple, Travaux en marché public…) : choisissez-en un, puis « "
        "Appliquer le modèle ». Ses phases, tâches et jalons se répartissent entre le début "
        "et la fin du projet. Les jalons déjà posés sont gardés : un jalon du modèle qui "
        "porte le même nom ou tombe le même jour n'est pas ajouté. Ajustez ensuite les barres"
        " dans le Gantt. Un programme n'a pas de planning propre : il montre la frise de ses "
        "sous-projets.",
        "#/planning",
        module="planning",
    ),
    Article(
        "modeles-organisation",
        "Enregistrer un projet comme modèle de planning",
        "modèle organisation enregistrer comme modèle réutiliser gabarit maison planning type",
        "Dans l'onglet Planning d'un projet, **Enregistrer comme modèle** garde ses phases, ses "
        "tâches, ses jalons et ses liens, avec leurs durées en jours ouvrés : ni personne, ni "
        "montant, ni avancement. Qui peut modifier le planning peut l'enregistrer. Le modèle se "
        "propose ensuite à tous les membres, à la création d'un projet et dans l'onglet "
        "Planning, à côté des modèles standard. Réglages, carte **Modèles de planning** : la "
        "liste des modèles de l'organisation ; un modèle se supprime par son auteur ou par "
        "l'administration, sans toucher aux projets qui l'ont appliqué.",
        "#/parametrage",
        members_only=True,
        module="planning",
    ),
    Article(
        "calendrier-ouvre",
        "Calendrier ouvré : fériés, ponts et fermetures",
        "calendrier ouvré jours fériés pont fermeture alsace moselle week-end durée jours ouvrés",
        "Les durées du planning se comptent en **jours ouvrés** : sans week-ends, sans jours "
        "fériés, sans les jours non travaillés de l'organisation. Un seul calendrier pour toute "
        "l'organisation : Réglages, carte **Calendrier ouvré** (administration). Choisissez les "
        "fériés de métropole ou d'**Alsace-Moselle** (Vendredi saint et 26 décembre en plus), "
        "puis ajoutez les ponts et les fermetures. Le Gantt les grise. Un changement vaut pour "
        "les prochains calculs : les tâches déjà posées ne bougent pas tant qu'on ne les "
        "déplace pas. La charge et la capacité calculée depuis les membres (Arbitrage, Charge, "
        "Équipes) le suivent aussi ; un forfait d'équipe reste le nombre de jours saisi.",
        "#/parametrage",
        members_only=True,
        module="planning",
    ),
    Article(
        "api-assistants",
        "Relier une application ou un assistant extérieur (API)",
        "api jeton token assistant extérieur mcp connecter application intégration automatiser "
        "lecture écriture",
        "Une autre application, ou un assistant extérieur, peut lire Setlines **en votre nom, "
        "avec vos droits** et rien de plus : un projet que vous ne voyez pas reste introuvable, "
        "les montants et les risques suivent votre rôle. Trois clés : l'administration active "
        "l'API (Réglages, onglet API et assistants) et vous autorise jusqu'à une date ; "
        "vous acceptez la charte dans **Mes sessions**, puis créez un **jeton** (lecture, ou "
        "lecture et écriture en version Pro ; 90 jours au plus). Le jeton n'est montré qu'une "
        "fois : collez-le dans l'outil, gardez-le secret, révoquez-le dès qu'il ne sert plus. "
        "Chaque usage est inscrit au journal, que l'administration voit. La référence de l'API, "
        "servie par votre instance, se lit à l'adresse **/api/v1/docs** ; la version 1 reste "
        "stable : un champ peut s'ajouter, un changement incompatible ouvrira /api/v2. Jamais "
        "pour un invité ni un prestataire ; fermée dans la démonstration.",
        "#/mes-sessions",
        members_only=True,
    ),
    Article(
        "formation",
        "Préparer une session de formation",
        "formation stagiaire session comptes former apprendre lien entraînement atelier",
        "Réglages, carte **Formation** (administration) : créez en une fois les comptes d'une "
        "session, par profil (lecteurs, contributeurs, responsables). Chaque stagiaire reçoit "
        "un **lien de connexion** valable la durée de la session, montré une seule fois : "
        "distribuez-le, il n'est jamais renvoyé. Désignez de préférence un **projet "
        "d'entraînement** : le profil ne vaut alors que sur lui, et un stagiaire qui écrit ne "
        "touche pas aux vrais projets. **Réinitialiser** un compte ferme ses sessions, rejoue "
        "sa prise en main et donne un nouveau lien. **Clore la session** efface les comptes et "
        "leurs données personnelles, sans courriel : les adresses sont fictives.",
        "#/parametrage",
        members_only=True,
        admin_only=True,
    ),
    Article(
        "ecart-reference",
        "Changer les dates ou le budget d'un projet lancé",
        "écart référence motif lancé décalage retard budget jalon date journal",
        "Une fois le projet lancé, sa **référence** ne bouge plus. Changer son début, sa fin, "
        "son budget prévu ou la date d'un jalon de la référence reste possible, mais demande un "
        "**motif** court. Le journal du projet garde l'écart et le motif, sans montant ; la fiche "
        "montre la référence à côté de la valeur actuelle. La règle vaut partout : dès qu'une "
        "écriture déplace la référence, le motif est demandé **une fois par enregistrement**, "
        "que ce soit depuis la fiche, le Gantt, le Kanban, les lots, l'import ou un modèle "
        "(ajout, suppression ou déplacement d'une tâche ou d'un jalon, lien), le budget tenu "
        "par lignes ou l'assistant, qui transmet le motif donné par la personne. Un geste qui "
        "ne touche pas la référence ne demande rien.",
    ),
    Article(
        "confirmations",
        "Pourquoi l'application demande-t-elle de confirmer ?",
        "confirmation confirmer annuler retirer membre équipe session dépendance clore terminé "
        "arrêté chef de projet visibilité plan de référence corbeille supprimer",
        "Ce qui va à la corbeille se supprime en un geste, avec **Annuler**. Retirer un membre "
        "de l'équipe, une dépendance ou fermer une session demande une confirmation qui nomme "
        "la personne et ce qu'elle perd ; **Annuler** la remet juste après. Clore un projet "
        "(Terminé, Arrêté), changer de Responsable ou retirer son propre rôle demande de "
        "**ressaisir le nom** du projet, ou de l'organisation, en minuscules. Valider un "
        "arbitrage nomme le plan de référence qu'il remplace. Le reste de la fiche se modifie "
        "en un geste, avec **Annuler**.",
    ),
    Article(
        "temps",
        "Saisir son temps passé",
        "temps passé saisie demi-journée journée reste à faire avancement taux journalier "
        "valorisation semaine",
        "Sur la fiche d'une tâche, le panneau **Temps passés** se saisit à la demi-journée, "
        "sans validation. Indiquer le reste à faire fait monter l'avancement jusqu'à passé ÷ "
        "(passé + reste), sans jamais le baisser : un recul se corrige sur la tâche. "
        "**Ma semaine**, dans Mon travail, reprend vos temps jour par jour. Le "
        "responsable peut rendre la saisie demandée sur son projet ; le coût se calcule au "
        "taux journalier de chaque équipe (Réglages, Temps et taux), visible de qui voit les "
        "montants.",
        "#/tableau-de-bord",
        module="time",
    ),
    Article(
        "fonctions",
        "Projets, Pilotage seul ou Complet : choisir les fonctions affichées",
        "fonctions usage pilotage ppm gestion de projets portefeuille seul complet préréglage "
        "mode simplifié petite équipe structure masquer modules",
        "Réglages, onglet **Fonctions** : choisissez d'abord l'usage. **Projets** : la gestion "
        "de projets seule (planning, Kanban et lots, sprints, Mon travail, temps passés). "
        "**Pilotage seul** : le portefeuille sans la gestion de projets (panorama, "
        "arbitrage, plan pluriannuel, "
        "notation des demandes), pour une direction dont les équipes exécutent dans un autre "
        "outil ; la fiche projet garde sa synthèse, sa météo, ses jalons, son budget et ses "
        "risques, saisis à la main. **Complet** : les deux. La taille vient ensuite : "
        "**Équipe** garde l'essentiel, **Structure** ajoute les instances et comités, les équipes "
        "et les sprints, **Portefeuille** montre tout. Masquer une fonction ne supprime aucune "
        "donnée et ne change aucun droit. En démonstration, « Essayer un réglage » "
        "(menu du compte) change l'affichage pour vous seul.",
        "#/parametrage",
        members_only=True,
        admin_only=True,
    ),
    Article(
        "equipage",
        "Inviter quelqu'un sur un projet",
        "équipe équipage invitation prestataire invité partenaire accès",
        "Depuis la fiche, Paramètres › Équipe et droits ajoute une personne de l'organisation "
        "ou invite un "
        "externe (partenaire, prestataire) avec une date de fin d'accès. Un prestataire est "
        "plafonné au rôle de contributeur.",
    ),
    Article(
        "import",
        "Importer un planning Excel, CSV ou MS Project",
        "import excel csv ms project mpp xml fichier reprise",
        "Importer un planning (menu du planning) lit un fichier Excel, CSV ou MS Project, propose "
        "la correspondance des colonnes, montre un aperçu, puis crée les tâches. Depuis MS "
        "Project : Fichier › Enregistrer sous › Format XML, puis déposez le fichier .xml.",
        "#/import",
    ),
    Article(
        "import-listes",
        "Importer des personnes et des projets",
        "import liste personnes projets annuaire portefeuille excel csv colonnes rôle équipe "
        "essai fichier modèle reprise",
        "Deux imports en nombre, chacun en deux temps : **Essayer** dit ligne par ligne ce qui "
        "serait fait sans rien écrire, puis **Importer** l'applique. Le fichier est un Excel ou "
        "un CSV dont la première ligne porte les en-têtes ; le modèle à télécharger donne les "
        "noms attendus. L'écran montre la **correspondance des colonnes** (quel en-tête "
        "alimente quel champ) et les colonnes ignorées.\n\n"
        "**Personnes** (administration, Équipe et droits › Importer des personnes) : Nom et "
        "Courriel, et si vous voulez Fonction, Rôle (lecteur, contributeur, responsable, pilote) "
        "et Équipe. Un **rôle** et une **équipe par défaut** valent pour toutes les lignes qui "
        "n'ont pas les leurs. Aucun courriel n'est envoyé : chacun demande son lien de connexion "
        "avec son adresse. Une personne déjà membre est laissée telle quelle, sauf si vous cochez "
        "**Mettre à jour les personnes déjà là** : son rôle sur l'organisation, sa fonction et "
        "son équipe (ajoutée) sont alors mis à jour, jamais le rôle d'un administrateur. Le "
        "rapport dit ce que le fichier n'a pas appliqué. Le rôle d'un fichier vaut sur toute "
        "l'organisation. **Annuler cet import**, juste après, ou **Annuler le dernier import** "
        "(actions de l'écran Équipe et droits), le défait pendant sept jours : les personnes "
        "ajoutées perdent l'accès (désactivées si elles se sont déjà connectées), les personnes "
        "mises à jour retrouvent rôle, fonction et équipes d'avant.\n\n"
        "**Projets** (Projets › Importer une liste de projets) : Projet, Portefeuille ou "
        "Direction, et si vous voulez Chef de projet, Début, Fin, Budget prévu, Engagé, "
        "Consommé, Avancement, Statut, Météo, Objectif. Les projets sont créés en suivi global, "
        "sans planning. Une date, un montant ou un avancement illisible refuse la ligne en la "
        "citant ; rien n'est remplacé en silence. Un projet du même nom dans le même portefeuille "
        "n'est pas recréé.\n\n"
        "Un import de projets ne se défait pas d'un geste : essayez toujours d'abord, et "
        "supprimez à la main un projet créé par erreur.",
        None,
        members_only=True,
    ),
    Article(
        "budget",
        "Budget, commandes et factures",
        "budget investissement fonctionnement capex opex commande engagement facture réalisé "
        "marché fournisseur achats tva ht ttc avenant reconduction ap cp autorisation programme "
        "crédits paiement imputation chapitre nature sous-traitance sous-traitant",
        "Le panneau **Budget et achats** de la fiche suit le prévu (lignes par exercice, en "
        "investissement et en fonctionnement), l'engagé (commandes) et le réalisé, c'est-à-dire "
        "le facturé : toutes les factures enregistrées, payées ou non (la date de paiement "
        "renseigne la facture, elle ne change pas le réalisé). "
        "Une commande soldée ne garde que ce qui a été facturé ; une facture ne peut pas dépasser "
        "sa commande. L'écran **Achats et marchés** tient les fournisseurs et les marchés : une "
        "commande ne peut pas dépasser le maximum de son marché, avenants compris. Chaque "
        "commande porte son taux de TVA (HT et TTC côte à côte) et ses sous-traitants déclarés "
        "(paiement direct attendu dès 600 € TTC dans le public). Dans le public, l'onglet "
        "**AP/CP** suit l'autorisation de programme et ses crédits de paiement par exercice ; "
        "une ligne de budget peut porter son imputation (chapitre, nature, fonction).",
        "#/achats",
        members_only=True,
        module="budget_detail",
    ),
    Article(
        "decideurs",
        "Suivre sans modifier : alertes, point, dossiers",
        "alerte alertes météo prévenir grosse mer houle demander un point élu dgs commanditaire "
        "dirigeant dossier pdf tableau de bord période 12 mois 18 mois recettes subventions "
        "financement reste à charge",
        "**Alertes météo** : dans **Notifications**, « Prévenez-moi si un projet de… » une "
        "direction (ou tout ce que vous lisez) passe en houle ou en grosse mer ; vous êtes "
        "prévenu aussitôt, seulement pour les projets que vous lisez. **Demander un point** : "
        "élu, DGS, commanditaire ou dirigeant, sur la fiche d'un projet que vous suivez sans le "
        "modifier ; le message entre aux échanges et le responsable est prévenu. **Dossiers en "
        "PDF** : projet, programme, comité et tableau de bord, avec ce que vous avez le droit de "
        "voir, rien de plus. Le **Plan pluriannuel** se resserre sur 12 ou 18 mois (« Période »). "
        "L'onglet **Recettes et subventions** du budget met en face des dépenses ce qui est "
        "attendu, acquis ou encaissé, et le reste à charge.",
        "#/notifications",
        members_only=True,
    ),
    Article(
        "echanges",
        "Échanges et documents",
        "commentaire message échange mention pièce jointe document fichier joindre",
        "Chaque fiche projet a un fil **Échanges et documents** ; chaque tâche aussi (bulle à "
        "côté de son nom dans le Gantt, ou sur sa carte Kanban). Tapez @ pour mentionner "
        "quelqu'un : seules les personnes qui voient l'élément sont proposées, et elles sont "
        "prévenues. Glissez un fichier pour le joindre. Un lecteur lit ; un contributeur écrit ; "
        "un prestataire n'échange que sur les tâches confiées à son entreprise.",
    ),
    Article(
        "qualite",
        "Vérifier ses données",
        "qualité vérification complétude données manquantes alertes",
        "L'écran Qualité des données liste ce qui manque ou se contredit : pas de responsable, "
        "dates dépassées, jalons passés non cochés, engagé au-delà du prévu, projet sans mise à "
        "jour. Chaque constat dit où le corriger.",
        "#/qualite",
    ),
    Article(
        "assistant",
        "L'assistant IA",
        "ia assistant question rédaction projection intelligence artificielle",
        "L'assistant répond sur vos projets, rédige (relance, compte rendu, synthèse), explique "
        "les projections et propose des créations que vous validez. Il agit avec votre identité "
        "et ne voit que ce que vous voyez. Il ne modifie rien sans votre validation. "
        "L'administration choisit le fournisseur, ou un modèle hébergé en interne, et peut le "
        "désactiver.",
    ),
    Article(
        "exports",
        "Exporter (PDF, PowerPoint, CSV)",
        "export pdf powerpoint pptx csv png impression",
        "Le menu Exporter des écrans produit un PDF, un PNG, un PowerPoint (supports de séance) "
        "ou un CSV lisible par Excel. Chaque export est tracé au journal.",
    ),
    Article(
        "donnees",
        "Mes données, export et RGPD",
        "rgpd données personnelles export effacement droit accès oubli réversibilité sauvegarde",
        "**Mes données** (menu du compte) télécharge tout ce qui vous concerne dans Setlines. "
        "L'administration exporte ou efface les données d'une personne depuis "
        "**Équipe et droits** (⋯ sur sa ligne) : après effacement, son nom devient "
        "« Personne supprimée » "
        "partout. **Réglages**, onglet Données et RGPD, produit l'export complet de "
        "l'organisation (JSON, Excel, documents) et affiche les durées de conservation.",
        "#/parametrage?onglet=donnees",
    ),
    Article(
        "securite",
        "Sessions et journal des connexions",
        "sécurité session appareil déconnexion journal connexion échec perdu volé",
        "**Mes sessions** (menu du compte) liste les appareils où vous êtes connecté : fermez "
        "celle d'un appareil que vous ne reconnaissez pas et prévenez l'administration. "
        "L'administration voit dans **Réglages**, onglet Sécurité, les sessions de "
        "l'organisation et le journal des connexions, échecs, déconnexions et fermetures, "
        "conservé un an. Depuis **Équipe et droits**, « Fermer les sessions » "
        "déconnecte tous les "
        "appareils d'une personne (départ, appareil perdu). Les données de chaque organisation "
        "sont aussi cloisonnées par la base de données elle-même. L'administration y règle "
        "aussi le double facteur, qu'elle peut exiger de toute l'organisation (désactivé par "
        "défaut), et le refus des fichiers à macros ; elle peut ouvrir à l'assistance un accès "
        "accompagné temporaire, qu'elle retire quand elle veut.",
        "#/mes-sessions",
    ),
    Article(
        "fichiers",
        "Documents du projet et partage avec un externe",
        "fichiers documents dossiers versions partage externe prestataire lien code",
        "Onglet **Échanges** du projet : rangez les documents en dossiers, glissez un fichier "
        "pour le déposer ou sur un dossier pour l'y ranger. Un fichier de même nom devient sa "
        "**version** suivante ; chaque version reste consultable et peut être rétablie. Pour "
        "partager un dossier avec une personne extérieure, « … › Partager avec un externe » : "
        "elle reçoit un lien à durée limitée et un **code** à son adresse pour l'ouvrir ; chaque "
        "accès est tracé, et le partage se révoque à tout moment.",
    ),
    Article(
        "favoris",
        "Favoris, récents et navigation dans un projet",
        "favoris étoile récents barre latérale navigation projet",
        "Dans un projet, la barre de gauche montre ses vues (Synthèse, Planning, Travail, Budget, "
        "Gouvernance, Échanges) ; « ← Tous les projets » ramène au global. L'**étoile** de "
        "l'en-tête épingle l'écran courant en haut de la barre, sur tous vos appareils ; les cinq "
        "derniers écrans visités suivent dans « Récents ». Touche [ : replier la barre.",
    ),
    Article(
        "etiquettes",
        "Étiquettes et icônes",
        "étiquettes labels filtre icône thème direction",
        "Les **étiquettes** (Sécurité, Recette…) se posent sur les tâches, cartes et stories, et "
        "filtrent le Kanban, le backlog et les lots. Elles sont communes à l'organisation : les "
        "responsables les créent (Réglages › Référentiels, ou en étiquetant). Une **icône** "
        "facultative se choisit pour un projet (Paramètres du projet), un thème ou une direction.",
    ),
    Article(
        "spot-temps",
        "Remonter le temps dans le Panorama et enregistrer une vue",
        "spot carte curseur temporel historique semaines lentilles vue enregistrée sites",
        "Panorama : le **curseur temporel** montre le portefeuille tel qu'il était chaque "
        "lundi (météo, avancement, montants, dates) ; ▶ fait défiler les semaines. Les "
        "regroupements s'imbriquent jusqu'à quatre niveaux (direction, puis thème, puis "
        "méthode…). « Enregistrer la vue » range ces réglages dans vos favoris. L'affichage "
        "**Sites** place les lieux de l'organisation sur une carte, avec leurs projets.",
        "#/carte",
        True,
        module="map",
    ),
    Article(
        "bilan",
        "Jalons du mandat et bilan de mi-mandat",
        "plan pluriannuel mandat jalons mi-mandat bilan comparer",
        "Plan pluriannuel : les **jalons du mandat** (vote du budget, élections…) se saisissent "
        "dans Réglages ; le mi-mandat est calculé. « Comparer au … » choisit une date passée : "
        "chaque projet montre sa position d'alors en pointillé et son glissement, avec un bilan "
        "(avancement gagné, fins repoussées, budget, nouveaux projets).",
        "#/plan",
        True,
        module="plan",
    ),
    Article(
        "connexion",
        "Se connecter sans mot de passe",
        "connexion connecter lien courriel mot de passe double facteur code authentification "
        "session déconnexion passkey clé d'accès empreinte",
        "Setlines n'a pas de mot de passe : saisissez votre adresse, un lien de connexion arrive "
        "par courriel, valable 20 minutes et une seule fois ; il ouvre une page « Se connecter ». "
        "Si votre organisation a une connexion unique, passez par son bouton. Une passkey "
        "(empreinte, visage ou code de l'appareil) vous connecte sans lien ni code. Le double "
        "facteur, exigé des administrateurs : une passkey ou une application d'authentification. "
        "Une session dure 30 jours au plus et se ferme après 12 heures sans activité.",
        "#/mes-sessions",
    ),
    Article(
        "mon-travail",
        "Mon travail et Ma semaine",
        "mon travail tâches semaine temps passés demi journée avancement livrable charge",
        "Mon travail réunit vos tâches de tous les projets. Ouvrez une tâche pour donner son "
        "avancement ou joindre un livrable à ses échanges. Dans « Ma semaine », un appui sur une "
        "case note une demi-journée, un second la journée entière ; les jours incomplets sont "
        "signalés quand un de vos projets demande la saisie. « Ma charge sur six mois » met vos "
        "tâches face à votre capacité, quotité et absences déduites.",
        "#/tableau-de-bord",
        module="work",
    ),
    Article(
        "equipes",
        "Équipes, quotité et absences",
        "équipe équipes quotité temps partiel absence congé capacité charge responsable membres",
        "La fiche d'une équipe montre son travail ouvert, tous projets confondus, et sa charge "
        "face à sa capacité sur six mois. Son responsable, nommé par l'administration, ajoute ou "
        "retire des membres et règle la quotité de chacun, de 10 à 100 % ; il voit le plan de "
        "charge de chaque membre, et chacun voit le sien. Chacun déclare ses absences sur la "
        "fiche, sans motif ; le responsable le fait aussi pour ses membres. Une absence réduit la "
        "capacité de l'équipe dans Arbitrage.",
        "#/equipes",
        module="teams",
    ),
    Article(
        "charge-par-personne",
        "Charge par personne",
        "charge personne surcharge semaine affectation pourcentage calendrier jours travaillés "
        "seuil alerte autres engagements",
        "Équipes › **Par personne** met, semaine par semaine, les tâches de chacun, tous projets "
        "confondus, face à sa capacité : jours travaillés × quotité, absences et réserve "
        "déduites. Une tâche se partage entre plusieurs personnes, chacune avec son pourcentage "
        "(fiche de la tâche, « Ajouter une personne »). Un appui sur une personne détaille sa "
        "charge par projet ; un projet que vous ne lisez pas y est compté sans nom, dans « Autres "
        "engagements ». Chacun voit sa charge ; son responsable d'équipe, le PMO et "
        "l'administration voient celle de tous, le chef de projet celle des personnes de ses "
        "projets. Le seuil d'alerte (100 % par défaut) se règle dans Réglages.",
        "#/equipes?vue=personnes",
        module="teams",
    ),
    Article(
        "comites",
        "Le comité de portefeuille et son dossier",
        "comité comités portefeuille direction dossier excel pdf imprimer revue décisions",
        "L'écran **Comités** prépare la revue de portefeuille de la direction. À la création, "
        "les projets qui demandent attention y sont inscrits d'office : météo en houle ou en "
        "grosse mer, date protégée menacée, fin qui recule, demande d'accord en attente ; un "
        "programme y porte le cumul de ses sous-projets. Un pilote ajuste la liste, prend des "
        "notes et marque le comité tenu. Le **dossier** s'exporte en Excel ou s'imprime en "
        "PDF : chacun n'y voit que les projets et les montants qu'il a le droit de lire, et un "
        "projet qu'il ne lit pas reste « Projet non visible ».",
        "#/comites",
        members_only=True,
    ),
    Article(
        "glossaire",
        "Les mots de l'application",
        "glossaire mots vocabulaire sigle définition spi cpi j/h quotité lentille copil "
        "coproj rida date protégée responsable météo commanditaire comité dossier",
        "Les termes que vous rencontrerez, dans l'ordre où l'on en a besoin.\n"
        "\n"
        "| Mot | Sens |\n"
        "|---|---|\n"
        "| **Météo** | L'état d'un projet, dit en état de la mer : calme (dans les "
        "temps), houle (à surveiller), grosse mer (en difficulté). |\n"
        "| **Donner la météo** | Dire où en est un projet, avec un commentaire court, "
        "depuis sa fiche. |\n"
        "| **Date protégée** | Date de jalon imposée (engagement, échéance légale) : "
        "elle ressort en rouge partout si le planning la dépasse. |\n"
        "| **Responsable** | Le rôle de la personne qui conduit un projet ou une équipe : "
        "cheffe ou chef de projet, responsable d'équipe. |\n"
        "| **Équipe et droits** | Qui travaille sur le projet et ce que chacun peut voir ou "
        "modifier. |\n"
        "| **Échanges** | Les commentaires, mentions et pièces jointes d'un projet, d'une "
        "tâche ou d'une demande. |\n"
        "| **j/h** | Jour de travail d'une personne. 20 j/h par mois : l'équivalent d'une "
        "personne à temps plein. |\n"
        "| **Quotité** | Part du temps de travail d'une personne, de 10 à 100 %. |\n"
        "| **Capacité, réserve** | Les j/h qu'une équipe peut consacrer aux projets "
        "chaque mois, après la part gardée pour l'activité courante. |\n"
        "| **Rythme (SPI)** | Avancement réalisé divisé par l'avancement prévu à cette "
        "date. Sous 1, le projet est en retard. |\n"
        "| **Coût (CPI)** | Valeur acquise divisée par le coût réel. Sous 1, le projet "
        "dépense plus que prévu. |\n"
        "| **Copil, Comité de projet** | Le comité de pilotage décide et valide les "
        "grandes étapes ; le comité de projet suit l'avancement et lève les blocages. |\n"
        "| **Comité de portefeuille** | La réunion de direction qui passe en revue les "
        "projets qui demandent attention ; son **dossier** (Excel ou PDF) en reprend la "
        "liste, les montants et les décisions attendues. |\n"
        "| **Commanditaire** | La personne de la direction qui porte le projet : elle le "
        "lit, montants compris, et reçoit les demandes d'accord. |\n"
        "| **RIDA** | Le relevé d'une séance : risques, informations, décisions, actions. |\n"
        "| **Regrouper par** | Le critère de regroupement du Panorama : méthode, "
        "météo, équipe, exercice… |\n"
        "| **Plan de référence** | Le plan validé en Arbitrage ; il sert de repère pour "
        "mesurer les écarts. |\n"
        "| **Référence, motif** | Ce qu'un projet fige au lancement (dates, budget) ; le "
        "motif est la raison demandée quand on s'en écarte. |",
    ),
]
ARTICLES += [Article(**a) for a in MORE]  # 0.4.3 : temps validés, compétences, vues


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


#: Mots vides : « de » ne doit pas trouver tous les articles (audit formateur, F2)
STOP = frozenset(
    "au aux ce de des du en et je la le les ma me mes mon ne on ou par pas pour sa se ses "
    "son sur ta te un une vos votre".split()
)


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", normalize(text)) if len(w) > 1 and w not in STOP]


def search(query: str, articles: list[Article], limit: int = 5) -> list[Article]:
    terms = words(query)
    if not terms:
        # Requête faite seulement de mots vides (« de ») : rien, plutôt que les premiers articles
        # (N40, 0.1.17) ; la liste complète reste celle d'une recherche vide
        return [] if query.strip() else articles[:limit]
    scored = []
    for a in articles:
        title, tags, body = words(a.title), words(a.tags), words(a.body)
        s = 0
        for t in terms:
            s += 5 * sum(w.startswith(t) for w in title)
            s += 3 * sum(w.startswith(t) for w in tags)
            s += sum(w.startswith(t) for w in body)
        if s:
            scored.append((s, a))
    scored.sort(key=lambda x: -x[0])
    return [a for _, a in scored[:limit]]


def articles_for(ctx: Context) -> list[Article]:
    """Articles utiles à la personne : ni réglage d'administration, ni fonction masquée."""
    from app.organisation.modules import hidden_of, shown

    hidden = hidden_of(ctx.tenant) | (set() if ctx.tenant.bodies_enabled else {"bodies"})
    found = [
        a
        for a in ARTICLES
        if (ctx.actor.is_member or not a.members_only)
        and (ctx.actor.is_admin or not a.admin_only)
        and shown(a.module, a.link, hidden)  # module de l'article, sinon de son écran (P10)
        and (a.id != "peak" or can_read_peak(ctx))  # arbitrer : qui peut simuler (audit F3)
    ]
    # Sans arbitrage (taille Équipe), les articles d'accueil n'en parlent pas
    if "peak" in hidden:
        found = [replace(a, body=a.team_body) if a.team_body else a for a in found]
    if not reads_only(ctx):
        return found
    rank = {name: i for i, name in enumerate(READER_FIRST)}
    return sorted(found, key=lambda a: rank.get(a.id, len(rank)))


#: Aide d'un lecteur (élu, direction générale), en tête : qui voit quoi, les mots, le comité
#: (audit élu, E6, 0.1.12). Le tri est stable : le reste garde son ordre.
READER_FIRST = ("droits", "glossaire", "comites")


def reads_only(ctx: Context) -> bool:
    """Vrai pour qui ne fait que lire : aucun rôle au-dessus de lecteur, aucune administration."""
    from app.models import Role

    if ctx.actor.is_admin:
        return False
    roles = [g.role for g in ctx.actor.grants]
    return bool(roles) and all(r == Role.reader for r in roles)


class ArticleOut(BaseModel):
    id: str
    title: str
    body: str
    link: str | None
    #: Module dont dépend l'article : l'interface le masque avec lui (lib/modules.ts)
    module: str | None = None


@router.get("/help", response_model=list[ArticleOut])
def help_articles(ctx: Ctx, q: str = "") -> list[ArticleOut]:
    items = search(q, articles_for(ctx), limit=20) if q.strip() else articles_for(ctx)
    return [
        ArticleOut(id=a.id, title=a.title, body=a.body, link=a.link, module=a.module) for a in items
    ]


# --- Premiers pas ---


def steps_for(ctx: Context) -> list[Step]:
    """Premiers pas tirés de ce que la personne peut réellement faire (audit, UX-003).

    Une mission utile d'abord (audit du 30 octobre, A05) : créer un projet ou une tâche, mettre à
    jour sa tâche, suivre une demande ; les réglages avancés ensuite. Chaque étape n'est
    proposée qu'à qui peut la réaliser ; l'interface retire celles d'un module masqué.
    """
    from app.projects.create import creatable_portfolios

    rights = [ctx.access(pid) for pid in ctx.directory.projects]
    manages = any(a.can_edit for a in rights)
    contributes = any(a.can_update_progress for a in rights)
    if ctx.actor.is_admin:
        # Sans portefeuille, aucun projet ne peut naître : le réglage d'abord (#290, PEM-01)
        first = ["project", "setup"] if creatable_portfolios(ctx) else ["setup", "project"]
        return [STEPS[i] for i in [*first, "people", "ai", "quality", "peak"]]
    if ctx.actor.account_type == AccountType.vendor:
        # Prestataire : ses tâches et ses livrables, rien d'autre
        return [STEPS["deliverable" if contributes else "dashboard"]]
    if not ctx.actor.is_member:
        # Invité responsable : il tient son planning ; invité contributeur : l'avancement
        if manages:
            return [STEPS[i] for i in ["task", "weather"]]
        return [STEPS[i] for i in (["progress", "dashboard"] if contributes else ["dashboard"])]
    creates = bool(creatable_portfolios(ctx))
    if can_simulate(ctx):
        ids = ["project" if creates else "task", "request", "peak", "quality", "meeting"]
    elif manages:
        ids = ["task", "weather", "meeting", "request", "quality"]
    elif contributes:
        ids = ["progress", "request"]
    else:
        # Lecteur : il suit et dépose des demandes ; il ne modifie aucun projet
        ids = ["follow", "request", "dashboard"]
    if creates and "project" not in ids:
        ids.insert(1, "project")
    return [STEPS[i] for i in ids]


class StepOut(BaseModel):
    id: str
    title: str
    body: str
    link: str | None
    done: bool
    module: str | None = None


class OnboardingOut(BaseModel):
    steps: list[StepOut]
    dismissed: bool
    tour_seen: bool


class OnboardingIn(BaseModel):
    step: str | None = None
    done: bool = True
    dismissed: bool | None = None
    tour_seen: bool | None = None


def _state(ctx: Context) -> dict:
    raw = ctx.membership.onboarding
    if isinstance(raw, dict):
        return dict(raw)
    return {"done": list(raw or [])}


def onboarding_out(ctx: Context) -> OnboardingOut:
    state = _state(ctx)
    done = set(state.get("done", []))
    mine = set(
        ctx.session.scalars(
            select(ActivityLog.action)
            .where(ActivityLog.tenant_id == ctx.tenant.id, ActivityLog.author == ctx.user.name)
            .distinct()
        )
    )
    out = []
    for s in steps_for(ctx):
        auto = any(a == m or m.startswith(a + ".") for a in s.actions for m in mine)
        out.append(
            StepOut(
                id=s.id,
                title=s.title,
                body=s.body,
                link=s.link,
                done=s.id in done or auto,
                module=s.module,
            )
        )
    return OnboardingOut(
        steps=out,
        dismissed=bool(state.get("dismissed")),
        tour_seen=bool(state.get("tour_seen")),
    )


@router.get("/onboarding", response_model=OnboardingOut)
def read_onboarding(ctx: Ctx) -> OnboardingOut:
    return onboarding_out(ctx)


@router.post("/onboarding", response_model=OnboardingOut)
def update_onboarding(body: OnboardingIn, ctx: Ctx) -> OnboardingOut:
    """Mon état de premiers pas ; il n'appartient qu'à moi (rangé sur mon appartenance)."""
    state = _state(ctx)
    if body.step is not None:
        if body.step not in {s.id for s in steps_for(ctx)}:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Étape inconnue")
        done = set(state.get("done", []))
        done = done | {body.step} if body.done else done - {body.step}
        state["done"] = sorted(done)
    if body.dismissed is not None:
        state["dismissed"] = body.dismissed
    if body.tour_seen is not None:
        state["tour_seen"] = body.tour_seen
    ctx.membership.onboarding = state
    ctx.session.flush()
    return onboarding_out(ctx)
