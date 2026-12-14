"""Fonctions de l'organisation : usage (Pilotage, Gestion de projets) et taille (lots V et EA).

Deux interrupteurs disent l'usage (lot EA, rc.12, issue #122) : **Pilotage** (vue d'ensemble,
arbitrage, plan pluriannuel, notation des demandes) et **Gestion de projets** (planning
détaillé, Kanban et lots, sprints, temps passés). Ils donnent trois configurations : *Projets*
(gestion seule), *Pilotage seul* (pilotage seul, pour une direction dont les équipes
exécutent ailleurs) et *Complet*. La taille (Équipe, Structure, Portefeuille, lot V) reste un
réglage secondaire qui allège ce que l'usage montre. Au moins un des deux reste actif.

Sans gestion de projets, la fiche projet reste entière (synthèse, météo, jalons, budget,
risques) : le projet est l'objet du portefeuille, saisi à la main.

Les modules masqués tiennent dans `tenant.hidden_modules`, la taille déclarée dans `tenant.size`
(0.3.1 ; vide pour une organisation antérieure, dont rien n'est alors masqué ni changé).
Masquer un module le retire des menus, des onglets et de la recherche ; il ne supprime aucune
donnée et ne change aucun droit
(le serveur répond comme avant). On le réactive à tout moment. Une organisation existante garde
exactement ce qu'elle voit : les modules ajoutés par le lot EA ne sont masqués que si on le
demande.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.auth import Ctx
from app.core.extensions import licence_allows, pro_present
from app.core.switches import OFF_IN_TEAM, team_default_off

router = APIRouter(prefix="/api", tags=["fonctions"])

#: Modules qu'on peut masquer, avec leur libellé (fonction d'abord), rangés par usage
MODULES: dict[str, str] = {
    # Pilotage
    "map": "Panorama",
    "peak": "Arbitrage (capacité des équipes)",
    "plan": "Plan pluriannuel",
    "scoring": "Notation des demandes et des projets en cours (critères et score)",
    # Gestion de projets
    "planning": "Planning détaillé (Gantt des tâches)",
    "planning_multi": "Gantt multi-projets (plusieurs projets sur un planning, en lecture)",
    "work": "Travail : Kanban, lots et Mon travail",
    "sprints": "Sprints et stories (Scrum)",
    "agile_scale": "Agile à l'échelle : équipes d'un programme sur une cadence commune",
    "time": "Temps passés",
    "teams": "Équipes : travail, charge et absences",
    "skills": "Compétences : liste de l'organisation, capacité et besoin par compétence",
    "absence_import": "Import des absences (fichier CSV)",
    "absence_feed": "Flux iCal des absences (relu chaque nuit)",
    # Communs aux deux usages
    "instances": "Instances : séances, décisions, actions",
    "procurement": "Achats et marchés",
    "budget_detail": "Budget détaillé : lignes, commandes, factures",
    "governance": "Gouvernance : comités, qualité des données, bénéfices attendus",
    "compliance": "Conformité : check-lists et portes du cycle de vie",
    "entity_margin": "Chiffre d'affaires et marge consolidés par entité (secteur privé)",
    "pptx": "Export PowerPoint (supports de séance, plan pluriannuel, rituels)",
    "ai_actions": "Gestes de l'assistant (propositions à valider avant d'agir)",
    "deputy": "Suppléance pendant une absence (arbitrages et relances remis à un remplaçant)",
    # Masquée sans licence comme les autres modules Pro (0.7.1) : l'interface n'appelle plus
    # `/api/groups` pour une organisation que la licence n'ouvre pas
    "org_groups": "Mutualisation entre organisations (panorama des membres d'un groupe)",
}

#: Fonctions **coupées par défaut** (0.3.1) : contrairement à `MODULES` (montrés tant qu'on ne les
#: masque pas), l'administration les active. Leur état n'est pas dans `hidden_modules` mais dans
#: une colonne de l'organisation (`Tenant.code_link_enabled`), réglée par sa propre route.
#: Pro : actives en démo, essai et kit de test tant que l'activation par licence n'existe pas.
OPT_IN: dict[str, str] = {
    "code_link": "Lien avec le dépôt de code (GitLab, GitHub, Gitea, lecture seule)",  # Pro
}

#: Modules de chaque usage ; les autres sont communs (la fiche projet n'en dépend pas)
PILOTAGE: frozenset[str] = frozenset({"map", "peak", "plan", "scoring"})
EXECUTION: frozenset[str] = frozenset(
    {"planning", "planning_multi", "work", "sprints", "agile_scale", "time", "teams"}
)
#: Ce qu'un usage actif montre toujours, quelle que soit la taille
CORE: dict[str, frozenset[str]] = {
    "pilotage": frozenset({"map"}),
    "gestion": frozenset({"planning", "work"}),
}

GROUPS: dict[str, list[str]] = {
    "pilotage": [m for m in MODULES if m in PILOTAGE],
    "gestion": [m for m in MODULES if m in EXECUTION],
    "commun": [m for m in MODULES if m not in PILOTAGE | EXECUTION],
}

#: Tailles (anciens préréglages du lot V) : modules masqués dans chacune
PRESETS: dict[str, set[str]] = {
    "equipe": {
        "agile_scale",
        "instances",
        "planning_multi",
        "teams",
        "map",
        "peak",
        "plan",
        "procurement",
        "budget_detail",
        "scoring",
        "governance",
        "skills",
        "absence_import",
        "compliance",
        "deputy",
    },
    "structure": {
        "agile_scale",
        "peak",
        "plan",
        "procurement",
        "budget_detail",
        "scoring",
        "skills",
        "absence_import",
        "deputy",
    },
    "portefeuille": set(),
}

#: Offre de chaque module (0.3.1) : « socle » (libre, toujours) ou « pro » (version payante,
#: modèle économique § 6). Depuis la 0.6.0, un module Pro n'est montré que si la version Pro est
#: dans l'image et que la licence l'ouvre (`core/extensions.licence_allows`) ; sans elle, il est
#: masqué et ses données restent. Un module absent d'ici est du socle. Le lien avec le dépôt de
#: code (`OPT_IN`) est Pro.
PRO: frozenset[str] = frozenset(
    {
        "code_link",
        "absence_feed",
        "skills",
        "entity_margin",
        "pptx",
        "ai_actions",
        "deputy",
        "org_groups",
    }
)
#: Modules Pro de la 0.6.0, coupés par défaut même en taille Portefeuille : l'administration
#: les active ; la démonstration les montre
PRO_DEFAULT_OFF: frozenset[str] = frozenset(
    {"absence_feed", "entity_margin", "pptx", "ai_actions", "deputy"}
)
#: Coupés pour toute nouvelle organisation, Portefeuille compris (0.6.0, P9 « montrer moins ») :
#: inscrits à la création dans ses modules masqués ; les organisations existantes gardent leur état
NEW_OFF: frozenset[str] = frozenset({"absence_import"})


#: Taille à choisir (0.6.0, P1) : premier démarrage d'une installation, l'administration la
#: choisit dans ses premiers pas ; une organisation plus ancienne sans taille n'est pas touchée
TO_CHOOSE = "a_choisir"


def initial_hidden(size: str | None) -> list[str]:
    """Modules masqués d'une organisation créée maintenant, à cette taille."""
    return sorted((PRESETS[size] if size else set()) | NEW_OFF)


