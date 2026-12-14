"""Règle d'un programme (0.5.0, lot 5 ; décision 1 du 27/11), la même partout : liste des
projets, Panorama, comité, onglet Budget du programme, assistant.

- Montants : **tout le programme**, sous-projets terminés compris (l'argent a été dépensé) ; un
  sous-projet en préparation n'entre pas dans le cumul d'un programme lancé (audit 0.1.10).
- Avancement : **pondéré par la charge** (jours/homme) sur tous les sous-projets, un sous-projet
  terminé comptant pour 100 % ; si un sous-projet n'a pas de charge connue (il ne
  pèserait rien), pondéré par le budget ; à défaut, moyenne.
- La règle est dite à l'écran (`RULE`).
"""

from __future__ import annotations

import math

RULE = (
    "Tout le programme, sous-projets terminés compris, brouillons exclus ; "
    "avancement pondéré par la charge."
)

DONE = "done"


def half_up(value: float) -> int:
    """Arrondi au demi supérieur, comme `Math.round` de l'interface (62,5 donne 63)."""
    return math.floor(value + 0.5)


def progress_of(leaves: list[dict], fallback: int | None = None) -> int | None:
    """Avancement d'un programme à partir de ses sous-projets (dictionnaires : `status`,
    `progress`, `effort_total`, `budget_planned`)."""

    def done(x: dict) -> int | None:
        status = getattr(x["status"], "value", x["status"])
        return 100 if status == DONE else x["progress"]

    known: list[tuple[dict, int]] = [(x, p) for x in leaves if (p := done(x)) is not None]
    if not known:
        return fallback
    effort = sum(float(x.get("effort_total") or 0) for x, _ in known)
    if all(float(x.get("effort_total") or 0) > 0 for x, _ in known):
        return half_up(sum(float(x.get("effort_total") or 0) * p for x, p in known) / effort)
    budget = sum(float(x["budget_planned"] or 0) for x, _ in known)
    if budget > 0:
        return half_up(sum(float(x["budget_planned"] or 0) * p for x, p in known) / budget)
    return half_up(sum(p for _, p in known) / len(known))


#: Clé du calcul partagé dans le cache du contexte (vidé par `Context.reset`)
_SHARED = "programmes:shared"


def shared_figures(ctx) -> dict:
    """Météo et avancement de chaque programme, **les mêmes pour tous ceux qui le lisent**
    (décision « A » du 09/12, 1.0.0) : calculés sur tous ses sous-projets, lisibles ou non, par la
    règle de la liste (`committee.consolidated`), budgets réels comme poids.

    Seuls l'avancement et la météo du programme en sortent, jamais le nom ni un chiffre d'un
    sous-projet : la personne lit le programme, c'est son état d'ensemble qu'elle voit. Calculé
    une fois par requête."""
    if _SHARED in ctx._cache:
        return ctx._cache[_SHARED]
    from sqlalchemy import select
    from sqlalchemy.orm import lazyload

    from app.governance.committee import consolidated
    from app.portfolio.indicators import _efforts, _profiles
    from app.portfolio.load import load_facts
    from app.projects.models import Project

    session, tenant_id = ctx.session, ctx.tenant.id
    projects = list(
        session.scalars(
            select(Project)
            .where(Project.tenant_id == tenant_id)
            .options(
                lazyload(Project.tasks),
                lazyload(Project.dependencies),
                lazyload(Project.children),
                lazyload(Project.themes),
                lazyload(Project.risks),
            )
        )
    )
    parents = {p.parent_id for p in projects if p.parent_id is not None}
    out: dict = {}
    if parents:
        profiles = _profiles(session, tenant_id)
        facts = load_facts(session, tenant_id)
        rows = [
            {
                "id": p.id,
                "parent_id": p.parent_id,
                "kind": p.kind,
                "status": p.status,
                "progress": p.progress,
                "weather": None if p.weather is None else p.weather.value,
                "budget_planned": float(p.budget_planned or 0),
                "budget_committed": 0.0,
                "budget_spent": 0.0,
                # La charge ne pèse que sur les feuilles : inutile de la calculer ailleurs
                "effort_total": 0.0
                if p.id in parents
                else round(_efforts(session, p, ctx.today, profiles, facts)[0], 1),
                "delta_weeks": None,
                "risk_max": None,
                "protected_risk": False,
            }
            for p in projects
        ]
        every = consolidated(rows)
        out = {
            pid: {"progress": every[pid]["progress"], "weather": every[pid]["weather"]}
            for pid in parents
            if pid in every
        }
    ctx._cache[_SHARED] = out
    return out


def hidden_names(ctx, project) -> list[str]:
    """Noms des sous-projets de `project` (à toute profondeur) que la personne ne lit pas en
    entier, caché ou confidentiel ; les plus longs d'abord, pour les taire dans un texte."""
    out: list[str] = []
    for child in project.children:
        a = ctx.access(child.id)
        if not a.can_read or a.masked:
            out.append(child.name)
        out.extend(hidden_names(ctx, child))
    return sorted(set(out), key=len, reverse=True)


def reads_whole(ctx, project) -> bool:
    """Vrai si la personne lit en entier tous les sous-projets de `project` (aucun caché ni
    confidentiel) : sinon, un commentaire de météo du programme, texte libre qui peut nommer un
    sous-projet ou citer ses chiffres, ne lui est pas montré (décision « A » du 09/12)."""
    return not hidden_names(ctx, project)


def without_names(text: str, names: list[str]) -> str:
    """`text` où chaque nom de `names` devient « un sous-projet » (journal d'un programme lu en
    partie, décision « A » du 09/12)."""
    for name in names:
        if name:
            text = text.replace(name, "un sous-projet")
    return text


def weather_history(ctx, project, history) -> list:
    """Historique de la météo ; le commentaire d'un programme, texte libre qui peut nommer un
    sous-projet ou citer ses chiffres, est tu à qui ne lit pas tous ses sous-projets (décision
    « A » du 09/12, 1.0.0) ; la météo et sa date restent."""
    from app.projects.schemas import WeatherReportOut

    whole = reads_whole(ctx, project)
    return [
        WeatherReportOut.model_validate(w).model_copy(update={} if whole else {"comment": None})
        for w in history
    ]


def activity_summary(row, hidden: list[str]) -> str:
    """Ligne du journal d'un projet pour qui ne lit pas tous les sous-projets du programme
    (`hidden`, décision « A » du 09/12, 1.0.0) : sans le nom de ceux qu'il ne lit pas, et une
    météo sans son commentaire, entre parenthèses en fin de ligne (`set_weather`)."""
    text = row.summary
    if hidden and row.action == "weather" and " (" in text:
        text = text.split(" (", 1)[0]
    return without_names(text, hidden)
