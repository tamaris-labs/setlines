"""Conformité par projet (0.5.3, L12) : check-lists, points, portes au lancement et à la clôture."""

import uuid
from datetime import date

import pytest

from app.compliance.gate import GatePoint, check, summary

P = uuid.uuid4()


@pytest.fixture(autouse=True)
def blank_compliance(db):
    """Les démos posent des check-lists (0.5.3, lot 5) : ces tests partent d'une organisation
    qui n'en a pas encore, comme une organisation existante au passage à la 0.5.3."""
    from sqlalchemy import delete, update

    from app.compliance.models import ComplianceItem, ComplianceTemplate, ProjectCompliance
    from app.models import ProjectType, Tenant

    with db() as session:
        for model in (ProjectCompliance, ComplianceItem, ComplianceTemplate):
            session.execute(delete(model))
        session.execute(update(Tenant).values(nis2_status="unknown"))
        session.execute(update(ProjectType).values(digital=False))
        session.commit()


def point(state="todo", required=True, mode="warn"):
    return GatePoint(P, "Projet", "AIPD", "Analyse", required, state, mode)


def test_the_gate_lists_required_points_neither_done_nor_not_applicable():
    result = check([point(), point("done"), point("not_applicable"), point(required=False)])
    assert len(result.missing) == 1 and not result.blocked
    assert check([point(mode="block")]).blocked
    assert not check([point("not_applicable", mode="block")]).blocked
    assert result.lines() == ["AIPD : Analyse"]
    assert summary(4, 6, 2) == "4 sur 6, 2 obligatoires manquants"
    assert summary(5, 5, 0) == "5 sur 5" and summary(1, 2, 1) == "1 sur 2, 1 obligatoire manquant"


def test_the_gate_names_each_project_when_several_are_launched_together():
    other = GatePoint(uuid.uuid4(), "Sous-projet", "NIS 2", "Accès", True, "todo", "block")
    lines = check([point(mode="block"), other]).lines(blocking_only=True)
    assert lines == ["Projet : AIPD : Analyse", "Sous-projet : NIS 2 : Accès"]


# --- Parcours ---


def settings(client):
    out = client.get("/api/admin/compliance")
    assert out.status_code == 200, out.text
    return out.json()


def add(client, key, **change):
    """Ajoute un modèle. L'AIPD sert ici de check-list ordinaire, sur des projets sans type : elle
    est posée sur tous les projets, sa portée par défaut (numérique, 0.8.6) a son test à part."""
    if key == "aipd":
        change.setdefault("scope", "all")
    out = client.post("/api/admin/compliance/templates", json={"standard": key})
    assert out.status_code == 201, out.text
    t = next(t for t in out.json()["templates"] if t["standard"] == key)
    if change:
        t = {**t, **change}
        out = client.put(f"/api/admin/compliance/templates/{t['id']}", json=t)
        assert out.status_code == 200, out.text
        t = next(x for x in out.json()["templates"] if x["id"] == t["id"])
    return t


def draft(client, name="Espace numérique des écoles", **extra):
    pf = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {
        "name": name,
        "template_id": "simple",
        "start_date": "2027-01-04",
        "portfolio_id": pf,
        "draft": True,
        **extra,
    }
    out = client.post("/api/projects", json=body)
    assert out.status_code == 201, out.text
    return out.json()


def state(client, pid):
    out = client.get(f"/api/projects/{pid}/compliance")
    assert out.status_code == 200, out.text
    return out.json()


def mark(client, pid, item, s="done", **extra):
    return client.put(f"/api/projects/{pid}/compliance/{item}", json={"state": s, **extra})


def activity(client, pid):
    return [e["summary"] for e in client.get(f"/api/projects/{pid}/activity").json()]


def test_nothing_shows_until_the_administration_adds_a_checklist(client):
    s = settings(client)
    assert s["enabled"] and s["templates"] == [] and s["nis2_status"] == "unknown"
    keys = {x["key"] for x in s["standards"]}
    assert keys == {"aipd", "homologation", "nis2"}  # commune : secteur public
    p = draft(client)
    assert state(client, p["id"])["checklists"] == []
    assert client.post(f"/api/projects/{p['id']}/launch").status_code == 200


