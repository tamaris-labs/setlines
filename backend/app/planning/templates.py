"""Modèles de projets (lot L4, écran E6) : un planning type, ajusté aux dates choisies.

Les modèles sont standard et sans paramétrage (principe du cahier des charges) : chaque phase
reçoit une part de la durée du projet, les tâches s'enchaînent, les jalons tombent en fin de phase.
Module pur : il produit des `PlanItem`, que `builder.materialize` transforme en planning.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from app.core.holidays import DEFAULT_CALENDAR, WorkCalendar
from app.models import Method, MilestoneKind, TaskKind
from app.planning.builder import PlanItem
from app.planning.templates_en import label


@dataclass(frozen=True)
class Step:
    name: str
    weight: int  # part relative de la durée du projet
    vendor: bool = False


@dataclass(frozen=True)
class Phase:
    name: str
    steps: tuple[Step, ...]
    milestone: tuple[str, MilestoneKind] | None = None


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    method: Method
    description: str
    weeks: int  # durée proposée par défaut
    phases: tuple[Phase, ...] = ()
    detailed: bool = True  # Kanban : suivi global, jalons seuls
    sprints: bool = False  # Scrum : sprints de deux semaines jusqu'à la fin
    extra_milestones: tuple[str, ...] = field(default=())
    #: Secteur du modèle (lot PB, rc.20) : None pour tous, « public » ou « private »
    sector: str | None = None
    #: Modèle de l'organisation (0.3.1, A3) : éléments enregistrés (`PlanTemplate.items`) et durée
    #: du projet d'origine ; vide pour un modèle standard
    saved: tuple[dict, ...] = ()
    span_days: int = 0
    #: Un modèle de l'organisation garde les mots de celui qui l'a enregistré : jamais traduit
    own: bool = False


INTERNAL, CONTRACTUAL = MilestoneKind.internal, MilestoneKind.contractual

TEMPLATES: tuple[Template, ...] = (
    Template(
        id="cycle-v",
        name="Par phases",
        method=Method.waterfall,
        description="Cadrage, conception, réalisation, recette : le projet classique, jalonné "
        "(cycle en V).",
        weeks=26,
        phases=(
            Phase(
                "Cadrage",
                (Step("Expression du besoin", 2), Step("Étude de faisabilité", 2)),
                ("Validation du cadrage", INTERNAL),
            ),
            Phase(
                "Conception",
                (Step("Spécifications", 3), Step("Conception détaillée", 3)),
                ("Validation de la conception", INTERNAL),
            ),
            Phase(
                "Réalisation",
                (Step("Réalisation", 7), Step("Tests d'intégration", 2)),
            ),
            Phase(
                "Recette et mise en service",
                (Step("Recette", 3), Step("Mise en production", 1), Step("Accompagnement", 2)),
                ("Mise en service", INTERNAL),
            ),
        ),
    ),
    Template(
        id="scrum",
        name="Scrum",
        method=Method.scrum,
        description="Un sprint 0 pour la vision et le backlog, puis des sprints de deux semaines.",
        weeks=16,
        phases=(
            Phase(
                "Sprint 0",
                (
                    Step("Vision produit et backlog initial", 1),
                    Step("Mise en place de l'équipe", 1),
                ),
            ),
        ),
        sprints=True,
    ),
    Template(
        id="kanban",
        name="Kanban",
        method=Method.kanban,
        description="Un flux continu suivi en global : pas de planning détaillé, des revues.",
        weeks=26,
        detailed=False,
        extra_milestones=("Revue à mi-parcours",),
    ),
    Template(
        id="simple",
        name="Projet simple",
        method=Method.waterfall,
        description="Trois étapes, une échéance : pour les petits sujets qui méritent un suivi.",
        weeks=8,
        phases=(
            Phase(
                "Projet",
                (Step("Préparer", 1), Step("Réaliser", 3), Step("Clôturer", 1)),
                ("Échéance", CONTRACTUAL),  # date protégée par défaut (E2)
            ),
        ),
    ),
    # Mise en conformité NIS 2 (0.5.3, décision du 29/11) : lots tirés du ReCyF de l'ANSSI (version
    # de travail 2.5, mars 2026), pour les deux secteurs ; Setlines ne notifie aucun incident
    Template(
        id="nis2",
        name="Mise en conformité NIS 2",
        method=Method.waterfall,
        description="Lots tirés du ReCyF, le référentiel de cybersécurité de l'ANSSI : "
        "enregistrement auprès de l'ANSSI, gouvernance, analyse des risques, fournisseurs, "
        "sauvegardes, plan de réponse aux incidents. Les incidents se déclarent sur le service "
        "de l'ANSSI : Setlines ne les notifie pas.",
        weeks=40,
        phases=(
            Phase(
                "Enregistrement auprès de l'ANSSI",
                (
                    Step("Test d'éligibilité et périmètre des entités", 1),
                    Step("Enregistrement sur MesServicesCyber", 1),
                ),
                ("Entité enregistrée", INTERNAL),
            ),
            Phase(
                "Gouvernance",
                (
                    Step("Responsabilités et formation de la direction", 2),
                    Step("Politique de sécurité", 2),
                ),
                ("Politique de sécurité validée", INTERNAL),
            ),
            Phase(
                "Analyse des risques",
                (
                    Step("Cartographie du système d'information", 3),
                    Step("Analyse des risques et plan de traitement", 3),
                ),
                ("Plan de traitement validé", INTERNAL),
            ),
            Phase(
                "Fournisseurs",
                (
                    Step("Inventaire des fournisseurs et sous-traitants", 2),
                    Step("Clauses de sécurité dans les contrats", 2),
                ),
                ("Fournisseurs encadrés", INTERNAL),
            ),
            Phase(
                "Sauvegardes et continuité",
                (
                    Step("Sauvegardes hors ligne et tests de restauration", 3),
                    Step("Plan de continuité d'activité", 2),
                ),
                ("Restauration testée", INTERNAL),
            ),
            Phase(
                "Plan de réponse aux incidents",
                (
                    Step("Procédure de gestion des incidents", 2),
                    Step("Déclaration des incidents sur le service de l'ANSSI", 1),
                    Step("Exercice de crise", 2),
                ),
                ("Plan de réponse éprouvé", INTERNAL),
            ),
        ),
    ),  # fmt: skip
    Template(
        id="travaux",
        name="Travaux en marché public",
        method=Method.waterfall,
        description="Études, consultation, chantier, réception : jalons contractuels.",
        weeks=52,
        sector="public",
        phases=(
            Phase(
                "Programme et études",
                (Step("Programme", 2), Step("Diagnostics", 2), Step("Avant-projet (APS, APD)", 4)),
                ("Validation de l'APD", INTERNAL),
            ),
            Phase(
                "Consultation",
                (
                    Step("Dossier de consultation (DCE)", 2),
                    Step("Consultation des entreprises", 3),
                    Step("Analyse des offres", 2),
                ),
                ("Notification des marchés", CONTRACTUAL),
            ),
            Phase(
                "Travaux",
                (Step("Préparation de chantier", 2, vendor=True), Step("Travaux", 10, vendor=True)),
            ),
            Phase(
                "Réception",
                (Step("Opérations préalables à la réception", 1), Step("Levée des réserves", 2)),
                ("Réception des travaux", CONTRACTUAL),
            ),
        ),
    ),
    # Modèles du privé (lot PB, rc.20)
    Template(
        id="projet-client",
        name="Projet client",
        method=Method.waterfall,
        description="Lancement, réalisation, recette et facturation : jalons du contrat client.",
        weeks=20,
        sector="private",
        phases=(
            Phase(
                "Lancement",
                (Step("Réunion de lancement", 1), Step("Plan de projet et planning", 1)),
                ("Signature du contrat", CONTRACTUAL),
            ),
            Phase(
                "Réalisation",
                (
                    Step("Conception", 3),
                    Step("Réalisation", 7),
                    Step("Points d'avancement client", 1),
                ),
                ("Livraison au client", CONTRACTUAL),
            ),
            Phase(
                "Recette et clôture",
                (Step("Recette client", 2), Step("Corrections", 1), Step("Bilan de projet", 1)),
                ("Procès-verbal de recette", CONTRACTUAL),
            ),
        ),
        extra_milestones=("Facture de solde",),
    ),
    # Artisans et petites entreprises du bâtiment (0.2.1, E3)
    Template(
        id="chantier",
        name="Chantier",
        method=Method.waterfall,
        description="Visite et devis, commande, travaux, réception avec le client : un chantier "
        "chez un client, du devis signé à la facture.",
        weeks=6,
        sector="private",
        phases=(
            Phase(
                "Préparation",
                (Step("Visite et métré", 1), Step("Devis et commande des fournitures", 2)),
                ("Devis signé", CONTRACTUAL),
            ),
            Phase(
                "Travaux",
                (Step("Dépose et préparation", 2), Step("Travaux", 6), Step("Finitions", 2)),
            ),
            Phase(
                "Réception",
                (Step("Nettoyage et levée des réserves", 1),),
                ("Réception avec le client", CONTRACTUAL),
            ),
        ),
        extra_milestones=("Facture de solde",),
    ),
    Template(
        id="r-et-d",
        name="R&D et innovation",
        method=Method.waterfall,
        description="Exploration, prototype, industrialisation : une décision à chaque étape.",
        weeks=36,
        sector="private",
        phases=(
            Phase(
                "Exploration",
                (Step("État de l'art", 2), Step("Hypothèses et critères de succès", 1)),
                ("Décision : prototyper", INTERNAL),
            ),
            Phase(
                "Prototype",
                (Step("Prototype", 5), Step("Essais", 3)),
                ("Décision : industrialiser", INTERNAL),
            ),
            Phase(
                "Industrialisation",
                (Step("Industrialisation", 5), Step("Transfert aux équipes", 2)),
                ("Mise sur le marché", INTERNAL),
            ),
        ),
    ),
    Template(
        id="transformation",
        name="Transformation interne",
        method=Method.waterfall,
        description="Diagnostic, cible, déploiement par vagues, ancrage : le changement suivi.",
        weeks=40,
        sector="private",
        phases=(
            Phase(
                "Diagnostic",
                (Step("Diagnostic de l'existant", 2), Step("Entretiens et irritants", 1)),
                ("Validation du diagnostic", INTERNAL),
            ),
            Phase(
                "Cible",
                (Step("Organisation et processus cibles", 3), Step("Plan de déploiement", 1)),
                ("Validation par le comité de direction", INTERNAL),
            ),
            Phase(
                "Déploiement",
                (Step("Vague pilote", 3), Step("Vagues suivantes", 5), Step("Formation", 2)),
            ),
            Phase(
                "Ancrage",
                (Step("Mesure des bénéfices", 2), Step("Retour d'expérience", 1)),
                ("Clôture de la transformation", INTERNAL),
            ),
        ),
    ),
)


def for_sector(sector: str | None) -> tuple[Template, ...]:
    """Modèles proposés à une organisation : ceux de son secteur d'abord, puis les communs."""
    mine = sector if sector in ("public", "private") else "public"
    own = tuple(t for t in TEMPLATES if t.sector == mine)
    common = tuple(t for t in TEMPLATES if t.sector is None)
    return own + common if mine == "private" else common + own


