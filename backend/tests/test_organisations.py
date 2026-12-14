"""Plusieurs organisations sur un même serveur (audit du 27 octobre, T-05, T-06, suite de T-01)."""

import pytest

from app.identity.security import limiter
from app.models import AccountType, Membership, SsoProvider, Tenant, User


@pytest.fixture()
def second_org(db):
    """Julie Bernard est aussi membre d'une autre organisation, qui a sa connexion unique."""
    with db() as s:
        other = Tenant(name="Agglomération témoin")
        s.add_all([other, Tenant(name="Ville témoin")])  # serveur de plusieurs organisations
        s.flush()
        julie = s.query(User).filter(User.name == "Julie Bernard").one()
        s.add(Membership(tenant_id=other.id, user_id=julie.id, account_type=AccountType.member))
        for tenant, label, domain in (
            (other.id, "Annuaire de l'agglo", "agglo-temoin.fr"),
            (s.query(Tenant).filter(Tenant.is_demo).one().id, "Microsoft", "demo.setline.fr"),
        ):
            s.add(
                SsoProvider(
                    tenant_id=tenant,
                    kind="oidc",
                    label=label,
                    issuer="https://idp.exemple.fr",
                    client_id="x",
                    allowed_domains=domain,
                    enabled=True,
                )
            )
        s.commit()
        return other.id


def test_shared_login_page_shows_no_customer_list(anonymous, second_org):
    """Serveur partagé : aucun bouton sans adresse ; ceux du domaine de l'adresse saisie.

    (Un serveur d'une seule organisation, démonstration mise à part, les montre d'emblée :
    tests/test_sso.py.)
    """
    assert anonymous.get("/api/auth/sso").json() == []
    found = anonymous.get("/api/auth/sso", params={"email": "x@agglo-temoin.fr"}).json()
    assert [b["label"] for b in found] == ["Annuaire de l'agglo"]
    assert anonymous.get("/api/auth/sso", params={"email": "x@ailleurs.fr"}).json() == []


def test_a_person_switches_organisation(as_user, second_org):
    julie = as_user("Julie Bernard")
    me = julie.get("/api/auth/me").json()
    assert [o["name"] for o in me["organisations"]] == [
        "Agglomération témoin",
        "Commune de démonstration",
    ]
    assert (
        next(o for o in me["organisations"] if o["current"])["name"] == "Commune de démonstration"
    )
    demo_projects = julie.get("/api/projects").json()
    assert demo_projects
    moved = julie.post("/api/auth/organisation", json={"tenant_id": str(second_org)})
    assert moved.status_code == 200, moved.text
    assert moved.json()["tenant"] == "Agglomération témoin"
    # Rien de la commune ne suit dans l'autre organisation
    assert julie.get("/api/auth/me").json()["tenant"] == "Agglomération témoin"
    assert julie.get("/api/projects").json() == []


def test_no_switch_into_an_organisation_one_does_not_belong_to(as_user, second_org):
    thomas = as_user("Thomas Roux")
    assert len(thomas.get("/api/auth/me").json()["organisations"]) == 1
    refused = thomas.post("/api/auth/organisation", json={"tenant_id": str(second_org)})
    assert refused.status_code == 404
    assert thomas.get("/api/auth/me").json()["tenant"] == "Commune de démonstration"


def _verify_target(link: str) -> str:
    """Adresse vers laquelle le lien de connexion renvoie la personne."""
    from conftest import open_link
    from fastapi.testclient import TestClient

    from app.main import app as application

    answer = open_link(TestClient(application), link)
    assert answer.status_code == 303
    return answer.headers["location"]


def _link_for(db, settings, name: str) -> str:
    from app.core.auth import login_link

    with db() as s:
        user = s.query(User).filter(User.name == name).one()
        link = login_link(s, settings, user)
        s.commit()
        return link


def test_link_with_several_organisations_asks_which_one(anonymous, db, settings, second_org):
    """Le lien mène à l'écran de choix, pas dans une organisation par défaut."""
    assert _verify_target(_link_for(db, settings, "Julie Bernard")).endswith("/#/?choix")


def test_link_with_one_organisation_goes_straight_in(anonymous, db, settings, second_org):
    assert _verify_target(_link_for(db, settings, "Thomas Roux")).endswith("/#/?accueil")


def test_choice_after_link_lists_only_own_organisations(anonymous, db, settings, second_org):
    from conftest import link_login

    julie = link_login(_link_for(db, settings, "Julie Bernard"))
    names = [o["name"] for o in julie.get("/api/auth/me").json()["organisations"]]
    assert names == ["Agglomération témoin", "Commune de démonstration"]  # pas « Ville témoin »
    moved = julie.post("/api/auth/organisation", json={"tenant_id": str(second_org)})
    assert moved.status_code == 200
    assert julie.get("/api/projects").json() == []


def test_login_limit_is_shared_between_processes(anonymous):
    """La limite tient même quand le compteur en mémoire d'un processus repart de zéro."""
    limiter.reset()
    body = {"email": "quelqu.un@exemple.fr"}
    codes = [anonymous.post("/api/auth/login", json=body).status_code for _ in range(5)]
    assert codes == [200] * 5
    limiter.reset()  # un autre processus, ou un redémarrage
    assert anonymous.post("/api/auth/login", json=body).status_code == 429
    limiter.reset()