def test_a_blocking_launch_gate_refuses_until_points_are_done_or_not_applicable(client):
    t = add(client, "aipd", mode="block")
    assert len(t["items"]) == 5 and t["gate"] == "launch"
    p = draft(client)
    pid = p["id"]
    s = state(client, pid)
    assert s["health"] == "blocked" and s["missing_required"] == 4 and s["can_check"]
    assert s["checklists"][0]["summary"] == "0 sur 5, 4 obligatoires manquants"
    refused = client.post(f"/api/projects/{pid}/launch")
    assert refused.status_code == 409 and "AIPD" in refused.json()["detail"]
    required = [i for i in t["items"] if i["required"]]
    # « Sans objet » demande une phrase
    assert mark(client, pid, required[0]["id"], "not_applicable").status_code == 422
    ok = mark(client, pid, required[0]["id"], "not_applicable", reason="Aucune donnée")
    assert ok.status_code == 200, ok.text
    for item in required[1:]:
        assert mark(client, pid, item["id"]).status_code == 200
    s = state(client, pid)
    assert s["health"] == "ok" and s["checklists"][0]["points"][0]["author"] == "Sophie Garnier"
    assert client.post(f"/api/projects/{pid}/launch").status_code == 200
    assert any("Conformité : Analyse d'impact" in x for x in activity(client, pid))


def test_a_warning_gate_launches_and_the_journal_keeps_the_gaps(client):
    add(client, "aipd")
    p = draft(client)
    launched = client.post(f"/api/projects/{p['id']}/launch")
    assert launched.status_code == 200 and launched.json()["status"] == "active"
    assert any("avec 4 points de conformité manquants" in x for x in activity(client, p["id"]))


def test_the_gate_covers_subprojects_launched_together(client):
    add(client, "aipd", mode="block")
    parent = draft(client, "Programme écoles", template_id="kanban")
    child = draft(client, "Lot réseau", parent_id=parent["id"])
    t = settings(client)["templates"][0]
    for item in t["items"]:
        mark(client, parent["id"], item["id"])
    refused = client.post(f"/api/projects/{parent['id']}/launch")
    assert refused.status_code == 409
    assert "Lot réseau" in refused.json()["detail"]
    for item in t["items"]:
        mark(client, child["id"], item["id"])
    assert client.post(f"/api/projects/{parent['id']}/launch").status_code == 200


def test_a_project_created_launched_passes_the_same_gate(client):
    add(client, "aipd", mode="block")
    pf = client.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {"name": "Direct", "template_id": "simple", "start_date": "2027-01-04"}
    refused = client.post("/api/projects", json={**body, "portfolio_id": pf})
    assert refused.status_code == 409
    assert draft(client, "En préparation")["status"] == "draft"


def test_the_closeout_gate_applies_to_the_patch_and_the_bulk_import(client):
    t = add(client, "aipd", gate="closeout", mode="block")
    p = draft(client)
    pid = p["id"]
    client.post(f"/api/projects/{pid}/launch")
    refused = client.patch(f"/api/projects/{pid}", json={"status": "done"})
    assert refused.status_code == 409 and "Clôture impossible" in refused.json()["detail"]
    pf = client.get("/api/projects/new/options").json()["portfolios"][0]["name"]
    csv = f"Nom;Portefeuille;Statut\nAncien chantier;{pf};terminé\n".encode()
    out = client.post(
        "/api/import/projects",
        data={"apply": "false"},
        files={"file": ("p.csv", csv, "text/csv")},
    )
    assert out.status_code == 200, out.text
    line = next(x for x in out.json()["lines"] if x["name"] == "Ancien chantier")
    assert line["outcome"] == "error" and "Conformité" in line["message"], line
    for item in t["items"]:
        mark(client, pid, item["id"])
    assert client.patch(f"/api/projects/{pid}", json={"status": "done"}).status_code == 200


def test_the_closeout_warns_and_logs(client):
    add(client, "aipd", gate="closeout")
    p = draft(client)
    client.post(f"/api/projects/{p['id']}/launch")
    assert client.patch(f"/api/projects/{p['id']}", json={"status": "done"}).status_code == 200
    assert any("clos avec 4 points" in x for x in activity(client, p["id"]))


