"""Lecture d'un planning MS Project au format XML (MSPDI). Module pur, sans base de données.

Le fichier .xml est celui de « Fichier › Enregistrer sous › Format XML » dans MS Project (et
ProjectLibre, GanttProject à l'export). Il est traduit en table, comme une feuille Excel :
la suite de l'import (correspondance des colonnes, hiérarchie, liens, rapport) est commune.

Repris : nom, niveau hiérarchique, début, fin, durée, avancement, jalons, liens (FS, SS, FF,
SF, avec décalage, types gardés depuis la 0.4.0), dates réelles et ressources affectées (en
responsable). Non repris : calendriers, coûts, champs personnalisés, contraintes de date.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from xml.etree import ElementTree

from app.core.tables import MAX_ROWS, ImportError_, Table

NS = "{http://schemas.microsoft.com/project}"
HEADERS = [
    "Identifiant",
    "Niveau",
    "Nom",
    "Début",
    "Fin",
    "Durée",
    "Avancement",
    "Jalon",
    "Prédécesseurs",
    "Responsable",
    "Début réel",
    "Fin réelle",
]
#: Type de lien MS Project → notation Setlines
LINK_TYPES = {"0": "FF", "1": "FS", "2": "SF", "3": "SS"}
DURATION = re.compile(r"^-?PT(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?$")


def is_msproject(content: bytes) -> bool:
    head = content[:2048].lstrip()
    return head.startswith(b"<?xml") or head.startswith(b"<Project")


def _text(node, tag: str) -> str | None:
    child = node.find(NS + tag)
    return child.text.strip() if child is not None and child.text else None


def _date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


def _hours(value: str | None) -> float | None:
    """« PT40H0M0S » → 40.0 heures."""
    if not value:
        return None
    match = DURATION.match(value)
    if not match:
        return None
    h, m, s = (float(x) if x else 0.0 for x in match.groups())
    return h + m / 60 + s / 3600


def read_msproject(content: bytes) -> Table:
    # Pas de DTD ni d'entités : un fichier MS Project n'en contient jamais (et elles
    # permettraient d'épuiser la mémoire du serveur)
    # (tout le fichier est lu, un commentaire en tête ne la cache pas ; un XML en UTF-16 ou UTF-32
    # est refusé : sa déclaration ne se lirait pas en octets)
    upper = content.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper or b"\x00" in content[:64]:
        raise ImportError_("Fichier XML refusé : il contient une déclaration de type (DOCTYPE)")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise ImportError_("Fichier XML illisible") from error
    if root.tag != NS + "Project":
        raise ImportError_(
            "Ce fichier XML n'est pas un planning MS Project : dans MS Project, utilisez "
            "Fichier › Enregistrer sous › Format XML"
        )
    minutes_per_day = float(_text(root, "MinutesPerDay") or 480) or 480
    hours_per_day = minutes_per_day / 60

    resources = {
        _text(r, "UID"): _text(r, "Name")
        for r in root.iterfind(f"{NS}Resources/{NS}Resource")
        if _text(r, "Name")
    }
    owners: dict[str, list[str]] = {}
    for a in root.iterfind(f"{NS}Assignments/{NS}Assignment"):
        name = resources.get(_text(a, "ResourceUID"))
        if name:
            # Part de la ressource (0.4.2) : « Units » vaut 1 pour 100 %, gardée dans le texte
            pct = round(float(_text(a, "Units") or 1) * 100)
            shown = name if pct == 100 else f"{name} ({pct} %)"
            owners.setdefault(_text(a, "TaskUID"), []).append(shown)

    rows: list[list[object]] = []
    numbers: list[int] = []
    for task in root.iterfind(f"{NS}Tasks/{NS}Task"):
        uid = _text(task, "UID")
        level = int(_text(task, "OutlineLevel") or 1)
        if (
            uid is None
            or level == 0  # tâche récapitulative du projet lui-même
            or _text(task, "IsNull") == "1"
            or _text(task, "Active") == "0"
            or not _text(task, "Name")
        ):
            continue
        hours = _hours(_text(task, "Duration"))
        days = round(hours / hours_per_day) if hours is not None else None
        milestone = _text(task, "Milestone") == "1"
        links = []
        for link in task.iterfind(NS + "PredecessorLink"):
            pred = _text(link, "PredecessorUID")
            if not pred:
                continue
            kind = LINK_TYPES.get(_text(link, "Type") or "1", "FS")
            lag_minutes = float(_text(link, "LinkLag") or 0) / 10  # dixièmes de minute
            lag = round(lag_minutes / minutes_per_day)
            links.append(f"{pred}{kind}{'+' if lag > 0 else ''}{lag if lag else ''}")
        rows.append(
            [
                uid,
                level,
                _text(task, "Name"),
                _date(_text(task, "Start")),
                _date(_text(task, "Finish")),
                0 if milestone else days,
                int(float(_text(task, "PercentComplete") or 0)),
                "oui" if milestone else "non",
                ";".join(links) or None,
                ", ".join(owners.get(uid, [])) or None,
                _date(_text(task, "ActualStart")),
                _date(_text(task, "ActualFinish")),
            ]
        )
        numbers.append(int(_text(task, "ID") or len(rows)))
        if len(rows) > MAX_ROWS:
            raise ImportError_(f"Fichier trop long : au plus {MAX_ROWS} tâches")
    if not rows:
        raise ImportError_("Ce planning MS Project ne contient aucune tâche")
    name = _text(root, "Title") or _text(root, "Name")
    return Table(HEADERS, rows, numbers, [0] * len(rows), name)