def tier_of(module: str) -> str:
    return "pro" if module in PRO else "core"


def sizes_of(module: str) -> list[str]:
    """Tailles pour lesquelles le module est proposé d'emblée (celles qui ne le masquent pas)."""
    return [s for s, hidden in PRESETS.items() if module not in hidden]


#: Seuils de la taille proposée selon le nombre de personnes (décision du 30/11, 0.6.1, P1) :
#: jusqu'à 20 Équipe, jusqu'à 150 Structure, au-delà Portefeuille ; mêmes seuils public et privé
SIZE_UP_TO = (("equipe", 20), ("structure", 150))


def default_preset(sector: str, headcount: int | None = None) -> str:
    """Taille présélectionnée à la création : selon le nombre de personnes s'il est donné,
    sinon Portefeuille pour une collectivité et Équipe pour une entreprise (étude de design
    0.3.0, § 3.8). L'effectif n'est pas gardé : la taille reste un choix, modifiable."""
    if headcount is not None:
        return next((size for size, top in SIZE_UP_TO if headcount <= top), "portefeuille")
    return "portefeuille" if sector == "public" else "equipe"


Preset = Literal["equipe", "structure", "portefeuille", "personnalise"]
Size = Literal["equipe", "structure", "portefeuille"]
Usage = Literal["projets", "pilotage", "complet"]

