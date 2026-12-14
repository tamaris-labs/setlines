"""PDF fait par le serveur (N32, P13, dossiers projet et programme, 0.3.0).

Un générateur volontairement petit, sans dépendance : les deux polices standard du format
(Helvetica et Helvetica gras, encodage Windows-1252 qui couvre le français, « € » et les
guillemets), des titres, des paragraphes, des listes « libellé : valeur » et des tableaux dont
les cellules passent à la ligne et dont l'en-tête se répète à chaque page. Le pied de page porte
le titre du document et « page n sur N ».

Le contenu vient toujours des fonctions de lecture de l'API, déjà filtrées par les droits de la
personne : ce module ne lit rien lui-même.
"""

from __future__ import annotations

import unicodedata
import zlib
from collections.abc import Sequence
from dataclasses import dataclass, field

A4 = (595.28, 841.89)
MARGIN = 40.0
INK = (0.12, 0.14, 0.17)
MUTED = (0.37, 0.41, 0.45)
LINE = (0.80, 0.82, 0.85)
SHADE = (0.95, 0.96, 0.97)
#: Couleurs de l'état de la mer, lisibles imprimées en noir et blanc par leur libellé
SEA = {"calm": (0.18, 0.55, 0.34), "swell": (0.58, 0.34, 0.06), "rough": (0.74, 0.16, 0.16)}

# Largeurs des glyphes (millièmes d'em) des polices standard, caractères 32 à 126
_REGULAR = (
    "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 "
    "556 556 556 556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 "
    "556 833 722 778 667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 333 556 "
    "556 500 556 556 278 556 556 222 222 500 222 833 556 556 556 556 333 500 278 556 500 722 "
    "500 500 500 334 260 334 584"
)
_BOLD = (
    "278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 "
    "556 556 556 556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 "
    "611 833 722 778 667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 556 333 556 "
    "611 556 611 556 333 611 611 278 278 556 278 889 611 611 611 611 389 556 333 611 556 778 "
    "556 556 500 389 280 389 584"
)
WIDTHS = {
    False: dict(zip(map(chr, range(32, 127)), map(int, _REGULAR.split()), strict=True)),
    True: dict(zip(map(chr, range(32, 127)), map(int, _BOLD.split()), strict=True)),
}
_WIDE = {"€": 556, "’": 222, "‘": 222, "«": 556, "»": 556, "–": 556, "—": 1000, "…": 1000, "·": 278}
#: Caractères hors Windows-1252 rendus par un équivalent lisible
_SUBSTITUTE = {" ": " ", " ": " ", "≥": ">=", "≤": "<=", "→": "->", "✓": "v"}


def clean(text: object) -> str:
    """Texte prêt pour la page : espaces insécables simplifiés, retours à la ligne gardés."""
    s = "" if text is None else str(text)
    return "".join(_SUBSTITUTE.get(c, c) for c in s).replace("\t", " ")


def width(text: str, size: float, bold: bool = False) -> float:
    table = WIDTHS[bold]
    total = 0
    for c in text:
        if c in table:
            total += table[c]
        elif c in _WIDE:
            total += _WIDE[c]
        else:
            base = unicodedata.normalize("NFD", c)[:1]
            total += table.get(base, 556)
    return total * size / 1000


def wrap(text: str, size: float, room: float, bold: bool = False) -> list[str]:
    """Coupe un texte en lignes qui tiennent dans `room` points ; un mot trop long est coupé."""
    lines: list[str] = []
    for paragraph in clean(text).split("\n"):
        current = ""
        for word in paragraph.split(" "):
            candidate = f"{current} {word}" if current else word
            if width(candidate, size, bold) <= room:
                current = candidate
                continue
            if current:
                lines.append(current)
            current = ""
            while width(word, size, bold) > room and len(word) > 1:
                cut = len(word)
                while cut > 1 and width(word[:cut], size, bold) > room:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        lines.append(current)
    return lines


def _literal(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    return b"(" + raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _rgb(color: tuple[float, float, float], stroke: bool = False) -> str:
    return f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} {'RG' if stroke else 'rg'}"


@dataclass
class Cell:
    """Cellule de tableau : texte, et au besoin un carré de couleur (météo) ou du gras."""

    text: object = ""
    sea: str | None = None
    bold: bool = False


