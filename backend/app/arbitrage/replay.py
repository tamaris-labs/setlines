"""Décision rejouable (ambition de design, étape 4 ; périmètre décidé le 29 octobre : les
arbitrages de Peak et de l'atelier).

Chaque validation fige ce qui était connu (`Baseline.content` : dates de chaque projet, conflits,
hypothèses, options comparées, justification). Rejouer, c'est relire cet instantané face au
calcul d'aujourd'hui, sans rien réécrire. Les dates et les chiffres viennent de l'instantané ;
les noms des projets, des droits du jour : un projet devenu invisible reste « non visible »,
sans date. Réservé à qui peut arbitrer, comme Peak.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.arbitrage.arbitrage import (
    _require_simulate,
    adjusted_months,
    hypotheses,
    simulate,
    to_dates,
)
from app.core.auth import Context, Ctx
from app.core.described import one_of
from app.core.i18n import day_text, lang_of, t, translate
from app.models import Baseline, Project

router = APIRouter(prefix="/api/peak", tags=["arbitrage"])

HIDDEN = "Projet non visible"


class DecisionItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    author: str | None
    reason: str | None
    name: str | None
    #: L'instantané porte le contexte complet (décisions prises depuis l'étape 4)
    replayable: bool


class ReplayRow(BaseModel):
    id: uuid.UUID | None
    #: Code du projet (1.2.1), seulement s'il est lu
    code: str | None = None
    name: str
    then_end: date | None
    now_end: date | None
    then_state: str | None
    now_state: str | None
    gap_weeks: int | None
    verdict: Annotated[
        str,
        one_of(
            "held", "slipped", "ahead", "stopped", "suspended", "done", "new", "hidden", "unknown"
        ),
    ]


class ReplayOut(BaseModel):
    decision: DecisionItem
    sentence: str
    then: dict
    now: dict
    rows: list[ReplayRow]
    changes: list[dict]


def _item(b: Baseline) -> DecisionItem:
    content = b.content or {}
    return DecisionItem(
        id=b.id,
        created_at=b.created_at,
        author=b.author,
        reason=b.reason,
        name=(content.get("decision") or {}).get("name"),
        replayable="context" in content,
    )


@router.get("/decisions", response_model=list[DecisionItem])
def list_decisions(ctx: Ctx) -> list[DecisionItem]:
    """Arbitrages validés, du plus récent au plus ancien."""
    _require_simulate(ctx)
    rows = ctx.session.scalars(
        select(Baseline)
        .where(Baseline.tenant_id == ctx.tenant.id)
        .order_by(Baseline.created_at.desc())
    )
    return [_item(b) for b in rows]


def verdict(
    then_state, now_state, then_end: date | None, now_end: date | None
) -> tuple[str, int | None]:
    """Ce qu'est devenu un projet depuis la décision, et l'écart en semaines."""
    if now_state in ("stopped", "suspended", "done") and then_state != now_state:
        return now_state, None
    if then_end and now_end:
        weeks = round((now_end - then_end).days / 7)
        if weeks > 0:
            return "slipped", weeks
        if weeks < 0:
            return "ahead", weeks
        return "held", 0
    return "unknown", None


def new_projects_text(names: list[str], lang: str = "fr") -> str:
    """Projets apparus depuis la décision : le compte et les noms concordent (0.2.1, C6), au-delà
    de quatre noms « et n autre(s) »."""
    shown = ", ".join(names[:4]) + (
        t(lang, " et {n} autre(s)", n=len(names) - 4) if len(names) > 4 else ""
    )
    return t(lang, "{n} projet(s) depuis : {names}.", n=len(names), names=shown)


def sentence(
    rows: list[ReplayRow], then_conflicts: int, now_conflicts: int, lang: str = "fr"
) -> str:
    """La phrase d'écart, par gabarit (comme l'atelier : rien d'inventé), dans la langue de la
    personne (0.2.1, contre-vérification)."""
    known = [r for r in rows if r.verdict not in ("hidden", "new", "unknown")]
    if not known:
        return t(lang, "Aucun projet visible pour vous n'était planifié ce jour-là.")
    held = [r for r in known if r.verdict in ("held", "ahead")]
    slipped = sorted(
        (r for r in known if r.verdict == "slipped"), key=lambda r: -(r.gap_weeks or 0)
    )
    parts = [
        t(
            lang,
            "Sur les {n} projets planifiés ce jour-là, {held} tiennent la date prévue"
            if len(held) > 1
            else "Sur les {n} projets planifiés ce jour-là, {held} tient la date prévue",
            n=len(known),
            held=len(held),
        )
    ]
    if slipped:
        worst = slipped[0]
        more = t(lang, " (et {n} autre(s))", n=len(slipped) - 1) if len(slipped) > 1 else ""
        parts.append(
            t(
                lang,
                "« {name} » a glissé de {weeks} semaine(s){more}",
                name=worst.name,
                weeks=worst.gap_weeks,
                more=more,
            )
        )
    stopped = [r for r in known if r.verdict in ("stopped", "suspended")]
    if stopped:
        n = len(stopped)
        parts.append(
            t(
                lang,
                "{n} projets arrêtés ou suspendus depuis"
                if n > 1
                else "{n} projet arrêté ou suspendu depuis",
                n=n,
            )
        )
    text = " ; ".join(parts) + "."
    if then_conflicts != now_conflicts:
        text += t(
            lang,
            " Conflits sur dates protégées : {then} → {now}.",
            then=then_conflicts,
            now=now_conflicts,
        )
    else:
        text += t(lang, " Conflits sur dates protégées inchangés ({n}).", n=now_conflicts)
    return text


@router.get("/decisions/{decision_id}", response_model=ReplayOut)
def replay(decision_id: uuid.UUID, ctx: Ctx) -> ReplayOut:
    """Ce qui était connu le jour de la décision, face au calcul d'aujourd'hui."""
    _require_simulate(ctx)
    b = ctx.session.get(Baseline, decision_id)
    if b is None or b.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Décision introuvable")
    return build_replay(ctx, b)


def build_replay(ctx: Context, b: Baseline) -> ReplayOut:
    session = ctx.session
    content = b.content or {}
    then_projects: dict = content.get("projects") or {}
    context = content.get("context") or {}
    result, _, leaves_, teams, base = simulate(session, ctx.tenant.id, ctx.today, None)
    now = {str(leaf.project.id): leaf for leaf in leaves_}

    codes: dict[uuid.UUID, str | None] = {}

    def label(pid: str) -> tuple[uuid.UUID | None, str, bool]:
        try:
            key = uuid.UUID(pid)
        except ValueError:
            return None, HIDDEN, False
        project = session.get(Project, key)
        if project is None:
            return None, "Projet supprimé", False
        if not ctx.access(key).can_read:
            return None, HIDDEN, False
        codes[key] = project.code
        return key, project.name, True

    rows: list[ReplayRow] = []
    for pid, then in then_projects.items():
        key, name, visible = label(pid)
        if not visible:
            rows.append(
                ReplayRow(
                    id=None,
                    name=name,
                    then_end=None,
                    now_end=None,
                    then_state=None,
                    now_state=None,
                    gap_weeks=None,
                    verdict="hidden",
                )
            )
            continue
        leaf = now.get(pid)
        now_end = now_state = None
        if leaf is not None:
            _, now_end = to_dates(leaf, result, base)
            now_state = result.placements[leaf.item.id].state
        else:
            project = session.get(Project, key)
            now_state = project.status.value if project else None
        then_end = date.fromisoformat(then["end"]) if then.get("end") else None
        v, weeks = verdict(then.get("state"), now_state, then_end, now_end)
        rows.append(
            ReplayRow(
                id=key,
                code=codes.get(key) if key else None,
                name=name,
                then_end=then_end,
                now_end=now_end,
                then_state=then.get("state"),
                now_state=now_state,
                gap_weeks=weeks,
                verdict=v,
            )
        )
    # Projets apparus depuis la décision
    for pid in now.keys() - then_projects.keys():
        key, name, visible = label(pid)
        if visible:
            rows.append(
                ReplayRow(
                    id=key,
                    code=codes.get(key) if key else None,
                    name=name,
                    then_end=None,
                    now_end=to_dates(now[pid], result, base)[1],
                    then_state=None,
                    now_state=result.placements[now[pid].item.id].state,
                    gap_weeks=None,
                    verdict="new",
                )
            )
    order = {"slipped": 0, "stopped": 1, "suspended": 2, "ahead": 3, "held": 4, "done": 5}
    rows.sort(key=lambda r: (order.get(r.verdict, 9), -(r.gap_weeks or 0), r.name))

    hidden_now = sum(1 for leaf in leaves_ if not ctx.access(leaf.project.id).can_read)
    now_hyp, now_cov = hypotheses(
        leaves_, teams, adjusted_months(session, ctx.tenant.id, base), hidden_now
    )
    then_conflicts = len(context.get("conflicts") or [])
    now_conflicts = len(result.conflicts)

    # Hypothèses enregistrées le jour de la décision, dans la langue de qui la relit : la
    # comparaison avec celles du jour se fait alors dans la même langue (0.2.1)
    lang = lang_of(ctx.user)
    then_hyp = [
        {**h, "text": translate(h.get("text"), lang)} for h in context.get("hypotheses") or []
    ]
    then_texts = {h["text"] for h in then_hyp}
    changes: list[dict] = [
        {"tag": t(lang, "Calcul changé"), "text": h["text"]}
        for h in now_hyp
        if h["key"] != "hidden" and then_texts and h["text"] not in then_texts
    ]
    later = session.scalars(
        select(Baseline).where(
            Baseline.tenant_id == ctx.tenant.id, Baseline.created_at > b.created_at
        )
    ).all()
    if later:
        changes.append(
            {
                "tag": t(lang, "Décision"),
                "text": t(
                    lang,
                    "{n} arbitrage(s) validé(s) depuis, le dernier le {day}.",
                    n=len(later),
                    day=day_text(max(x.created_at for x in later).date(), lang),
                ),
            }
        )
    new = [r.name for r in rows if r.verdict == "new"]
    if new:
        changes.append({"tag": t(lang, "Projet ajouté"), "text": new_projects_text(new, lang)})
    for r in rows:
        if r.verdict in ("stopped", "suspended", "done"):
            word = {"stopped": "arrêté", "suspended": "suspendu", "done": "terminé"}[r.verdict]
            changes.append(
                {
                    "tag": t(lang, "Projet"),
                    "text": t(lang, "« {name} » " + word + " depuis la décision.", name=r.name),
                }
            )

    decision = content.get("decision") or {}
    return ReplayOut(
        decision=_item(b),
        sentence=sentence(rows, then_conflicts, now_conflicts, lang),
        then={
            "date": b.created_at.isoformat(),
            "conflicts": then_conflicts,
            "unplannable": context.get("unplannable"),
            "hypotheses": then_hyp,
            "coverage": context.get("coverage"),
            "options": decision.get("options") or [],
            "boost_days": sum(
                (x.get("months") or 0) * (x.get("days_per_month") or 0)
                for x in (decision.get("scenario") or {}).get("boosts") or []
            ),
            "complete": "context" in content,
        },
        now={
            "date": ctx.today.isoformat(),
            "conflicts": now_conflicts,
            "unplannable": sum(1 for p in result.placements.values() if p.state == "unplannable"),
            "hypotheses": now_hyp,
            "coverage": now_cov,
        },
        rows=rows,
        changes=changes,
    )
