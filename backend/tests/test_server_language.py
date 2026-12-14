"""Notifications et courriels dans la langue de la personne (lot LB, rc.21, #167)."""

import ast
import re
from pathlib import Path

import pytest
from conftest import login
from sqlalchemy import select

from app.collaboration import notify as notify_module
from app.collaboration.notify import notify
from app.core import auth
from app.core.i18n import EN, t, translate
from app.models import Tenant, User

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize(
    ("fr", "en"),
    [
        ("D-12 : demande acceptée", "D-12: request accepted"),
        ("D-3 : le projet est créé", "D-3: the project has been created"),
        ("Invitation : COPIL de mars", "Invitation: COPIL de mars"),
        ("Voirie · 12/03/2027 à 14:30 · Salle 2", "Voirie · 12/03/2027 at 14:30 · Salle 2"),
        ("Voirie · par Julie Bernard · d'accord", "Voirie · by Julie Bernard · d'accord"),
        ("Arbitrage rendu : Option B", "Decision made: Option B"),
        ("Paul Mercier vous mentionne", "Paul Mercier mentioned you"),
        (
            "Votre demande « Wifi » est maintenant refusée.\n\nPas de budget cette année",
            "Your request “Wifi” is now rejected.\n\nPas de budget cette année",
        ),
    ],
)
def test_a_composed_text_is_recognised(fr, en):
    assert translate(fr, "en") == en
    assert translate(fr, "fr") == fr


def test_free_text_stays_as_written():
    assert translate("Réunion de chantier déplacée", "en") == "Réunion de chantier déplacée"
    assert translate(None, "en") is None


def _templates(call: ast.Call, names: tuple[str, ...]) -> list[str]:
    out = []
    for kw in call.keywords:
        if kw.arg not in names:
            continue
        value = kw.value
        if isinstance(value, ast.JoinedStr):
            out.append(
                "".join(
                    v.value if isinstance(v, ast.Constant) else "{}" for v in value.values
                ).strip()
            )
        elif isinstance(value, ast.Constant) and isinstance(value.value, str):
            out.append(value.value)
    return out


def test_every_notification_title_has_its_english():
    """Une nouvelle notification sans anglais est signalée ici : ajouter son modèle à
    `app/core/i18n.py` (EN)."""
    known = {re.sub(r"\{\w+\}", "{}", k) for k in EN}
    missing = []
    for path in APP.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "notify":
                for template in _templates(node, ("title",)):
                    if template not in known:
                        missing.append(f"{path.name} : {template}")
    assert missing == []


def _plant(db, name: str, *, urgent=False, language=None) -> None:
    with db() as s:
        user = s.scalar(select(User).where(User.name == name))
        user.language = language
        tenant = s.scalar(select(Tenant).where(Tenant.is_demo))
        notify(
            s,
            auth.get_settings(),
            tenant.id,
            user.id,
            key="test-lb",
            kind="action",
            title="Action confiée : Relancer le fournisseur",
            body="Voirie · échéance le 12/03/2027",
            urgent=urgent,
        )
        s.commit()


def test_the_centre_reads_in_the_language_of_the_screen(anonymous, db):
    _plant(db, "Julie Bernard")
    c = login(anonymous, "Julie Bernard")
    fr = c.get("/api/notifications").json()["items"]
    assert any(i["title"] == "Action confiée : Relancer le fournisseur" for i in fr)
    en = c.get("/api/notifications", headers={"X-Setline-Lang": "en"}).json()["items"]
    item = next(i for i in en if i["title"].startswith("Action assigned"))
    assert item["title"] == "Action assigned: Relancer le fournisseur"
    assert item["body"] == "Voirie · due 12/03/2027"


def test_an_urgent_email_follows_the_account_language(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notify_module, "send_mail", lambda *a, **k: sent.append(a))
    _plant(db, "Julie Bernard", urgent=True, language="en")
    _settings, _to, subject, body = sent[-1]
    assert subject == "[Setlines] Action assigned: Relancer le fournisseur"
    assert body.startswith("Voirie · due 12/03/2027")


def test_an_urgent_email_without_account_language_is_in_french(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notify_module, "send_mail", lambda *a, **k: sent.append(a))
    _plant(db, "Julie Bernard", urgent=True)
    assert sent[-1][2] == "[Setlines] Action confiée : Relancer le fournisseur"


def test_the_digest_follows_the_account_language(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notify_module, "send_mail", lambda *a, **k: sent.append(a))
    _plant(db, "Julie Bernard", language="en")
    with db() as s:
        notify_module.send_digests(s, auth.get_settings())
    mine = [m for m in sent if "Action assigned: Relancer le fournisseur" in m[3]]
    assert mine and mine[0][2].startswith("[Setlines] Your summary: ")
    assert "Here is what happened in Setlines" in mine[0][3]


def test_every_email_template_is_translated():
    """Les modèles des courriels ont tous leur anglais, et le même jeu de valeurs."""
    for fr, en in EN.items():
        assert set(re.findall(r"\{(\w+)\}", fr)) == set(re.findall(r"\{(\w+)\}", en)), fr
    assert t("en", "Votre lien de connexion à Setlines") == "Your Setlines sign-in link"
    assert t("fr", "Votre lien de connexion à Setlines") == "Votre lien de connexion à Setlines"