def test_a_changed_template_does_not_rewrite_a_checked_point(client):
    t = add(client, "aipd")
    p = draft(client)
    item = t["items"][0]
    mark(client, p["id"], item["id"])
    t["items"][0] = {**item, "label": "Nouveau libellé"}
    t["items"][1] = {**t["items"][1], "label": "Autre libellé"}
    client.put(f"/api/admin/compliance/templates/{t['id']}", json=t)
    pts = state(client, p["id"])["checklists"][0]["points"]
    assert pts[0]["label"] == item["label"]  # coché : figé
    assert pts[1]["label"] == "Autre libellé"  # à faire : suit le modèle


def test_digital_checklists_apply_to_digital_types_only(client):
    add(client, "nis2", mode="block")
    s = settings(client)
    app_type = next(t for t in s["types"] if t["name"] == "Application")
    client.put("/api/admin/compliance/digital-types", json={"ids": [app_type["id"]]})
    plain = draft(client, "Voirie")
    digital = draft(client, "Portail familles", type_id=app_type["id"])
    assert state(client, plain["id"])["checklists"] == []
    assert state(client, digital["id"])["health"] == "blocked"
    assert client.post(f"/api/projects/{plain['id']}/launch").status_code == 200
    assert client.post(f"/api/projects/{digital['id']}/launch").status_code == 409


def by_types(client, *names, mode="block"):
    """Check-list de portée « types choisis » (0.9.0) sur les types nommés."""
    ids = [t["id"] for t in settings(client)["types"] if t["name"] in names]
    return add(client, "nis2", mode=mode, scope="types", type_ids=ids)


def test_a_checklist_can_target_chosen_project_types(client):
    """0.9.0 (propriétaire, 06/12 : « A ») : par exemple un règlement des travaux électriques."""
    t = by_types(client, "Travaux", "Infrastructure")
    types = {x["name"]: x["id"] for x in settings(client)["types"]}
    assert t["scope"] == "types"
    assert sorted(t["type_ids"]) == sorted([types["Travaux"], types["Infrastructure"]])
    works = draft(client, "Rénovation électrique", type_id=types["Travaux"])
    app = draft(client, "Portail familles", type_id=types["Application"])
    untyped = draft(client, "Voirie")
    assert state(client, works["id"])["health"] == "blocked"
    assert state(client, app["id"])["checklists"] == []
    assert state(client, untyped["id"])["checklists"] == []
    assert client.post(f"/api/projects/{works['id']}/launch").status_code == 409
    assert client.post(f"/api/projects/{app['id']}/launch").status_code == 200
    # La case « numérique » d'un type ne change rien à une check-list de types choisis
    client.put("/api/admin/compliance/digital-types", json={"ids": [types["Application"]]})
    assert state(client, app["id"])["checklists"] == []


def test_the_chosen_types_can_change_and_leave_the_other_scopes(client):
    t = by_types(client, "Travaux")
    types = {x["name"]: x["id"] for x in settings(client)["types"]}
    out = client.put(
        f"/api/admin/compliance/templates/{t['id']}",
        json={**t, "type_ids": [types["Application"]]},
    )
    assert out.status_code == 200, out.text
    again = next(x for x in out.json()["templates"] if x["id"] == t["id"])
    assert again["type_ids"] == [types["Application"]]
    # Repassée à « tous les projets » : la liste est vidée, elle ne sert plus
    out = client.put(f"/api/admin/compliance/templates/{t['id']}", json={**again, "scope": "all"})
    back = next(x for x in out.json()["templates"] if x["id"] == t["id"])
    assert back["scope"] == "all" and back["type_ids"] == []


def test_chosen_types_are_required_and_belong_to_the_organisation(client):
    t = add(client, "nis2")
    url = f"/api/admin/compliance/templates/{t['id']}"
    empty = client.put(url, json={**t, "scope": "types", "type_ids": []})
    assert empty.status_code == 422
    assert empty.json()["code"] == "compliance.types_missing"
    foreign = client.put(url, json={**t, "scope": "types", "type_ids": [str(uuid.uuid4())]})
    assert foreign.status_code == 422
    assert foreign.json()["code"] == "project_type.unknown"
    created = client.post(
        "/api/admin/compliance/templates",
        json={"template": {"name": "Habilitations électriques", "scope": "types", "items": []}},
    )
    assert created.status_code == 422
    assert created.json()["code"] == "compliance.types_missing"


