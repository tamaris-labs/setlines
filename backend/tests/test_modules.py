"""Fonctions de l'organisation (lot V) : préréglages, affichage seulement, droits inchangés."""

import pytest
from conftest import SOCLE_OFF

from app.organisation.modules import PRO_DEFAULT_OFF  # modules Pro de la 0.6.0, coupés par défaut


def test_presets_hide_modules_without_changing_rights(client, as_user, db):
    from app.models import Tenant

    with db() as s:  # une organisation réelle (la démonstration se règle par visiteur)
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    assert client.get("/api/auth/me").json()["hidden_modules"] == sorted(
        PRO_DEFAULT_OFF | SOCLE_OFF
    )
    out = client.put("/api/admin/modules", json={"preset": "equipe"})
    assert out.status_code == 200, out.text
    assert out.json()["preset"] == "equipe" and "peak" in out.json()["hidden"]
    me = client.get("/api/auth/me").json()
    assert "peak" in me["hidden_modules"] and "plan" in me["hidden_modules"]
    # Masquer n'est pas interdire : l'API répond comme avant
    assert client.get("/api/peak").status_code == 200
    # Personnalisé : une liste exacte, les inconnus ignorés
    custom = client.put("/api/admin/modules", json={"hidden": ["peak", "inconnu"]}).json()
    # Liste exacte : les fonctions Pro qu'elle ne masque pas sont montrées
    assert custom["preset"] == "personnalise" and custom["hidden"] == sorted({"peak"} | SOCLE_OFF)
    # Les fonctions Pro montrées par la liste exacte le restent : la taille ne les recoupe pas
    portfolio = client.put("/api/admin/modules", json={"preset": "portefeuille"}).json()
    assert portfolio["hidden"] == sorted(SOCLE_OFF)


def test_only_the_administration_chooses(as_user):
    for name in ("Julie Bernard", "Thomas Roux", "Karim Benali"):
        person = as_user(name)
        assert person.put("/api/admin/modules", json={"preset": "equipe"}).status_code == 403
        assert person.put("/api/admin/modules", json={"gestion": False}).status_code == 403
        assert person.get("/api/admin/modules").status_code == 403


def test_the_shared_demo_is_set_per_visitor(client):
    refused = client.put("/api/admin/modules", json={"preset": "equipe"})
    assert refused.status_code == 409 and "Essayer un réglage" in refused.json()["detail"]
    usage = client.put("/api/admin/modules", json={"pilotage": True, "gestion": False})
    assert usage.status_code == 409


# --- Lot EA (rc.12, #122) : usage Pilotage / Gestion de projets, taille secondaire ---


def _real(db):
    from app.models import Tenant

    with db() as s:  # une organisation réelle (la démonstration se règle par visiteur)
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()


def test_old_presets_keep_exactly_what_they_show():
    """Une organisation existante garde ce qu'elle voit : chaque ancien préréglage se lit."""
    from app.organisation.modules import PRESETS, compose, size_of, usage_of

    assert usage_of(PRESETS["equipe"]) == "projets" and size_of(PRESETS["equipe"]) == "equipe"
    assert usage_of(PRESETS["structure"]) == "complet"
    assert size_of(PRESETS["structure"]) == "structure"
    assert usage_of(set()) == "complet" and size_of(set()) == "portefeuille"
    # Et l'usage recompose exactement la liste d'origine
    assert compose(False, True, PRESETS["equipe"]) == PRESETS["equipe"]
    assert compose(True, True, PRESETS["structure"]) == PRESETS["structure"]


