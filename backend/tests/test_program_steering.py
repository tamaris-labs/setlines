"""Pilotage du programme (0.6.8, § 12.39) : risques classés par traitement, bilan figé à la
clôture, rétrospective d'incrément, données personnelles, notes de priorité sans licence."""

import json
import uuid

from sqlalchemy import select
from test_attention import today  # noqa: F401  (fixture)
from test_privacy import storage  # noqa: F401  (fixture)
from test_scale import TODAY, _enable, build_programme

from app.models import (
    IncrementRetroItem,
    ProgramIncrement,
    Project,
    Risk,
    RiskState,
    RiskStrategy,
    Story,
    StoryStatus,
    User,
)


def _ready(client, db, today):  # noqa: F811
    today.set(TODAY)
    ids = build_programme(db)
    assert _enable(client, ids["prog"]).status_code == 200
    return ids


def _risk(db, project_id, label, **kw):
    with db() as s:
        p = s.get(Project, project_id)
        r = Risk(
            id=uuid.uuid4(),
            tenant_id=p.tenant_id,
            project_id=p.id,
            label=label,
            probability=3,
            impact=3,
            **kw,
        )
        s.add(r)
        s.commit()
        return r.id


def _classes(client, pid):
    out = client.get(f"/api/projects/{pid}/scale/risks")
    assert out.status_code == 200, out.text
    return {c["key"]: [i["label"] for i in c["items"]] for c in out.json()["classes"]}


