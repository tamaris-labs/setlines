"""Lecture d'un document joint (txt, md, docx, pdf) pour en tirer une proposition de projet.

Le document n'est pas conservé : on en extrait le texte, borné, le temps de la question.
"""

from __future__ import annotations

import io

MAX_BYTES = 10 * 1024 * 1024
MAX_CHARS = 40_000
#: Contenu décompressé d'un .docx (1.0.0 ; test d'intrusion 0.8.1, M2) : un fichier de 10 Mo qui
#: se décompresse en plusieurs Go est refusé avant d'être ouvert
MAX_UNPACKED = 50 * 1024 * 1024


class DocumentError(ValueError):
    pass


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise DocumentError("Document trop volumineux (10 Mo au plus)")
    name = (filename or "").lower()
    if name.endswith((".txt", ".md", ".markdown", ".csv")):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
    elif name.endswith(".docx"):
        text = _docx(data)
    elif name.endswith(".pdf"):
        text = _pdf(data)
    else:
        raise DocumentError("Format non pris en charge : texte, Markdown, Word (.docx) ou PDF")
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = "\n".join(p for p in text.split("\n\n\n") if p.strip())
    if not text.strip():
        raise DocumentError("Aucun texte lisible dans ce document (PDF scanné ?)")
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "\n…(document tronqué)"
    return text


def _docx(data: bytes) -> str:
    import zipfile

    from docx import Document

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            unpacked = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as error:
        raise DocumentError("Ce fichier Word ne s'ouvre pas") from error
    if unpacked > MAX_UNPACKED:
        raise DocumentError("Ce fichier Word est trop lourd une fois décompressé")
    try:
        doc = Document(io.BytesIO(data))
    except Exception as error:  # noqa: BLE001 : fichier corrompu ou mal nommé
        raise DocumentError("Ce fichier Word ne s'ouvre pas") from error
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages[:60])
    except Exception as error:  # noqa: BLE001
        raise DocumentError("Ce PDF ne s'ouvre pas") from error
