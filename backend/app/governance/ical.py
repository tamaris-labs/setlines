"""Format iCalendar (RFC 5545), écrit à la main : module pur, sans dépendance ni requête.

L'agenda (lot DL) produit une liste d'événements déjà filtrés selon les droits de la personne ;
ce module ne fait que les écrire :
- lignes terminées par CRLF ;
- lignes pliées à 75 octets (UTF-8), la suite commençant par une espace, sans couper un caractère ;
- textes échappés : barre oblique inverse, point-virgule, virgule, retour à la ligne ;
- heures en UTC (suffixe Z), journées entières en VALUE=DATE avec une fin exclusive (lendemain).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from app.core.produit import PRODUIT

PRODID = f"-//{PRODUIT}//Agenda//FR"
CRLF = "\r\n"
LIMIT = 75


@dataclass(frozen=True)
class Event:
    """Un événement de l'agenda : jalon, séance, échéance, début ou fin de sprint."""

    uid: str
    kind: str  # milestone, meeting, task, action, sprint_start, sprint_end
    title: str
    #: Journée entière : une date ; séance : une heure (UTC, ou avec fuseau)
    start: date | datetime
    end: date | datetime | None = None
    project_id: str | None = None
    project: str | None = None
    location: str | None = None
    #: Adresse dans l'application (« #/projets/… »)
    link: str | None = None
    protected: bool = False
    #: L'élément est à moi (porteur, affecté, participant)
    mine: bool = False
    done: bool = False
    #: Codes lisibles de l'objet et de son projet (1.2.1) : l'écran Agenda les montre
    code: str | None = None
    project_code: str | None = None

    @property
    def all_day(self) -> bool:
        return not isinstance(self.start, datetime)


def escape(text: str) -> str:
    """Échappement des valeurs TEXT (RFC 5545, 3.3.11)."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def fold(line: str) -> str:
    """Plie une ligne à 75 octets ; chaque suite commence par une espace (RFC 5545, 3.1)."""
    out: list[str] = []
    current, size, limit = [], 0, LIMIT
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > limit:
            out.append("".join(current))
            current, size, limit = [char], width, LIMIT - 1  # l'espace de tête compte
        else:
            current.append(char)
            size += width
    out.append("".join(current))
    return (CRLF + " ").join(out)


def utc(moment: datetime) -> str:
    moment = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _date(day: date) -> str:
    return day.strftime("%Y%m%d")


def _times(event: Event) -> list[str]:
    if event.all_day:
        start = event.start
        end = event.end if isinstance(event.end, date) and event.end >= start else start
        return [
            f"DTSTART;VALUE=DATE:{_date(start)}",
            f"DTEND;VALUE=DATE:{_date(end + timedelta(days=1))}",
        ]
    end = event.end if isinstance(event.end, datetime) else event.start + timedelta(hours=1)
    return [f"DTSTART:{utc(event.start)}", f"DTEND:{utc(end)}"]


def vevent(event: Event, stamp: datetime, base_url: str = "") -> list[str]:
    lines = ["BEGIN:VEVENT", f"UID:{event.uid}", f"DTSTAMP:{utc(stamp)}", *_times(event)]
    lines.append(f"SUMMARY:{escape(event.title)}")
    if event.location:
        lines.append(f"LOCATION:{escape(event.location)}")
    url = f"{base_url.rstrip('/')}/{event.link}" if event.link and base_url else None
    description = [p for p in (event.project, url) if p]
    if description:
        lines.append(f"DESCRIPTION:{escape(chr(10).join(description))}")
    if url:
        lines.append(f"URL:{url}")
    lines.append(f"CATEGORIES:{escape(CATEGORY.get(event.kind, PRODUIT))}")
    lines.append("TRANSP:TRANSPARENT" if event.all_day else "TRANSP:OPAQUE")
    if event.done:
        lines.append("STATUS:CONFIRMED")
    lines.append("END:VEVENT")
    return lines


CATEGORY = {
    "milestone": "Jalon",
    "meeting": "Séance",
    "task": "Échéance",
    "action": "Action",
    "sprint_start": "Sprint",
    "sprint_end": "Sprint",
}


def calendar(
    events: Iterable[Event], name: str, stamp: datetime | None = None, base_url: str = ""
) -> str:
    """Le flux complet, prêt à servir en text/calendar."""
    stamp = stamp or datetime.now(UTC)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(name)}",
        # Les agendas relisent le flux d'eux-mêmes ; une heure est une indication
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
    ]
    for event in events:
        lines += vevent(event, stamp, base_url)
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + CRLF for line in lines)


# --- Sélection : ce que montre l'agenda (pur, après le filtre des droits) ---


@dataclass(frozen=True)
class Candidate:
    """Un événement possible, déjà lisible par la personne. `in_my_projects` : il appartient à
    un projet où elle a un rôle ; `event.mine` : il lui est confié (ou elle y participe)."""

    event: Event
    in_my_projects: bool = False


def day_of(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value


def _order(e: Event):
    if isinstance(e.start, datetime):
        moment = e.start if e.start.tzinfo else e.start.replace(tzinfo=UTC)
        return (day_of(e.start), 1, moment.astimezone(UTC).time(), e.title)
    return (e.start, 0, datetime.min.time(), e.title)


def pick(
    candidates: Iterable[Candidate], scope: str, start: date | None = None, end: date | None = None
) -> list[Event]:
    """« mine » : mes échéances seulement ; « projects » : en plus, tout ce qui date mes projets
    (jalons, séances, sprints). Fenêtre [start, end] incluse ; un identifiant n'apparaît qu'une
    fois ; tri par date (journées entières d'abord), puis par heure."""
    seen: dict[str, Event] = {}
    for c in candidates:
        e = c.event
        if not (e.mine or (scope == "projects" and c.in_my_projects)):
            continue
        first, last = day_of(e.start), day_of(e.end or e.start)
        if start and last < start:
            continue
        if end and first > end:
            continue
        previous = seen.get(e.uid)
        if previous is None or (e.mine and not previous.mine):
            seen[e.uid] = e
    return sorted(seen.values(), key=_order)