USAGE_LABEL = {"projets": "Projets", "pilotage": "Pilotage seul", "complet": "Complet"}
SIZE_LABEL = {"equipe": "Équipe", "structure": "Structure", "portefeuille": "Portefeuille"}


#: Modules ajoutés après coup (0.1.8, 0.4.1, 0.4.3) : une organisation existante garde sa
#: taille sans eux
LATER: frozenset[str] = frozenset(
    {
        "teams",
        "governance",
        "planning_multi",
        "skills",
        "absence_import",
        "compliance",
        "agile_scale",
        # Mutualisation (0.7.1) : masquée sans licence, elle ne change pas la taille lue
        "org_groups",
    }
    | PRO_DEFAULT_OFF
)
#: Modules coupés par défaut hors Portefeuille (0.4.3) : masqués tant que l'administration ne
#: les a pas montrés (`tenant.shown_modules`), sauf en taille Portefeuille. Une organisation
#: antérieure ne voit donc rien de nouveau, sans que ses réglages soient réécrits
DEFAULT_OFF: frozenset[str] = frozenset({"skills", "absence_import", "agile_scale"})
#: Modules qu'une taille montre depuis (0.1.20, D6 : les sprints en taille Équipe) : une
#: organisation réglée avant les garde masqués, et sa taille reste lue
SHOWN_SINCE: dict[str, frozenset[str]] = {"equipe": frozenset({"sprints"})}


def _same(a: set[str], b: set[str], size: str = "") -> bool:
    loose = LATER | SHOWN_SINCE.get(size, frozenset())
    return a - loose == b - loose


def preset_of(hidden: set[str]) -> str:
    return next((k for k, v in PRESETS.items() if _same(v, hidden, k)), "personnalise")


def pilotage_on(hidden: set[str]) -> bool:
    """Le pilotage est actif tant qu'un de ses modules est montré."""
    return not PILOTAGE <= hidden


def gestion_on(hidden: set[str]) -> bool:
    """La gestion de projets est active tant qu'un de ses modules est montré."""
    return not (EXECUTION - LATER) <= hidden


def code_link_on(tenant) -> bool:
    """Liens avec les outils de développement (dépôt de code, Jira) montrés (#560) : activés par
    l'administration, ouverts par la licence, et gestion de projets active (ils parlent de
    tâches ; « Pilotage seul » les retire, comme les autres modules de la gestion)."""
    return (
        bool(tenant.code_link_enabled)
        and licence_allows("code_link", tenant)
        and gestion_on(hidden_of(tenant))
    )


def usage_of(hidden: set[str]) -> str:
    p, g = pilotage_on(hidden), gestion_on(hidden)
    return "complet" if p and g else "pilotage" if p else "projets"


def compose(pilotage: bool, gestion: bool, base: set[str]) -> set[str]:
    """Modules masqués pour un usage, à partir de ceux d'une taille (ou d'un réglage)."""
    hidden = set(base)
    hidden = hidden - CORE["pilotage"] if pilotage else hidden | PILOTAGE
    hidden = hidden - CORE["gestion"] if gestion else hidden | EXECUTION
    return hidden


