"""Tableau de bord du portefeuille sur une page PDF (P13, 0.3.0).

La feuille de la réunion : les chiffres du portefeuille (`portfolio_summary`) et les projets en
cours qui demandent attention en premier (grosse mer, houle, date protégée menacée, écart au plan
validé), tant qu'ils tiennent sur la page ; le nombre des autres est dit en bas. Tout vient des
fonctions de l'écran, avec les droits de la personne : projets invisibles absents, confidentiels
comptés sans leur nom, montants seulement s'ils sont vus.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response

from app.core.auth import Ctx
from app.core.i18n import lang_of
from app.core.pdf import PDF_TYPE, Cell, Pdf, response_headers, say
from app.models import Weather
from app.portfolio.api import portfolio_summary
from app.portfolio.indicators import project_rows
from app.portfolio.portfolio_count import IN_PROGRESS

router = APIRouter(prefix="/api", tags=["portefeuille"])

#: Lignes lues au plus ; le tableau s'arrête de toute façon au bas de la page
ROWS = 40
SEVERITY = {"rough": 0, "swell": 1}


def day(value) -> str:
    return value.strftime("%d/%m/%Y") if value else ""


def amount(value: float | None) -> str:
    return "" if value is None else f"{value:,.0f} €".replace(",", " ")


def attention(row: dict) -> tuple:
    """Ordre de lecture : mer d'abord, puis date protégée, puis retard sur le plan validé."""
    return (
        SEVERITY.get(row["weather"] or "", 2),
        not row["protected_risk"],
        -(row["delta_weeks"] or 0),
        row["name"].lower(),
    )


def dashboard_pdf(ctx, org_unit_id: uuid.UUID | None = None) -> bytes:
    lang = lang_of(ctx.user)

    def s(text: str, **values) -> str:
        return say(lang, text, **values)

    summary = portfolio_summary(ctx, org_unit_id=org_unit_id)
    rows = project_rows(ctx)
    parents = {r["parent_id"] for r in rows if r["parent_id"]}
    shown = [
        r
        for r in rows
        if not r["masked"]
        and r["id"] not in parents
        and not r["archived"]
        and r["status"] in IN_PROGRESS
        and (org_unit_id is None or r["org_unit_id"] == org_unit_id)
    ]
    shown.sort(key=attention)
    pdf = Pdf(s("Tableau de bord du portefeuille"), landscape=True, lang=lang)
    pdf.heading(s("Tableau de bord du portefeuille"), 0)
    pdf.note(f"{ctx.tenant.name} · {s('édité le {d}', d=day(ctx.today))}")
    w = summary.weather
    figures = [
        (s("Projets en cours"), str(summary.projects)),
        (
            s("Météo"),
            f"{w.get(Weather.calm, 0)} {s('Calme').lower()} · {w.get(Weather.swell, 0)} "
            f"{s('Houle').lower()} · {w.get(Weather.rough, 0)} {s('Grosse mer').lower()}",
        ),
        (s("Avancement pondéré"), f"{summary.progress_weighted} %"),
        (s("Dates protégées menacées"), str(summary.protected_milestones_at_risk)),
        (s("Budget prévu"), amount(summary.budget_planned)),
        (s("Engagé"), amount(summary.budget_committed)),
    ]
    if summary.masked or summary.hidden:
        figures.append(
            (
                s("Total partiel"),
                s("{n} projet(s) non lus ou confidentiels", n=summary.masked + summary.hidden),
            )
        )
    pdf.facts(figures)
    table = [
        [
            r.get("code") or "",
            Cell(r["name"], bold=True),
            Cell(
                s(
                    {"calm": "Calme", "swell": "Houle", "rough": "Grosse mer"}.get(
                        r["weather"] or "", ""
                    )
                ),
                sea=r["weather"],
            ),
            f"{r['progress']} %",
            day(r["end_date"]),
            "" if r["delta_weeks"] is None else f"{r['delta_weeks']:+d}",
            s("oui") if r["protected_risk"] else "",
            amount(r["budget_planned"]),
            amount(r["budget_committed"]),
        ]
        for r in shown[:ROWS]
    ]
    headers = [
        s("Code"),
        s("Projet"),
        s("Météo"),
        s("Avancement"),
        s("Fin prévue"),
        s("Écart (sem.)"),
        s("Date protégée menacée"),
        s("Budget prévu"),
        s("Engagé"),
    ]
    widths = [0.9, 4.1, 1.5, 1.2, 1.4, 1.1, 1.6, 1.6, 1.6]
    drawn = pdf.table(headers, table, widths, size=8, one_page=30)
    if len(shown) > drawn:
        pdf.note(
            s(
                "Et {n} autre(s) projet(s) en cours, à lire dans l'application.",
                n=len(shown) - drawn,
            )
        )
    return pdf.output()


@router.get("/portfolio/dashboard.pdf")
def dashboard(ctx: Ctx, org_unit_id: uuid.UUID | None = None) -> Response:
    from app.core.exports import trace

    ctx.require_member()
    content = dashboard_pdf(ctx, org_unit_id)
    trace(ctx, "portfolio-pdf")
    stem = "portfolio-dashboard" if lang_of(ctx.user) == "en" else "tableau-de-bord"
    return Response(
        content, media_type=PDF_TYPE, headers=response_headers(f"{stem}-{ctx.today.isoformat()}")
    )
