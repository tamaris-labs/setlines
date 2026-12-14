"""Achats et marchés, lecture de direction (balayage 1.0.7, ajout 1.0.8) : l'élu, lecteur de sa
délégation, lit les montants des marchés (D8, 0.1.9 : voulu), mais seulement la part de ses
projets, comme un pilote de direction (R3, 0.2.1). La DGS, lectrice de toute l'organisation, lit
le marché entier. Personne n'écrit."""

ELU = "Bernard Lacroix"
DGS = "Hélène Vidal"


def _rounded(x):
    return round(x or 0.0, 2)


def test_elected_reads_only_the_share_of_his_delegation(as_user):
    whole = {c["id"]: c for c in as_user(DGS).get("/api/procurement").json()["contracts"]}
    out = as_user(ELU).get("/api/procurement").json()
    assert out["can_see_amounts"] and not out["can_manage"]
    seen_partial = False
    for c in out["contracts"]:
        # Rien d'agrégé hors de sa délégation : le consommé est la somme de ses projets
        assert c["others"] == 0, c["reference"]
        assert _rounded(c["consumed"]) == _rounded(sum(p["committed"] for p in c["projects"]))
        full = whole[c["id"]]
        if full["others"] or len(full["projects"]) > len(c["projects"]):
            seen_partial = True
            assert c["partial"] and c["consumed"] <= full["consumed"], c["reference"]
    assert seen_partial, "la démonstration doit avoir un marché partagé hors de sa délégation"


def test_senior_management_reads_whole_contracts(as_user):
    out = as_user(DGS).get("/api/procurement").json()
    assert out["can_see_amounts"] and not out["can_manage"]
    assert not any(c["partial"] for c in out["contracts"])
