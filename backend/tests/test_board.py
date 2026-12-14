"""Kanban (écran E4, lot L7) : colonnes, avancement, droits du planning."""

from test_rights import change, named

from app.agile.board import DEFAULT_COLUMNS, check_columns, column_of, progress_for

CUSTOM = [
    {"key": "todo", "label": "À faire", "stage": "todo"},
    {"key": "doing", "label": "En cours", "stage": "doing"},
    {"key": "recette", "label": "En recette", "stage": "doing"},
    {"key": "done", "label": "Terminé", "stage": "done"},
]


def test_column_follows_progress_unless_chosen():
    assert column_of(None, 0, DEFAULT_COLUMNS) == "todo"
    assert column_of(None, 40, DEFAULT_COLUMNS) == "doing"
    assert column_of(None, 100, DEFAULT_COLUMNS) == "done"
    assert column_of("recette", 60, CUSTOM) == "recette"
    # Colonne choisie mais avancement d'une autre étape : l'avancement l'emporte
    assert column_of("recette", 100, CUSTOM) == "done"
    assert column_of("disparue", 50, CUSTOM) == "doing"


def test_progress_changes_only_when_the_stage_requires_it():
    assert progress_for("todo", 60) == 0
    assert progress_for("done", 60) == 100
    assert progress_for("doing", 60) == 60
    assert progress_for("doing", 0) == 10
    assert progress_for("doing", 100) == 90


def test_columns_need_the_three_stages():
    assert check_columns(CUSTOM) is None
    assert check_columns(CUSTOM[:1]) == "Entre 2 et 8 colonnes"
    assert "au moins" in check_columns([CUSTOM[0], CUSTOM[3]])
    assert check_columns([*CUSTOM, CUSTOM[0]]) == "Deux colonnes ont la même clé"


def plan(client, pid):
    return client.get(f"/api/projects/{pid}/plan").json()


def first_task(p, **where):
    return next(
        t
        for t in p["tasks"]
        if t["kind"] == "task" and all(t.get(k) == v for k, v in where.items())
    )


def test_moving_a_card_sets_progress_and_column(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    p = plan(julie, pid)
    assert [c["key"] for c in p["board_columns"]] == ["todo", "doing", "done"]
    assert p["teams"] and p["companies"]  # noms des équipes et entreprises des cartes
    task = first_task(p, progress=0)
    moved = change(julie, pid, updates=[{"id": task["id"], "board_column": "done"}])
    assert moved.status_code == 200, moved.text
    after = next(t for t in moved.json()["tasks"] if t["id"] == task["id"])
    assert after["progress"] == 100 and after["board_column"] == "done"
    back = change(julie, pid, updates=[{"id": task["id"], "board_column": "doing"}])
    assert next(t for t in back.json()["tasks"] if t["id"] == task["id"])["progress"] == 90
    assert (
        change(julie, pid, updates=[{"id": task["id"], "board_column": "nulle-part"}]).status_code
        == 422
    )


def test_custom_columns_are_for_the_manager(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    saved = julie.put(f"/api/projects/{pid}/board", json={"columns": CUSTOM})
    assert saved.status_code == 200, saved.text
    assert [c["key"] for c in saved.json()["board_columns"]] == [
        "todo",
        "doing",
        "recette",
        "done",
    ]
    task = first_task(saved.json(), progress=0)
    moved = change(julie, pid, updates=[{"id": task["id"], "board_column": "recette"}])
    row = next(t for t in moved.json()["tasks"] if t["id"] == task["id"])
    assert row["board_column"] == "recette" and row["progress"] == 10
    # Le Gantt passe la tâche à 100 % : elle quitte « En recette » pour « Terminé »
    done = change(julie, pid, updates=[{"id": task["id"], "progress": 100}])
    assert next(t for t in done.json()["tasks"] if t["id"] == task["id"])["board_column"] == "done"
    bad = julie.put(f"/api/projects/{pid}/board", json={"columns": CUSTOM[:2]})
    assert bad.status_code == 422

    thomas = as_user("Thomas Roux")
    assert thomas.put(f"/api/projects/{pid}/board", json={"columns": CUSTOM}).status_code == 403


def test_contributor_and_vendor_move_cards_within_their_rights(as_user):
    thomas = as_user("Thomas Roux")  # contributeur par son équipe
    pid = named(thomas, "Messagerie et agendas")["id"]
    task = first_task(plan(thomas, pid))
    ok = change(thomas, pid, updates=[{"id": task["id"], "board_column": "doing"}])
    assert ok.status_code == 200

    karim = as_user("Karim Benali")
    p = plan(karim, pid)
    assert {c["name"] for c in p["companies"]} == {"Hexa Réseaux"}
    own = first_task(p)
    assert (
        change(karim, pid, updates=[{"id": own["id"], "board_column": "done"}]).status_code == 200
    )
    # Une tâche qui n'est pas confiée à son entreprise reste introuvable
    assert change(karim, pid, updates=[{"id": task["id"], "board_column": "done"}]).status_code in (
        403,
        404,
    )

    nadia = as_user("Nadia Haddad")  # lectrice
    assert (
        change(nadia, pid, updates=[{"id": own["id"], "board_column": "todo"}]).status_code == 403
    )


def test_exports_are_logged_and_reserved_to_members(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    assert (
        julie.post("/api/exports", json={"kind": "gantt-pdf", "project_id": pid}).status_code == 204
    )
    entries = julie.get(f"/api/projects/{pid}/activity").json()
    assert entries[0]["summary"] == "Planning exporté en PDF"
    assert entries[0]["author"] == "Julie Bernard"
    karim = as_user("Karim Benali")
    assert (
        karim.post("/api/exports", json={"kind": "gantt-png", "project_id": pid}).status_code == 403
    )
    hidden = named(as_user("Sophie Garnier"), "Portail citoyen")["id"]
    nadia = as_user("Nadia Haddad")
    assert (
        nadia.post("/api/exports", json={"kind": "gantt-png", "project_id": hidden}).status_code
        == 404
    )
    assert nadia.post("/api/exports", json={"kind": "map-csv"}).status_code == 204


def test_a_card_is_created_in_a_column(as_user):
    """Retour du 30 octobre : on ne pouvait pas créer de tâche depuis le Kanban."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    julie.put(f"/api/projects/{pid}/board", json={"columns": CUSTOM})
    made = julie.post(
        f"/api/projects/{pid}/tasks",
        json={"name": "Carte du tableau", "start_date": "2026-11-02", "board_column": "recette"},
    )
    assert made.status_code == 201, made.text
    row = next(t for t in made.json()["tasks"] if t["name"] == "Carte du tableau")
    assert row["board_column"] == "recette" and row["progress"] == 10 and row["parent_id"] is None
    bad = julie.post(
        f"/api/projects/{pid}/tasks",
        json={"name": "Perdue", "start_date": "2026-11-02", "board_column": "nulle-part"},
    )
    assert bad.status_code == 422
    thomas = as_user("Thomas Roux")
    refused = thomas.post(
        f"/api/projects/{pid}/tasks", json={"name": "Non", "start_date": "2026-11-02"}
    )
    assert refused.status_code in (403, 404)
