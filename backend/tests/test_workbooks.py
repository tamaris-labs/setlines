"""Exports Excel (lot EF) : classeurs relus avec openpyxl, droits appliqués au contenu."""

import io
import re

from openpyxl import load_workbook
from test_rights import named

CONFIDENTIAL = ["Requalification de l'avenue", "Portail citoyen"]


def book(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return load_workbook(io.BytesIO(response.content))


def texts(workbook) -> str:
    return "\n".join(
        str(v)
        for sheet in workbook.worksheets
        for row in sheet.iter_rows(values_only=True)
        for v in row
        if v is not None
    )


def header(sheet) -> list:
    return [c.value for c in sheet[4] if c.value is not None]


def body(sheet) -> list[tuple]:
    return [r for r in sheet.iter_rows(min_row=5, values_only=True) if any(r)]


def save(client, name, scenario):
    sent = client.post("/api/peak/scenarios", json={"name": name, "scenario": scenario})
    assert sent.status_code == 201, sent.text
    return sent.json()["id"]


def test_peak_workbook_compares_saved_scenarios(as_user):
    sophie = as_user("Sophie Garnier")
    peak = sophie.get("/api/peak").json()
    first = next(p for p in peak["projects"] if not p["masked"] and p["state"] == "planned")
    team = peak["teams"][0]
    stop = save(sophie, "Sans le premier", {"actions": {first["id"]: {"action": "stop"}}})
    boost = {
        "key": "b1",
        "team_id": team["id"],
        "start": peak["months"][1],
        "months": 3,
        "days_per_month": 10,
        "daily_rate": 500,
    }
    extra = {
        "key": "x1",
        "name": "Nouvelle médiathèque",
        "team_id": team["id"],
        "days_per_month": 5,
        "months": 2,
        "rank": 1,
    }
    other = save(sophie, "Avec renfort", {"boosts": [boost], "extras": [extra]})

    response = sophie.get(f"/api/peak/export.xlsx?scenarios={stop},{other}")
    assert "arbitrage-scenarios-" in response.headers["content-disposition"]
    wb = book(response)
    assert wb.sheetnames == [
        "Synthèse",
        "Charge par équipe",
        "Projets décalés",
        "Conflits",
        "Couverture",
    ]

    summary = wb["Synthèse"]
    assert header(summary) == ["Indicateur", "Plan validé", "Sans le premier", "Avec renfort"]
    assert summary.freeze_panes == "B5"
    labels = [r[0] for r in body(summary)]
    assert "Projets décalés" in labels and "Non planifiables" in labels
    # L'administratrice voit les montants : coût des renforts et budget par exercice
    cost = next(r for r in body(summary) if r[0] == "Coût des renforts")
    assert cost[3] == 15_000
    assert any(str(r[0]).startswith("Budget ") for r in body(summary))

    load = wb["Charge par équipe"]
    assert header(load)[:4] == ["Équipe", "Mois", "Capacité · Plan validé", "Charge · Plan validé"]
    assert len(header(load)) == 2 + 2 * 3
    assert len(body(load)) == len(peak["teams"]) * len(peak["months"])
    assert load.cell(5, 2).number_format == "MMM YYYY"

    shifted = wb["Projets décalés"]
    rows = body(shifted)
    stopped = [r for r in rows if r[0] == "Sans le premier" and r[3] == first["name"]]
    assert stopped and stopped[0][4] == "arrêté" and stopped[0][2] == first["code"]
    assert any(r[3] == "Nouvelle médiathèque (inséré)" for r in rows)

    # Tracé au journal comme les autres exports
    log = sophie.get("/api/admin/activity").json()
    entries = log["entries"] if isinstance(log, dict) else log
    assert any("Arbitrage exportée en Excel" in e["summary"] for e in entries[:5])


def test_peak_workbook_hides_what_the_pilot_cannot_see(as_user):
    marc = as_user("Marc Lefèvre")  # pilote : le projet confidentiel est masqué
    peak = marc.get("/api/peak").json()
    assert any(p["masked"] for p in peak["projects"])
    assert all(p.get("code") is None for p in peak["projects"] if p["masked"])  # 0.8.4
    assert peak["budget"] is None  # il ne voit pas tous les montants
    team = peak["teams"][0]
    boost = {
        "key": "b1",
        "team_id": team["id"],
        "start": peak["months"][1],
        "months": 2,
        "days_per_month": 10,
        "daily_rate": 800,
    }
    sid = save(marc, "Renfort chiffré", {"boosts": [boost]})
    wb = book(marc.get(f"/api/peak/export.xlsx?scenarios={sid}"))
    content = texts(wb)
    for name in CONFIDENTIAL:
        assert name not in content
    labels = [r[0] for r in body(wb["Synthèse"])]
    assert "Coût des renforts" not in labels
    assert not any(str(label).startswith("Budget ") for label in labels)
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            assert all(c.number_format != '#,##0 "€"' for c in row), sheet.title


def test_peak_workbook_rejects_unknown_or_too_many_scenarios(as_user):
    sophie = as_user("Sophie Garnier")
    assert sophie.get("/api/peak/export.xlsx?scenarios=pas-un-id").status_code == 404
    unknown = "00000000-0000-0000-0000-000000000000"
    assert sophie.get(f"/api/peak/export.xlsx?scenarios={unknown}").status_code == 404
    ids = [save(sophie, f"S{i}", {}) for i in range(4)]
    assert sophie.get(f"/api/peak/export.xlsx?scenarios={','.join(ids)}").status_code == 422
    # Sans scénario : le plan validé seul
    wb = book(sophie.get("/api/peak/export.xlsx"))
    assert header(wb["Synthèse"]) == ["Indicateur", "Plan validé"]


def test_plan_workbook_lists_every_element(as_user):
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    plan = julie.get(f"/api/projects/{pid}/plan").json()
    response = julie.get(f"/api/projects/{pid}/plan.xlsx")
    assert "planning-messagerie-et-agendas-" in response.headers["content-disposition"]
    wb = book(response)
    sheet = wb["Planning"]
    assert sheet["A1"].value == "Messagerie et agendas"
    assert header(sheet) == [
        "Niveau",
        "Type",
        "Code",
        "Nom",
        "Début",
        "Fin",
        "Durée (jours)",
        "Avancement",
        "Responsable",
        "Équipe",
        "Entreprise",
        "Prédécesseurs",
        "Date protégée",
        "Date due",
        "Chemin critique",
    ]
    rows = body(sheet)
    assert len(rows) == len(plan["tasks"])
    assert {r[1] for r in rows} <= {"Phase", "Tâche", "Jalon"}
    assert all(re.fullmatch(r"T-\d+", r[2]) for r in rows)  # code lisible (0.8.4)
    assert sheet.cell(5, 5).number_format == "DD/MM/YYYY"
    assert sheet.cell(5, 8).number_format == "0%"
    milestones = [r for r in rows if r[1] == "Jalon"]
    assert all(r[6] == 0 for r in milestones)
    if plan["dependencies"]:
        assert any(r[11] for r in rows)  # prédécesseurs nommés
        assert any(r[14] == "oui" for r in rows)  # chemin critique
    entries = julie.get(f"/api/projects/{pid}/activity").json()
    assert entries[0]["summary"] == "Planning exporté en Excel"


def test_plan_workbook_follows_plan_rights(as_user):
    hidden = named(as_user("Sophie Garnier"), "Portail citoyen")["id"]
    nadia = as_user("Nadia Haddad")  # lectrice : le projet restreint est introuvable
    assert nadia.get(f"/api/projects/{hidden}/plan.xlsx").status_code == 404
    karim = as_user("Karim Benali")  # prestataire : pas d'export (cahier des charges, 8 bis)
    pid = named(karim, "Messagerie et agendas")["id"]
    assert karim.get(f"/api/projects/{pid}/plan.xlsx").status_code == 403


EN = {"X-Setline-Lang": "en"}


def test_workbooks_follow_the_screen_language(as_user):
    """L2 (0.2.1) : un écran anglais exporte des classeurs anglais, noms de fichiers compris."""
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    response = julie.get(f"/api/projects/{pid}/plan.xlsx", headers=EN)
    assert "schedule-messagerie-et-agendas-" in response.headers["content-disposition"]
    sheet = book(response)["Schedule"]
    assert header(sheet)[:4] == ["Level", "Type", "Code", "Name"]
    assert sheet["A2"].value.startswith("Schedule · from ")
    assert {r[1] for r in body(sheet)} <= {"Phase", "Task", "Milestone"}
    sophie = as_user("Sophie Garnier")
    response = sophie.get("/api/peak/export.xlsx", headers=EN)
    assert "prioritisation-scenarios-" in response.headers["content-disposition"]
    wb = book(response)
    assert wb.sheetnames == ["Summary", "Load by team", "Moved projects", "Conflicts", "Coverage"]
    content = texts(wb)
    for french in ("Exporté le", "Équipe", "Plan validé", "Aucun conflit", "Synthèse"):
        assert french not in content, french


def test_budget_workbook_follows_the_screen_language(as_user):
    """Vérification des profils 1.0.3 : l'export du budget restait en français en anglais."""
    sophie = as_user("Sophie Garnier")
    pid = named(sophie, "Messagerie et agendas")["id"]
    for url in (f"/api/projects/{pid}/budget.xlsx", "/api/portfolio/budget.xlsx"):
        wb = book(sophie.get(url, headers=EN))
        assert wb.sheetnames[0] == "Summary", url
        assert header(wb["Summary"])[:2] == ["Financial year", "Section"], url
        content = texts(wb)
        french_words = (
            "Exporté le",
            "Exercice",
            "Synthèse",
            "Payée le",
            "Engagé",
            "Fonctionnement",
        )
        for french in french_words:
            assert french not in content, (url, french)
    response = sophie.get("/api/portfolio/budget.xlsx", headers=EN)
    assert "budget-portfolio-" in response.headers["content-disposition"]
    # En français, rien ne change
    wb = book(sophie.get(f"/api/projects/{pid}/budget.xlsx"))
    assert wb.sheetnames[0] == "Synthèse"
    assert header(wb["Synthèse"])[:2] == ["Exercice", "Section"]
