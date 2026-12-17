"""Lecture d'un fichier Excel de budget (0.5.1, lot 1) et modèle à télécharger.

- **Valeurs seules** (`openpyxl`, `read_only`, `data_only`) : une formule sans valeur calculée
  (fichier produit par un programme, jamais ouvert dans Excel) est refusée en le disant.
- **5 Mo et 5 000 lignes au plus** ; un classeur qui se décompresse au-delà de 60 Mo est refusé
  (archive piégée). Le fichier est lu en mémoire puis jeté : rien n'est gardé.
- Trois feuilles reconnues à leur nom (« Lignes », « Commandes », « Factures »), colonnes à leur
  en-tête (sans accents ni majuscules) ; une colonne inconnue est ignorée sans être lue.
- Aucun contact de fournisseur ni nom de personne n'est demandé par le modèle.
- 1.1.6 (revue externe B du 15/12) : le taux de TVA lit « 5,5 % » et le format pourcentage
  d'Excel (0,055 affiché 5,5 %) ; un taux illisible refuse la ligne, une cellule vide garde le
  taux par défaut. Une date est entière (« 2026-03-07 à confirmer » est refusée). Une référence
  a 80 caractères au plus.
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
MAX_UNZIPPED = 60 * 1024 * 1024

KINDS = ("lines", "orders", "invoices")
SHEETS = {"lines": "Lignes", "orders": "Commandes", "invoices": "Factures"}
SHEET_NAMES = {"lignes": "lines", "commandes": "orders", "factures": "invoices"}

#: Colonnes reconnues, par feuille : clé → en-têtes admis (normalisés)
COLUMNS: dict[str, dict[str, tuple[str, ...]]] = {
    "lines": {
        "ref": ("reference", "ref"),
        "project": ("projet", "projet facultatif"),
        "section": ("section",),
        "year": ("exercice",),
        "label": ("libelle",),
        "amount": ("montant ttc", "montant ht", "montant"),
        "chapter": ("chapitre",),
        "nature": ("nature",),
        "function": ("fonction",),
    },
    "orders": {
        "ref": ("reference", "ref"),
        "project": ("projet", "projet facultatif"),
        "line": ("ligne", "ligne sa reference", "ligne de budget"),
        "number": ("n", "no", "numero", "numero de commande"),
        "label": ("libelle",),
        "supplier": ("fournisseur", "fournisseur nom ou siret"),
        "contract": (
            "marche",
            "marche n facultatif",
            "marche facultatif",
            "contrat",
            "contrat n facultatif",
        ),
        "amount": ("montant ttc", "montant ht", "montant"),
        "vat": ("tva %", "tva", "taux de tva"),
        "date": ("date", "date de commande"),
        "year": ("exercice", "exercice facultatif"),
    },
    "invoices": {
        "ref": ("reference", "ref"),
        "order": ("commande", "commande sa reference"),
        "number": ("n", "no", "numero", "numero de facture"),
        "amount": ("montant ttc", "montant ht", "montant"),
        "vat": ("tva %", "tva", "tva % facultatif", "taux de tva"),
        "date": ("date", "date de facture"),
        "paid": ("payee le", "payee le facultatif", "mandatee le", "date de paiement"),
    },
}


class ReadError(ValueError):
    """Fichier illisible : le message est montré tel quel."""


@dataclass
class Row:
    kind: str
    number: int  # numéro de ligne dans la feuille (en-tête = 1)
    values: dict[str, object] = field(default_factory=dict)
    error: str | None = None
    #: Colonnes dont la cellule est au format pourcentage d'Excel (0,055 affiché 5,5 %)
    percent: set[str] = field(default_factory=set)


def normalize(text: object) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"[_\-./()°:,]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def blank(v: object) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _open(content: bytes, data_only: bool):
    try:
        return load_workbook(io.BytesIO(content), read_only=True, data_only=data_only)
    except Exception as error:  # fichier corrompu, chiffré, autre format
        raise ReadError("Fichier Excel illisible : enregistrez-le au format .xlsx") from error


def read_book(content: bytes) -> list[Row]:
    """Les lignes des trois feuilles, dans l'ordre Lignes, Commandes, Factures."""
    if len(content) > MAX_BYTES:
        raise ReadError("Fichier trop lourd : 5 Mo au plus")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise ReadError("Classeur trop volumineux une fois ouvert")
    except zipfile.BadZipFile as error:
        raise ReadError("Fichier Excel illisible : enregistrez-le au format .xlsx") from error
    values, formulas = _open(content, True), _open(content, False)
    found = {SHEET_NAMES[normalize(n)]: n for n in values.sheetnames if normalize(n) in SHEET_NAMES}
    if not found:
        raise ReadError(
            "Aucune feuille « Lignes », « Commandes » ou « Factures » : partez du modèle"
        )
    rows: list[Row] = []
    for kind in KINDS:
        if kind in found:
            rows += _sheet(kind, values[found[kind]], formulas[found[kind]], len(rows))
    values.close()
    formulas.close()
    return rows


