"""Référence d'une tâche à citer dans un commit, une demande de fusion ou un ticket (0.3.1, E26).

Au socle : la tâche affiche sa référence et les jeux de démonstration l'emploient ; la lecture
du dépôt de code qui la retrouve est de la version Pro (`app/pro/codelink.py`).
"""

from __future__ import annotations

import re
import uuid

REF = re.compile(r"\bSL-([0-9A-F]{8})\b", re.IGNORECASE)


def task_ref(task_id: uuid.UUID) -> str:
    """Référence à citer dans un message de commit, un titre de demande de fusion ou de ticket."""
    return f"SL-{task_id.hex[:8].upper()}"


def refs_in(text: str) -> set[str]:
    return {m.group(1).lower() for m in REF.finditer(text or "")}
