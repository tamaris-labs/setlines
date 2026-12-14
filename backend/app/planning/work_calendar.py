"""Calendrier ouvré de l'organisation (0.3.1, P15) : réglage et lecture.

Un seul calendrier par organisation : fériés de métropole, Alsace-Moselle en option (Vendredi saint
et 26 décembre), et jours non travaillés réglables (pont, fermeture). Pas de calendrier par
personne (décision du 24/11, il attend la charge de la 0.4). Les calculs sont dans
`app/core/holidays.py` (`WorkCalendar`) ; ici, seulement la route.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.auth import Ctx
from app.core.described import one_of
from app.core.holidays import ALSACE_MOSELLE, METROPOLE, REGIONS, holidays_of, work_calendar

router = APIRouter(tags=["planning"])

MAX_DAYS_OFF = 120


class WorkCalendarOut(BaseModel):
    region: Annotated[str, one_of(*REGIONS)]
    #: Jours non travaillés réglés par l'organisation, en plus des fériés
    days_off: list[date]
    #: Fériés de l'année en cours et de la suivante, pour que l'écran les grise sans les recalculer
    holidays: list[date]


class WorkCalendarIn(BaseModel):
    region: str = Field(default=METROPOLE, pattern="^(metropole|alsace-moselle)$")
    days_off: list[date] = Field(default_factory=list, max_length=MAX_DAYS_OFF)


def _out(ctx: Ctx) -> WorkCalendarOut:
    calendar = work_calendar(ctx.tenant)
    year = ctx.today.year
    shown = sorted(
        day for y in (year - 1, year, year + 1, year + 2) for day in holidays_of(y, calendar.region)
    )
    return WorkCalendarOut(
        region=calendar.region, days_off=sorted(calendar.days_off), holidays=shown
    )


@router.get("/work-calendar", response_model=WorkCalendarOut)
def read_work_calendar(ctx: Ctx) -> WorkCalendarOut:
    """Le calendrier ouvré : lu par le Gantt, qui compte ses durées en jours ouvrés."""
    return _out(ctx)


@router.put("/admin/work-calendar", response_model=WorkCalendarOut)
def write_work_calendar(body: WorkCalendarIn, ctx: Ctx) -> WorkCalendarOut:
    """Régler le calendrier : administration seulement. Les tâches déjà posées ne bougent pas ;
    le nouveau calendrier joue aux prochains déplacements et créations."""
    ctx.require_admin()
    days = sorted(set(body.days_off))
    if days and (days[0].year < 2000 or days[-1].year > 2100):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Date hors de la plage permise")
    before = {
        "region": work_calendar(ctx.tenant).region,
        "days_off": [d.isoformat() for d in sorted(work_calendar(ctx.tenant).days_off)],
    }
    ctx.tenant.work_region = ALSACE_MOSELLE if body.region == ALSACE_MOSELLE else METROPOLE
    ctx.tenant.work_days_off = [d.isoformat() for d in days]
    after = {"region": ctx.tenant.work_region, "days_off": ctx.tenant.work_days_off}
    if before != after:
        place = "Alsace-Moselle" if ctx.tenant.work_region == ALSACE_MOSELLE else "métropole"
        ctx.log(
            "settings",
            f"Calendrier ouvré : jours fériés de {place}, {len(days)} jour(s) non travaillé(s)",
            before=before,
            after=after,
        )
    ctx.session.flush()
    return _out(ctx)