def test_three_usages_and_the_project_sheet_stays(client, db):
    _real(db)
    first = client.get("/api/admin/modules").json()
    assert first["usage"] == "complet" and first["pilotage"] and first["gestion"]
    pilot = client.put("/api/admin/modules", json={"pilotage": True, "gestion": False})
    assert pilot.status_code == 200, pilot.text
    out = pilot.json()
    assert out["usage"] == "pilotage" and out["size"] == "portefeuille"
    assert {"planning", "work", "sprints", "time"} <= set(out["hidden"])
    assert not out["gestion"] and out["pilotage"]
    # La fiche projet ne dépend d'aucun module : budget, instances et pilotage restent
    for kept in ("map", "peak", "plan", "scoring", "budget_detail", "instances"):
        assert kept not in out["hidden"]
    assert out["groups"]["pilotage"] == ["map", "peak", "plan", "scoring"]
    me = client.get("/api/auth/me").json()
    assert "planning" in me["hidden_modules"] and "work" in me["hidden_modules"]
    # Masquer n'est pas interdire : la fiche et les tâches répondent comme avant
    project = client.get("/api/projects").json()[0]["id"]
    assert client.get(f"/api/projects/{project}").status_code == 200
    # Projets : la gestion seule ; la taille Équipe redonne l'ancien préréglage
    team = client.put("/api/admin/modules", json={"pilotage": False, "gestion": True}).json()
    assert team["usage"] == "projets" and "map" in team["hidden"]
    small = client.put("/api/admin/modules", json={"size": "equipe"}).json()
    assert small["usage"] == "projets" and small["size"] == "equipe"
    assert small["preset"] == "equipe"
    # Complet en taille Équipe : le pilotage garde au moins la vue d'ensemble
    both = client.put("/api/admin/modules", json={"pilotage": True}).json()
    assert both["usage"] == "complet" and "map" not in both["hidden"]
    assert both["size"] == "equipe" and "peak" in both["hidden"]


def test_at_least_one_usage_stays(client, db):
    _real(db)
    refused = client.put("/api/admin/modules", json={"pilotage": False, "gestion": False})
    assert refused.status_code == 422 and "au moins" in refused.json()["detail"]
    everything = ["map", "peak", "plan", "scoring", "planning", "work", "sprints", "time"]
    assert client.put("/api/admin/modules", json={"hidden": everything}).status_code == 422
    client.put("/api/admin/modules", json={"gestion": False})
    assert client.put("/api/admin/modules", json={"pilotage": False}).status_code == 422
    assert client.get("/api/admin/modules").json()["usage"] == "pilotage"


def test_custom_choices_on_common_modules_survive_a_usage_change(client, db):
    _real(db)
    client.put("/api/admin/modules", json={"hidden": ["procurement", "peak"]})
    out = client.put("/api/admin/modules", json={"gestion": False}).json()
    assert out["usage"] == "pilotage" and out["size"] is None
    assert "procurement" in out["hidden"] and "peak" not in out["hidden"]


def test_agenda_without_project_management(client, db):
    """Sans gestion de projets : ni échéance de tâche, et les jalons s'ouvrent sur la fiche."""
    from test_agenda import _all_year

    _real(db)
    client.put("/api/admin/modules", json={"pilotage": True, "gestion": False})
    seen = _all_year(client)
    assert "task" not in {e["kind"] for e in seen}
    milestones = [e for e in seen if e["kind"] == "milestone"]
    assert milestones
    for e in milestones:
        assert "/planning" not in e["link"] and "/kanban" not in e["link"]


def test_proposed_style_reaches_everyone(client, db):
    """Style proposé par l'organisation (0.1.2) : enregistré, journalisé, rendu par /me."""
    from app.models import Tenant

    with db() as s:  # une organisation réelle (la démonstration se règle par visiteur)
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    assert client.get("/api/auth/me").json()["proposed_style"] is None
    assert client.put("/api/admin/style", json={"style": "pilotage"}).json() == {
        "style": "pilotage"
    }
    assert client.get("/api/auth/me").json()["proposed_style"] == "pilotage"
    assert client.put("/api/admin/style", json={"style": "fluo"}).status_code == 422
    assert client.put("/api/admin/style", json={"style": None}).json() == {"style": None}
    assert client.get("/api/auth/me").json()["proposed_style"] is None


def test_team_size_hides_governance_and_keeps_old_teams():
    """Taille Équipe (0.1.13) : comités, qualité des données et bénéfices masqués ; une organisation
    réglée avant garde sa taille sans le nouveau module."""
    from app.organisation.modules import MODULES, PRESETS, size_of

    assert "governance" in MODULES and "governance" in PRESETS["equipe"]
    assert "governance" not in PRESETS["structure"] | PRESETS["portefeuille"]
    assert size_of(PRESETS["equipe"] - {"governance"}) == "equipe"


def test_team_size_shows_sprints_and_keeps_older_settings():
    """D6 (0.1.20) : la taille Équipe montre les sprints ; une organisation réglée avant garde ses
    sprints masqués, et sa taille reste « Équipe »."""
    from app.organisation.modules import PRESETS, preset_of, size_of

    assert "sprints" not in PRESETS["equipe"]
    before = PRESETS["equipe"] | {"sprints"}
    assert size_of(before) == "equipe" and preset_of(before) == "equipe"
    assert size_of(PRESETS["structure"] | {"sprints"}) is None