def test_a_type_cited_by_a_checklist_is_renamed_rather_than_deleted(client):
    """Un type visé par une check-list compte comme utilisé, comme par un projet : le paramétrage
    propose de le renommer, la check-list ne perd pas son type en silence."""
    by_types(client, "Organisation")
    kind = next(t for t in settings(client)["types"] if t["name"] == "Organisation")
    out = client.delete(f"/api/admin/setup/types/{kind['id']}")
    assert out.status_code == 409
    assert out.json()["code"] == "setup.value_in_use"


def test_the_impact_assessment_applies_to_digital_projects_only(client):
    """0.8.6 (propriétaire, 06/12 : « A ») : l'AIPD ne vise plus les chantiers de bâtiment."""
    out = client.post("/api/admin/compliance/templates", json={"standard": "aipd"})
    assert out.status_code == 201, out.text
    aipd = next(t for t in out.json()["templates"] if t["standard"] == "aipd")
    assert aipd["scope"] == "digital"
    s = settings(client)
    app_type = next(t for t in s["types"] if t["name"] == "Application")
    client.put("/api/admin/compliance/digital-types", json={"ids": [app_type["id"]]})
    plain = draft(client, "Voirie")
    digital = draft(client, "Portail familles", type_id=app_type["id"])
    assert state(client, plain["id"])["checklists"] == []
    names = [c["name"] for c in state(client, digital["id"])["checklists"]]
    assert names == ["Analyse d'impact (AIPD)"]


def test_an_adopted_impact_assessment_keeps_its_scope(client):
    """Pas de migration : une organisation qui a mis l'AIPD sur tous les projets la garde."""
    t = add(client, "aipd")
    assert t["scope"] == "all"
    names = [c["name"] for c in state(client, draft(client, "Voirie")["id"])["checklists"]]
    assert names == ["Analyse d'impact (AIPD)"]


def test_a_document_must_belong_to_the_project(client, db):
    from app.models import Attachment

    t = add(client, "aipd")
    p = draft(client)
    with db() as s:
        other = s.query(Attachment).filter(Attachment.project_id.is_not(None)).first()
    if other is None:
        pytest.skip("aucun document dans la démonstration")
    out = mark(client, p["id"], t["items"][2]["id"], attachment_id=str(other.id))
    assert out.status_code == 422


def test_the_module_off_disables_everything_but_the_nis2_status(client, db):
    from app.models import Tenant

    add(client, "aipd", mode="block")
    p = draft(client)
    with db() as s:
        for tenant in s.query(Tenant).all():
            tenant.hidden_modules = [*(tenant.hidden_modules or []), "compliance"]
        s.commit()
    s = state(client, p["id"])
    assert s["enabled"] is False and s["checklists"] == []
    item = settings(client)["templates"][0]["items"][0]["id"]
    assert mark(client, p["id"], item).status_code == 403
    assert client.post(f"/api/projects/{p['id']}/launch").status_code == 200
    out = client.put("/api/admin/compliance/nis2", json={"status": "essential"})
    assert out.status_code == 200 and out.json()["nis2_status"] == "essential"
    assert client.get("/api/compliance/portfolio").json()["enabled"] is False


def test_the_portfolio_lists_projects_with_gaps(client):
    add(client, "aipd", mode="block")
    draft(client, "Bloqué")
    out = client.get("/api/compliance/portfolio").json()
    assert out["active"] and out["followed"] >= 1
    row = next(r for r in out["projects"] if r["name"] == "Bloqué")
    assert row["health"] == "blocked" and row["templates"] == ["Analyse d'impact (AIPD)"]


def test_a_validated_arbitration_leaves_a_blocked_draft_in_preparation(client, db):
    from app.models import Project, ProjectStatus

    add(client, "aipd", mode="block")
    p = draft(client, "Attente conformité")
    out = client.post("/api/peak/validate", json={"order": [], "actions": {}, "reason": "Essai"})
    assert out.status_code == 200, out.text
    with db() as s:
        assert s.get(Project, uuid.UUID(p["id"])).status == ProjectStatus.draft
    log = client.get("/api/admin/activity").json()
    changes = [e for e in log if e["summary"].startswith("Arbitrage validé")]
    text = str(changes[0]) if changes else ""
    if "Attente conformité" in text:
        assert "Attente conformité : non lancé : conformité" in text


