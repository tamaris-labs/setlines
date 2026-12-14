"""Agile à l'échelle, contenu d'un incrément (0.6.7, § 12.38) : features, story rattachée
depuis sa fiche, objectifs, prévisibilité, clôture, démonstration, données personnelles et
non-régression d'un programme sans option."""

import json
import uuid

from sqlalchemy import select
from test_attention import today  # noqa: F401  (fixture)
from test_privacy import storage  # noqa: F401  (fixture)
from test_scale import TODAY, _enable, build_programme

from app.models import (
    ActivityLog,
    Dependency,
    Feature,
    Method,
    Project,
    Story,
    StoryStatus,
    Task,
    TaskKind,
    User,
)


def _story(db, project_id, title, status=StoryStatus.todo, points=3, done_at=None):
    with db() as s:
        p = s.get(Project, project_id)
        story = Story(
            id=uuid.uuid4(),
            tenant_id=p.tenant_id,
            project_id=p.id,
            title=title,
            points=points,
            status=status,
            done_at=done_at,
        )
        s.add(story)
        s.commit()
        return story.id


def _ready(client, db, today):  # noqa: F811
    today.set(TODAY)
    ids = build_programme(db)
    assert _enable(client, ids["prog"]).status_code == 200
    return ids


def _feature(client, pid, **kw):
    body = {"name": "Compte usager unique", "iteration": 2, **kw}
    out = client.post(f"/api/projects/{pid}/scale/features", json=body)
    assert out.status_code == 200, out.text
    return out.json()


