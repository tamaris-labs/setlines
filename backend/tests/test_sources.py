"""Reprise d'un export CSV de Jira, Redmine ou OpenProject (0.6.3, lot 1) : lecteurs purs,
sécurité des fichiers (formules, archive trop grosse, XML)."""

import io
import zipfile
from datetime import date

import pytest

from app.models import TaskKind
from app.planning.importer import ImportError_, build, read_table, suggest_mapping
from app.planning.msproject import read_msproject
from app.planning.sources import HEADERS, detect, export_date

JIRA = (
    "Summary,Issue key,Issue id,Issue Type,Status,Priority,Assignee,Created,Due date,Resolved,"
    "Parent,Labels,Labels\n"
    "Portail citoyen,PROJ-1,10001,Epic,In Progress,High,,01/Dec/26 2:30 PM,31/Dec/26 12:00 AM,,,,\n"
    "Formulaire de contact,PROJ-2,10002,Story,Done,Medium,Julie Bernard,02/Dec/26 9:00 AM,"
    "10/Dec/26 12:00 AM,09/Dec/26 4:10 PM,10001,front,urgent\n"
    '"Valider les champs\nobligatoires",PROJ-3,10003,Sub-task,Done,Medium,Thomas Roux,'
    "03/Dec/26 9:00 AM,,08/Dec/26 5:00 PM,10002,,\n"
    "Moteur de recherche,PROJ-4,10004,Story,To Do,Low,,04/Dec/26 9:00 AM,20/Dec/26 12:00 AM,,"
    "PROJ-1,,\n"
    '=HYPERLINK("http://x"),PROJ-5,10005,Bug,To Do,Low,,05/Dec/26 9:00 AM,,,,,\n'
)
REDMINE_FR = (
    "#;Projet;Tracker;Statut;Priorité;Sujet;Assigné à;Début;Échéance;% réalisé;Tâche parente\n"
    "12;Site;Fonctionnalité;En cours;Normal;Refonte du site;Julie Bernard;2026-12-01;2026-12-31;"
    "30;\n"
    "13;Site;Tâche;Terminé;Normal;Maquettes;Thomas Roux;2026-12-01;2026-12-10;;12\n"
    "14;Site;Tâche;Nouveau;Normal;Intégration;Thomas Roux;2026-12-11;2026-12-24;;#12\n"
)
OPENPROJECT_EN = (
    "ID,Project,Type,Status,Subject,Assignee,Parent,Start date,Finish date,% Complete\n"
    "7,Alpha,Phase,In progress,Lancement,Sophie Garnier,,2026-12-01,2026-12-31,40\n"
    "8,Alpha,Task,Closed,Recette,Julie Bernard,7,2026-12-02,2026-12-12,\n"
    "9,Alpha,Task,New,Mise en ligne,Julie Bernard,7,2026-12-14,2026-12-30,0\n"
)


def table(csv: str, name: str = "export.csv"):
    return read_table(csv.encode(), name)


def test_each_tool_is_recognised_by_its_headers():
    assert table(JIRA).source == "jira"
    assert table(REDMINE_FR).source == "redmine"
    assert table(OPENPROJECT_EN).source == "openproject"
    assert detect(["Issue key", "Résumé", "Statut"]) == "jira"
    assert detect(["Clé de ticket", "Résumé"]) == "jira"
    assert detect(["Nom", "Début", "Fin"]) is None
    # Un tableau ordinaire reste ordinaire, sans traduction
    plain = table("Nom;Début;Fin\nTâche A;01/12/2026;05/12/2026\n")
    assert plain.source is None and plain.headers == ["Nom", "Début", "Fin"]


def test_jira_is_translated_into_a_tree_with_levels():
    t = table(JIRA)
    assert t.headers == HEADERS
    names = [r[2] for r in t.rows]
    # Parent avant ses enfants, quel que soit l'ordre du fichier ; le parent est un numéro
    # interne (« 10001 ») ou une clé (« PROJ-1 »)
    assert names[:4] == [
        "Portail citoyen",
        "Formulaire de contact",
        "Valider les champs\nobligatoires",
        "Moteur de recherche",
    ]
    assert [r[1] for r in t.rows] == [1, 2, 3, 2, 1]
    assert t.row_numbers == [2, 3, 4, 5, 6]


def test_jira_dates_and_progress_from_the_status():
    t = table(JIRA)
    contact = t.rows[1]
    assert contact[3] == date(2026, 12, 2) and contact[4] == date(2026, 12, 10)
    assert contact[5] == 100  # « Done » sans colonne d'avancement : terminé
    assert t.rows[0][5] is None  # « In Progress » : pas d'avancement inventé
    # Sans échéance, la fin est la date de résolution
    assert t.rows[2][4] == date(2026, 12, 8)
    assert contact[6] == "Julie Bernard" and contact[7] == "Done"


def test_export_dates():
    assert export_date("01/Dec/26 2:30 PM") == date(2026, 12, 1)
    assert export_date("1/déc./2026") == date(2026, 12, 1)
    assert export_date("15/janv./27 08:00") == date(2027, 1, 15)
    assert export_date("2026-12-01") == date(2026, 12, 1)
    assert export_date("2026-12-01T14:30:00.000+0100") == date(2026, 12, 1)
    assert export_date("01/12/2026 14:30") == date(2026, 12, 1)
    assert export_date("") is None
    assert export_date("bientôt") == "bientôt"  # gardée : le rapport l'annoncera


