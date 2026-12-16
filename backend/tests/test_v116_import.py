"""Import du budget, revue externe B du 15/12 (1.1.6) : taux de TVA (B04), dates annotées (B05),
références trop longues (B17), facture d'une commande soldée (B18)."""

from __future__ import annotations

import io
from datetime import date

import pytest
from openpyxl import load_workbook
from test_rights import named
from test_v051 import M365, _book, _send

from app.budget import import_read as rd

# --- B04 : taux de TVA ---


@pytest.mark.parametrize(
    ("cell", "percent", "expected"),
    [
        ("5,5 %", False, 5.5),
        ("5,5%", False, 5.5),
        ("5,5", False, 5.5),
        ("20", False, 20.0),
        (20, False, 20.0),
        (5.5, False, 5.5),
        ("0,5 %", False, 0.5),
        (0.5, False, 0.5),  # un taux réel de 0,5 % n'est pas multiplié par 100
        (0.055, True, 5.5),  # cellule au format pourcentage d'Excel
        (0.2, True, 20.0),
        (0, False, 0.0),
        (None, False, None),
        ("  ", False, None),
    ],
)
def test_vat_rate_reads_the_percent_sign_and_the_cell_format(cell, percent, expected):
    assert rd.vat_rate(cell, percent=percent) == expected


@pytest.mark.parametrize("cell", ["abc", "vingt", "5,5 % à vérifier", "%", 0.055, "0,055"])
def test_an_unreadable_vat_rate_is_refused(cell):
    with pytest.raises(ValueError):
        rd.vat_rate(cell)


def test_only_a_real_percent_format_multiplies_by_100():
    assert rd.is_percent("0%") and rd.is_percent("0.0%") and rd.is_percent("0.00%;[Red]-0.00%")
    assert not rd.is_percent('0.00"%"') and not rd.is_percent("0\\%")
    assert not rd.is_percent("General") and not rd.is_percent("")


def _with_percent_format(content: bytes, sheet: str, cell: str) -> bytes:
    wb = load_workbook(io.BytesIO(content))
    wb[sheet][cell].number_format = "0.0%"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _order(ref, vat, amount=1_000):
    return (ref, "", f"BC-{ref}", "Licences", "", "", amount, vat, date(2027, 2, 1), "")


def test_import_keeps_the_vat_rate_written_with_a_percent_sign(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, M365)["id"]
    content = _book(
        orders=[_order("C-TVA-1", "5,5 %"), _order("C-TVA-2", "abc"), _order("C-TVA-3", "")],
        invoices=[("F-TVA-1", "C-TVA-1", "FA-TVA-1", 100, "", date(2027, 3, 1), "")],
    )
    # Le taux 0,055 au format pourcentage d'Excel, troisième commande (colonne H)
    content = _with_percent_format(content, "Commandes", "H4")
    wb = load_workbook(io.BytesIO(content))
    wb["Commandes"]["H4"] = 0.055
    out = io.BytesIO()
    wb.save(out)
    rows = _send(julie, m365, out.getvalue(), apply=True).json()["rows"]
    by_ref = {r["reference"]: r for r in rows}
    assert by_ref["C-TVA-1"]["status"] == "created"
    assert by_ref["C-TVA-2"]["status"] == "refused"
    assert "TVA illisible" in by_ref["C-TVA-2"]["detail"]
    assert by_ref["C-TVA-3"]["status"] == "created"
    orders = {
        o["external_ref"]: o for o in julie.get(f"/api/projects/{m365}/budget").json()["orders"]
    }
    assert float(orders["C-TVA-1"]["vat_rate"]) == 5.5
    assert float(orders["C-TVA-3"]["vat_rate"]) == 5.5
    # La facture sans taux reprend celui de sa commande, lu juste
    assert float(orders["C-TVA-1"]["invoices"][0]["vat_rate"]) == 5.5