def size_of(hidden: set[str]) -> str | None:
    """Taille dont l'usage actuel redonne exactement ces modules masqués, s'il y en a une."""
    p, g = pilotage_on(hidden), gestion_on(hidden)
    return next((s for s, base in PRESETS.items() if _same(compose(p, g, base), hidden, s)), None)


class ModulesOut(BaseModel):
    preset: Preset
    hidden: list[str]
    modules: dict[str, str]
    presets: dict[str, list[str]]
    #: Usage (lot EA) : les deux interrupteurs, et la configuration qu'ils donnent
    pilotage: bool
    gestion: bool
    usage: Usage
    #: Taille qui correspond, sinon None (réglage module par module)
    size: Size | None
    groups: dict[str, list[str]]
    #: Taille déclarée à la création ou dans Réglages (vide : organisation antérieure à la 0.3.1)
    declared_size: Size | None = None
    #: Modules de la version Pro, et tailles pour lesquelles chaque module est proposé
    pro: list[str] = []
    #: Modules Pro que la licence n'ouvre pas : non cochables (renvoi à la carte « Version Pro »)
    unlicensed: list[str] = []
    #: Premier démarrage d'une installation : taille et secteur à choisir (premiers pas)
    size_to_choose: bool = False
    sizes: dict[str, list[str]] = {}


class ModulesIn(BaseModel):
    #: Ancien préréglage (lot V), toujours accepté : il fixe toute la liste
    preset: Literal["equipe", "structure", "portefeuille"] | None = None
    #: La liste exacte des modules masqués
    hidden: list[str] | None = None
    #: Usage et taille (lot EA) ; un champ absent garde la valeur actuelle
    pilotage: bool | None = None
    gestion: bool | None = None
    size: Size | None = None


#: Écran de chaque lien lié à un module, comme `moduleOfLink` de l'interface (`lib/modules.ts`)
MODULE_OF_PATH = {
    "#/carte": "map",
    "#/peak": "peak",
    "#/atelier": "peak",
    "#/decisions": "peak",
    "#/plan": "plan",
    "#/planning": "planning",
    "#/achats": "procurement",
    "#/equipes": "teams",
    "#/competences": "skills",
    "#/comites": "governance",
    "#/qualite": "governance",
}
PROJECT_VIEW = {"planning": "planning", "kanban": "work", "lots": "work", "agile": "sprints"}


def module_of_link(link: str | None) -> str | None:
    """Module dont dépend l'écran d'un lien interne (« #/peak?demande=… » → peak)."""
    if not link:
        return None
    path = link.split("?")[0].rstrip("/")
    parts = path.split("/")
    if len(parts) == 4 and parts[1] == "projets":  # « #/projets/<id>/kanban »
        return PROJECT_VIEW.get(parts[3])
    return MODULE_OF_PATH.get(path)


def shown(module: str | None, link: str | None, hidden: set[str]) -> bool:
    """Un article ou une étape est-il montré ? Ni son module, ni l'écran vers lequel il mène ne
    sont coupés (P11, 0.6.5 : un article d'un module montré ne mène pas à un écran coupé) : la
    même règle que l'interface (`isShown`), pour l'aide de l'écran, de l'assistant et de l'API
    (simplicité fonctionnelle, P10)."""
    return all(m not in hidden for m in (module, module_of_link(link)) if m)


def pro_off(tenant) -> set[str]:
    """Modules Pro masqués : sans licence qui les ouvre, toujours ; avec, ceux de la 0.6.0 tant
    que l'administration ne les a pas montrés (la démonstration les montre). Un flux iCal déjà
    réglé reste montré (0.6.0, § 12.2)."""
    shown = set(getattr(tenant, "shown_modules", None) or [])
    if getattr(tenant, "is_demo", False):
        shown |= PRO_DEFAULT_OFF
    if getattr(tenant, "absence_feed_url_enc", None):
        shown.add("absence_feed")
    return unlicensed(tenant) | (PRO_DEFAULT_OFF - shown)