def test_the_author_of_a_point_is_exported_and_erased(as_user, db):
    """Données personnelles (plan § 7) : l'auteur du dernier changement d'un point."""
    import json

    from sqlalchemy import select

    from app.core.privacy import ERASED, collect
    from app.models import Tenant

    sophie = as_user("Sophie Garnier")
    t = add(sophie, "aipd")
    from test_rights_compliance import pid

    m365 = pid(sophie, "Messagerie et agendas")
    julie = as_user("Julie Bernard")
    assert mark(julie, m365, t["items"][0]["id"]).status_code == 200
    sophie = as_user("Sophie Garnier")
    row = next(
        p for p in sophie.get("/api/admin/people").json() if p["user"]["name"] == "Julie Bernard"
    )
    url = f"/api/admin/people/{row['membership_id']}"
    assert "project_compliance" in json.dumps(sophie.get(f"{url}/export").json())
    assert sophie.post(f"{url}/erase", json={"confirm_name": "Julie Bernard"}).status_code == 200
    with db() as s:
        tenant = s.scalars(select(Tenant)).first()
        rows = collect(s, tenant.id)["project_compliance"]
        assert rows and all(r["author"] == ERASED and r["user_id"] is None for r in rows)


def test_the_committee_dossier_names_the_gaps_and_counts_the_projects(client):
    """Vue 8 : une ligne par point obligatoire manquant, et le compte du dossier ; un dossier
    sans check-list active n'en dit rien."""
    p = draft(client, "Bloqué au comité")
    body = {"title": "Revue", "held_on": "2026-12-01", "project_ids": [p["id"]]}
    plain = client.post("/api/committees", json=body).json()
    assert plain["compliance"] is None and plain["lines"][0]["compliance"] == []
    add(client, "aipd", mode="block")
    made = client.post("/api/committees", json=body).json()
    assert made["compliance"] == {"missing": 1, "blocked": 1}
    points = made["lines"][0]["compliance"]
    assert points and all(
        x["blocking"] and x["template"] == "Analyse d'impact (AIPD)" for x in points
    )


def test_the_nis2_project_template_is_suggested_to_essential_entities(client, db):
    """Lot 3 : le modèle « Mise en conformité NIS 2 », pour les deux secteurs, proposé à une entité
    essentielle ou importante ; un jalon interne en fin de chaque lot."""
    from app.planning.templates import BY_ID, generate

    nis2 = BY_ID["nis2"]
    assert nis2.sector is None and len(nis2.phases) == 6
    assert all(p.milestone and p.milestone[1].value == "internal" for p in nis2.phases)
    items = generate(nis2, date(2027, 1, 4), date(2027, 10, 8))
    assert sum(1 for i in items if i.kind.value == "milestone") == 7

    def offered():
        rows = client.get("/api/templates").json()
        return next((t for t in rows if t["id"] == "nis2"), None)

    # Caché tant que l'organisation n'est ni essentielle ni importante (propriétaire, 29/11)
    for status in ("unknown", "not_concerned"):
        assert client.put("/api/admin/compliance/nis2", json={"status": status}).status_code == 200
        assert offered() is None, status
    assert client.put("/api/admin/compliance/nis2", json={"status": "essential"}).status_code == 200
    assert offered()["suggested_for"] == "essential"
    assert client.put("/api/admin/compliance/nis2", json={"status": "important"}).status_code == 200
    assert offered()["suggested_for"] == "important"
    # Conformité masquée (taille Équipe, ou masquée à la main) : le modèle n'est pas proposé
    from app.models import Tenant

    with db() as s:
        for tenant in s.query(Tenant).all():
            tenant.hidden_modules = [*(tenant.hidden_modules or []), "compliance"]
        s.commit()
    assert "nis2" not in {t["id"] for t in client.get("/api/templates").json()}


def test_a_replaced_version_is_not_a_document_of_the_point(client, db):
    """Relecture sécurité 0.5.3 : une version remplacée ne se rattache pas à un point."""
    import uuid
    from datetime import UTC, datetime

    from app.models import Attachment

    t = add(client, "aipd")
    p = draft(client)
    with db() as s:
        doc = s.query(Attachment).filter(Attachment.project_id.is_not(None)).first()
        if doc is None:
            pytest.skip("aucun document dans la démonstration")
        doc.project_id, doc.superseded_at = uuid.UUID(p["id"]), datetime.now(UTC)
        s.commit()
        doc_id = str(doc.id)
    out = mark(client, p["id"], t["items"][2]["id"], attachment_id=doc_id)
    assert out.status_code == 422
