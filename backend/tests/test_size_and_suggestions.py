"""Taille déclarée, registre socle ou Pro et fonctions proposées (0.3.1)."""

from conftest import SOCLE_OFF, link_login
from test_platform import new_org

# Modules Pro de la 0.6.0, et ceux coupés par défaut
from app.organisation.modules import PRO, PRO_DEFAULT_OFF


def test_registry_says_core_or_pro_and_for_which_sizes():
    from app.organisation.modules import (
        MODULES,
        OPT_IN,
        PRESETS,
        PRO,
        default_preset,
        sizes_of,
        tier_of,
    )

    assert PRO <= set(MODULES) | set(OPT_IN)
    assert tier_of("code_link") == "pro"
    assert all(tier_of(m) in ("core", "pro") for m in MODULES)
    assert sizes_of("map") == ["structure", "portefeuille"]
    assert sizes_of("peak") == ["portefeuille"]
    assert sizes_of("work") == list(PRESETS)
    assert default_preset("public") == "portefeuille" and default_preset("private") == "equipe"


def test_size_is_preselected_by_sector_and_kept(operator, db):
    """Portefeuille pour une collectivité, Équipe pour une entreprise ; l'administrateur la
    change ensuite."""
    from app.models import Tenant

    public = new_org(operator)
    assert public.json()["tenant"]["preset"] == "portefeuille"
    private = new_org(
        operator, name="Atelier Morel", sector="private", admin_email="direction@morel.fr"
    )
    assert private.status_code == 201, private.text
    assert private.json()["tenant"]["preset"] == "equipe"
    with db() as s:
        sizes = {t.name: t.size for t in s.query(Tenant).all()}
    assert sizes["Commune de Saint-Exemple"] == "portefeuille"
    assert sizes["Atelier Morel"] == "equipe"
    eve = link_login(private.json()["link"])
    out = eve.get("/api/admin/modules").json()
    assert out["declared_size"] == "equipe" and out["size"] == "equipe"
    changed = eve.put("/api/admin/modules", json={"size": "structure"}).json()
    assert changed["declared_size"] == "structure" and changed["size"] == "structure"


def test_an_existing_organisation_keeps_what_it_sees(client, db):
    """Taille non déclarée (organisation d'avant la 0.3.1) : rien n'est masqué ni changé."""
    from app.models import Tenant

    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False, Tenant.size: None})
        s.commit()
    out = client.get("/api/admin/modules").json()
    assert out["declared_size"] is None and out["hidden"] == sorted(PRO_DEFAULT_OFF | SOCLE_OFF)
    assert out["pro"] == sorted(PRO) and out["sizes"]["peak"] == ["portefeuille"]
    custom = client.put("/api/admin/modules", json={"hidden": ["peak"]}).json()
    assert custom["declared_size"] is None
    chosen = client.put("/api/admin/modules", json={"preset": "equipe"}).json()
    assert chosen["declared_size"] == "equipe"


def test_suggestions_rule_is_pure_and_proposes_only_hidden_modules():
    from app.organisation.suggestions import Counts, suggest

    assert suggest(set(), Counts(projects=50, requests=50, budget_lines=50)) == []
    assert suggest({"map"}, Counts(projects=1)) == []
    assert [s.module for s in suggest({"map", "peak"}, Counts(projects=2))] == ["map"]
    every = {"map", "peak", "scoring", "budget_detail"}
    both = suggest(every, Counts(projects=9, requests=5, budget_lines=1))
    assert [s.module for s in both] == ["map", "budget_detail", "scoring", "peak"]
    assert both[1].because == "budget_lines" and both[1].count == 1


def test_suggestions_route_follows_the_organisation(client, db):
    from app.models import Tenant

    with db() as s:
        s.query(Tenant).update({Tenant.is_demo: False})
        s.commit()
    assert client.put("/api/admin/modules", json={"preset": "equipe"}).status_code == 200
    out = client.get("/api/admin/suggestions").json()
    assert "map" in {s["module"] for s in out}  # le jeu d'exemple compte plus de deux projets
    client.put("/api/admin/modules", json={"preset": "portefeuille"})
    assert client.get("/api/admin/suggestions").json() == []


def test_counts_carry_the_signals_of_the_04_series(client, db):
    """0.4.0 : liens entre projets, personnes affectées, personnes avec des temps, comptés sur
    les seuls projets que la personne lit ; aucune règle ne s'en sert encore."""
    from types import SimpleNamespace as NS

    from sqlalchemy import select

    from app.models import Project, Tenant
    from app.organisation.suggestions import RULES, counts_for

    with db() as s:
        tenant = s.scalars(select(Tenant)).first()
        ids = list(s.scalars(select(Project.id).where(Project.tenant_id == tenant.id)))

        def ctx(projects):
            access = NS(can_read=True, can_see_amounts=False)
            return NS(
                session=s,
                tenant=tenant,
                directory=NS(projects=projects),
                access=lambda _p: access,
            )

        everything = counts_for(ctx(ids))
        nothing = counts_for(ctx([]))
    assert everything.assigned_people >= 1 and everything.planned_projects >= 3
    assert nothing.planned_projects == 0
    assert everything.project_links >= 0 and everything.people_with_time >= 0
    assert (nothing.project_links, nothing.assigned_people, nothing.people_with_time) == (0, 0, 0)
    assert not {key for _, key, _ in RULES} & {
        "project_links",
        "assigned_people",
        "people_with_time",
    }


def test_multi_plan_is_offered_from_three_planned_projects():
    """0.4.2, décision du propriétaire : trois projets planifiés, liés ou non."""
    from app.organisation.suggestions import Counts, suggest

    hidden = {"planning_multi"}
    assert suggest(hidden, Counts(planned_projects=2)) == []
    offered = suggest(hidden, Counts(planned_projects=3))
    assert [(s.module, s.because) for s in offered] == [("planning_multi", "planned_projects")]
    assert suggest(set(), Counts(planned_projects=9)) == []
