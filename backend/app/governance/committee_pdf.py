"""Dossier de comité en PDF fait par le serveur (N32, 0.3.0), et en classeur Excel.

Même contenu dans le classeur (`dossier_workbook`, ici depuis la 1.2.1) et à l'écran : le dossier se
calcule avec les droits de qui le lit (projet non visible, confidentiel compté sans son nom,
montants retirés selon le rôle). A4 paysage, une ligne par projet, en-tête répété à chaque page.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Response
from openpyxl import Workbook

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


def dossier_workbook(out: CommitteeOut, today: date) -> Workbook:
    from app.arbitrage.workbooks import (
        DATE,
        EUROS,
        HEADER_ROW,
        PERCENT,
        _filter,
        _formats,
        _table,
        _title,
    )

    book = Workbook()
    sheet = book.active
    sheet.title = "Dossier"
    place = f" · {out.location}" if out.location else ""
    _title(
        sheet,
        out.title,
        f"Comité du {out.held_on.strftime('%d/%m/%Y')}{place} · {len(out.lines)} projets · "
        f"édité le {today.strftime('%d/%m/%Y')}",
    )
    headers = [
        "Code",
        "Projet",
        "Direction",
        "État",
        "Météo",
        "Avancement",
        "Début",
        "Fin prévue",
        "Écart au plan validé (sem., + = retard)",
        "Recul depuis le lancement (sem.)",
        "Date protégée menacée",
        "Budget prévu",
        "Engagé",
        "Facturé",
        "Demandé au comité (décisions attendues)",
        "Pourquoi inscrit",
        "Fin au rythme constaté",
        "Pire risque ouvert",
    ]
    _table(sheet, headers, [9, 34, 22, 14, 12, 11, 12, 12, 11, 13, 12, 14, 14, 14, 60, 34, 14, 40])
    # Imprimable tel quel : A4 paysage, une page de large, en-tête répété (audit pilote, M3)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = f"{HEADER_ROW}:{HEADER_ROW}"
    row = HEADER_ROW + 1
    for line in out.lines:
        values = [
            line.code,
            line.name,
            line.org_unit,
            STATUS.get(line.status or "", line.status),
            WEATHER.get(line.weather or "", line.weather),
            None if line.progress is None else line.progress / 100,
            line.start_date,
            line.end_date,
            line.delta_weeks,
            line.slip_weeks,
            "oui" if line.protected_risk else None,
            line.budget_planned,
            line.budget_committed,
            line.budget_spent,
            " · ".join(
                f"{pending_text(p)} ({'échue le' if p.due_date < today else 'le'} "
                f"{p.due_date.strftime('%d/%m')}, décision de {p.recipient})"
                for p in line.pending
            )
            or None,
            ", ".join(REASON.get(r, r) for r in line.reasons) or None,
            line.forecast_end,
            line.worst_risk,
        ]
        for col, value in enumerate(values, start=1):
            sheet.cell(row, col, value)
        money = {12: EUROS, 13: EUROS, 14: EUROS}
        _formats(sheet, row, {6: PERCENT, 7: DATE, 8: DATE, **money, 17: DATE})
        row += 1
    # Filtre posé sur les seules lignes de projets : un tri ne mêle pas le total aux projets
    # (audit 0.1.18, contrôleur A10)
    _filter(sheet, len(headers))
    if out.totals.budget_planned is not None:
        label = "Total (partiel)" if out.totals.partial else "Total"
        sheet.cell(row, 2, label)  # sous « Projet » : la colonne 1 porte le code (0.8.4)
        sheet.cell(row, 12, out.totals.budget_planned)
        sheet.cell(row, 13, out.totals.budget_committed)
        sheet.cell(row, 14, out.totals.budget_spent)
        _formats(sheet, row, {12: EUROS, 13: EUROS, 14: EUROS})
    if out.notes:
        notes = book.create_sheet("Compte rendu")
        notes.column_dimensions["A"].width = 120
        for i, text in enumerate(plain(out.notes).splitlines() or [out.notes], start=1):
            notes.cell(i, 1, text)
    return book


@router.get("/{committee_id}/dossier.xlsx")
def dossier_xlsx(committee_id: uuid.UUID, ctx: Ctx) -> Response:
    from app.arbitrage.workbooks import slug, to_bytes
    from app.core.exports import _file, trace

    _require_read(ctx)
    out = committee_out(ctx, _get(ctx, committee_id))
    content = to_bytes(dossier_workbook(out, ctx.today))
    trace(ctx, "committee-xlsx")
    ctx.session.flush()
    return _file(content, f"comite-{slug(out.title) or 'portefeuille'}-{out.held_on.isoformat()}")
