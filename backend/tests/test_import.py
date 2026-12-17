"""Import Excel et CSV (lot L4, section 7 du cahier des charges)."""

import io
import json
from datetime import date
from pathlib import Path

import pytest

from app.models import TaskKind
from app.planning.importer import (
    ImportError_,
    build,
    parse_date,
    parse_duration,
    parse_flag,
    parse_level,
    parse_predecessors,
    parse_progress,
    read_table,
    suggest_mapping,
)

# --- Lecture des valeurs ---


def test_dates():
    assert parse_date("03/02/2027") == date(2027, 2, 3)
    assert parse_date("2027-02-03") == date(2027, 2, 3)
    assert parse_date("03.02.2027") == date(2027, 2, 3)
    assert parse_date("03/02/27") == date(2027, 2, 3)
    assert parse_date("lun 03/02/27") == date(2027, 2, 3)  # export MS Project
    assert parse_date(46421) == date(2027, 2, 3)  # numéro de série Excel
    assert parse_date("") is None
    with pytest.raises(ValueError):
        parse_date("demain")


def test_durations_in_working_days():
    assert parse_duration(5) == 5
    assert parse_duration("5 j") == 5
    assert parse_duration("3 sem.") == 15
    assert parse_duration("2 semaines") == 10
    assert parse_duration("1 mois") == 20
    assert parse_duration("2,5 jours") == 3
    assert parse_duration("4 days") == 4
    assert parse_duration("0") == 0


def test_progress_levels_flags_links():
    assert parse_progress("40 %") == 40
    assert parse_progress(0.4) == 40
    assert parse_progress("0,4") == 40
    assert parse_progress(40) == 40
    assert parse_level("1.2.3", wbs=True) == 3 and parse_level("2", wbs=True) == 1
    assert parse_level(2) == 2 and parse_level("2") == 2
    assert parse_flag("x") is True and parse_flag("non") is False
    assert parse_predecessors("4") == [("4", "FS", 0)]
    assert parse_predecessors("4FS;7") == [("4", "FS", 0), ("7", "FS", 0)]
    assert parse_predecessors("13FS+5j") == [("13", "FS", 5)]
    assert parse_predecessors("3DD") == [("3", "DD", 0)]


def test_column_synonyms():
    headers = ["N°", "Nom de la tâche", "Début", "Fin", "Durée", "% achevé", "Prédécesseurs"]
    mapping = suggest_mapping(headers)
    assert mapping == {
        "id": 0,
        "name": 1,
        "start": 2,
        "end": 3,
        "duration": 4,
        "progress": 5,
        "predecessors": 6,
    }
    english = suggest_mapping(["Task Name", "Start", "Finish", "Percent Complete", "Outline Level"])
    assert english == {"name": 0, "start": 1, "end": 2, "progress": 3, "level": 4}


# --- Construction ---

CSV = """\
Tâche;Niveau;Début;Fin;Durée;Avancement;Jalon;Prédécesseurs;Équipe
Études;1;;;;;;;
Diagnostic;2;04/01/2027;15/01/2027;;100 %;;;Bâtiments
Avant-projet;2;18/01/2027;;3 sem.;0,5;;2;Inconnue
Validation;2;05/02/2027;;0;;x;3;
;2;01/02/2027;;;;;;
Sans date;2;;;5;;;;
Chantier;1;08/02/2027;;10;;;4;
Boucle A;1;01/03/2027;;5;;;9;
Boucle B;1;08/03/2027;;5;;;8;
Réception;1;;20/03/2027;;;;99;
"""


def test_build_rules_and_report():
    table = read_table(CSV.encode("cp1252"), "planning.csv")
    mapping = suggest_mapping(table.headers)
    items, report = build(table, mapping, {"batiments": "team-bat"})
    by_name = {i.name: i for i in items}
    assert by_name["Études"].kind == TaskKind.phase
    assert by_name["Diagnostic"].parent == by_name["Études"].key
    assert by_name["Diagnostic"].team_id == "team-bat"
    assert by_name["Avant-projet"].end == date(2027, 2, 5)  # 15 jours ouvrés
    assert by_name["Avant-projet"].progress == 50
    assert by_name["Validation"].kind == TaskKind.milestone
    assert by_name["Chantier"].parent is None  # niveau 1 sans enfant : tâche hors phase
    # Fin seule (un samedi) : début déduit à fin moins 5 jours ouvrés, du lundi au vendredi
    assert by_name["Réception"].start == date(2027, 3, 15)
    reasons = dict(report.rejected)
    assert reasons[6] == "nom manquant"
    assert reasons[7] == "aucune date (début ou fin)"
    notes = " | ".join(n for _, n in report.corrected)
    assert "équipe « Inconnue » inconnue" in notes
    assert "prédécesseur 99 introuvable" in notes
    assert report.phases == 1 and report.milestones == 1