def _sheet(kind: str, ws, wf, already: int) -> list[Row]:
    # Les cellules, pas seulement leurs valeurs : leur format dit si 0,055 est un pourcentage
    cells_of = ws.iter_rows(max_row=MAX_ROWS + 2)
    forms = wf.iter_rows(values_only=True, max_row=MAX_ROWS + 2)
    first = next(cells_of, None)
    next(forms, None)
    if first is None:
        return []
    head = tuple(getattr(c, "value", None) for c in first)
    names = [normalize(h) if not blank(h) else "" for h in head]
    cols: dict[str, int] = {}
    for key, words in COLUMNS[kind].items():
        i = next((i for i, n in enumerate(names) if n in words and i not in cols.values()), None)
        if i is not None:
            cols[key] = i
    out: list[Row] = []
    for number, (raw, frow) in enumerate(zip(cells_of, forms, strict=False), start=2):
        row = tuple(getattr(c, "value", None) for c in raw)
        cells = {k: (row[i] if i < len(row) else None) for k, i in cols.items()}
        if all(blank(v) for v in cells.values()):
            continue
        if already + len(out) >= MAX_ROWS:
            # Texte fixe, traduit par l'interface (1.2.1) : MAX_ROWS = 5000
            raise ReadError("Fichier trop long : 5 000 lignes au plus")
        percent = {k for k, i in cols.items() if i < len(raw) and is_percent(_format(raw[i]))}
        r = Row(kind, number, cells, percent=percent)
        for k, i in cols.items():
            f = frow[i] if i < len(frow) else None
            if cells[k] is None and isinstance(f, str) and f.startswith("="):
                r.error = (
                    f"Colonne « {head[i]} » : formule sans valeur calculée ; ouvrez et "
                    "enregistrez le fichier dans Excel, puis réessayez"
                )
                break
        out.append(r)
    return out


def _format(cell: object) -> str:
    return str(getattr(cell, "number_format", "") or "")


def is_percent(number_format: str) -> bool:
    """Format pourcentage d'Excel (la valeur est multipliée par 100 à l'affichage) : un « % »
    hors texte entre guillemets et hors caractère échappé (`0.00"%"` ou `0\\%` n'en sont pas)."""
    return "%" in re.sub(r'"[^"]*"|\\.', "", number_format)


# --- Valeurs ---


def text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        v = int(v)
    return str(v).strip()


def amount(v: object) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return float(v)
    s = re.sub(r"[\s  €]", "", text(v)).replace(",", ".")
    try:
        return float(s) if s else None
    except ValueError:
        return None


def vat_rate(v: object, percent: bool = False) -> float | None:
    """Taux de TVA en % : « 5,5 % », « 5,5 », 5.5, ou 0,055 dans une cellule au format
    pourcentage (`percent`). Vide : None (le taux par défaut s'applique). Illisible, hors de 0 à
    100 ou à plus de deux décimales (0,055 sans format pourcentage) : ValueError, jamais un taux
    deviné. 0,5 reste 0,5 % : rien n'est multiplié par 100 sans le format de la cellule."""
    if blank(v):
        return None
    if isinstance(v, bool):
        raise ValueError("TVA illisible : un taux en %, par exemple 5,5 % ou 20")
    if isinstance(v, int | float):
        n = float(v) * 100 if percent else float(v)
    else:
        s = re.sub(r"[\s\u00a0\u202f]", "", text(v)).replace(",", ".")
        if s.endswith("%"):
            s = s[:-1]
        try:
            n = float(s)
        except ValueError as error:
            raise ValueError(
                f"TVA illisible (« {text(v)} ») : un taux en %, par exemple 5,5 % ou 20"
            ) from error
    n = round(n, 6)
    if not math.isfinite(n) or not 0 <= n <= 100:
        raise ValueError("Taux de TVA hors limites (de 0 à 100 %)")
    if round(n, 2) != n:
        raise ValueError(
            "TVA illisible : deux décimales au plus (écrivez 5,5 %, ou 0,055 au format pourcentage)"
        )
    return n


def year(v: object) -> int | None:
    n = amount(v)
    return int(n) if n is not None and n == int(n) and 2000 <= n <= 2100 else None


#: Date ISO entière ; un horodatage (heure, fuseau) est admis, aucun texte après
ISO_DAY = (
    r"^(\d{4})-(\d{2})-(\d{2})"
    r"(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$"
)


def day(v: object) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = text(v)
    for pattern, order in (
        # Date entière, horodatage admis ; rien d'autre après (« à confirmer » est refusé)
        (ISO_DAY, "ymd"),
        (r"^(\d{2})/(\d{2})/(\d{4})$", "dmy"),
    ):
        m = re.match(pattern, s)
        if m:
            a, b, c = (int(x) for x in m.groups())
            try:
                return date(a, b, c) if order == "ymd" else date(c, b, a)
            except ValueError:
                return None
    return None