def test_risks_are_classed_from_existing_fields(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    pid = ids["prog"]
    with db() as s:
        owner_id = s.scalar(select(User.id).where(User.name == "Thomas Roux"))
    _risk(db, pid, "Retard de l'hébergeur", state=RiskState.controlled)
    _risk(db, ids["a"], "Lenteur du prestataire", strategy=RiskStrategy.accept)
    _risk(db, ids["b"], "Fuite de données", strategy=RiskStrategy.reduce)
    _risk(db, ids["k"], "Charge de l'équipe", owner_id=owner_id)
    _risk(db, ids["b"], "Panne du paiement", state=RiskState.occurred)
    _risk(db, ids["a"], "Risque clos", closed=True)
    _risk(db, ids["secret"], "Risque caché")
    classes = _classes(client, pid)
    assert list(classes) == ["open", "resolved", "owned", "accepted", "mitigated"]
    assert classes["resolved"] == ["Retard de l'hébergeur"]
    assert classes["accepted"] == ["Lenteur du prestataire"]
    assert classes["mitigated"] == ["Fuite de données"]
    assert classes["owned"] == ["Charge de l'équipe"]
    assert classes["open"] == ["Panne du paiement"]
    labels = {x for items in classes.values() for x in items}
    # Ni risque clos, ni équipe invisible (les risques transverses ne sont pas lus du tout)
    assert not labels & {"Risque clos", "Risque caché"}
    out = client.get(f"/api/projects/{pid}/scale/risks").json()
    survenu = next(
        i for c in out["classes"] for i in c["items"] if i["label"] == "Panne du paiement"
    )
    assert survenu["occurred"] is True and survenu["project"] == "Équipe Paiement"
    porte = next(
        i for c in out["classes"] for i in c["items"] if i["label"] == "Charge de l'équipe"
    )
    assert porte["owner"] == "Thomas Roux"


def _close(client, db, ids):
    pid = ids["prog"]
    content = client.get(f"/api/projects/{pid}/scale/content").json()
    inc = content["increment_id"]
    feat = client.post(
        f"/api/projects/{pid}/scale/features", json={"name": "Compte usager unique"}
    ).json()["features"][0]["id"]
    with db() as s:
        for team, status in ((ids["a"], StoryStatus.done), (ids["secret"], StoryStatus.todo)):
            p = s.get(Project, team)
            s.add(
                Story(
                    id=uuid.uuid4(),
                    tenant_id=p.tenant_id,
                    project_id=p.id,
                    title="Story",
                    points=3,
                    status=status,
                    feature_id=uuid.UUID(feat),
                )
            )
        s.commit()
    url = f"/api/projects/{pid}/scale/increments/{inc}"
    client.post(f"{url}/objectives", json={"team_id": str(ids["a"]), "text": "Dépôt ouvert"})
    teams = client.get(f"/api/projects/{pid}/scale/content").json()["teams"]
    o = next(t for t in teams if t["id"] == str(ids["a"]))
    oid = o["objectives"][0]["id"]
    client.patch(f"/api/objectives/{oid}", json={"planned_value": 8, "actual_value": 9})
    _risk(db, pid, "Retard de l'hébergeur", state=RiskState.controlled)
    _risk(db, ids["secret"], "Risque caché")
    return pid, inc, url


def test_review_opens_at_closing_and_is_frozen(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    pid, inc, url = _close(client, db, ids)
    assert client.get(f"{url}/review").status_code == 409
    assert client.post(f"{url}/close").status_code == 200
    review = client.get(f"{url}/review").json()
    assert review["frozen"] is True
    teams = {t["name"]: t for t in review["teams"]}
    assert "Équipe Secrète" not in teams
    dem = teams["Équipe Démarches"]
    assert (dem["committed_met"], dem["committed_total"]) == (1, 1)
    assert (dem["planned"], dem["actual"], dem["features_done"]) == (8, 9, 1)
    # La story de l'équipe secrète n'est pas terminée : la feature est reportée
    assert [c["name"] for c in review["carried"]] == ["Compte usager unique"]
    risks = {r["key"]: r["count"] for r in review["risks"]}
    assert risks["resolved"] == 1 and risks["open"] == 0
    # L'export de qui a clôturé ne garde du bilan figé que son nom : rien des autres équipes
    export = client.get("/api/me/export").json()
    frozen = [
        r["closing_snapshot"]
        for r in export["data"].get("program_increment", [])
        if r.get("closing_snapshot")
    ]
    assert frozen and all(set(f) == {"closed_by"} for f in frozen)
    assert "Équipe Secrète" not in json.dumps(export, ensure_ascii=False)
    # Ce qui change après la clôture ne touche pas le bilan figé
    _risk(db, pid, "Nouveau risque")
    again = client.get(f"{url}/review").json()
    assert {r["key"]: r["count"] for r in again["risks"]}["open"] == 0
    # Conclusion
    out = client.put(f"{url}/review", json={"conclusion": "Portail associé plus tôt."})
    assert out.status_code == 200 and out.json()["conclusion"] == "Portail associé plus tôt."


def test_old_closed_increment_review_is_computed(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    pid, inc, url = _close(client, db, ids)
    assert client.post(f"{url}/close").status_code == 200
    with db() as s:
        s.get(ProgramIncrement, uuid.UUID(inc)).closing_snapshot = None
        s.commit()
    review = client.get(f"{url}/review").json()
    assert review["frozen"] is False
    assert review["closed_by"] is None  # pas le nom de qui lit
    assert "Équipe Démarches" in {t["name"] for t in review["teams"]}


def test_increment_retro_items(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    pid, inc, url = _close(client, db, ids)
    body = {"column": "keep", "text": "Démonstration commune"}
    assert client.post(f"{url}/retro", json=body).status_code == 409
    client.post(f"{url}/close")
    out = client.post(f"{url}/retro", json=body)
    assert out.status_code == 200
    item = out.json()["retro"][0]
    assert item["column"] == "keep" and item["can_delete"] is True
    assert client.post(f"{url}/retro", json={"column": "vote", "text": "abc"}).status_code == 422
    out = client.delete(f"/api/increment-retro/{item['id']}")
    assert out.status_code == 200 and out.json()["retro"] == []


def test_retro_author_is_exported_and_erased(as_user, db, today):  # noqa: F811
    from app.core.privacy import ERASED, collect

    sophie = as_user("Sophie Garnier")
    ids = _ready(sophie, db, today)
    pid, inc, url = _close(sophie, db, ids)
    sophie.post(f"{url}/close")
    with db() as s:
        thomas = s.scalar(select(User).where(User.name == "Thomas Roux"))
        p = s.get(Project, pid)
        s.add(
            IncrementRetroItem(
                id=uuid.uuid4(),
                tenant_id=p.tenant_id,
                increment_id=uuid.UUID(inc),
                column="start",
                text="Revue des dépendances",
                author_id=thomas.id,
                author=thomas.name,
            )
        )
        s.commit()
    people = sophie.get("/api/admin/people").json()
    member = next(p for p in people if p["user"]["name"] == "Thomas Roux")
    purl = f"/api/admin/people/{member['membership_id']}"
    exported = sophie.get(f"{purl}/export").json()
    rows = exported["data"]["increment_retro_item"]
    assert any(r["text"] == "Revue des dépendances" for r in rows)
    sophie.post(f"{purl}/erase", json={"confirm_name": "Thomas Roux"})
    with db() as s:
        item = s.scalar(
            select(IncrementRetroItem).where(IncrementRetroItem.text == "Revue des dépendances")
        )
        assert item.author_id is None and item.author == ERASED
        dump = json.dumps(
            collect(s, item.tenant_id)["increment_retro_item"], default=str, ensure_ascii=False
        )
        assert "Thomas Roux" not in dump


def test_priority_notes_need_the_licence(client, db, today, no_licence):  # noqa: F811
    ids = _ready(client, db, today)
    pid = ids["prog"]
    fid = client.post(f"/api/projects/{pid}/scale/features", json={"name": "Compte unique"}).json()[
        "features"
    ][0]["id"]
    assert client.get(f"/api/projects/{pid}/scale/priority").status_code == 404
    assert client.patch(f"/api/features/{fid}", json={"value": 9}).status_code == 404
    # Le panneau renvoie des notes vides inchangées : sans effet, sans refus
    assert (
        client.patch(f"/api/features/{fid}", json={"name": "Compte", "value": None}).status_code
        == 200
    )
    feature = client.get(f"/api/features/{fid}").json()
    assert feature["value"] is None and feature["priority"] is None