def test_mapping_must_name_a_task_and_a_date():
    table = read_table(CSV.encode(), "planning.csv")
    with pytest.raises(ImportError_):
        build(table, {"name": 0})


def test_unknown_format_is_refused():
    with pytest.raises(ImportError_, match="xlsx, .csv ou .xml"):
        read_table(b"%PDF", "planning.pdf")


# --- API ---


def example_file(client) -> bytes:
    response = client.get("/api/import/example.xlsx")
    assert response.status_code == 200
    return response.content


def portfolio(client) -> str:
    return client.get("/api/projects/new/options").json()["portfolios"][0]["id"]


def run_import(client, content, filename, mapping, target):
    return client.post(
        "/api/import",
        files={"file": (filename, io.BytesIO(content))},
        data={"mapping": json.dumps(mapping), "target": json.dumps(target)},
    )


def test_example_file_imports_cleanly(client):
    content = example_file(client)
    preview = client.post(
        "/api/import/preview", files={"file": ("modele.xlsx", io.BytesIO(content))}
    ).json()
    assert preview["row_count"] == 30 and len(preview["rows"]) == 10
    assert preview["headers"][2] == "Nom de la tâche"
    assert preview["mapping"]["name"] == 2 and preview["mapping"]["level"] == 1
    result = run_import(
        client,
        content,
        "modele.xlsx",
        preview["mapping"],
        {"project": {"name": "Téléphonie IP", "portfolio_id": portfolio(client)}},
    )
    assert result.status_code == 201, result.text
    report = result.json()
    assert report["created"] and report["rejected"] == []
    assert report["phases"] == 5 and report["milestones"] == 3
    assert report["imported"] == 25  # 22 tâches et 3 jalons
    plan = client.get(f"/api/projects/{report['project_id']}/plan").json()
    assert len(plan["dependencies"]) >= 24
    tasks = {t["name"]: t for t in plan["tasks"]}
    assert tasks["Recueil des besoins"]["owner"] == "Julie Bernard"
    assert tasks["Recueil des besoins"]["team_id"] is not None
    assert tasks["Recueil des besoins"]["progress"] == 100
    assert tasks["Cadrage"]["kind"] == "phase"
    # La fiche reflète le planning importé
    project = client.get(f"/api/projects/{report['project_id']}").json()
    assert project["has_plan"] and project["manager"] == "Sophie Garnier"
    assert [m["name"] for m in project["milestones"]][-1] == "Fin du projet"


def test_import_into_an_empty_project_and_refusals(client, as_user):
    content = CSV.encode("utf-8")
    preview = client.post(
        "/api/import/preview", files={"file": ("p.csv", io.BytesIO(content))}
    ).json()
    projects = {p["name"]: p for p in client.get("/api/projects").json()}
    empty = projects["Plan mercredi"]["id"]  # jalons seuls, pas de planning
    ok = run_import(client, content, "p.csv", preview["mapping"], {"project_id": empty})
    assert ok.status_code == 201 and not ok.json()["created"]
    assert len(ok.json()["rejected"]) == 2
    notes = " ".join(c["note"] for c in ok.json()["corrected"])
    assert "boucle" in notes  # Boucle A ↔ Boucle B
    again = run_import(client, content, "p.csv", preview["mapping"], {"project_id": empty})
    assert again.status_code == 409
    nadia = as_user("Nadia Haddad")  # lectrice : ne crée rien
    denied = run_import(
        nadia,
        content,
        "p.csv",
        preview["mapping"],
        {
            "project": {
                "name": "Essai",
                "portfolio_id": projects["Plan mercredi"]["portfolio"]["id"],
            }
        },
    )
    assert denied.status_code == 403


def test_preview_rejects_unreadable_files(client):
    bad = client.post("/api/import/preview", files={"file": ("x.xlsx", io.BytesIO(b"pas excel"))})
    assert bad.status_code == 422 and "illisible" in bad.json()["detail"]