def test_redmine_french_with_semicolons_and_parent_task():
    t = table(REDMINE_FR)
    assert t.headers == HEADERS
    assert [r[2] for r in t.rows] == ["Refonte du site", "Maquettes", "Intégration"]
    assert [r[1] for r in t.rows] == [1, 2, 2]
    assert t.rows[0][5] == "30"  # la colonne « % réalisé » prime
    assert t.rows[1][5] == 100  # « Terminé » sans pourcentage
    assert t.rows[2][5] is None


def test_openproject_english():
    t = table(OPENPROJECT_EN)
    assert [r[1] for r in t.rows] == [1, 2, 2]
    assert t.rows[1][5] == 100 and t.rows[1][4] == date(2026, 12, 12)
    assert t.rows[0][6] == "Sophie Garnier"


def test_a_missing_parent_or_a_loop_leaves_the_row_at_the_root():
    loop = (
        "#;Sujet;Tracker;Statut;Début;Échéance;Tâche parente\n"
        "1;A;Tâche;Nouveau;2026-12-01;2026-12-05;2\n"
        "2;B;Tâche;Nouveau;2026-12-01;2026-12-05;1\n"
        "3;C;Tâche;Nouveau;2026-12-01;2026-12-05;99\n"
    )
    t = table(loop)
    assert sorted(r[2] for r in t.rows) == ["A", "B", "C"]
    assert all(isinstance(r[1], int) and r[1] >= 1 for r in t.rows)
    assert [r[1] for r in t.rows if r[2] == "C"] == [1]


def test_the_common_chain_takes_over_after_translation():
    t = table(JIRA)
    mapping = suggest_mapping(t.headers)
    assert {"id", "level", "name", "start", "end", "progress", "owner"} <= set(mapping)
    assert "status" not in mapping
    items, report = build(t, mapping)
    phases = [i for i in items if i.kind == TaskKind.phase]
    assert [p.name for p in phases] == ["Portail citoyen"]
    # La story qui a une sous-tâche est un regroupement : ses tâches rejoignent l'epic
    assert report.phases == 1 and report.imported == 3
    assert any("regroupement de niveau 2" in note for _, note in report.corrected)
    # Avancement repris du statut
    done = next(i for i in items if i.name.startswith("Valider"))
    assert done.progress == 100 and done.owner == "Thomas Roux"
    assert report.rejected == []


def test_a_formula_is_never_kept_as_is():
    items, _ = build(table(JIRA), suggest_mapping(table(JIRA).headers))
    names = [i.name for i in items]
    assert '\'=HYPERLINK("http://x")' in names
    assert not any(n.startswith(("=", "+", "@")) for n in names)
    # Les montants négatifs ou les signes de liste ne sont pas traités en formule quand ils se
    # lisent comme un nombre
    plain = table(
        "Nom;Début;Fin\n-12;01/12/2026;05/12/2026\n- Faire la liste;01/12/2026;05/12/2026\n"
    )
    got, _ = build(plain, suggest_mapping(plain.headers))
    assert [i.name for i in got] == ["-12", "'- Faire la liste"]


def _zip_of(size: int) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * size)
        archive.writestr("[Content_Types].xml", "<Types/>")
    return buffer.getvalue()


def test_an_excel_archive_that_unpacks_too_big_is_refused():
    big = _zip_of(51 * 1024 * 1024)
    assert len(big) < 1024 * 1024  # petit fichier, grosse bombe
    with pytest.raises(ImportError_, match="50 Mo"):
        read_table(big, "bombe.xlsx")
    # Un fichier qui n'est pas une archive reste « illisible », sans erreur brute
    with pytest.raises(ImportError_, match="illisible"):
        read_table(b"pas un zip", "faux.xlsx")


XML_HEAD = b'<?xml version="1.0"?>'


@pytest.mark.parametrize(
    "payload",
    [
        XML_HEAD
        + b'<!DOCTYPE Project [<!ENTITY x "boom">]><Project xmlns="http://schemas.microsoft.com/project"/>',
        XML_HEAD + b"<!-- " + b"x" * 5000 + b" --><!DOCTYPE Project []><Project/>",
        XML_HEAD + b'<!doctype Project [<!entity a "b">]><Project/>',
        '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE Project []><Project/>'.encode("utf-16"),
    ],
)
def test_xml_with_a_doctype_or_entities_is_refused(payload):
    with pytest.raises(ImportError_, match="DOCTYPE"):
        read_msproject(payload)
    with pytest.raises(ImportError_):
        read_table(payload, "planning.xml")


def test_preview_announces_the_recognised_tool(client):
    for text, source in ((JIRA, "jira"), (REDMINE_FR, "redmine"), (OPENPROJECT_EN, "openproject")):
        files = {"file": ("export.csv", io.BytesIO(text.encode()))}
        out = client.post("/api/import/preview", files=files)
        assert out.status_code == 200, out.text
        body = out.json()
        assert body["source"] == source
        assert body["mapping"]["name"] == 2 and "start" in body["mapping"]
    ordinary = b"Nom;Debut;Fin\nA;01/12/2026;05/12/2026\n"
    plain = client.post("/api/import/preview", files={"file": ("p.csv", io.BytesIO(ordinary))})
    assert plain.json()["source"] is None
