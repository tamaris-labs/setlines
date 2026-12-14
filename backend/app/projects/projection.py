"""Projections d'un projet (lot L10) : calcul déterministe, hypothèses explicites.

Méthode de la valeur acquise, simplifiée et dite comme telle :
- valeur planifiée (PV) : part du travail qui devrait être faite aujourd'hui selon le planning,
  chaque tâche pesant sa durée en jours ouvrés ;
- valeur acquise (EV) : part réellement faite (avancement des tâches) ;
- SPI = EV / PV : moins de 1, on va moins vite que prévu ; la fin projetée prolonge le reste à
  faire au rythme constaté ;
- CPI = valeur acquise en euros / coût constaté : le facturé s'il existe, sinon l'engagé, qui
  n'en est qu'une approximation (dite comme telle) ; calculé seulement si la personne voit les
  montants.

Périmètre (audit du 30 octobre, A09) : la projection porte sur les tâches que la personne voit.
Pour un prestataire, ce sont celles confiées à son entreprise : la projection est alors bornée par
le début et la fin de ces tâches, pas par les dates du projet, et le dit (`scope = "visible"`).
Elle ne lit aucune tâche qui lui est interdite.

L'IA ne calcule rien : elle explique ces chiffres. Module pur, testé sans base.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.access import Access
from app.core.auth import Context, Ctx
from app.core.i18n import lang_of, translate
from app.models import Project, TaskKind
from app.projects.projects import project_for

#: Au-delà, le coût constaté traîne loin derrière le travail (facturation en retard sur un
#: chantier) : projeter un coût final bien sous le budget serait trompeur. Un CPI bas, lui,
#: reste projeté : c'est la dérive de coût qu'on veut voir.
CPI_MAX = 1.5
#: Prévu à date (%) sous lequel le rythme (SPI) ne se mesure pas encore
SPI_MIN_PLANNED = 5

router = APIRouter(prefix="/api")


@dataclass
class Work:
    start: date
    end: date
    progress: int  # 0 à 100


@dataclass
class Projection:
    as_of: date
    planned_pct: float | None  # PV en % du total
    earned_pct: float | None  # EV en % du total
    spi: float | None
    forecast_end: date | None
    planned_end: date | None
    slip_days: int | None
    cpi: float | None
    estimate_at_completion: float | None
    budget_planned: float | None
    hypotheses: list[str] = field(default_factory=list)
    verdict: str = ""
    #: « project » : tout le planning ; « visible » : seulement les tâches visibles par la personne
    scope: str = "project"
    #: Tâches prises en compte
    tasks_counted: int = 0
    #: Base du coût projeté : « invoiced » (facturé), « committed » (engagé, approximation)
    cost_basis: str | None = None


def workdays(start: date, end: date) -> int:
    """Jours ouvrés de start à end inclus (lundi à vendredi)."""
    if end < start:
        return 0
    days = (end - start).days + 1
    weeks, rest = divmod(days, 7)
    count = weeks * 5
    for i in range(rest):
        if (start + timedelta(days=weeks * 7 + i)).weekday() < 5:
            count += 1
    return count


def add_workdays(day: date, n: int) -> date:
    while n > 0:
        day += timedelta(days=1)
        if day.weekday() < 5:
            n -= 1
    return day


def planned_fraction(w: Work, today: date) -> float:
    total = max(workdays(w.start, w.end), 1)
    if today < w.start:
        return 0.0
    if today >= w.end:
        return 1.0
    return workdays(w.start, today) / total


def planned_pct_at(works: list[Work], day: date) -> float:
    """Valeur planifiée (PV) à une date, en % du total : chaque tâche pèse sa durée ouvrée."""
    weights = [max(workdays(w.start, w.end), 1) for w in works]
    pv = sum(wt * planned_fraction(w, day) for wt, w in zip(weights, works, strict=True))
    return 100 * pv / sum(weights)


def forecast(
    works: list[Work],
    today: date,
    *,
    project_start: date | None,
    project_end: date | None,
    project_progress: int,
    budget_planned: float | None,
    budget_committed: float | None,
    actual_is_spent: bool = False,
    engaged: float | None = None,
    scope: str = "project",
) -> Projection:
    hyp = []
    if scope == "visible":
        hyp.append(
            f"Périmètre : les {len(works)} tâche(s) qui vous sont visibles, de leur début à leur "
            "fin prévue ; l'avancement global du projet porte sur toutes ses tâches"
        )
    if works:
        planned_pct = planned_pct_at(works, today)
        weights = [max(workdays(w.start, w.end), 1) for w in works]
        ev = sum(wt * w.progress / 100 for wt, w in zip(weights, works, strict=True))
        earned_pct = 100 * ev / sum(weights)
        hyp.append("Chaque tâche pèse sa durée en jours ouvrés")
    elif project_start and project_end:
        planned_pct = planned_pct_at([Work(project_start, project_end, project_progress)], today)
        earned_pct = float(project_progress)
        hyp.append("Pas de planning détaillé : avancement global du projet, réparti linéairement")
    else:
        if scope == "visible":
            return Projection(
                today, None, None, None, None, None, None, None, None, None,
                ["Aucune tâche ne vous est visible dans ce projet"],
                "Aucune tâche visible : pas de projection.", scope, 0,
            )  # fmt: skip
        return Projection(
            today, None, None, None, None, project_end, None, None, None, budget_planned,
            ["Dates du projet manquantes : aucune projection possible"],
            "Renseignez les dates du projet pour obtenir une projection.",
        )  # fmt: skip

    # Pas de rythme sous 5 % de prévu à date : un SPI de 16 au premier jour ne dit rien (audit
    # 0.1.18, PMO A5)
    spi = round(earned_pct / planned_pct, 2) if planned_pct >= SPI_MIN_PLANNED else None
    forecast_end = slip = None
    if project_end and project_start:
        if earned_pct >= 100:
            forecast_end = min(today, project_end)
        elif earned_pct > 0 and today > project_start:
            # Reste à faire au rythme constaté depuis le début (en jours ouvrés)
            pace = earned_pct / max(workdays(project_start, today), 1)
            forecast_end = add_workdays(today, math.ceil((100 - earned_pct) / pace))
            hyp.append("Le rythme constaté depuis le début se maintient jusqu'à la fin")
        slip = (forecast_end - project_end).days if forecast_end else None
    if spi is None:
        hyp.append("Trop tôt pour mesurer un rythme : le projet a à peine commencé")

    cpi = eac = cost_basis = None
    if scope == "visible":
        hyp.append("Pas de projection de coût sur une partie seulement du projet")
    elif budget_planned is not None and budget_committed is not None:
        if budget_planned > 0 and budget_committed > 0 and earned_pct > 0:
            raw = budget_planned * earned_pct / 100 / budget_committed
            if raw > CPI_MAX:
                # Facturé en retard sur un chantier : CPI de 2,96 (audit 0.1.9, DSI)
                hyp.append(
                    "Pas de projection de coût : le coût constaté est trop en retard sur "
                    "l'avancement (factures pas encore reçues)"
                )
            else:
                cpi, eac = round(raw, 2), round(budget_planned / raw)
                cost_basis = "invoiced" if actual_is_spent else "committed"
                # Jamais sous l'engagé : les commandes passées seront payées (audit 0.1.18,
                # contrôleur A5 : 516 k€ à terminaison pour 490 k€ déjà engagés)
                if engaged and eac < engaged:
                    eac = round(engaged)
                    hyp.append(
                        "Coût à terminaison porté à l'engagé : les commandes passées seront payées"
                    )
            hyp.append(
                "Coût constaté : le facturé (factures enregistrées, payées ou non)"
                if actual_is_spent
                else "Approximation : l'engagé tient lieu de coût constaté, faute de factures "
                "(il le devance : commandes passées)"
            )
    else:
        hyp.append("Montants non visibles pour vous : pas de projection de coût")

    if spi is None and earned_pct > 0:
        verdict = "Le travail a commencé avant la date prévue : rien à projeter encore."
    elif spi is None:
        verdict = "Trop tôt pour projeter."
    elif slip is not None and slip > 14:
        verdict = f"À ce rythme, la fin glisse d'environ {round(slip / 7)} semaines."
    elif spi < 0.9 and slip is not None and slip <= 0:
        # Moins avancé que la courbe prévue, mais le rythme tient la fin : ne pas dire « moins
        # vite que prévu » avec une fin en avance (rejeu du 18/11, Création de l'intranet)
        verdict = "En retard sur le prévu à ce jour, mais à ce rythme la fin est tenue."
    elif spi < 0.9:
        verdict = "Le projet avance moins vite que prévu."
    elif slip is not None and slip > 1:
        # Pas « tient son rythme » au-dessus d'un retard affiché (audit prestataire, C5)
        verdict = f"Léger retard : à ce rythme, la fin glisse de {slip} jours."
    else:
        verdict = "Le projet tient son rythme."
    if cpi is not None and cpi < 0.9:
        verdict += " Le coût dérive : l'engagé dépasse la valeur produite."

    return Projection(
        as_of=today,
        planned_pct=round(planned_pct, 1),
        earned_pct=round(earned_pct, 1),
        spi=spi,
        forecast_end=forecast_end,
        planned_end=project_end,
        slip_days=slip,
        cpi=cpi,
        estimate_at_completion=eac,
        budget_planned=budget_planned,
        hypotheses=hyp,
        verdict=verdict,
        scope=scope,
        tasks_counted=len(works),
        cost_basis=cost_basis,
    )


# --- Projection à une date future (rc.12, lot EJ) : curseur temporel de Spot ---

#: Hypothèses de la projection du portefeuille, dites dans Spot telles quelles
OUTLOOK_HYPOTHESES = [
    "Avancement prévu : la valeur planifiée à cette date selon le planning de chaque projet "
    "(chaque tâche pèse sa durée en jours ouvrés ; sans planning détaillé, l'avancement est "
    "réparti linéairement entre le début et la fin du projet).",
    "Avancement projeté : le rythme constaté depuis le début (avancement par jour ouvré) se "
    "maintient ; la fin projetée prolonge le reste à faire à ce rythme.",
    "Projet pas encore commencé ou à peine commencé : le planning est supposé tenu.",
    "Retard projeté : fin projetée moins fin prévue, en semaines. Les jalons protégés glissent "
    "comme la fin : une date protégée dépassée est menacée.",
    "Météo projetée : grosse mer si le retard dépasse 4 semaines ou si une date protégée est "
    "menacée, houle pour un retard ou un projet qui devait avoir commencé sans avancement, "
    "calme sinon ; jamais meilleure que la météo déclarée aujourd'hui.",
    "Projets terminés, suspendus ou arrêtés : inchangés. Montants, charge et droits : ceux "
    "d'aujourd'hui. Risques déclarés et fraîcheur : non projetés.",
]

_SEVERITY = {"calm": 0, "swell": 1, "rough": 2}


@dataclass
class Outlook:
    when: date
    #: « not_started », « running », « done » (fin projetée atteinte) ou « frozen »
    phase: str
    planned_pct: float | None
    projected_pct: float
    forecast_end: date | None
    planned_end: date | None
    slip_days: int | None
    weather: str
    protected_risk: bool
    #: Base : « pace » (rythme constaté), « plan » (planning supposé tenu), « stalled » (aucun
    #: avancement alors que le travail devait commencer), « none » (pas de dates), « frozen »
    basis: str


def delay_weather(slip_days: int | None, protected_risk: bool) -> str:
    """Même seuils que la couleur « Écart planning » de Spot : plus de 4 semaines, grosse mer."""
    weeks = round(slip_days / 7) if slip_days is not None else 0
    if protected_risk or weeks > 4:
        return "rough"
    return "swell" if weeks > 0 else "calm"


def worse(a: str, b: str) -> str:
    return a if _SEVERITY.get(a, 0) >= _SEVERITY.get(b, 0) else b


def outlook(
    works: list[Work],
    today: date,
    when: date,
    *,
    project_start: date | None,
    project_end: date | None,
    project_progress: int,
    status: str,
    weather: str,
    protected: Sequence[tuple[date, date]] = (),
    protected_risk_today: bool = False,
) -> Outlook:
    """État projeté d'un projet à une date future, sans rien d'autre que son planning.

    `protected` : jalons protégés non atteints, (date prévue, date due). Module pur.
    """
    base = forecast(
        works,
        today,
        project_start=project_start,
        project_end=project_end,
        project_progress=project_progress,
        budget_planned=None,
        budget_committed=None,
    )
    earned = base.earned_pct if base.earned_pct is not None else float(project_progress)
    if works:
        planned = planned_pct_at(works, when)
    elif project_start and project_end:
        planned = planned_pct_at([Work(project_start, project_end, project_progress)], when)
    else:
        planned = None
    if status != "active":
        return Outlook(
            when, "done" if status == "done" else "frozen", round(planned, 1) if planned is not None
            else None, earned, None, project_end, None, weather, protected_risk_today, "frozen",
        )  # fmt: skip

    end, basis = base.forecast_end, "pace"
    if planned is None or project_end is None:
        end, basis, projected = None, "none", earned
    elif earned >= 100:
        projected = 100.0
    elif end is not None and project_start is not None:
        pace = earned / max(workdays(project_start, today), 1)
        projected = min(100.0, earned + pace * workdays(today + timedelta(days=1), when))
        if when >= end:
            projected = 100.0
    elif earned == 0 and base.planned_pct and base.planned_pct >= 1:
        # Le travail devait avoir commencé, rien n'est fait : pas de fin projetable
        basis, projected = "stalled", 0.0
    else:
        # Trop tôt pour mesurer un rythme : le planning est supposé tenu
        end, basis, projected = project_end, "plan", max(earned, planned)

    slip = (end - project_end).days if end and project_end else None
    threat = protected_risk_today or any(
        planned_on + timedelta(days=max(slip or 0, 0)) > due for planned_on, due in protected
    )
    rule = delay_weather(slip, threat)
    if basis == "stalled":
        rule = worse(rule, "swell")
    if project_start and when < project_start and earned == 0:
        phase = "not_started"
    elif projected >= 100:
        phase = "done"
    else:
        phase = "running"
    return Outlook(
        when=when,
        phase=phase,
        planned_pct=round(planned, 1) if planned is not None else None,
        projected_pct=round(projected, 1),
        forecast_end=end,
        planned_end=project_end,
        slip_days=slip,
        weather=worse(weather, rule),
        protected_risk=threat,
        basis=basis,
    )


class ProjectionOut(BaseModel):
    project_id: uuid.UUID
    project_name: str
    as_of: date
    planned_pct: float | None
    earned_pct: float | None
    spi: float | None
    forecast_end: date | None
    planned_end: date | None
    slip_days: int | None
    cpi: float | None
    estimate_at_completion: float | None
    budget_planned: float | None
    hypotheses: list[str]
    verdict: str
    scope: str
    tasks_counted: int
    cost_basis: str | None
    #: Fin au plan validé (dernière référence d'Arbitrage) : la carte mesure son écart à cette
    #: date ; la projection la redit pour que les deux lectures se recoupent (rejeu du 18/11)
    baseline_end: date | None = None


def _baseline_end(ctx: Context, project: Project) -> date | None:
    from app.arbitrage.arbitrage import latest_baseline

    baseline = latest_baseline(ctx.session, ctx.tenant.id)
    ref = ((baseline.content or {}).get("projects", {}) if baseline else {}).get(str(project.id))
    return date.fromisoformat(ref["end"]) if ref and ref.get("end") else None


def visible_works(ctx: Context, project: Project, access: Access) -> tuple[list[Work], bool]:
    """Tâches que la personne voit (un prestataire : les siennes) et si le périmètre est partiel.

    Même filtre que le planning (`plan_out`) : on ne lit jamais une tâche qui lui est interdite.
    """
    from app.planning.plan import shared_with

    shown = shared_with(ctx, project, access)
    works = [
        Work(t.start_date, t.end_date, t.progress or 0)
        for t in sorted(project.tasks, key=lambda t: (t.sort_order, t.start_date))
        if t.kind == TaskKind.task and (shown is None or t.id in shown)
    ]
    return works, shown is not None


def projection_of(ctx: Context, project: Project, access: Access) -> ProjectionOut:
    # Tâches visibles seulement (un prestataire ne projette que les siennes)
    works, partial = visible_works(ctx, project, access)
    amounts = access.can_see_amounts and not partial
    # Périmètre partiel : bornes des tâches visibles, jamais les dates d'un travail non visible
    start = min((w.start for w in works), default=None) if partial else project.start_date
    end = max((w.end for w in works), default=None) if partial else project.end_date
    p = forecast(
        works,
        ctx.today,
        project_start=start,
        project_end=end,
        project_progress=project.progress or 0,
        budget_planned=float(project.budget_planned or 0) if amounts else None,
        budget_committed=(float(project.budget_spent or 0) or float(project.budget_committed or 0))
        if amounts
        else None,
        actual_is_spent=bool(float(project.budget_spent or 0)),
        engaged=float(project.budget_committed or 0) if amounts else None,
        scope="visible" if partial else "project",
    )
    return ProjectionOut(
        project_id=project.id,
        project_name=project.name,
        **asdict(p),
        baseline_end=None if partial else _baseline_end(ctx, project),
    )


@router.get("/projects/{project_id}/projection", response_model=ProjectionOut)
def read_projection(project_id: uuid.UUID, ctx: Ctx) -> ProjectionOut:
    p, access = project_for(ctx, project_id, "read")
    out = projection_of(ctx, p, access)
    # Verdict composé par le serveur, dans la langue de la personne (rc.21)
    lang = lang_of(ctx.user)
    out.verdict = translate(out.verdict, lang)
    out.hypotheses = [translate(h, lang) for h in out.hypotheses]
    return out
