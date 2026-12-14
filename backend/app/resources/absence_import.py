"""Import des absences (0.4.3, lot 5, Pro) : un fichier CSV ou un calendrier iCal du SIRH.

- Aperçu d'abord, rien n'est écrit ; l'import refait la même lecture et l'applique.
- Rapprochement des personnes par leur adresse ; une adresse inconnue est signalée, ignorée.
- Identifiant externe (colonne « identifiant » du CSV, UID de l'iCal ; à défaut, l'adresse et
  les dates) : réimporter le même fichier met à jour au lieu de doubler. Une absence saisie à la
  main n'est jamais modifiée : une absence importée qui la chevauche est écartée.
- **Jamais de motif importé** : une absence peut révéler la santé. Seules l'adresse, les dates et
  la demi-journée sont lues ; toute autre colonne (motif, type, commentaire) et le titre d'un
  événement iCal sont ignorés sans être gardés.

Réservé à l'administration (l'import touche les absences de toute l'organisation).
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import Context, Ctx
from app.core.described import one_of
from app.models import Absence, User
from app.resources.charge import _members

router = APIRouter(prefix="/api", tags=["équipes"])

MAX_ROWS = 5000
EMAIL = re.compile(r"[^@\s<>:;,]+@[^@\s<>:;,]+\.[^@\s<>:;,]+")


@dataclass
class Parsed:
    line: int
    email: str | None
    start: date | None
    end: date | None
    half_day: bool
    external_id: str | None
    error: str | None = None


def _date(value: str) -> date | None:
    value = value.strip()
    for pattern in (
        r"^(\d{4})-(\d{2})-(\d{2})",
        r"^(\d{2})/(\d{2})/(\d{4})$",
        r"^(\d{4})(\d{2})(\d{2})",
    ):
        m = re.match(pattern, value)
        if m:
            a, b, c = m.groups()
            try:
                return date(int(c), int(b), int(a)) if len(a) == 2 else date(int(a), int(b), int(c))
            except ValueError:
                return None
    return None


HEADERS = {
    "email": ("email", "e-mail", "courriel", "adresse", "mail"),
    "start": ("début", "debut", "date de début", "date de debut", "start", "du"),
    "end": ("fin", "date de fin", "end", "au"),
    "half": ("demi-journée", "demi-journee", "demi", "half_day", "half"),
    "id": ("identifiant", "id", "uid", "référence", "reference"),
}


def parse_csv(content: str) -> list[Parsed]:
    """Colonnes reconnues par leur en-tête ; les autres (dont tout motif) sont ignorées."""
    sample = content[:2000]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    rows = list(csv.reader(io.StringIO(content.lstrip("﻿")), delimiter=delimiter))
    if not rows:
        return []
    head = [h.strip().lower() for h in rows[0]]
    col = {
        key: next((i for i, h in enumerate(head) if h in names), None)
        for key, names in HEADERS.items()
    }
    if col["email"] is None or col["start"] is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "En-têtes attendus : courriel, début, fin (facultatifs : demi-journée, identifiant)",
        )
    out = []
    for n, row in enumerate(rows[1 : MAX_ROWS + 1], start=2):
        if not any(c.strip() for c in row):
            continue

        def cell(key: str, row=row) -> str:
            i = col[key]
            return row[i].strip() if i is not None and i < len(row) else ""

        start = _date(cell("start"))
        end = _date(cell("end")) if cell("end") else start
        out.append(
            Parsed(
                line=n,
                email=cell("email").lower() or None,
                start=start,
                end=end,
                half_day=cell("half").lower() in ("1", "oui", "o", "x", "yes", "true", "vrai"),
                external_id=cell("id") or None,
                error=None if start and end else "Date illisible",
            )
        )
    return out


def _unfold(content: str) -> list[str]:
    lines: list[str] = []
    for raw in content.replace("\r\n", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def parse_ical(content: str) -> list[Parsed]:
    """Événements VEVENT : début, fin (exclusive pour une date entière), UID, et l'adresse de
    la personne (ATTENDEE, sinon ORGANIZER). Le titre (SUMMARY) et la description sont ignorés."""
    out: list[Parsed] = []
    event: dict[str, str] | None = None
    n = 0
    for line in _unfold(content):
        n += 1
        if line.startswith("BEGIN:VEVENT"):
            event = {"line": str(n)}
            continue
        if line.startswith("END:VEVENT") and event is not None:
            raw_start, raw_end = event.get("DTSTART", ""), event.get("DTEND", "")
            start = _date(raw_start)
            end = _date(raw_end) if raw_end else start
            whole_day = bool(raw_end) and len(raw_end.strip()) == 8
            if start and end and whole_day and end > start:
                end -= timedelta(days=1)
            email = event.get("ATTENDEE") or event.get("ORGANIZER") or ""
            found = EMAIL.search(email)
            out.append(
                Parsed(
                    line=int(event["line"]),
                    email=found.group(0).lower() if found else None,
                    start=start,
                    end=end,
                    half_day=False,
                    external_id=event.get("UID") or None,
                    error=None if start and end else "Date illisible",
                )
            )
            event = None
            if len(out) >= MAX_ROWS:
                break
            continue
        if event is None or ":" not in line:
            continue
        name, value = line.split(":", 1)
        key = name.split(";", 1)[0].upper()
        if key in ("DTSTART", "DTEND", "UID") or (
            key in ("ATTENDEE", "ORGANIZER") and key not in event
        ):
            event[key] = value.strip()
    return out


class ImportIn(BaseModel):
    format: Literal["csv", "ical"]
    content: str = Field(min_length=1, max_length=2_000_000)


class ImportRow(BaseModel):
    line: int
    email: str | None = None
    name: str | None = None
    start: date | None = None
    end: date | None = None
    half_day: bool = False
    #: new (ajoutée), update (dates changées), same (déjà là), et les écartées : unknown
    #: (adresse inconnue), manual (chevauche une absence saisie à la main), invalid
    status: Annotated[str, one_of("new", "update", "same", "unknown", "manual", "invalid")]


class ImportOut(BaseModel):
    rows: list[ImportRow]
    added: int
    updated: int
    skipped: int
    applied: bool


def _external(source: str, p: Parsed) -> str:
    if p.external_id:
        return f"{source}:{p.external_id}"[:200]
    digest = hashlib.sha256(f"{p.email}|{p.start}|{p.end}|{p.half_day}".encode()).hexdigest()
    return f"{source}:{digest[:40]}"


def merge(
    session: Session,
    tenant_id: uuid.UUID,
    people: dict[str, User],
    parsed: list[Parsed],
    source: str,
    apply: bool,
) -> ImportOut:
    """Rapproche les lignes lues des absences déjà là ; les écrit si `apply`. Sans contexte de
    requête : l'import à l'écran et la lecture de nuit du flux (`absence_feed`) le partagent."""
    existing = list(session.scalars(select(Absence).where(Absence.tenant_id == tenant_id)))
    by_external = {a.external_id: a for a in existing if a.external_id}
    manual = [a for a in existing if not a.external_id]
    rows: list[ImportRow] = []
    added = updated = skipped = 0
    for p in parsed:
        user = people.get(p.email or "")
        row = ImportRow(
            line=p.line,
            email=p.email,
            name=user.name if user else None,
            start=p.start,
            end=p.end,
            half_day=p.half_day and p.start == p.end,
            status="new",
        )
        if p.error or p.start is None or p.end is None or p.end < p.start:
            row.status = "invalid"
        elif user is None:
            row.status = "unknown"
        elif any(
            a.user_id == user.id and a.start_date <= p.end and a.end_date >= p.start for a in manual
        ):
            row.status = "manual"
        else:
            key = _external(source, p)
            known = by_external.get(key)
            if known is not None and known.user_id == user.id:
                same = (known.start_date, known.end_date, known.half_day) == (
                    p.start,
                    p.end,
                    row.half_day,
                )
                row.status = "same" if same else "update"
                if apply and not same:
                    known.start_date, known.end_date, known.half_day = p.start, p.end, row.half_day
            else:
                if apply:
                    absence = Absence(
                        tenant_id=tenant_id,
                        user_id=user.id,
                        start_date=p.start,
                        end_date=p.end,
                        half_day=row.half_day,
                        external_id=key,
                        source=source,
                    )
                    session.add(absence)
                    by_external[key] = absence
        added += row.status == "new"
        updated += row.status == "update"
        skipped += row.status in ("unknown", "manual", "invalid")
        rows.append(row)
    if apply:
        session.flush()
    return ImportOut(rows=rows, added=added, updated=updated, skipped=skipped, applied=apply)


def people_of(ctx: Context) -> dict[str, User]:
    return {u.email.lower(): u for u, _ in _members(ctx).values()}


def _run(ctx: Context, body: ImportIn, apply: bool) -> ImportOut:
    ctx.require_admin()
    parsed = parse_csv(body.content) if body.format == "csv" else parse_ical(body.content)
    out = merge(ctx.session, ctx.tenant.id, people_of(ctx), parsed, body.format, apply)
    if apply:
        ctx.log(
            "absence",
            f"Absences importées ({body.format.upper()}) : {out.added} ajoutées, {out.updated} "
            f"mises à jour, {out.skipped} écartées",
        )
    return out


@router.post("/absences/import/preview", response_model=ImportOut)
def preview_absences(body: ImportIn, ctx: Ctx) -> ImportOut:
    """Aperçu de l'import : ce qui serait ajouté, mis à jour ou écarté. Rien n'est écrit."""
    return _run(ctx, body, apply=False)


@router.post("/absences/import", response_model=ImportOut)
def import_absences(body: ImportIn, ctx: Ctx) -> ImportOut:
    return _run(ctx, body, apply=True)