def test_an_empty_vat_rate_keeps_the_documented_default(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, M365)["id"]
    rows = _send(julie, m365, _book(orders=[_order("C-TVA-V", None)]), apply=True).json()["rows"]
    assert rows[0]["status"] == "created"
    orders = julie.get(f"/api/projects/{m365}/budget").json()["orders"]
    assert float(next(o for o in orders if o["external_ref"] == "C-TVA-V")["vat_rate"]) == 20


# --- B05 : dates ---


def test_an_annotated_date_is_refused():
    assert rd.day("2026-03-07") == date(2026, 3, 7)
    assert rd.day("07/03/2026") == date(2026, 3, 7)
    assert rd.day("2026-03-07 10:30:00") == date(2026, 3, 7)  # horodatage admis
    assert rd.day("2026-03-07T10:30") == date(2026, 3, 7)
    assert rd.day("2026-03-07T00:00:00Z") == date(2026, 3, 7)
    assert rd.day("2026-03-07T00:00:00+01:00") == date(2026, 3, 7)
    assert rd.day("2026-03-07 à confirmer") is None
    assert rd.day("2026-03-07x") is None
    assert rd.day("07/03/2026 à confirmer") is None


# --- B17 : références ---


def test_a_reference_longer_than_80_characters_is_refused(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, M365)["id"]
    long_a, long_b = "L-" + "x" * 78 + "A", "L-" + "x" * 78 + "B"
    exact = "L-" + "y" * 78
    content = _book(
        lines=[
            (long_a, "", "Investissement", 2027, "Première", 1_000),
            (long_b, "", "Investissement", 2027, "Seconde", 1_000),
            (exact, "", "Investissement", 2027, "Juste 80", 1_000),
        ]
    )
    rows = _send(julie, m365, content).json()["rows"]
    assert [r["status"] for r in rows] == ["refused", "refused", "created"]
    assert "80 caractères au plus" in rows[0]["detail"]
    assert "déjà vue" not in rows[1]["detail"]


# --- B18 : facture d'une commande soldée ---


def test_an_imported_invoice_of_a_closed_order_keeps_its_amount(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, M365)["id"]
    lines = [("L-SOLDE", "", "Investissement", 2027, "Ligne", 1_000)]
    orders = [("C-SOLDE", "L-SOLDE", "BC-SOLDE", "Commande", "", "", 100, 20, date(2027, 2, 1), "")]

    def invoice(amount, paid="", vat=""):
        return [("F-SOLDE", "C-SOLDE", "FA-SOLDE", amount, vat, date(2027, 3, 1), paid)]

    # Facture à 10 %, autre taux que sa commande (20 %)
    done = _send(julie, m365, _book(lines, orders, invoice(60, vat=10)), apply=True).json()
    assert done["applied"], done
    order = next(
        o
        for o in julie.get(f"/api/projects/{m365}/budget").json()["orders"]
        if o["external_ref"] == "C-SOLDE"
    )
    assert julie.patch(f"/api/orders/{order['id']}", json={"status": "closed"}).status_code == 200
    # Montant porté à 90 sur la commande soldée : refusé, comme à l'écran
    rows = _send(julie, m365, _book(lines, orders, invoice(90)), apply=True).json()["rows"]
    refused = next(r for r in rows if r["reference"] == "F-SOLDE")
    assert refused["status"] == "refused" and "soldée" in refused["detail"]
    # La date de paiement seule reste modifiable, TVA vide comprise (le taux de la facture reste)
    rows = _send(
        julie, m365, _book(lines, orders, invoice(60, date(2027, 4, 2))), apply=True
    ).json()["rows"]
    paid = next(r for r in rows if r["reference"] == "F-SOLDE")
    assert paid["status"] == "updated" and "paiement" in paid["detail"]
    after = next(
        o
        for o in julie.get(f"/api/projects/{m365}/budget").json()["orders"]
        if o["external_ref"] == "C-SOLDE"
    )
    assert after["invoices"][0]["amount"] == 60
    assert after["invoices"][0]["paid_on"] == "2027-04-02"
    assert after["invoices"][0]["vat_rate"] == 10