def unlicensed(tenant) -> set[str]:
    """Modules Pro que la licence n'ouvre pas (tous, dans l'image du socle)."""
    return {m for m in PRO & set(MODULES) if not licence_allows(m, tenant)}


def hidden_of(tenant) -> set[str]:
    stored = {m for m in (tenant.hidden_modules or []) if m in MODULES}
    shown = set(getattr(tenant, "shown_modules", None) or [])
    if size_of(stored) == "portefeuille":
        return stored | pro_off(tenant)
    # Conformité (0.5.3) : coupée d'office en taille Équipe tant qu'elle n'est pas montrée
    return stored | (DEFAULT_OFF - shown) | team_default_off(tenant) | pro_off(tenant)


def pro_on(tenant, module: str) -> bool:
    """Fonction Pro utilisable : licence qui l'ouvre et module montré (garde du serveur)."""
    return module not in hidden_of(tenant)


def _out(tenant) -> ModulesOut:
    hidden = hidden_of(tenant)
    return ModulesOut(
        preset=preset_of(hidden),
        hidden=sorted(hidden),
        modules=MODULES,
        presets={k: sorted(v) for k, v in PRESETS.items()},
        pilotage=pilotage_on(hidden),
        gestion=gestion_on(hidden),
        usage=usage_of(hidden),
        size=size_of(hidden),
        groups=GROUPS,
        declared_size=tenant.size if tenant.size in PRESETS else None,
        pro=sorted(PRO),
        # Fonctions Pro à activer (lien avec le dépôt de code) comprises : l'interface ne montre
        # pas leur réglage sans licence (1.0.9) ; elles restent hors des modules masqués
        unlicensed=sorted(
            unlicensed(tenant) | {m for m in PRO & set(OPT_IN) if not licence_allows(m, tenant)}
        ),
        size_to_choose=tenant.size == TO_CHOOSE,
        sizes={m: sizes_of(m) for m in MODULES},
    )


def next_hidden(current: set[str], body: ModulesIn) -> set[str]:
    """Modules masqués après la demande ; refuse de couper à la fois pilotage et gestion."""
    if body.preset:
        hidden = set(PRESETS[body.preset])
    elif body.pilotage is not None or body.gestion is not None or body.size is not None:
        p = pilotage_on(current) if body.pilotage is None else body.pilotage
        g = gestion_on(current) if body.gestion is None else body.gestion
        size = body.size or size_of(current)
        # Réglage personnalisé : on garde ses choix sur les modules communs
        base = set(PRESETS[size]) if size else current - PILOTAGE - EXECUTION
        hidden = compose(p, g, base)
    else:
        hidden = {m for m in (body.hidden or []) if m in MODULES}
    if not pilotage_on(hidden) and not gestion_on(hidden):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Gardez au moins le pilotage ou la gestion de projets",
        )
    return hidden


@router.get("/admin/modules", response_model=ModulesOut)
def read_modules(ctx: Ctx) -> ModulesOut:
    ctx.require_admin()
    return _out(ctx.tenant)


@router.put("/admin/modules", response_model=ModulesOut)
def write_modules(body: ModulesIn, ctx: Ctx) -> ModulesOut:
    ctx.require_admin()
    if ctx.tenant.is_demo:
        # La démonstration est partagée : chaque visiteur choisit son mode pour lui seul
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Démonstration : passez par « Essayer un réglage », dans le menu du compte",
        )
    hidden = next_hidden(hidden_of(ctx.tenant), body)
    # Un module Pro sans licence n'est pas réglable : il garde l'état choisi avant, qu'il
    # retrouve quand la licence l'ouvre (relecture 0.6.0)
    closed = unlicensed(ctx.tenant)
    kept_hidden = set(ctx.tenant.hidden_modules or []) & closed
    kept_shown = set(ctx.tenant.shown_modules or []) & closed
    ctx.tenant.hidden_modules = sorted((hidden - closed) | kept_hidden)
    shown = (DEFAULT_OFF | OFF_IN_TEAM | PRO_DEFAULT_OFF) - hidden - closed
    ctx.tenant.shown_modules = sorted(shown | kept_shown)
    # La taille déclarée suit le choix de taille ; un réglage module par module la laisse
    chosen = body.preset or body.size
    if chosen:
        ctx.tenant.size = chosen
    size = size_of(hidden)
    detail = SIZE_LABEL[size] if size else "personnalisé"
    ctx.log("modules", f"Fonctions de l'organisation : {USAGE_LABEL[usage_of(hidden)]} · {detail}")
    ctx.session.flush()
    return _out(ctx.tenant)


