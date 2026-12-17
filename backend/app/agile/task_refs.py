"""Référence d'une tâche à citer dans un commit, une demande de fusion ou un ticket (0.3.1, E26).

Un seul identifiant depuis la 1.2.0 (propriétaire, 16/12 : « Oui, un seul identifiant T-45 ») :
la tâche se cite par son code, T-45, le même qu'à l'écran. Les anciennes références (`SL-` et huit
caractères, jusqu'à la 1.1.9) restent reconnues pour les commits déjà écrits.

Au socle : la tâche affiche sa référence et les jeux de démonstration l'emploient ; la lecture
du dépôt de code qui la retrouve est de la version Pro (`app/pro/codelink.py`).
"""

from __future__ import annotations

import re
import uuid

#: Ancienne référence, gardée pour les commits écrits avant la 1.2.0
REF = re.compile(r"\bSL-([0-9A-F]{8})\b", re.IGNORECASE)
#: Code de la tâche : « T-45 », « t-45 » ; ni « ST-45 », ni « T-45-2 », ni « T-4.5 »
CODE = re.compile(r"(?<![\w-])T-(\d{1,9})(?![\w.-]\d|[\w-])", re.IGNORECASE)


def task_ref(task) -> str:
    """Référence à citer dans un message de commit, un titre de demande de fusion ou de ticket :
    le code de la tâche (T-45), ou l'ancienne référence tant qu'elle n'a pas de numéro."""
    code = getattr(task, "code", None)
    if code:
        return code
    task_id = task if isinstance(task, uuid.UUID) else task.id
    return f"SL-{task_id.hex[:8].upper()}"


def refs_in(text: str) -> set[str]:
    """Anciennes références citées : les huit caractères, en minuscules."""
    return {m.group(1).lower() for m in REF.finditer(text or "")}


def codes_in(text: str) -> set[int]:
    """Numéros des tâches citées par leur code (T-45 → 45)."""
    return {int(m.group(1)) for m in CODE.finditer(text or "") if int(m.group(1)) > 0}