@dataclass
class Pdf:
    title: str
    landscape: bool = False
    lang: str | None = None
    pages: list[list[bytes]] = field(default_factory=list)
    y: float = 0.0

    def __post_init__(self) -> None:
        self.page_width, self.page_height = A4[::-1] if self.landscape else A4
        self.new_page()

    # --- Mise en page ---

    @property
    def room(self) -> float:
        return self.page_width - 2 * MARGIN

    def new_page(self) -> None:
        self.pages.append([])
        self.y = self.page_height - MARGIN

    def ensure(self, height: float) -> bool:
        """Passe à la page suivante si `height` ne tient plus ; dit si une page a été ouverte."""
        if self.y - height < MARGIN + 18:
            self.new_page()
            return True
        return False

    def _op(self, op: str | bytes) -> None:
        self.pages[-1].append(op.encode("latin-1") if isinstance(op, str) else op)

    def _text(self, x: float, y: float, text: str, size: float, bold=False, color=INK) -> None:
        font = "F2" if bold else "F1"
        head = f"BT {_rgb(color)} /{font} {size:.1f} Tf {x:.2f} {y:.2f} Td ".encode("latin-1")
        self._op(head + _literal(text) + b" Tj ET")

    def _rect(self, x: float, y: float, w: float, h: float, color) -> None:
        self._op(f"{_rgb(color)} {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")

    def _rule(self, y: float, color=LINE) -> None:
        self._op(f"{_rgb(color, True)} 0.6 w {MARGIN:.2f} {y:.2f} m ")
        self._op(f"{self.page_width - MARGIN:.2f} {y:.2f} l S")

    # --- Blocs ---

    def heading(self, text: str, level: int = 1) -> None:
        size = {0: 18.0, 1: 13.0, 2: 11.0}[level]
        lines = wrap(text, size, self.room, bold=True)
        gap = 10 if level else 0
        if self.ensure(gap + size * 1.3 * len(lines) + 30):
            gap = 0
        self.y -= gap
        for line in lines:
            self.y -= size * 1.15
            self._text(MARGIN, self.y, line, size, bold=True)
        self.y -= 4
        if level == 1:
            self._rule(self.y)
            self.y -= 6

    def paragraph(self, text: object, size: float = 9.5, color=INK, bold=False) -> None:
        for line in wrap(str(text or ""), size, self.room, bold):
            self.ensure(size * 1.35)
            self.y -= size * 1.35
            self._text(MARGIN, self.y, line, size, bold, color)
        self.y -= 3

    def note(self, text: object) -> None:
        self.paragraph(text, 8.5, MUTED)

    def facts(self, pairs: Sequence[tuple[str, object]]) -> None:
        """Libellé à gauche, valeur à droite ; une ligne vide est sautée."""
        label_w = min(170.0, self.room * 0.32)
        for label, value in pairs:
            if value in (None, ""):
                continue
            lines = wrap(str(value), 9.5, self.room - label_w)
            self.ensure(12 * len(lines))
            top = self.y
            self._text(MARGIN, top - 11, clean(label), 9, color=MUTED)
            for line in lines:
                self.y -= 12
                self._text(MARGIN + label_w, self.y + 1, line, 9.5)
            self.y -= 2

    def table(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[object]],
        widths: Sequence[float] | None = None,
        size: float = 8.5,
        one_page: float | None = None,
    ) -> int:
        """Tableau : largeurs relatives, cellules à la ligne, en-tête répété à chaque page.

        `one_page` : le tableau s'arrête au bas de la page en y laissant cette hauteur libre
        (tableau de bord d'une page) ; rend le nombre de lignes écrites."""
        n = len(headers)
        weights = list(widths or [1.0] * n)
        total = sum(weights)
        cols = [self.room * w / total for w in weights]
        pad, lead = 3.0, size * 1.25

        def cells(row: Sequence[object]) -> list[Cell]:
            return [c if isinstance(c, Cell) else Cell(c) for c in row]

        def layout(row: list[Cell], bold=False) -> list[list[str]]:
            out = []
            for cell, w in zip(row, cols, strict=True):
                inset = 9 if cell.sea else 0
                text = "" if cell.text is None else str(cell.text)
                out.append(wrap(text, size, w - 2 * pad - inset, bold or cell.bold))
            return out

        def draw(row: list[Cell], header=False) -> None:
            texts = layout(row, header)
            height = max(len(t) for t in texts) * lead + 2 * pad
            if not header and self.ensure(height):
                draw(head, header=True)
            if header:
                self.ensure(height + lead * 2)
                self._rect(MARGIN, self.y - height, self.room, height, SHADE)
            x = MARGIN
            for cell, lines, w in zip(row, texts, cols, strict=True):
                inset = 0.0
                if cell.sea in SEA:
                    self._rect(x + pad, self.y - pad - size + 1, 6, 6, SEA[cell.sea])
                    inset = 9
                for i, line in enumerate(lines):
                    base = self.y - pad - (i + 1) * lead + 2
                    color = MUTED if header else INK
                    self._text(x + pad + inset, base, line, size, header or cell.bold, color)
                x += w
            self.y -= height
            self._rule(self.y)

        head = cells(headers)
        draw(head, header=True)
        drawn = 0
        for row in rows:
            line = cells(row)
            if one_page is not None:
                need = max(len(t) for t in layout(line)) * lead + 2 * pad
                if self.y - need < MARGIN + 18 + one_page:
                    break
            draw(line)
            drawn += 1
        self.y -= 8
        return drawn

    # --- Fichier ---

    def output(self) -> bytes:
        total = len(self.pages)
        for i, ops in enumerate(self.pages, start=1):
            footer = f"{clean(self.title)} · {say(self.lang, 'page {i} sur {n}', i=i, n=total)}"
            size = 7.5
            x = self.page_width - MARGIN - width(footer, size)
            head = f"BT {_rgb(MUTED)} /F1 {size} Tf {x:.2f} {MARGIN - 18:.2f} Td ".encode()
            ops.append(head + _literal(footer) + b" Tj ET")
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        font = b"/Type /Font /Subtype /Type1 /Encoding /WinAnsiEncoding /BaseFont /"
        f1 = add(b"<< " + font + b"Helvetica >>")
        f2 = add(b"<< " + font + b"Helvetica-Bold >>")
        pages_id = len(objects) + 1 + 2 * total + 1
        kids = []
        for ops in self.pages:
            stream = zlib.compress(b"\n".join(ops))
            content = add(
                f"<< /Length {len(stream)} /Filter /FlateDecode >>\nstream\n".encode()
                + stream
                + b"\nendstream"
            )
            kids.append(
                add(
                    f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {self.page_width:.2f} "
                    f"{self.page_height:.2f}] /Contents {content} 0 R /Resources << /Font << "
                    f"/F1 {f1} 0 R /F2 {f2} 0 R >> >> >>".encode()
                )
            )
        info = add(b"<< /Title " + _literal(clean(self.title)) + b" /Producer (Setlines) >>")
        refs = " ".join(f"{k} 0 R" for k in kids)
        if add(f"<< /Type /Pages /Kids [{refs}] /Count {total} >>".encode()) != pages_id:
            raise RuntimeError("PDF : numérotation des objets")
        # Langue et titre affiché à l'ouverture (RGAA 13.3, 0.9.1) : un lecteur d'écran lit le
        # document dans la bonne langue et annonce son titre plutôt que le nom du fichier
        language = "en-GB" if self.lang == "en" else "fr-FR"
        catalog = add(
            f"<< /Type /Catalog /Pages {pages_id} 0 R /Lang ({language}) "
            "/ViewerPreferences << /DisplayDocTitle true >> >>".encode()
        )
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for number, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
        out += (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R /Info {info} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode()
        return bytes(out)


def response_headers(name: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{name}.pdf"'}


PDF_TYPE = "application/pdf"


#: Libellés des dossiers en anglais ; le français est la clé, comme pour l'interface
EN: dict[str, str] = {
    "Dossier · {name}": "File · {name}",
    "Édité le {d}, avec les droits de {who}.": "Issued on {d}, with the rights of {who}.",
    "Dossier arrêté à {n} projets.": "File stopped at {n} projects.",
    "{n} sous-projet(s) confidentiel(s) : comptés, sans détail.": (
        "{n} confidential sub-project(s): counted, without detail."
    ),
    "État": "Status",
    "Météo": "Weather",
    "Calme": "Calm",
    "Houle": "Swell",
    "Grosse mer": "Rough sea",
    "Dernier point": "Last update",
    "Dernière météo": "Latest weather",
    "Avancement": "Progress",
    "Début": "Start",
    "Fin": "End",
    "Fin prévue": "Planned end",
    "Responsable": "Manager",
    "Commanditaire": "Sponsor",
    "Type": "Type",
    "Portefeuille": "Portfolio",
    "Budget prévu": "Planned budget",
    "Engagé": "Committed",
    "Réalisé": "Spent",
    "Prévu": "Planned",
    "Client": "Client",
    "Recette prévue": "Planned revenue",
    "Objectif": "Objective",
    "Description et objectif": "Description and objective",
    "En préparation": "In preparation",
    "En cours": "In progress",
    "Suspendu": "Suspended",
    "Terminé": "Done",
    "Arrêté": "Stopped",
    "Sous-projets": "Sub-projects",
    "Projet": "Project",
    "Jalons": "Milestones",
    "Jalon": "Milestone",
    "jalon": "milestone",
    "Date due": "Due date",
    "Atteint": "Reached",
    "Menacé": "At risk",
    "En retard": "Late",
    "date protégée": "protected date",
    "Météos": "Weather reports",
    "Date": "Date",
    "Commentaire": "Comment",
    "Par": "By",
    "Planning": "Schedule",
    "Tâche": "Task",
    "Budget": "Budget",
    "Section": "Section",
    "Exercice": "Fiscal year",
    "Ligne": "Line",
    "Commande": "Order",
    "Objet": "Subject",
    "Fournisseur": "Supplier",
    "Montant": "Amount",
    "Facturé": "Invoiced",
    "Risques": "Risks",
    "Risque": "Risk",
    "Criticité": "Criticality",
    "Action": "Action",
    "Échéance": "Due",
    "Clos": "Closed",
    "Ouvert": "Open",
    "Décisions": "Decisions",
    "Décision": "Decision",
    "Instance": "Meeting",
    "remplacée": "replaced",
    "Documents": "Documents",
    "Document": "Document",
    "Dossier": "Folder",
    "Version": "Version",
    "Déposé par": "Uploaded by",
    "Le": "On",
    "Journal": "Activity",
    "Événement": "Event",
    "Dossier de comité": "Committee file",
    "Comité du {d}": "Committee of {d}",
    "{n} projets": "{n} projects",
    "édité le {d}": "issued on {d}",
    "Dossier figé le {d} : tel qu’à la séance, vu avec vos droits.": (
        "File frozen on {d}: as at the meeting, seen with your rights."
    ),
    "au rythme": "at current pace",
    "Direction": "Department",
    "Écart (sem.)": "Gap (wk)",
    "Pourquoi inscrit": "Why listed",
    "Décisions attendues": "Pending decisions",
    "Total (partiel)": "Total (partial)",
    "Total": "Total",
    "Décisions prises": "Decisions taken",
    "Compte rendu": "Minutes",
    "Date protégée menacée": "Protected date at risk",
    "Fin reculée depuis le lancement": "End pushed back since launch",
    "Écart au plan validé": "Gap to the approved plan",
    "Décision attendue": "Decision pending",
    "Choisi par le pilote": "Chosen by the portfolio lead",
    "Tableau de bord du portefeuille": "Portfolio dashboard",
    "Projets en cours": "Projects in progress",
    "Avancement pondéré": "Weighted progress",
    "Dates protégées menacées": "Protected dates at risk",
    "Total partiel": "Partial total",
    "{n} projet(s) non lus ou confidentiels": "{n} unread or confidential project(s)",
    "oui": "yes",
    "page {i} sur {n}": "page {i} of {n}",
    "Méthode": "Method",
    "Thèmes": "Themes",
    "Projet simple": "Simple project",
    "Par phases": "By phases",
    "Référence du lancement": "Launch baseline",
    "Budget de la référence": "Baseline budget",
    "Projection": "Forecast",
    "Fin projetée": "Forecast end",
    "Coût projeté à terminaison": "Estimate at completion",
    "Constat": "Finding",
    "Équipe": "Team",
    "Personne": "Person",
    "Rôle": "Role",
    "Entreprise": "Company",
    "Lecteur": "Reader",
    "Contributeur": "Contributor",
    "Pilote": "Portfolio lead",
    "Administrateur": "Administrator",
    "Et {n} autre(s) projet(s) en cours, à lire dans l'application.": (
        "And {n} more project(s) in progress, to read in the application."
    ),
}


def say(lang: str | None, text: str, **values) -> str:
    """Le libellé dans la langue de la personne ; un libellé sans anglais reste en français."""
    out = EN.get(text, text) if lang == "en" else text
    return out.format(**values) if values else out