def test_a_closed_pro_module_keeps_the_administration_choice(client, db, monkeypatch):
    """Relecture 0.6.0 : sans licence, un réglage enregistré ne perd pas le choix fait avant sur
    un module Pro ; il le retrouve quand la licence l'ouvre."""
    from app.models import Tenant
    from app.organisation import modules

    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    client.put("/api/admin/modules", json={"hidden": ["skills"]})
    monkeypatch.setattr(modules, "licence_allows", lambda feature, tenant: False)
    closed = client.put("/api/admin/modules", json={"hidden": ["peak"]}).json()
    assert "skills" in closed["unlicensed"] and "skills" in closed["hidden"]
    monkeypatch.undo()
    reopened = client.get("/api/admin/modules").json()
    assert "skills" in reopened["hidden"] and "peak" in reopened["hidden"]


@pytest.mark.parametrize("size", ["equipe", "structure", "portefeuille"])
def test_mutualisation_hidden_keeps_the_size(size):
    """Sans la Pro, `org_groups` est masqué faute de licence : la taille lue ne change pas (0.7.1,
    CI rapide du socle seul : « personnalise » au lieu de la taille choisie)."""
    from app.organisation.modules import PRESETS, preset_of, size_of

    hidden = set(PRESETS[size]) | {"org_groups"}
    assert preset_of(hidden) == size
    assert size_of(hidden) == size


def test_mutualisation_is_hidden_without_its_licence(client, db, monkeypatch):
    """0.7.1 (propriétaire) : la mutualisation est un module Pro comme les autres ; sans licence
    qui l'ouvre, elle est masquée et l'interface n'appelle plus `/api/groups`."""
    from app.models import Tenant
    from app.organisation import modules

    assert "org_groups" in modules.PRO and "org_groups" in modules.MODULES
    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    monkeypatch.setattr(modules, "licence_allows", lambda feature, tenant: feature != "org_groups")
    closed = client.get("/api/admin/modules").json()
    assert "org_groups" in closed["unlicensed"] and "org_groups" in closed["hidden"]
    assert "org_groups" in client.get("/api/auth/me").json()["hidden_modules"]
    monkeypatch.setattr(modules, "licence_allows", lambda feature, tenant: True)
    assert "org_groups" not in client.get("/api/admin/modules").json()["hidden"]


def test_code_link_is_listed_unlicensed_without_its_licence(client, monkeypatch):
    """1.0.9 (vérification de la 1.0.8) : le lien avec le dépôt de code, fonction à activer
    (`OPT_IN`) et non module, figure dans `unlicensed` quand la licence ne l'ouvre pas ; Réglages
    › Fonctions n'affiche alors pas le titre « Dépôt de code et Jira » sans contenu."""
    from app.organisation import modules

    assert "code_link" in modules.PRO and "code_link" in modules.OPT_IN
    monkeypatch.setattr(modules, "licence_allows", lambda feature, tenant: feature != "code_link")
    closed = client.get("/api/admin/modules").json()
    assert "code_link" in closed["unlicensed"]
    # Le reste ne bouge pas : une fonction à activer n'est pas un module masqué
    assert "code_link" not in closed["hidden"]
    assert "code_link" not in client.get("/api/auth/me").json()["hidden_modules"]
    monkeypatch.setattr(modules, "licence_allows", lambda feature, tenant: True)
    assert "code_link" not in client.get("/api/admin/modules").json()["unlicensed"]


def test_a_new_installation_asks_its_size_once(client, db):
    """0.6.0, P1 : au premier démarrage d'une installation, la taille est à choisir ; une fois
    choisie, l'étape disparaît. Une organisation sans taille plus ancienne n'est pas touchée."""
    from app.models import Tenant
    from app.organisation.modules import TO_CHOOSE

    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False, Tenant.size: None})
        s.commit()
    assert client.get("/api/admin/modules").json()["size_to_choose"] is False
    with db() as s:
        s.query(Tenant).update({Tenant.size: TO_CHOOSE})
        s.commit()
    assert client.get("/api/admin/modules").json()["size_to_choose"] is True
    out = client.put("/api/admin/modules", json={"preset": "equipe"}).json()
    assert out["size_to_choose"] is False and out["declared_size"] == "equipe"
