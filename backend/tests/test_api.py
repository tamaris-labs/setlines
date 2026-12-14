from app.main import app
from demo.seed import seed_demo


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["database"] == "ok"
    assert body["version"].count(".") == 2
    assert body["build"]  # « dev » hors image, le commit dans une image construite (DOC-001)


def test_projects_are_ranked_with_subprojects(client):
    projects = client.get("/api/projects").json()
    # 17 projets du jeu initial, l'intranet (lot DD) et quatre projets en préparation (E36)
    assert len(projects) == 22
    assert [p["rank"] for p in projects] == list(range(1, 23))
    assert projects[-5]["name"] == "Création de l'intranet"
    # Le fil rouge est le premier projet du programme « Autonomie numérique » (#389)
    assert projects[0]["name"] == "Autonomie numérique" and projects[0]["kind"] == "program"
    assert "Messagerie et agendas" in {c["name"] for c in projects[0]["children"]}
    assert len(projects[0]["children"]) == 8
    renovation = next(p for p in projects if p["name"] == "Rénovation énergétique des écoles")
    assert renovation["kind"] == "program"
    assert len(renovation["children"]) == 3
    assert renovation["themes"][0] == {
        "id": renovation["themes"][0]["id"],
        "name": "Bâtiments",
        "is_primary": True,
        "icon": "building",
    }


def test_summary_consolidates_leaves(client):
    summary = client.get("/api/portfolio/summary").json()
    # 14 projets simples (dont l'intranet) + 18 sous-projets (dont le raccordement fibre, clos
    # et sans budget, lot EC, et les huit du programme « Autonomie numérique », #389) ; les
    # 4 programmes ne comptent pas
    # Règle unique (D-22, #302) : en cours seulement ; le raccordement clos est dit à côté
    assert summary["projects"] == 29
    # En préparation : six, dont « Mise en conformité NIS 2 » tiré du modèle (0.5.3)
    assert (summary["masked"], summary["preparing"], summary["closed"]) == (1, 6, 2)
    # Le projet confidentiel, masqué pour l'administratrice, compte dans le nombre et les montants,
    # pas dans la météo : 28 projets lisibles
    assert summary["weather"] == {"calm": 16, "swell": 6, "rough": 6}
    # dont 48 000 € pour l'intranet et 261 000 € pour les cinq nouveaux projets en cours du
    # programme « Autonomie numérique » ; les projets en préparation n'y entrent pas
    assert summary["budget_planned"] == 8_294_000
    assert summary["protected_milestones_at_risk"] == 4
    assert 0 < summary["progress_weighted"] < 100


def test_seed_is_idempotent(client):
    from app.core.db import get_session as dep

    gen = app.dependency_overrides[dep]()
    session = next(gen)
    seed_demo(session)
    assert len(client.get("/api/projects").json()) == 22


def test_sqlite_enforces_foreign_keys_like_postgres(db):
    from sqlalchemy import text

    with db() as session:
        assert session.execute(text("PRAGMA foreign_keys")).scalar() == 1
