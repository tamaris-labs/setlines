"""Travaux de nuit des domaines, lancés par la veille quotidienne (`collaboration/watch.daily`).

La veille vit dans le domaine « collaboration », qui ne dépend pas des autres domaines métier
(`scripts/structure.py`) : chaque travail est nommé ici par son chemin et chargé à l'exécution.
Un travail rend un nombre (ce qu'il a traité) ; une erreur n'arrête pas les suivants.
"""

from __future__ import annotations

import importlib
import logging
from datetime import date

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.extensions import REGISTRY

log = logging.getLogger("setline.nightly")

#: Nom du résultat → « module:fonction(session, settings, today) -> int ». Les travaux de la
#: version Pro (flux iCal des absences…) s'inscrivent au registre d'extensions (0.6.0)
JOBS: dict[str, str] = {}


def run(session: Session, settings: Settings, today: date) -> dict[str, int]:
    out: dict[str, int] = {}
    for name, path in {**JOBS, **REGISTRY.nightly}.items():
        module, function = path.split(":")
        try:
            job = getattr(importlib.import_module(module), function)
            # Point de reprise : une erreur de base ne gâte pas la suite de la veille
            with session.begin_nested():
                out[name] = job(session, settings, today)
        except Exception:  # noqa: BLE001 - un travail en échec n'arrête pas la veille
            log.exception("Travail de nuit en échec : %s", name)
            out[name] = -1
    return out


def run_background(session: Session, settings: Settings) -> dict[str, int]:
    """Travaux de fond de la Pro (envoi des webhooks…), chaque minute : lancés par la relève des
    boîtes aux lettres (`collaboration/mailbox.py`), qui tourne déjà à ce rythme."""
    out: dict[str, int] = {}
    for name, path in REGISTRY.background.items():
        module, function = path.split(":")
        try:
            job = getattr(importlib.import_module(module), function)
            with session.begin_nested():
                out[name] = job(session, settings)
        except Exception:  # noqa: BLE001 - un travail en échec n'arrête pas les autres
            log.exception("Travail de fond en échec : %s", name)
            out[name] = -1
    return out
