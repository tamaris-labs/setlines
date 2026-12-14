"""Exports protégés des formules (0.5.3, lot 4, a) : la fonction commune, des points d'écriture
réels, et un contrôle sur tout `app/` qui refuse un classeur enregistré ou un CSV écrit ailleurs
que dans `app/core/cells.py`, pour qu'un export ajouté plus tard ne passe pas à côté."""

import io
import re
from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from app.core.cells import csv_text, safe, workbook_bytes

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize(
    ("value", "out"),
    [
        ("=1+1", "'=1+1"),
        ("-2+3", "'-2+3"),
        ("+33 6 12", "'+33 6 12"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\tcmd", "'\tcmd"),
        ("\nligne", "'\nligne"),
        ("-12,5", "-12,5"),
        ("+3 %", "+3 %"),
        ("-5", "-5"),
        ("Portail citoyen", "Portail citoyen"),
        (-5, -5),
        (12.5, 12.5),
        (date(2026, 11, 29), date(2026, 11, 29)),
        (None, None),
    ],
)
def test_safe_prefixes_formulas_and_keeps_numbers(value, out):
    assert safe(value) == out


def test_a_workbook_keeps_numbers_and_dates_and_neutralises_text():
    book = Workbook()
    book.active.append(["=1+1", "-2+3", -5, "-12,5", date(2026, 11, 29)])
    sheet = load_workbook(io.BytesIO(workbook_bytes(book))).active
    row = [c.value for c in sheet[1]]
    assert row[:4] == ["'=1+1", "'-2+3", -5, "-12,5"]
    assert row[4].date() == date(2026, 11, 29)
    assert all(c.data_type != "f" for c in sheet[1])


def test_a_csv_neutralises_text_before_quoting():
    text = csv_text([["=1+1", "a;b", -5, "-12,5"]])
    assert text.strip() == '\'=1+1;"a;b";-5;-12,5'


def test_the_saved_view_export_writes_formulas_as_text(as_user):
    out = as_user("Thomas Roux").post(
        "/api/views/export",
        json={"title": "=HYPERLINK(1)", "columns": ["Projet"], "rows": [["=1+1"], ["-2+3"]]},
    )
    sheet = load_workbook(io.BytesIO(out.content)).active
    values = [c.value for row in sheet.iter_rows() for c in row if c.value]
    assert "'=HYPERLINK(1)" in values and "'=1+1" in values and "'-2+3" in values


def test_the_privacy_export_goes_through_the_common_point(as_user):
    from app.core import privacy

    assert "workbook_bytes" in Path(privacy.__file__).read_text(encoding="utf-8")


WRITES = re.compile(r"\bcsv\.(writer|DictWriter)\(|\b(book|wb|workbook|sheet_book)\.save\(")


def test_no_workbook_nor_csv_is_written_outside_the_common_point():
    offenders = []
    for path in APP.rglob("*.py"):
        if path.name == "cells.py" and path.parent.name == "core":
            continue
        text = path.read_text(encoding="utf-8")
        if WRITES.search(text) or ("openpyxl" in text and re.search(r"\.save\(\w*\)", text)):
            offenders.append(str(path.relative_to(APP)))
    assert offenders == [], offenders
