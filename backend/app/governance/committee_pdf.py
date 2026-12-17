"""Dossier de comité en PDF fait par le serveur (N32, 0.3.0).

Même contenu que le classeur Excel (`committee.dossier_workbook`) et que l'écran : le dossier se
calcule avec les droits de qui le lit (projet non visible, confidentiel compté sans son nom,
montants retirés selon le rôle). A4 paysage, une ligne par projet, en-tête répété à chaque page.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response

from app.core.auth import Ctx
from app.core.i18n import lang_of
from app.core.pdf import PDF_TYPE, Cell, Pdf, response_headers, say
from app.core.richtext import plain
from app.governance.committee import (
    REASON,
    STATUS,
    WEATHER,
    CommitteeOut,
    _get,
    _require_read,
    committee_out,
)
from app.governance.pending import pending_text

router = APIRouter(prefix="/api/committees", tags=["comités"])


def day(value) -> str:
    return value.strftime("%d/%m/%Y") if value else ""


def amount(value: float | None) -> str:
    return "" if value is None else f"{value:,.0f} €".replace(",", " ")


def committee_pdf(out: CommitteeOut, organisation: str, today, lang: str | None) -> bytes:
    def s(text: str, **values) -> str:
        return say(lang, text, **values)

    pdf = Pdf(f"{s('Dossier de comité')} · {out.title}", landscape=True, lang=lang)
    pdf.heading(out.title, 0)
    place = f" · {out.location}" if out.location else ""
    pdf.note(
        f"{s('Comité du {d}', d=day(out.held_on))}{place} · {organisation} · "
        f"{s('{n} projets', n=len(out.lines))} · {s('édité le {d}', d=day(today))}"
    )
    if out.frozen_on:
        pdf.note(
            s("Dossier figé le {d} : tel qu’à la séance, vu avec vos droits.", d=day(out.frozen_on))
        )
    rows = []
    for line in out.lines:
        pending = " · ".join(
            f"{pending_text(p)} ({day(p.due_date)}, {p.recipient})" for p in line.pending
        )
        gap = "" if line.delta_weeks is None else f"{line.delta_weeks:+d}"
        rows.append(
            [
                # Code lisible devant le nom (0.8.4), aucun pour un projet masqué
                Cell(f"{line.code} {line.name}" if line.code else line.name, bold=not line.masked),
                line.org_unit or "",
                Cell(s(WEATHER.get(line.weather or "", "")), sea=line.weather),
                s(STATUS.get(line.status or "", line.status or "")),
                "" if line.progress is None else f"{line.progress} %",
                day(line.end_date)
                + (f" ({s('au rythme')} {day(line.forecast_end)})" if line.forecast_end else ""),
                gap,
                amount(line.budget_planned),
                amount(line.budget_committed),
                ", ".join(s(REASON.get(r, r)) for r in line.reasons),
                pending,
            ]
        )
    headers = [
        s("Projet"),
        s("Direction"),
        s("Météo"),
        s("État"),
        s("Avancement"),
        s("Fin prévue"),
        s("Écart (sem.)"),
        s("Budget prévu"),
        s("Engagé"),
        s("Pourquoi inscrit"),
        s("Décisions attendues"),
    ]
    pdf.table(headers, rows, [3.2, 1.8, 1.3, 1.2, 1, 1.6, 0.9, 1.4, 1.4, 2, 3.4], size=7.5)
    if out.totals.budget_planned is not None:
        label = s("Total (partiel)") if out.totals.partial else s("Total")
        pdf.facts(
            [
                (f"{label} · {s('Budget prévu')}", amount(out.totals.budget_planned)),
                (s("Engagé"), amount(out.totals.budget_committed)),
            ]
        )
    if out.decisions:
        pdf.heading(s("Décisions prises"), 1)
        pdf.table(
            [s("Code"), s("Projet"), s("Décision")],
            [[d.code or "", d.project, plain(d.text)] for d in out.decisions],
            [0.4, 1, 3],
        )
    if out.notes:
        pdf.heading(s("Compte rendu"), 1)
        pdf.paragraph(plain(out.notes))
    return pdf.output()


@router.get("/{committee_id}/dossier.pdf")
def dossier_pdf(committee_id: uuid.UUID, ctx: Ctx) -> Response:
    from app.arbitrage.workbooks import slug
    from app.core.exports import trace

    _require_read(ctx)
    out = committee_out(ctx, _get(ctx, committee_id))
    content = committee_pdf(out, ctx.tenant.name, ctx.today, lang_of(ctx.user))
    trace(ctx, "committee-pdf")
    name = f"comite-{slug(out.title) or 'portefeuille'}-{out.held_on.isoformat()}"
    return Response(content, media_type=PDF_TYPE, headers=response_headers(name))