# --- Liste des fonctions Pro (0.6.0, lot 2, maquette 1) ---

#: Ce que la version Pro ajoute, dit à l'administration seule : texte sobre, sans prix ni bouton
#: d'achat ni bandeau (§ 12.1, § 12.2, question 6). `now` : ce que le socle fait à la place.
PRO_LIST: list[dict[str, str]] = [
    {
        "key": "api_write",
        "label": "Modifier Setlines depuis d'autres logiciels (API)",
        "detail": "Créer des actions, commenter, déposer des demandes.",
        "now": "Aujourd'hui : consultation seulement.",
    },
    {
        "key": "absence_feed",
        "label": "Synchronisation des absences avec votre logiciel RH, chaque nuit",
        "detail": "",
        "now": "Aujourd'hui : import par fichier.",
    },
    {
        "key": "code_link",
        "label": "Liens avec les outils de développement",
        "detail": "GitLab, GitHub, Gitea ou Jira : le code et l'état des tickets sur les tâches.",
        "now": "",
    },
    {
        "key": "skills",
        "label": "Compétences",
        "detail": "Liste de l'organisation, capacité et besoin par compétence.",
        "now": "",
    },
    {
        "key": "entity_margin",
        "label": "Chiffre d'affaires et marge par entité",
        "detail": "Les montants clients consolidés pour chaque entité du groupe.",
        "now": "Aujourd'hui : le total de l'entreprise et la marge de chaque projet.",
    },
    {
        "key": "ai_actions",
        "label": "L'assistant agit pour vous",
        "detail": (
            "Il propose de lancer un projet, de décaler un planning, de toucher au budget ; "
            "vous validez."
        ),
        "now": "Aujourd'hui : il répond, cherche et cite ses sources.",
    },
    {
        "key": "pptx",
        "label": "Export PowerPoint",
        "detail": "Supports de séance et plan pluriannuel.",
        "now": "Aujourd'hui : export PDF.",
    },
    {
        "key": "scim",
        "label": "Comptes tenus par votre annuaire (SCIM)",
        "detail": "Entra ID ou Okta créent, désactivent et rangent les personnes en continu.",
        "now": "Aujourd'hui : groupes lus à la connexion, fin d'accès à l'échéance de la session.",
    },
    {
        "key": "deputy",
        "label": "Suppléance pendant une absence",
        "detail": "Arbitrages et relances passent à un remplaçant déclaré qui lit le projet.",
        "now": "Aujourd'hui : l'arbitrage se change de destinataire à la main.",
    },
    {
        "key": "webhooks",
        "label": "Vos outils prévenus des changements (webhooks)",
        "detail": "Météo, jalon, décision, demande ou budget : un avis signé, sans contenu.",
        "now": "Aujourd'hui : relire l'API à intervalles.",
    },
    {
        "key": "scheduled_reports",
        "label": "Envoi mensuel aux élus et à la direction",
        "detail": "Tableau de bord ou dossier en PDF, chaque mois, fait avec les droits de chacun.",
        "now": "Aujourd'hui : export PDF à la main.",
    },
    {
        "key": "org_groups",
        "label": "Mutualisation entre organisations",
        "detail": "Une intercommunalité, ou une commune et son CCAS, lit le panorama des projets "
        "que chaque membre accepte de partager.",
        "now": "Aujourd'hui : chaque organisation envoie son tableau de bord.",
    },
    {
        "key": "scale_capacity",
        "label": "Répartition de la capacité d'un incrément",
        "detail": "Part prévue des features, des catalyseurs et de la maintenance, comparée au "
        "réalisé de chaque équipe (Agile à l'échelle).",
        "now": "Aujourd'hui : features et objectifs, sans la répartition.",
    },
    {
        "key": "scale_dependencies",
        "label": "Dépendances entre équipes d'un incrément",
        "detail": "Une feature en attend une autre pour une itération ; « En conflit » quand la "
        "livraison prévue tombe après (Agile à l'échelle).",
        "now": "Aujourd'hui : dépendances entre projets seulement.",
    },
    {
        "key": "scale_priority",
        "label": "Priorité des features",
        "detail": "Valeur, urgence, réduction du risque et taille, de 1 à 10 : la priorité "
        "éclaire la décision sans rien réordonner (Agile à l'échelle).",
        "now": "Aujourd'hui : l'ordre des features à la main.",
    },
    {
        "key": "documents_m365",
        "label": "Fichiers des projets dans SharePoint et OneDrive",
        "detail": "Le dossier de chaque projet, lu et écrit au nom de chacun, sans copie.",
        "now": "Aujourd'hui : Nextcloud, ou les fichiers dans Setlines.",
    },
    {
        "key": "documents_google",
        "label": "Fichiers des projets dans Google Drive",
        "detail": "Le dossier de chaque projet, lu et écrit au nom de chacun, sans copie, "
        "Drive partagés compris.",
        "now": "Aujourd'hui : Nextcloud, ownCloud, WebDAV, ou les fichiers dans Setlines.",
    },
]
PRO_INFO = "setlines.fr/pro"


