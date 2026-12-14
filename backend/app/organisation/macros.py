"""Refus des fichiers à macros au dépôt (0.2.6, S3).

Réglage de l'organisation (`tenant.macro_files_refused`), désactivé par défaut, changé par
l'administration (Réglages, Sécurité). Les extensions à macros (.docm, .xlsm, .pptm…) ne sont
jamais acceptées au dépôt (liste blanche de `discussion.EXTENSIONS`) ; ce contrôle lit le
contenu des formats acceptés qui peuvent en porter :

- Office Open XML (.docx, .xlsx, .pptx) : projet VBA (`vbaProject.bin`) ou type « macroEnabled » ;
- Office 97-2003 (.doc, .xls, .ppt) : flux VBA ou stockage « Macros » du fichier composé ;
- OpenDocument (.odt, .ods, .odp) : dossiers `Basic/` ou `Scripts/` ;
- archives .zip : un fichier à macros parmi les noms, ou l'un des cas ci-dessus à l'intérieur.

Le contrôle ne dépend pas de l'antivirus. Il ne lit que la structure du fichier, jamais n'exécute
rien. Un refus est consigné au journal de l'organisation.
"""

from __future__ import annotations

import io
import uuid
import zipfile
from pathlib import Path

from fastapi import status

from app.core.refusals import Refusal
from app.models import ActivityLog

#: Extensions Office et OpenDocument à macros
MACRO_EXTENSIONS = {
    ".docm", ".dotm", ".xlsm", ".xltm", ".xlam", ".xlsb", ".pptm", ".potm", ".ppsm", ".ppam",
    ".sldm", ".odb",
}  # fmt: skip
OOXML = {".docx", ".xlsx", ".pptx"}
OLE = {".doc", ".xls", ".ppt"}
ODF = {".odt", ".ods", ".odp"}
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
#: Noms de flux et de stockages VBA tels que les écrit le répertoire d'un fichier composé : UTF-16
#: terminé par un zéro (un mot « VBA » dans le texte du document ne suffit pas)
OLE_MARKERS = tuple(
    (n + "\0").encode("utf-16-le") for n in ("_VBA_PROJECT", "VBA", "Macros", "_VBA_PROJECT_CUR")
)
#: Au-delà, une archive n'est pas ouverte plus loin (archives imbriquées)
MAX_DEPTH = 2


def _zip_reason(data: bytes, depth: int) -> str | None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        names = archive.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    for n in names:
        low = n.lower()
        if low.endswith("vbaproject.bin"):
            return "projet de macros VBA"
        if low.startswith(("basic/", "scripts/")):
            return "macros OpenDocument"
        if Path(low).suffix in MACRO_EXTENSIONS:
            return f"fichier à macros dans l'archive ({Path(n).name})"
    if "[Content_Types].xml" in names:
        try:
            types = archive.read("[Content_Types].xml").lower()
        except (KeyError, OSError, zipfile.BadZipFile):
            types = b""
        if b"macroenabled" in types:
            return "document Office à macros"
    if depth < MAX_DEPTH:
        for n in names:
            suffix = Path(n.lower()).suffix
            if suffix in OOXML | OLE | ODF | {".zip"}:
                try:
                    inner = archive.read(n)
                except (KeyError, OSError, zipfile.BadZipFile, RuntimeError):
                    continue
                reason = reason_of(n, inner, depth + 1)
                if reason:
                    return reason
    return None


def reason_of(name: str, data: bytes, depth: int = 0) -> str | None:
    """Ce qui fait de ce fichier un fichier à macros, ou None."""
    ext = Path(name).suffix.lower()
    if ext in MACRO_EXTENSIONS:
        return "format à macros"
    if data.startswith(OLE_MAGIC):
        if any(marker in data for marker in OLE_MARKERS):
            return "macros VBA"
        return None
    if data.startswith(b"PK"):
        return _zip_reason(data, depth)
    return None


def guard(
    session,
    tenant,
    data: bytes,
    name: str,
    author: str,
    user_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
) -> None:
    """Refuse le fichier si l'organisation l'a demandé et qu'il porte des macros."""
    if not getattr(tenant, "macro_files_refused", False):
        return
    reason = reason_of(name, data)
    if reason is None:
        return
    session.add(
        ActivityLog(
            tenant_id=tenant.id,
            project_id=project_id,
            action="macros",
            summary=f"Fichier à macros refusé : {name} ({reason})"[:300],
            before={},
            after={"filename": name, "reason": reason},
            author=author[:120],
            user_id=user_id,
        )
    )
    session.commit()  # commit volontaire : le refus reste au journal malgré l'erreur
    raise Refusal(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "file.macros_refused",
        "Fichier refusé : il contient des macros ({reason}), que votre organisation n'accepte "
        "pas. Enregistrez-le sans macros (par exemple en .docx ou .xlsx), puis déposez-le.",
        {"reason": reason},
    )
