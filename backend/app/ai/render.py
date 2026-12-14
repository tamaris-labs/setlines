"""Volet de rendu de l'assistant (rc.14) : une réponse mise en forme, exportée en Word.

Pure conversion du texte de la réponse (Markdown simple : titres, listes, tableaux, gras) : aucune
donnée de Setlines n'est lue ici, la réponse a déjà été construite avec les droits de la personne.
"""

from __future__ import annotations

import io
import re

BOLD = re.compile(r"\*\*(.+?)\*\*")


def _runs(paragraph, text: str) -> None:
    last = 0
    for m in BOLD.finditer(text):
        if m.start() > last:
            paragraph.add_run(text[last : m.start()])
        paragraph.add_run(m.group(1)).bold = True
        last = m.end()
    if last < len(text):
        paragraph.add_run(text[last:])


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def to_docx(title: str, markdown: str) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(title, level=1)
    lines = markdown.replace("\r", "").split("\n")
    para: list[str] = []
    table_rows: list[list[str]] = []

    def flush_para():
        if para:
            _runs(doc.add_paragraph(), " ".join(para))
            para.clear()

    def flush_table():
        if not table_rows:
            return
        width = max(len(r) for r in table_rows)
        table = doc.add_table(rows=0, cols=width)
        table.style = "Table Grid"
        for i, row in enumerate(table_rows):
            cells = table.add_row().cells
            for j in range(width):
                p = cells[j].paragraphs[0]
                _runs(p, row[j] if j < len(row) else "")
                if i == 0:
                    for run in p.runs:
                        run.bold = True
        table_rows.clear()

    for raw in lines:
        line = raw.strip()
        is_table = line.startswith("|") and "|" in line[1:]
        if not is_table:
            flush_table()
        if not line:
            flush_para()
            continue
        if is_table:
            flush_para()
            if not re.fullmatch(r"\|[\s:|-]+\|?", line):
                table_rows.append(_cells(line))
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        bullet = re.match(r"^(?:[-*•]|\d+[.)])\s+(.*)$", line)
        if heading:
            flush_para()
            doc.add_heading(heading.group(2), level=min(len(heading.group(1)) + 1, 4))
        elif bullet:
            flush_para()
            _runs(doc.add_paragraph(style="List Bullet"), bullet.group(1))
        else:
            para.append(line)
    flush_para()
    flush_table()
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
