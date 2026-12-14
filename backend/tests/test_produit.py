"""Nom affiché regroupé (1.1.0, propriétaire, 13/12 : « Usages techniques »).

Les usages techniques lisent `app.core.produit.PRODUIT`. Si le nom change, ce test liste les
fichiers du serveur qui écrivent encore l'ancien nom : textes traduits, aide, messages à reprendre
par remplacement.
"""

from pathlib import Path

from app.core.produit import PRODUIT
from app.governance.ical import PRODID
from app.identity.second_factor import ISSUER

APP = Path(__file__).resolve().parents[1] / "app"
NOM_ECRIT = "Setlines"


def test_usages_techniques_lisent_la_constante():
    assert ISSUER == PRODUIT
    assert PRODID == f"-//{PRODUIT}//Agenda//FR"


def test_aucun_texte_ne_garde_un_autre_nom():
    if PRODUIT == NOM_ECRIT:
        return
    restants = sorted(
        str(p.relative_to(APP))
        for p in APP.rglob("*.py")
        if p.name != "produit.py" and NOM_ECRIT in p.read_text(encoding="utf-8")
    )
    assert restants == [], f"textes à renommer de {NOM_ECRIT} en {PRODUIT} : {restants}"