class ProFunction(BaseModel):
    key: str
    label: str
    detail: str
    now: str


class ProListOut(BaseModel):
    functions: list[ProFunction]
    #: Lien texte « Renseignements : setlines.fr/pro »
    info: str
    #: Version Pro présente dans l'image (le dépôt de la licence s'affiche alors)
    pro_present: bool


@router.get("/fonctions/pro", response_model=ProListOut)
def read_pro_list(ctx: Ctx) -> ProListOut:
    """Liste sobre des fonctions Pro : administration de l'organisation seule ; les autres
    profils reçoivent « introuvable ». La marge par entité ne se dit qu'en secteur privé."""
    if not ctx.actor.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    private = ctx.tenant.sector == "private"
    return ProListOut(
        functions=[ProFunction(**f) for f in PRO_LIST if f["key"] != "entity_margin" or private],
        info=PRO_INFO,
        pro_present=pro_present(),
    )


# --- Style proposé par l'organisation (0.1.2, #164) ---

StyleName = Literal["registre", "pilotage", "editorial", "tech"]
STYLE_LABEL = {
    "registre": "Registre",
    "pilotage": "Pilotage",
    "editorial": "Éditorial",
    "tech": "Tech",
}


class ProposedStyle(BaseModel):
    #: Vide : plus de style proposé, celui de l'application s'applique
    style: StyleName | None = None


@router.put("/admin/style", response_model=ProposedStyle)
def write_proposed_style(body: ProposedStyle, ctx: Ctx) -> ProposedStyle:
    """Style proposé par défaut : il s'applique à qui n'a pas choisi le sien dans Affichage."""
    ctx.require_admin()
    if ctx.tenant.is_demo:
        # La démonstration est partagée : chaque visiteur choisit son style pour lui seul
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Démonstration : choisissez votre style dans le menu du compte (« Affichage »)",
        )
    if body.style != ctx.tenant.proposed_style:
        ctx.tenant.proposed_style = body.style
        label = STYLE_LABEL[body.style] if body.style else "aucun, celui de l'application"
        ctx.log("setup", f"Style proposé à l'organisation : {label}")
        ctx.session.flush()
    return ProposedStyle(style=ctx.tenant.proposed_style)
