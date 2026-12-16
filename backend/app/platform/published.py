"""Textes publiés à toutes les organisations (lot SB, rc.21.1, décision D2).

La feuille de route du produit et le journal de sécurité ne se saisissent plus dans la console :
ils viennent de `app/publie/`, livrés avec l'image du serveur, donc mis à jour à chaque
publication. Les entrées saisies avant la rc.21.1 restent lisibles, après celles du dépôt,
jusqu'à leur reprise. Module pur, hors lecture des fichiers.
"""

from __future__ import annotations

import re
import uuid
from datetime import date
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parents[1] / "publie"  # app/publie/, contenu commun aux domaines
NS = uuid.UUID("6f0b1b3e-9c1a-4c71-9d0e-5e7a2f3c1b21")

ROADMAP_STATUS = {
    "en cours": "in_progress",
    "in progress": "in_progress",
    "prévu": "planned",
    "planned": "planned",
    "livré": "released",
    "released": "released",
}
NOTE_KIND = {
    "sécurité": "securite",
    "security": "securite",
    "conformité": "conformite",
    "compliance": "conformite",
    "mise à jour": "mise-a-jour",
    "update": "mise-a-jour",
}


def table(text: str) -> list[list[str]]:
    """Les lignes de la première table Markdown, sans l'en-tête ni la ligne de séparation."""
    rows: list[list[str]] = []
    seen_header = False
    for line in text.replace("\r", "").split("\n"):
        line = line.strip()
        if not line.startswith("|"):
            if rows or seen_header:
                break
            continue
        cells = [c.strip().replace("\\|", "|") for c in line.strip("|").split(" | ")]
        if not seen_header:
            seen_header = True
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows


def _blank(value: str) -> str | None:
    return None if value in ("", "—", "-") else value


def parse_roadmap(text: str) -> list[dict]:
    out = []
    for cells in table(text):
        if len(cells) < 4:
            continue
        status = ROADMAP_STATUS.get(cells[0].lower())
        if not status or len(cells[1]) < 3:
            continue
        out.append(
            {
                "id": uuid.uuid5(NS, f"roadmap:{cells[1]}"),
                "title": cells[1],
                "horizon": _blank(cells[2]),
                "detail": _blank(cells[3]),
                "status": status,
            }
        )
    return out


def parse_notes(text: str) -> list[dict]:
    out = []
    for cells in table(text):
        if len(cells) < 5:
            continue
        kind = NOTE_KIND.get(cells[2].lower())
        if not kind or len(cells[3]) < 3:
            continue
        try:
            when = date.fromisoformat(cells[0]).isoformat()
        except ValueError:
            when = ""
        out.append(
            {
                "id": uuid.uuid5(NS, f"note:{cells[1]}:{cells[3]}"),
                "published_on": when,
                "version": _blank(cells[1]),
                "kind": kind,
                "title": cells[3],
                "detail": cells[4],
            }
        )
    out.sort(key=lambda n: n["published_on"], reverse=True)
    return out


@lru_cache(maxsize=8)
def _read(name: str) -> str:
    path = ROOT / name
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _file(stem: str, lang: str) -> str:
    return (_read(f"{stem}.en.md") if lang == "en" else "") or _read(f"{stem}.md")


def version_key(text: str | None) -> tuple:
    """Clé de tri d'une version : 1.1.10 après 1.1.9, une candidate (0.1.0-rc.21) avant sa
    version (0.1.0) ; ce qui n'est pas une version passe en dernier."""
    m = re.match(r"(\d+(?:\.\d+)*)(?:-rc\.(\d+(?:\.\d+)*))?", (text or "").strip())
    if not m:
        return ((-1,), 0, ())
    base = tuple(int(x) for x in m[1].split("."))
    base += (0,) * (3 - len(base))
    rc = tuple(int(x) for x in m[2].split(".")) if m[2] else ()
    return (base, 0 if rc else 1, rc)


def roadmap(lang: str = "fr") -> list[dict]:
    """En cours, puis prévu (ordre du fichier), puis livré de la plus récente à la plus ancienne
    (1.1.9, retour du 16/12 : l'ordre du fichier faisait foi et s'était mélangé)."""
    order = {"in_progress": 0, "planned": 1, "released": 2}
    rows = parse_roadmap(_file("feuille-de-route", lang))
    rows.sort(
        key=lambda r: version_key(r["horizon"]) if r["status"] == "released" else (), reverse=True
    )
    return sorted(rows, key=lambda r: order[r["status"]])


def notes(lang: str = "fr") -> list[dict]:
    return parse_notes(_file("securite", lang))