SECTIONS = {
    "investissement": "investment",
    "invest": "investment",
    "capex": "investment",
    "fonctionnement": "operating",
    "fonct": "operating",
    "opex": "operating",
}


def section(v: object) -> str | None:
    return SECTIONS.get(normalize(text(v)))


# --- Modèle à télécharger ---

GUIDE = (
    "Import du budget : mode d'emploi",
    "",
    "Trois feuilles, reliées par leur référence : « Lignes » (le prévu), « Commandes » "
    "(l'engagé), « Factures » (le réalisé).",
    "Chaque élément porte une référence unique, la vôtre (celle de votre logiciel de finances). "
    "Réimporter le même fichier met à jour, sans doubler.",
    "Un élément saisi à la main dans Setlines (sans référence) n'est jamais touché ; rien n'est "
    "supprimé par un import.",
    "Colonne « Projet » : vide, le projet d'où vous importez ; sinon le nom exact du projet.",
    "Une commande vise sa ligne par la référence de la ligne ; une facture, sa commande.",
    "Fournisseur : son nom ou son SIRET, tel qu'il est dans Achats. Un fournisseur inconnu fait "
    "refuser la commande : créez-le d'abord.",
    "Montants {unit}. Dates au format jj/mm/aaaa. TVA en % (5,5 % ou 20) ; vide, 20 % pour "
    "une commande et le taux de sa commande pour une facture. Exercice de la commande : vide, "
    "celui de sa ligne, à défaut l'année de la commande.",
    "L'import se fait en deux temps : un essai à blanc qui dit ligne à ligne ce qui serait créé, "
    "mis à jour ou refusé, puis la confirmation.",
    "5 Mo et 5 000 lignes au plus. Les colonnes en trop sont ignorées.",
)


def _headers(sector: str) -> dict[str, list[str]]:
    unit = "TTC" if sector == "public" else "HT"
    return {
        "lines": [
            "Référence",
            "Projet (facultatif)",
            "Section",
            "Exercice",
            "Libellé",
            f"Montant {unit}",
            # Imputation comptable des collectivités : chapitre, nature, fonction
            *(["Chapitre", "Nature", "Fonction"] if sector == "public" else []),
        ],
        "orders": [
            "Référence",
            "Ligne (sa référence)",
            "N°",
            "Libellé",
            "Fournisseur (nom ou SIRET)",
            "Marché (n°, facultatif)" if sector == "public" else "Contrat (n°, facultatif)",
            f"Montant {unit}",
            "TVA %",
            "Date",
            "Exercice (facultatif)",
            "Projet (facultatif)",
        ],
        "invoices": [
            "Référence",
            "Commande (sa référence)",
            "N°",
            f"Montant {unit}",
            "TVA % (facultatif)",
            "Date",
            "Payée le (facultatif)",
        ],
    }


def template(sector: str, year_now: int) -> Workbook:
    public = sector == "public"
    inv, ope = ("Investissement", "Fonctionnement") if public else ("CAPEX", "OPEX")
    examples = {
        "lines": [
            ["L-001", "", inv, year_now, "Matériel", 12000, *(["21", "", ""] if public else [])]
        ],
        "orders": [
            [
                "C-001",
                "L-001",
                "BC-001",
                "Achat du matériel",
                "Nom du fournisseur",
                "",
                6000,
                20,
                date(year_now, 3, 1),
                "",
            ]  # fmt: skip
        ],
        "invoices": [["F-001", "C-001", "FA-001", 6000, "", date(year_now, 4, 1), ""]],
    }
    book = Workbook()
    guide = book.active
    guide.title = "Mode d'emploi"
    unit = "toutes taxes comprises (TTC)" if public else "hors taxes (HT)"
    for i, line in enumerate(GUIDE, start=1):
        guide.cell(i, 1, line.format(unit=unit))
    guide["A1"].font = Font(bold=True, size=13)
    guide.column_dimensions["A"].width = 110
    bold, fill = Font(bold=True), PatternFill("solid", fgColor="EEF2F5")
    headers = _headers(sector)
    for kind in KINDS:
        ws = book.create_sheet(SHEETS[kind])
        ws.append(headers[kind])
        for c in ws[1]:
            c.font, c.fill = bold, fill
            ws.column_dimensions[c.column_letter].width = max(14, len(str(c.value)) + 4)
        for row in examples[kind]:
            ws.append(row)
        for c in ws[2]:
            if isinstance(c.value, date):
                c.number_format = "DD/MM/YYYY"
        ws.freeze_panes = "A2"
        if kind == "lines":
            check = DataValidation(type="list", formula1=f'"{inv},{ope}"', allow_blank=False)
            ws.add_data_validation(check)
            check.add(f"C2:C{MAX_ROWS + 1}")
    return book
