"""1.1.7 : HT + TVA = TTC au centime (revue externe B du 15/12, B06).

Le montant saisi fait référence, arrondi au centime ; l'autre se calcule en décimal, arrondi au
centime le plus proche (demi vers le haut) ; la TVA est la différence des deux.
"""

from decimal import Decimal

import pytest

from app.budget.rules import vat_split


def cents(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


def test_reported_case():
    """10 000,55 € HT à 10 % : 1 000,06 € de TVA, 11 000,61 € TTC (demi vers le haut)."""
    assert vat_split(10000.55, 10, "HT") == {"ht": 10000.55, "vat": 1000.06, "ttc": 11000.61}


@pytest.mark.parametrize("unit", ["HT", "TTC"])
@pytest.mark.parametrize("rate", [0, 2.1, 5.5, 10, 20])
def test_ht_plus_vat_is_ttc(unit, rate):
    for k in range(0, 200_000, 997):
        amount = k / 100 + 0.005 * (k % 3)
        split = vat_split(amount, rate, unit)
        assert cents(split["ht"]) + cents(split["vat"]) == cents(split["ttc"]), (amount, split)


def test_the_entered_amount_is_kept():
    assert vat_split(1055, 5.5, "TTC")["ttc"] == 1055.0
    assert vat_split(1000.01, 20, "HT")["ht"] == 1000.01


def test_known_values_are_unchanged():
    assert vat_split(1200, 20, "TTC") == {"ht": 1000.0, "vat": 200.0, "ttc": 1200.0}
    assert vat_split(1000, 20, "HT") == {"ht": 1000.0, "vat": 200.0, "ttc": 1200.0}
    assert vat_split(500, 0, "TTC") == {"ht": 500.0, "vat": 0.0, "ttc": 500.0}
