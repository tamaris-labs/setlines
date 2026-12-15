"""Notation des projets en cours (0.5.2, P27) : calcul pur, note datée et figée, grille, données
personnelles."""

import uuid
from datetime import UTC, date, datetime
from types import SimpleNamespace

from sqlalchemy import select
from test_rights import flat, named

from app.core.auth import org_today
from app.requests.scoring import notations, trend, weighted

MESSAGERIE = "Messagerie et agendas"


def test_weighted_score_on_100():
    assert weighted([(3, 4), (3, 3), (2, 3), (2, 3), (1, 2)]) == 64
    assert weighted([]) is None and weighted([(0, 5)]) is None
    assert weighted([(1, 5)]) == 100


def row(on, at, cid, weight, value, author="Olivier Marchand"):
    return SimpleNamespace(
        scored_on=on,
        created_at=at,
        criterion_id=cid,
        criterion_name=f"Critère {cid}",
        weight=weight,
        value=value,
        author=author,
    )


def test_notations_keep_their_weights_and_say_the_trend():
    early = datetime(2026, 10, 3, 9, tzinfo=UTC)
    late = datetime(2026, 12, 2, 9, tzinfo=UTC)
    rows = [
        row(date(2026, 10, 3), early, 1, 3, 5),
        row(date(2026, 10, 3), early, 2, 1, 5),
        row(date(2026, 12, 2), late, 1, 3, 3),
        row(date(2026, 12, 2), late, 2, 1, 4),
    ]
    history = notations(rows)
    assert [n.scored_on for n in history] == [date(2026, 12, 2), date(2026, 10, 3)]
    assert trend(history) == {
        "score": 65,
        "scored_on": date(2026, 12, 2),
        "previous": 100,
        "previous_on": date(2026, 10, 3),
    }
    assert trend([]) == {"score": None, "scored_on": None, "previous": None, "previous_on": None}


def test_a_note_is_frozen_when_a_weight_changes(db, as_user):
    from app.models import RequestCriterion

    sophie = as_user("Sophie Garnier")
    pid = named(sophie, MESSAGERIE)["id"]
    before = sophie.get(f"/api/projects/{pid}/scores").json()
    assert before["can_rate"] and before["criteria"]
    scores = {c["id"]: 4 for c in before["criteria"]}
    first = sophie.post(f"/api/projects/{pid}/scores", json={"scores": scores})
    assert first.status_code == 201, first.text
    out = first.json()
    assert out["score"] == 80 and out["notations"][0]["author"] == "Sophie Garnier"
    # Le jour de l'organisation (Paris), pas celui du runner : après minuit à Paris, il est
    # encore la veille en UTC (CI publique de la 1.1.3)
    assert out["scored_on"] == org_today().isoformat()

    # Un poids changé et un critère retiré ne réécrivent pas la note
    with db() as session:
        criteria = session.scalars(
            select(RequestCriterion).where(RequestCriterion.id.in_([uuid.UUID(c) for c in scores]))
        ).all()
        criteria[0].weight += 5
        criteria[1].active = False
        session.commit()
    again = sophie.get(f"/api/projects/{pid}/scores").json()
    assert again["score"] == 80
    assert len(again["notations"][0]["items"]) == len(scores)

    # Seconde notation : la précédente sert à dire l'évolution
    left = {c["id"]: 2 for c in again["criteria"]}
    second = sophie.post(f"/api/projects/{pid}/scores", json={"scores": left}).json()
    assert second["score"] == 40 and second["previous"] == 80
    row = named(sophie, MESSAGERIE)
    assert (row["score"], row["score_previous"]) == (40, 80)

    # Notes hors bornes ou critère inconnu : refusés
    bad = sophie.post(f"/api/projects/{pid}/scores", json={"scores": {next(iter(left)): 6}})
    assert bad.status_code == 422
    unknown = {str(uuid.uuid4()): 3}
    assert sophie.post(f"/api/projects/{pid}/scores", json={"scores": unknown}).status_code == 422

    # Seul un projet en cours se note : ni clos, ni brouillon
    from app.models import Project, ProjectStatus

    for closed in (ProjectStatus.done, ProjectStatus.draft):
        with db() as session:
            session.get(Project, uuid.UUID(pid)).status = closed
            session.commit()
        refused = sophie.post(f"/api/projects/{pid}/scores", json={"scores": left})
        assert refused.status_code == 422
        assert sophie.get(f"/api/projects/{pid}/scores").json()["can_rate"] is False


def test_project_scores_follow_the_personal_data_rules(db, as_user):
    """L'auteur d'une note (`user_id`, `author`) entre à l'export d'une personne ; effacée, la
    note reste et l'auteur devient anonyme, comme une décision."""
    from app.core.privacy import SHEETS, erase
    from app.models import ProjectScore, Tenant, User

    sophie = as_user("Sophie Garnier")
    pid = named(sophie, MESSAGERIE)["id"]
    criteria = sophie.get(f"/api/projects/{pid}/scores").json()["criteria"]
    marc = as_user("Marc Lefèvre")
    own = next(
        p
        for p in flat(marc.get("/api/projects").json())
        if not p["masked"]
        and p["access"]["can_rank"]
        and p["status"] == "active"
        and p["kind"] != "program"
    )
    done = marc.post(f"/api/projects/{own['id']}/scores", json={"scores": {criteria[0]["id"]: 3}})
    assert done.status_code == 201, done.text
    assert SHEETS["project_score"] == "Notes des projets"
    with db() as session:
        user = session.scalar(select(User).where(User.name == "Marc Lefèvre"))
        tenant = session.scalar(
            select(Tenant).where(
                Tenant.id
                == session.get(ProjectScore, session.scalar(select(ProjectScore.id))).tenant_id
            )
        )
        erase(session, tenant.id, user)
        session.commit()
        kept = session.scalars(
            select(ProjectScore).where(ProjectScore.project_id == uuid.UUID(own["id"]))
        ).all()
        assert kept and all(r.user_id is None and r.author == "Personne supprimée" for r in kept)