def test_feature_counts_stories_of_visible_teams_only(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    pid = ids["prog"]
    content = _feature(client, pid, enabler=True, reason="sécurité")
    f = content["features"][0]
    assert f["enabler"] and f["reason"] == "sécurité" and content["enablers"] == 1
    assert f["stories_total"] == 0 and f["state"] == "late"  # itération 2 finie, rien livré
    a1 = _story(db, ids["a"], "Créer un compte", StoryStatus.done, done_at=TODAY)
    a2 = _story(db, ids["a"], "Relier un compte", StoryStatus.doing)
    secret = _story(db, ids["secret"], "Story confidentielle", StoryStatus.done)
    for sid in (a1, a2):
        r = client.patch(f"/api/stories/{sid}", json={"feature_id": f["id"]})
        assert r.status_code == 200, r.text
        assert r.json()["features"][0]["id"] == f["id"]
    with db() as s:  # l'équipe confidentielle relie la sienne sans qu'on la voie
        s.get(Story, secret).feature_id = uuid.UUID(f["id"])
        s.commit()
    out = client.get(f"/api/projects/{pid}/scale/content").json()
    f = out["features"][0]
    assert (f["stories_done"], f["stories_total"]) == (1, 2)
    assert f["teams"] == ["Équipe Démarches"]
    detail = client.get(f"/api/features/{f['id']}").json()
    assert {s["title"] for s in detail["stories"]} == {"Créer un compte", "Relier un compte"}
    # Une story qui change d'équipe garde sa feature
    with db() as s:
        s.get(Story, a2).project_id = ids["b"]
        s.commit()
        assert s.get(Story, a2).feature_id == uuid.UUID(f["id"])
    f = client.get(f"/api/projects/{pid}/scale/content").json()["features"][0]
    assert f["teams"] == ["Équipe Démarches", "Équipe Paiement"]
    # Supprimer la feature : les stories restent, sans feature
    client.delete(f"/api/features/{f['id']}")
    with db() as s:
        assert s.get(Story, a1).feature_id is None


def test_story_feature_must_be_of_the_same_programme(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    f = _feature(client, ids["prog"])["features"][0]
    other = build_programme(db)  # un second programme, avec ses équipes
    sid = _story(db, other["a"], "Ailleurs")
    r = client.patch(f"/api/stories/{sid}", json={"feature_id": f["id"]})
    assert r.status_code == 422
    unknown = client.patch(f"/api/stories/{sid}", json={"feature_id": str(uuid.uuid4())})
    assert unknown.status_code == 422


def test_story_feature_needs_the_offered_list(client, db, today, monkeypatch):  # noqa: F811
    """Le serveur n'accepte que les features que la fiche propose : une feature du bon programme
    est refusée quand le module n'est plus montré (relecture sécurité de la 0.6.7)."""
    import app.agile.features as features

    ids = _ready(client, db, today)
    f = _feature(client, ids["prog"])["features"][0]
    sid = _story(db, ids["a"], "Ici")
    monkeypatch.setattr(features, "scale_on", lambda *a, **k: False)
    r = client.patch(f"/api/stories/{sid}", json={"feature_id": f["id"]})
    assert r.status_code == 422


def test_objectives_predictability_and_closing(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    pid = ids["prog"]
    inc = client.get(f"/api/projects/{pid}/scale/content").json()["increment_id"]
    url = f"/api/projects/{pid}/scale/increments/{inc}"
    body = {"team_id": str(ids["a"]), "text": "Dépôt d'état civil ouvert", "planned_value": 8}
    out = client.post(f"{url}/objectives", json=body).json()
    team = next(t for t in out["teams"] if t["name"] == "Équipe Démarches")
    first = team["objectives"][0]["id"]
    body = {"team_id": str(ids["a"]), "text": "Prise de rendez-vous", "committed": False}
    out = client.post(f"{url}/objectives", json=body).json()
    team = next(t for t in out["teams"] if t["name"] == "Équipe Démarches")
    second = team["objectives"][1]["id"]
    assert team["predictability"] is None  # non calculée avant la clôture
    client.patch(f"/api/objectives/{first}", json={"actual_value": 6})
    client.patch(f"/api/objectives/{second}", json={"planned_value": 3, "actual_value": 3})
    with db() as s:
        summaries = [a.summary for a in s.scalars(select(ActivityLog))]
    assert any("Valeur obtenue de « Dépôt d'état civil ouvert »" in x for x in summaries)
    # Une équipe invisible : ni objectif, ni prévisibilité, ni écriture
    secret = {"team_id": str(ids["secret"]), "text": "Objectif caché"}
    assert client.post(f"{url}/objectives", json=secret).status_code == 404
    assert str(ids["secret"]) not in {t["id"] for t in out["teams"]}
    closed = client.post(f"{url}/close").json()
    team = next(t for t in closed["teams"] if t["name"] == "Équipe Démarches")
    assert closed["closed_at"] and team["predictability"] == (6 + 3) / 8
    assert not team["can_write"]
    # La clôture fige : plus de valeur, plus d'objectif, pas de seconde clôture
    assert client.patch(f"/api/objectives/{first}", json={"actual_value": 8}).status_code == 409
    assert client.post(f"{url}/objectives", json=body).status_code == 409
    assert client.post(f"{url}/close").status_code == 409


def test_demo_is_a_milestone_of_the_programme(client, db, today):  # noqa: F811
    ids = _ready(client, db, today)
    pid = ids["prog"]
    inc = client.get(f"/api/projects/{pid}/scale/content").json()["increment_id"]
    url = f"/api/projects/{pid}/scale/increments/{inc}/demo"
    assert client.put(url, json={"day": "2027-06-01"}).status_code == 422
    out = client.put(url, json={"day": "2027-03-12"}).json()
    assert out["demo"]["day"] == "2027-03-12"
    with db() as s:
        task = s.get(Task, uuid.UUID(out["demo"]["task_id"]))
        assert task.kind == TaskKind.milestone and task.project_id == pid
    # Une tâche du planning suit la démonstration : elle se recale quand la démonstration bouge,
    # et le lien part avec le jalon retiré
    demo_id = uuid.UUID(out["demo"]["task_id"])
    with db() as s:
        after = Task(
            id=uuid.uuid4(),
            tenant_id=task.tenant_id,
            project_id=pid,
            kind=TaskKind.task,
            name="Bilan de la démonstration",
            start_date=task.start_date,
            end_date=task.start_date,
            sort_order=99,
        )
        s.add(after)
        s.flush()
        s.add(
            Dependency(
                id=uuid.uuid4(),
                tenant_id=task.tenant_id,
                project_id=pid,
                predecessor_id=demo_id,
                successor_id=after.id,
            )
        )
        s.commit()
        after_id = after.id
    moved = client.put(url, json={"day": "2027-03-19"}).json()
    assert moved["demo"]["task_id"] == out["demo"]["task_id"]
    with db() as s:
        assert s.get(Task, after_id).start_date.isoformat() >= "2027-03-19"
    assert client.put(url, json={"day": None}).json()["demo"] is None
    with db() as s:
        assert s.get(Task, demo_id) is None
        assert s.scalar(select(Dependency).where(Dependency.successor_id == after_id)) is None


def test_feature_owner_is_exported_and_erased(as_user, db, today):  # noqa: F811
    from app.core.privacy import ERASED, collect

    sophie = as_user("Sophie Garnier")
    ids = _ready(sophie, db, today)
    with db() as s:
        thomas = s.scalar(select(User).where(User.name == "Thomas Roux"))
        thomas_id = thomas.id
    out = sophie.post(
        f"/api/projects/{ids['prog']}/scale/features",
        json={"name": "Paiement des cantines", "owner_id": str(thomas_id)},
    )
    assert out.status_code == 200, out.text
    assert out.json()["features"][0]["owner"] == "Thomas Roux"
    people = sophie.get("/api/admin/people").json()
    member = next(p for p in people if p["user"]["name"] == "Thomas Roux")
    url = f"/api/admin/people/{member['membership_id']}"
    exported = sophie.get(f"{url}/export").json()
    assert any(r["name"] == "Paiement des cantines" for r in exported["data"]["feature"])
    sophie.post(f"{url}/erase", json={"confirm_name": "Thomas Roux"})
    with db() as s:
        f = s.scalar(select(Feature).where(Feature.name == "Paiement des cantines"))
        assert f.owner_id is None and f.owner_name == ERASED
        dump = json.dumps(collect(s, f.tenant_id)["feature"], default=str, ensure_ascii=False)
        assert "Thomas Roux" not in dump


def test_objectives_only_for_teams_on_the_cadence(client, db, today):  # noqa: F811
    """Un cycle en V reste hors cadence : pas d'objectifs d'incrément (vérification par profils
    de la 0.6.7)."""
    ids = _ready(client, db, today)
    content = client.get(f"/api/projects/{ids['prog']}/scale/content").json()
    with db() as s:
        v = s.get(Project, ids["v"])
        v_id, v_name = str(v.id), v.name
    assert v_name not in {t["name"] for t in content["teams"]}
    url = f"/api/projects/{ids['prog']}/scale/increments/{content['increment_id']}/objectives"
    out = client.post(url, json={"team_id": v_id, "text": "Recette des sites"})
    assert out.status_code == 422


def test_unchanged_owner_is_not_checked_again(as_user, db, today, monkeypatch):  # noqa: F811
    """Le panneau renvoie toujours le responsable : un responsable qui ne lit plus le programme
    n'empêche pas de corriger la feature."""
    import app.agile.features as features

    sophie = as_user("Sophie Garnier")
    ids = _ready(sophie, db, today)
    with db() as s:
        thomas_id = s.scalar(select(User.id).where(User.name == "Thomas Roux"))
    f = _feature(sophie, ids["prog"], owner_id=str(thomas_id))["features"][0]
    monkeypatch.setattr(features, "access_of", lambda *a, **k: None)
    url = f"/api/features/{f['id']}"
    out = sophie.patch(url, json={"name": "Compte usager", "owner_id": str(thomas_id)})
    assert out.status_code == 200, out.text
    assert out.json()["features"][0]["owner"] == "Thomas Roux"
    other = sophie.patch(url, json={"owner_id": str(uuid.uuid4())})
    assert other.status_code == 422


def test_programme_without_option_is_unchanged(client, db, today):  # noqa: F811
    today.set(TODAY)
    ids = build_programme(db)  # option coupée
    pid = ids["prog"]
    assert client.get(f"/api/projects/{pid}/scale/content").status_code == 422
    sid = _story(db, ids["a"], "Sans programme à l'échelle")
    agile = client.get(f"/api/projects/{ids['a']}/agile").json()
    assert agile["features"] == []
    story = next(s for s in agile["stories"] if s["id"] == str(sid))
    assert story["feature_id"] is None
    # Un projet Scrum seul, sans programme : aucun champ « Feature »
    with db() as s:
        alone = s.scalar(
            select(Project).where(Project.parent_id.is_(None), Project.method == Method.scrum)
        )
    if alone is not None:
        assert client.get(f"/api/projects/{alone.id}/agile").json()["features"] == []