BY_ID = {t.id: t for t in TEMPLATES}
SPRINT_DAYS = 14
#: Tâche du planning qui couvre les sprints d'un projet Scrum (D4)
SPRINTS_TASK = "Développement en sprints"


def _split(start: date, end: date, weights: list[int]) -> list[tuple[date, date]]:
    """Découpe [start, end] (jours inclus) en périodes contiguës proportionnelles aux poids."""
    days = (end - start).days + 1
    total = sum(weights) or 1
    out, cursor, used = [], start, 0
    for i, w in enumerate(weights):
        if i == len(weights) - 1:
            length = days - used
        else:
            length = max(1, round(days * w / total))
            length = min(length, days - used - (len(weights) - i - 1))
        length = max(1, length)
        out.append((cursor, cursor + timedelta(days=length - 1)))
        cursor += timedelta(days=length)
        used += length
    return out


def _generate_standard(template: Template, start: date, end: date) -> list[PlanItem]:
    """Planning type du modèle entre `start` et `end` (inclus)."""
    if end < start:
        raise ValueError("La fin ne peut pas précéder le début")
    items: list[PlanItem] = [PlanItem("m0", TaskKind.milestone, "Lancement", start)]
    if not template.detailed:
        middle = start + (end - start) / 2
        for i, name in enumerate(template.extra_milestones, start=1):
            items.append(PlanItem(f"m{i}", TaskKind.milestone, name, middle))
        items.append(PlanItem("mz", TaskKind.milestone, "Bilan", end))
        return items

    phases = list(template.phases)
    if template.sprints:
        # Une seule tâche pour les sprints (D4, 0.1.20) : les sprints eux-mêmes sont de vrais
        # sprints planifiés (`sprint_windows`), pas des tâches « Sprint 1…7 » du planning
        days = (end - start).days + 1
        zero = max(7, days // 8)
        weights = [zero, days - zero]
        phases.append(Phase("Sprints", (Step(SPRINTS_TASK, 1),), ("Mise en production", INTERNAL)))
    else:
        weights = [sum(s.weight for s in p.steps) for p in phases]

    # Un jalon de fin de phase tombe le lendemain de sa dernière tâche (lien fin-début) : la
    # dernière phase s'arrête donc la veille de la fin pour que son jalon tombe à la fin
    work_end = end - timedelta(days=1) if phases[-1].milestone else end
    steps = sum(len(p.steps) for p in phases)
    if (work_end - start).days + 1 < steps:
        raise ValueError(f"Durée trop courte pour ce modèle : au moins {steps + 1} jours")
    previous: str | None = "m0"
    for p_index, (phase, (p_start, p_end)) in enumerate(
        zip(phases, _split(start, work_end, weights), strict=True)
    ):
        phase_key = f"p{p_index}"
        items.append(PlanItem(phase_key, TaskKind.phase, phase.name))
        for s_index, (step, (s_start, s_end)) in enumerate(
            zip(phase.steps, _split(p_start, p_end, [s.weight for s in phase.steps]), strict=True)
        ):
            key = f"t{p_index}.{s_index}"
            items.append(
                PlanItem(
                    key,
                    TaskKind.task,
                    step.name,
                    s_start,
                    s_end,
                    parent=phase_key,
                    vendor=step.vendor,
                    deps=[(previous, 0)] if previous else [],
                )
            )
            previous = key
        if phase.milestone:
            name, kind = phase.milestone
            key = f"m{p_index + 1}"
            items.append(
                PlanItem(
                    key,
                    TaskKind.milestone,
                    name,
                    p_end + timedelta(days=1),
                    parent=phase_key,
                    milestone_kind=kind,
                    deps=[(previous, 0)],
                )
            )
    return items


def sprint_windows(start: date, end: date) -> list[tuple[str, date, date]]:
    """Sprints de deux semaines environ entre `start` et `end` (inclus) : nom, début, fin."""
    count = max(1, ((end - start).days + 1) // SPRINT_DAYS)
    windows = _split(start, end, [1] * count)
    return [(f"Sprint {n}", a, b) for n, (a, b) in enumerate(windows, start=1)]


def _outline_standard(template: Template) -> list[tuple[str, list[str]]]:
    """Aperçu pour l'écran de création : les phases et leurs tâches."""
    if not template.detailed:
        return [("Jalons", ["Lancement", *template.extra_milestones, "Bilan"])]
    out = [(p.name, [s.name for s in p.steps]) for p in template.phases]
    if template.sprints:
        out.append(("Sprints", ["Sprint 1, Sprint 2… (sprints planifiés)", "Mise en production"]))
    return out


# --- Modèles de l'organisation (0.3.1, A3) et langue (P8) ---

ORG_PREFIX = "org:"


def from_saved(row) -> Template:
    """Le modèle d'organisation `PlanTemplate` vu comme un `Template`."""
    return Template(
        id=f"{ORG_PREFIX}{row.id}",
        name=row.name,
        method=Method(row.method),
        description=row.description or "",
        weeks=max(1, -(-int(row.span_days or 1) // 7)),
        detailed=True,
        saved=tuple(row.items or ()),
        span_days=int(row.span_days or 1),
        own=True,
    )


def _generate_saved(
    template: Template, start: date, end: date, calendar: WorkCalendar
) -> list[PlanItem]:
    """Le planning enregistré, recalé sur [start, end] : positions et durées (en jours ouvrés)
    gardent leurs proportions ; un lien fin-début reste un lien."""
    span = max(1, (end - start).days + 1)
    factor = span / max(1, template.span_days)
    out: list[PlanItem] = []
    for raw in template.saved:
        kind = TaskKind(raw["kind"])
        begin = calendar.last_day(start, round(int(raw.get("start", 0)) * factor) + 1)
        item = PlanItem(str(raw["key"]), kind, str(raw["name"]), parent=raw.get("parent"))
        if kind == TaskKind.milestone:
            item.start = begin
            mk = raw.get("milestone_kind")
            item.milestone_kind = MilestoneKind(mk) if mk else MilestoneKind.internal
        elif kind == TaskKind.task:
            length = max(1, round(int(raw.get("length", 1)) * factor))
            item.start, item.end = begin, calendar.last_day(begin, length)
            item.vendor = bool(raw.get("vendor"))
        # [clé, décalage] ou, depuis la 0.4.0, [clé, décalage, type]
        item.deps = [
            (str(d[0]), int(d[1]), str(d[2])) if len(d) > 2 else (str(d[0]), int(d[1]))
            for d in raw.get("deps", [])
        ]
        out.append(item)
    return out


def generate(
    template: Template,
    start: date,
    end: date,
    lang: str | None = None,
    calendar: WorkCalendar | None = None,
) -> list[PlanItem]:
    """Planning type du modèle entre `start` et `end` (inclus), dans la langue voulue."""
    if end < start:
        raise ValueError("La fin ne peut pas précéder le début")
    if template.saved:
        return _generate_saved(template, start, end, calendar or DEFAULT_CALENDAR)
    items = _generate_standard(template, start, end)
    for item in items:
        item.name = label(item.name, lang)
        if calendar is not None and item.start is not None:
            # Calendrier ouvré (P15) : une tâche commence et finit un jour ouvré
            item.start = calendar.next_working(item.start)
            if item.end is not None:
                item.end = max(item.start, calendar.previous_working(item.end))
    return items


def outline(template: Template, lang: str | None = None) -> list[tuple[str, list[str]]]:
    """Aperçu pour l'écran de création : les phases et leurs tâches, dans la langue voulue."""
    if template.saved:
        keys = {str(r["key"]) for r in template.saved}
        out: list[tuple[str, list[str]]] = []
        loose: list[str] = []
        for raw in template.saved:
            if raw["kind"] == "phase":
                kids = [r["name"] for r in template.saved if r.get("parent") == raw["key"]]
                out.append((raw["name"], kids))
            elif raw.get("parent") not in keys:
                loose.append(raw["name"])
        return out + ([("Jalons", loose)] if loose else [])
    return [
        (label(phase, lang), [label(s, lang) for s in steps])
        for phase, steps in _outline_standard(template)
    ]


def shown(template: Template, lang: str | None) -> tuple[str, str]:
    """Nom et description affichés : ceux d'un modèle standard se traduisent, pas les siens."""
    if template.own:
        return template.name, template.description
    return label(template.name, lang), label(template.description, lang)