def test_import_routes_run_outside_the_event_loop():
    """B-08 (rc.25) : lecture et analyse synchrones, donc routes en « def » (servies dans le
    pool de threads) ; en « async def », un gros classeur bloquait toutes les requêtes."""
    import inspect

    from app.planning import imports

    assert not inspect.iscoroutinefunction(imports.preview)
    assert not inspect.iscoroutinefunction(imports.run)


def test_import_says_when_an_owner_has_no_role_on_the_project(client):
    """0.2.1, F3 : une tâche importée « à » une personne sans rôle sur le projet lui arrivait
    « à vous » en lecture seule, sans que l'import le dise."""
    content = (
        "Nom;Début;Fin;Responsable\n"
        "Recette;04/01/2027;15/01/2027;Nadia Haddad\n"
        "Bascule;18/01/2027;22/01/2027;Quelqu'un d'extérieur\n"
    ).encode()
    preview = client.post(
        "/api/import/preview", files={"file": ("r.csv", io.BytesIO(content))}
    ).json()
    done = run_import(
        client,
        content,
        "r.csv",
        preview["mapping"],
        {"project": {"name": "Import des rôles", "portfolio_id": portfolio(client)}},
    )
    assert done.status_code == 201, done.text
    notes = [c["note"] for c in done.json()["corrected"]]
    assert any(n.startswith("Nadia Haddad n'a pas de rôle sur le projet") for n in notes), notes
    assert not any("extérieur" in n for n in notes)


def test_report_follows_the_screen_language(client):
    """Revue de code de la 1.2.0 (1.2.1) : le compte rendu ligne à ligne de l'import de planning
    suit la langue de l'écran ; noms et valeurs du fichier restent tels quels."""
    content = (
        "Tâche;Début;Fin;Avancement;Prédécesseurs;Équipe\n"
        "Recette;32/13/2027;20/03/2027;;;\n"
        "Bascule;01/03/2027;05/03/2027;150;x?;Inconnue\n"
        "Clôture;10/03/2027;12/03/2027;;;Durée\n"
        ";01/03/2027;;;;\n"
    ).encode()
    preview = client.post("/api/import/preview", files={"file": ("p.csv", io.BytesIO(content))})
    mapping = preview.json()["mapping"]

    def report(lang):
        return client.post(
            "/api/import",
            files={"file": ("p.csv", io.BytesIO(content))},
            data={
                "mapping": json.dumps(mapping),
                "target": json.dumps(
                    {"project": {"name": "Essai langue", "portfolio_id": portfolio(client)}}
                ),
                "dry_run": "true",
            },
            headers={"X-Setline-Lang": lang},
        ).json()

    en, fr = report("en"), report("fr")
    notes = [c["note"] for c in en["corrected"]]
    assert "Start unreadable (32/13/2027)" in notes, notes
    assert "progress 150 brought back between 0 and 100" in notes, notes
    assert "unreadable predecessor (x?), links ignored" in notes, notes
    assert "team “Inconnue” unknown, left empty" in notes, notes
    # Un nom saisi qui ressemble à un libellé connu garde sa forme (relecture de la 1.2.1)
    assert "team “Durée” unknown, left empty" in notes, notes
    assert [r["reason"] for r in en["rejected"]] == ["name missing"]
    assert "Début illisible (32/13/2027)" in [c["note"] for c in fr["corrected"]]
    assert not any("illisible" in n or "ramené" in n for n in notes), notes


def test_budget_row_limit_matches_its_message():
    """Le texte fixe « 5 000 lignes au plus » (relevé des textes, 1.2.1) suit `MAX_ROWS`."""
    from app.budget import import_read

    text = (Path(import_read.__file__)).read_text(encoding="utf-8")
    assert f"Fichier trop long : {import_read.MAX_ROWS:,} lignes au plus".replace(",", " ") in text


def test_target_fields_follow_the_screen_language(client):
    """Tri du 16/12 (1.2.0) : les champs cibles de l'import suivent la langue de l'écran."""
    content = CSV.encode("utf-8")
    fr = client.post("/api/import/preview", files={"file": ("p.csv", io.BytesIO(content))}).json()
    en = client.post(
        "/api/import/preview",
        files={"file": ("p.csv", io.BytesIO(content))},
        headers={"X-Setline-Lang": "en"},
    ).json()
    labels = {f["key"]: f["label"] for f in en["fields"]}
    assert labels["predecessors"] == "Predecessors" and labels["name"] == "Name"
    assert labels["actual_end"] == "Actual end" and labels["id"] == "ID"
    assert {f["key"]: f["label"] for f in fr["fields"]}["predecessors"] == "Prédécesseurs"
