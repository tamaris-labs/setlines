"""Taille proposée selon le nombre de personnes, à la création d'une organisation (0.6.1, lot 9).

Seuils décidés le 30/11 : 1 à 20 Équipe, 21 à 150 Structure, plus de 150 Portefeuille ; non
renseigné : la règle de la 0.6.0 (public → Portefeuille, privé → Équipe). L'effectif n'est pas
gardé (aucune migration) et la taille reste un choix modifiable.
"""

import pytest

from app.organisation.modules import default_preset
from app.platform.platform import TenantIn


def new_org(c, name="Commune de Saint-Exemple", **extra):
    slug = name.lower().replace(" ", "-")
    body = {
        "name": name,
        "admin_email": f"dsi@{slug}.fr",
        "admin_name": "Claire Martin",
        **extra,
    }
    return c.post("/api/platform/tenants", json=body)


@pytest.mark.parametrize(
    ("headcount", "size"),
    [
        (1, "equipe"),
        (8, "equipe"),
        (20, "equipe"),
        (21, "structure"),
        (60, "structure"),
        (150, "structure"),
        (151, "portefeuille"),
        (400, "portefeuille"),
    ],
)
@pytest.mark.parametrize("sector", ["public", "private"])
def test_headcount_proposes_the_size_in_both_sectors(operator, sector, headcount, size):
    out = new_org(operator, sector=sector, headcount=headcount)
    assert out.status_code == 201, out.text
    assert out.json()["tenant"]["preset"] == size


@pytest.mark.parametrize(("sector", "size"), [("public", "portefeuille"), ("private", "equipe")])
def test_without_headcount_the_sector_rule_of_0_6_0_stays(operator, sector, size):
    out = new_org(operator, sector=sector)
    assert out.status_code == 201, out.text
    assert out.json()["tenant"]["preset"] == size
    other = new_org(operator, "Autre organisation", sector=sector, headcount=None)
    assert other.json()["tenant"]["preset"] == size


def test_the_chosen_size_wins_over_the_headcount(operator):
    out = new_org(operator, headcount=8, preset="portefeuille")
    assert out.json()["tenant"]["preset"] == "portefeuille"


@pytest.mark.parametrize("headcount", [0, -3, 10_000_000])
def test_an_absurd_headcount_is_refused(operator, headcount):
    assert new_org(operator, headcount=headcount).status_code == 422


def test_the_headcount_is_not_kept(operator):
    out = new_org(operator, headcount=60)
    assert "headcount" not in out.json()["tenant"]
    name = "Commune de Saint-Exemple"
    listed = next(t for t in operator.get("/api/platform/tenants").json() if t["name"] == name)
    assert "headcount" not in listed and listed["preset"] == "structure"


@pytest.mark.parametrize(
    "name", ["Julie Bernard", "Karim Benali", "Sophie Garnier", "Paul Mercier"]
)
def test_only_operators_create_an_organisation(as_user, name):
    """Profil par profil : hors opérateur, la création (effectif compris) est « introuvable »."""
    assert new_org(as_user(name), headcount=60).status_code == 404


def test_pure_rule():
    assert default_preset("public") == "portefeuille"
    assert default_preset("private", 60) == "structure"
    assert TenantIn(name="Abc", admin_email="a@b.fr", admin_name="Zoé", headcount=5).headcount == 5
