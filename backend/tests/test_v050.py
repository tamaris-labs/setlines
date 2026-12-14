"""0.5.0 « engagements et marge justes » (plan 0.5.0) : le fonctionnement.

Les droits par profil des routes changées sont dans `test_rights.py`.
"""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

from conftest import needs_pro
from test_rights import _person, named
from test_timesheet import last_weekday, m365_task

from app.resources.validated import split_validated

M365 = "Messagerie et agendas"


# --- Lot 1 : seuls les temps validés coûtent ---


def _entry(project, user, day, half_days=2, vendor=False):
    return SimpleNamespace(
        project_id=project, user_id=user, day=day, half_days=half_days, vendor=vendor
    )


def test_split_validated_counts_approved_weeks_only():
    p, q, u = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    monday, wednesday = date(2026, 11, 16), date(2026, 11, 18)
    approved = {(p, u, monday)}
    entries = [
        _entry(p, u, wednesday),  # semaine validée : coûte
        _entry(p, u, date(2026, 11, 25)),  # semaine suivante, non validée : à valider
        _entry(p, None, date(2026, 11, 25)),  # personne effacée : coûte comme avant
        _entry(q, u, date(2026, 11, 25)),  # projet sans validation : coûte
        _entry(p, u, date(2026, 11, 26), 1, vendor=True),  # prestataire : ni coût ni à valider
    ]
    counted, pending = split_validated(entries, {p}, approved)
    assert [e.day for e in counted] == [wednesday, date(2026, 11, 25), date(2026, 11, 25)]
    assert pending == 1.0
    # Sans projet à validation : tout coûte, rien à valider (comme avant la 0.5.0)
    assert split_validated(entries, set(), set()) == (entries, 0.0)


def _rate(client, team="Infrastructure", amount=400):
    teams = {t["name"]: t["id"] for t in client.get("/api/admin/rates").json()["teams"]}
    since = f"{date.today().year - 1}-06-01"
    out = client.post(
        "/api/admin/rates", json={"team_id": teams[team], "amount": amount, "valid_from": since}
    )
    assert out.status_code == 201, out.text


def test_time_costs_once_its_week_is_approved(as_user, client):
    _rate(client)
    julie = _person(as_user, "Julie Bernard")
    thomas = _person(as_user, "Thomas Roux")
    m365, task = m365_task(thomas, "Retour d'expérience")
    day = last_weekday()
    body = {"task_id": task["id"], "day": day.isoformat(), "half_days": 2}
    assert thomas.put("/api/time", json=body).status_code == 200
    sophie = _person(as_user, "Sophie Garnier")
    before = sophie.get(f"/api/projects/{m365}/time").json()
    assert before["pending_days"] is None  # sans validation : comme avant
    assert julie.patch(f"/api/projects/{m365}", json={"time_validation": True}).status_code == 200
    sent = sophie.get(f"/api/projects/{m365}/time").json()
    assert sent["spent_days"] == before["spent_days"]
    assert sent["pending_days"] >= 1
    assert sent["cost"] <= before["cost"] - 400
    # Le lecteur sans montants ne lit ni coût ni jours à valider
    reader = thomas.get(f"/api/projects/{m365}/time").json()
    assert reader["cost"] is None and reader["pending_days"] is None
    # Semaine envoyée puis validée : le temps coûte
    assert thomas.post("/api/me/time/submit", json={"start": day.isoformat()}).status_code == 200
    item = next(
        i for i in julie.get("/api/time/approvals").json()["items"] if i["person"] == "Thomas Roux"
    )
    out = julie.post(f"/api/time/approvals/{item['id']}", json={"decision": "approve"})
    assert out.status_code == 200
    after = sophie.get(f"/api/projects/{m365}/time").json()
    assert after["cost"] == sent["cost"] + 400
    assert after["pending_days"] == sent["pending_days"] - 1


def test_demand_spent_follows_validation(as_user, client):
    _rate(client)
    julie = _person(as_user, "Julie Bernard")
    thomas = _person(as_user, "Thomas Roux")
    m365, task = m365_task(thomas, "Retour d'expérience")
    day = last_weekday()
    thomas.put("/api/time", json={"task_id": task["id"], "day": day.isoformat(), "half_days": 2})
    sophie = _person(as_user, "Sophie Garnier")
    spent = sophie.get(f"/api/projects/{m365}/team-demand").json()["spent"]
    julie.patch(f"/api/projects/{m365}", json={"time_validation": True})
    later = sophie.get(f"/api/projects/{m365}/team-demand").json()["spent"]
    assert (later or 0) <= spent - 400
    assert named(sophie, M365)["id"] == m365


# --- Lot 2 : exercice de l'engagement, facture à sa date ---


def test_consolidate_counts_invoices_at_their_date():
    from app.budget.rules import OrderFacts, consolidate

    # Commande de l'exercice 2026, facturée en 2026 et en 2027
    order = OrderFacts(10_000, "ordered", 7_000, 2026, "investment", [(2026, 4_000), (2027, 3_000)])
    rows = {(r["fiscal_year"], r["section"]): r for r in consolidate([], [order])}
    assert rows[(2026, "investment")]["committed"] == 10_000
    assert rows[(2026, "investment")]["spent"] == 4_000
    assert rows[(2027, "investment")]["spent"] == 3_000
    assert rows[(2027, "investment")]["committed"] == 0


def _order(julie, project, number, **extra):
    body = {"number": number, "label": "Commande d'essai", "amount": 10_000}
    body |= {"ordered_on": "2026-12-15"} | extra
    out = julie.post(f"/api/projects/{project}/orders", json=body)
    assert out.status_code == 201, out.text
    return out.json(), next(o for o in out.json()["orders"] if o["number"] == number)


def test_order_takes_its_line_fiscal_year_and_invoice_its_date(as_user):
    julie = _person(as_user, "Julie Bernard")
    m365 = named(julie, M365)["id"]
    b = julie.post(
        f"/api/projects/{m365}/budget/lines",
        json={"section": "operating", "fiscal_year": 2027, "label": "Exercice 2027", "amount": 50},
    ).json()
    line = next(x for x in b["lines"] if x["label"] == "Exercice 2027")
    # Commandée en décembre 2026 sur une ligne de 2027 : engagée en 2027
    _, order = _order(julie, m365, "EX-1", budget_line_id=line["id"])
    assert order["fiscal_year"] == 2027
    # Sans ligne : l'année de commande ; exercice choisi à la main : il est gardé
    _, free = _order(julie, m365, "EX-2")
    assert free["fiscal_year"] == 2026
    _, chosen = _order(julie, m365, "EX-3", fiscal_year=2028)
    assert chosen["fiscal_year"] == 2028
    # Changer de ligne sans dire l'exercice : celui de la nouvelle ligne
    b = julie.patch(f"/api/orders/{free['id']}", json={"budget_line_id": line["id"]}).json()
    assert next(o for o in b["orders"] if o["number"] == "EX-2")["fiscal_year"] == 2027
    b = julie.patch(f"/api/orders/{free['id']}", json={"fiscal_year": 2026}).json()
    assert next(o for o in b["orders"] if o["number"] == "EX-2")["fiscal_year"] == 2026
    # Facture d'une commande de 2027 datée de 2028 : réalisée en 2028, signalée si future
    later = date.today().replace(year=date.today().year + 2).isoformat()
    b = julie.post(
        f"/api/orders/{order['id']}/invoices",
        json={"number": "FX-1", "amount": 1_000, "invoice_date": later},
    ).json()
    mine = next(o for o in b["orders"] if o["number"] == "EX-1")
    assert mine["invoices"][0]["future"] is True
    year = date.today().year + 2
    spent = {(r["fiscal_year"], r["section"]): r["spent"] for r in b["rows"]}
    assert spent[(year, "operating")] >= 1_000


# --- Lot 3 : contrôle des crédits ---


def _line(julie, project, label, amount=10_000):
    b = julie.post(
        f"/api/projects/{project}/budget/lines",
        json={"section": "operating", "fiscal_year": 2027, "label": label, "amount": amount},
    ).json()
    return next(x for x in b["lines"] if x["label"] == label)


def test_credit_control_warns_by_default_then_blocks(as_user):
    julie = _person(as_user, "Julie Bernard")
    client = _person(as_user, "Sophie Garnier")
    m365 = named(julie, M365)["id"]
    line = _line(julie, m365, "Crédits contrôlés")
    assert line["available"] == 10_000
    # Dans le disponible : aucun message
    b, first = _order(julie, m365, "CR-1", amount=8_000, budget_line_id=line["id"])
    assert b["warning"] is None and b["credit_control"] == "warn"
    # Au-delà : enregistrée, avec le message du plan
    b, second = _order(julie, m365, "CR-2", amount=4_400, budget_line_id=line["id"])
    assert b["warning"].startswith("La commande dépasse de 2 400,00 € le disponible de la ligne")
    assert next(x for x in b["lines"] if x["id"] == line["id"])["available"] == -2_400
    # Un geste qui n'aggrave pas le dépassement ne le reproche pas
    b = julie.patch(f"/api/orders/{second['id']}", json={"label": "Libellé corrigé"}).json()
    assert b["warning"] is None
    # Commande sans ligne : non contrôlée
    b, _ = _order(julie, m365, "CR-3", amount=50_000)
    assert b["warning"] is None
    # Bloquer : l'administration seule règle ; refus, rien n'est écrit
    assert julie.put("/api/admin/credit-control", json={"mode": "block"}).status_code == 403
    out = client.put("/api/admin/credit-control", json={"mode": "block"})
    assert out.status_code == 200 and out.json() == {"mode": "block", "available": True}
    before = julie.get(f"/api/projects/{m365}/budget").json()
    refused = julie.post(
        f"/api/projects/{m365}/orders",
        json={"number": "CR-4", "label": "Refusée", "amount": 100, "ordered_on": "2027-01-04",
              "budget_line_id": line["id"]},
    )  # fmt: skip
    assert refused.status_code == 422 and "bloque les dépassements" in refused.json()["detail"]
    raised = julie.patch(f"/api/orders/{first['id']}", json={"amount": 9_000})
    assert raised.status_code == 422
    # Baisser le prévu sous l'engagé (écran comme assistant) : refusé aussi
    lowered = julie.patch(f"/api/budget-lines/{line['id']}", json={"amount": 5_000})
    assert lowered.status_code == 422
    after = julie.get(f"/api/projects/{m365}/budget").json()
    assert after["committed"] == before["committed"] and len(after["orders"]) == len(
        before["orders"]
    )
    # Aucun : plus de message
    client.put("/api/admin/credit-control", json={"mode": "off"})
    b, _ = _order(julie, m365, "CR-5", amount=100, budget_line_id=line["id"])
    assert b["warning"] is None and b["credit_control"] == "off"


def test_credit_control_needs_the_detailed_budget(as_user, client, db):
    from app.models import Tenant

    name = client.get("/api/auth/me").json()["tenant"]
    with db() as s:
        tenant = s.query(Tenant).filter(Tenant.name == name).one()
        tenant.hidden_modules = [*(tenant.hidden_modules or []), "budget_detail"]
        s.commit()
    s = client.get("/api/admin/credit-control").json()
    assert s["available"] is False
    julie = _person(as_user, "Julie Bernard")
    m365 = named(julie, M365)["id"]
    assert julie.get(f"/api/projects/{m365}/budget").json()["credit_control"] == "off"


@needs_pro
def test_assistant_budget_gesture_goes_through_the_credit_control(as_user):
    from app.ai.routes import get_provider
    from app.main import app
    from app.pro.ai.actions import MODULES

    # /apply est fermé sans fournisseur : un fournisseur factice, jamais appelé (test_rights)
    app.dependency_overrides[get_provider] = lambda: object()
    try:
        _assistant_gesture(as_user, MODULES)
    finally:
        app.dependency_overrides.pop(get_provider, None)


def _assistant_gesture(as_user, modules):
    julie = _person(as_user, "Julie Bernard")
    admin = _person(as_user, "Sophie Garnier")
    settings = {"enabled": False, "provider": "none", "actions": list(modules)}
    assert admin.put("/api/ai/settings", json=settings).status_code == 200
    m365 = named(julie, M365)["id"]
    line = _line(julie, m365, "Ligne de l'assistant")
    _order(julie, m365, "AS-1", amount=8_000, budget_line_id=line["id"])

    def lower(amount):
        args = {
            "project": m365,
            "line": "Ligne de l'assistant",
            "amount": amount,
            "reason": "Essai",
        }
        out = julie.post("/api/ai/apply", json={"items": [{"kind": "budget_update", "args": args}]})
        assert out.status_code == 200, out.text
        return out.json()

    # Avertir : le geste est fait, et son compte rendu dit le dépassement
    done = lower(6_000)
    assert done["applied"] is True
    assert "sous ses commandes engagées" in json.dumps(done, ensure_ascii=False)
    # Bloquer : le geste est refusé et dit pourquoi
    admin.put("/api/admin/credit-control", json={"mode": "block"})
    refused = lower(5_000)
    assert refused["applied"] is False
    assert "bloque les dépassements" in json.dumps(refused, ensure_ascii=False)


# --- Lot 4 : budget en Excel, mandaté ---


def test_budget_workbook_one_sheet_per_project_and_summary(as_user):
    import io

    from openpyxl import load_workbook

    julie = _person(as_user, "Julie Bernard")
    m365 = named(julie, M365)["id"]
    line = _line(julie, m365, "Ligne exportée", 5_000)
    _, order = _order(julie, m365, "XL-1", amount=3_000, budget_line_id=line["id"])
    b = julie.post(
        f"/api/orders/{order['id']}/invoices",
        json={"number": "FXL", "amount": 1_000, "invoice_date": "2027-02-01",
              "paid_on": "2027-03-15"},
    ).json()  # fmt: skip
    assert b["paid"] >= 1_000
    assert any(r["paid"] >= 1_000 for r in b["rows"] if r["fiscal_year"] == 2027)
    out = julie.get(f"/api/projects/{m365}/budget.xlsx")
    assert out.status_code == 200, out.text
    book = load_workbook(io.BytesIO(out.content))
    assert book.sheetnames[0] == "Synthèse" and len(book.sheetnames) == 2
    cells = [c for row in book.worksheets[1].iter_rows(values_only=True) for c in row]
    assert "Commande XL-1" in cells and "FXL" in cells and "Ligne exportée" in cells
    # Le montant d'une commande n'apparaît qu'une fois (pas de double compte par facture)
    rows = list(book.worksheets[1].iter_rows(values_only=True))
    assert sum(1 for r in rows if r[0] == "Commande XL-1") == 1
    # Portefeuille : une feuille par projet lisible avec budget, plus la synthèse
    whole = julie.get("/api/portfolio/budget.xlsx")
    assert whole.status_code == 200
    assert len(load_workbook(io.BytesIO(whole.content)).sheetnames) >= 2
    # Inscrit au journal du projet
    feed = julie.get(f"/api/projects/{m365}/activity")
    if feed.status_code == 200:
        assert "Budget exporté en Excel" in feed.text


# --- Lot 5 : règle d'un programme ---


def test_programme_progress_weighs_effort_and_counts_done_at_100():
    from app.governance.programme import progress_of

    def leaf(status, progress, effort, budget=0.0):
        return {
            "status": status,
            "progress": progress,
            "effort_total": effort,
            "budget_planned": budget,
        }

    # 30 j à 50 %, 10 j terminés (100 %) : (15 + 10) / 40 = 62,5, arrondi au demi supérieur
    assert progress_of([leaf("active", 50, 30), leaf("done", 80, 10)]) == 63
    # Sans charge : par le budget ; sans budget : moyenne ; rien : la valeur du programme
    assert progress_of([leaf("active", 20, 0, 300), leaf("active", 60, 0, 100)]) == 30
    assert progress_of([leaf("active", 20, 0), leaf("active", 60, 0)]) == 40
    assert progress_of([], fallback=7) == 7


def test_programme_same_rule_in_the_list_and_the_committee(as_user):
    """Liste des projets et comité donnent le même avancement ; la règle est dite ; le total du
    comité ne compte pas deux fois un sous-projet inscrit avec son programme."""
    sophie = _person(as_user, "Sophie Garnier")
    video = named(sophie, "Vidéoprotection, phase 2")
    assert video["programme_rule"] and "terminés compris" in video["programme_rule"]
    assert all(c["effort_total"] is not None for c in video["children"])
    child = video["children"][0]
    body = {"title": "Revue", "held_on": "2026-12-01"}
    made = sophie.post("/api/committees", json=body).json()
    ids = [video["id"], child["id"]]
    out = sophie.patch(f"/api/committees/{made['id']}", json={"project_ids": ids}).json()
    lines = {x["name"]: x for x in out["lines"]}
    assert lines[video["name"]]["progress"] == video["progress"]
    assert out["totals"]["budget_planned"] == video["budget_planned"]


def test_programme_budget_tab_sums_its_sub_projects(as_user):
    sophie = _person(as_user, "Sophie Garnier")
    video = named(sophie, "Vidéoprotection, phase 2")
    got = sophie.get(f"/api/projects/{video['id']}/budget/programme").json()
    assert got["projects"] and got["unread"] == 0
    assert got["planned"] == round(sum(p["planned"] for p in got["projects"]), 2)
    assert got["planned"] == video["budget_planned"]


def test_programme_without_effort_on_one_leaf_weighs_by_budget():
    """Un sous-projet terminé sans charge connue ne doit pas peser zéro (Vidéoprotection)."""
    from app.governance.programme import progress_of

    leaves = [
        {"status": "active", "progress": 0, "effort_total": 116, "budget_planned": 220_000},
        {"status": "active", "progress": 0, "effort_total": 116, "budget_planned": 200_000},
        {"status": "done", "progress": 100, "effort_total": 0, "budget_planned": 45_000},
    ]
    assert progress_of(leaves) == 10  # 45 / 465


# --- Lot 6 : marge calculée et jours vendus ---


def test_computed_margin_is_revenue_minus_purchases_minus_time():
    from app.portfolio.margin import computed_margin

    assert computed_margin(60_000, 12_000, 8_500.5) == 39_499.5
    assert computed_margin(None, 12_000, 1) is None
    assert computed_margin(1_000, None, None) == 1_000


def test_computed_margin_and_sold_days_on_a_client_project(client, as_user):
    pid = named(client, "Messagerie et agendas")["id"]
    body = {"client_name": "Client industriel", "revenue_actual": 60000, "margin_actual": -4000}
    assert client.patch(f"/api/projects/{pid}", json=body).status_code == 200
    plan = client.get(f"/api/projects/{pid}/plan").json()
    task = next(t for t in plan["tasks"] if t["kind"] == "task")
    day = last_weekday().isoformat()  # un jour ouvré : le week-end se refuse (0.5.1)
    logged = client.put("/api/time", json={"task_id": task["id"], "day": day, "half_days": 2})
    assert logged.status_code == 200, logged.text
    # Le mode se choisit par la responsable du projet (décision du 27/11), pas par l'administration
    julie = _person(as_user, "Julie Bernard")
    out = julie.patch(f"/api/projects/{pid}", json={"margin_mode": "computed", "sold_days": 20})
    assert out.status_code == 200, out.text
    got = named(client, "Messagerie et agendas")
    assert got["margin_mode"] == "computed" and got["sold_days"] == 20
    assert got["consumed_days"] >= 1
    cost = got["margin_time_cost"] or 0
    assert got["margin_actual"] == round(60000 - got["budget_spent"] - cost, 2)
    assert got["unrated_days"] is not None
    # En mode calculé, la marge réalisée ne se saisit plus
    refused = client.patch(f"/api/projects/{pid}", json={"margin_actual": 5})
    assert refused.status_code == 422
    summary = client.get("/api/portfolio/summary").json()
    assert summary["margin_actual"] == got["margin_actual"]
    # Sans les montants : le mode se lit, ni marge ni jours ; pas de modification
    nadia = _person(as_user, "Nadia Haddad")
    seen = named(nadia, "Messagerie et agendas")
    assert seen["margin_actual"] is None and seen["sold_days"] is None
    assert seen["margin_time_cost"] is None and seen["consumed_days"] is None
    karim = _person(as_user, "Karim Benali")
    assert karim.patch(f"/api/projects/{pid}", json={"sold_days": 1}).status_code in (403, 404)


# --- Lot 7 : idées de la 0.4.3 reprises ---


def test_missing_days_of_a_sent_week():
    from app.resources.approvals import missing_days

    monday = date(2026, 11, 23)
    entries = [
        SimpleNamespace(day=monday, half_days=2),
        SimpleNamespace(day=date(2026, 11, 24), half_days=1),
    ]
    # Jeudi : lundi complet, mardi à moitié, mercredi vide ; jeudi pas fini, vendredi pas venu
    assert missing_days(entries, monday, date(2026, 11, 26)) == [
        date(2026, 11, 24),
        date(2026, 11, 25),
    ]


def test_a_lead_approving_her_own_week_is_flagged_not_refused(as_user):
    julie = _person(as_user, "Julie Bernard")
    m365, task = m365_task(julie, "Retour d'expérience")
    assert julie.patch(f"/api/projects/{m365}", json={"time_validation": True}).status_code == 200
    day = last_weekday()
    body = {"task_id": task["id"], "day": day.isoformat(), "half_days": 2}
    assert julie.put("/api/time", json=body).status_code == 200
    sent = julie.post("/api/me/time/submit", json={"start": day.isoformat()})
    assert sent.status_code == 200 and isinstance(sent.json()["missing"], list)
    item = next(
        i
        for i in julie.get("/api/time/approvals").json()["items"]
        if i["person"] == "Julie Bernard"
    )
    assert item["own"] is True
    out = julie.post(f"/api/time/approvals/{item['id']}", json={"decision": "approve"})
    assert out.status_code == 200
    seen = _person(as_user, "Sophie Garnier").get(f"/api/projects/{m365}/time").json()
    assert {"person": "Julie Bernard", "week": str(day - timedelta(days=day.weekday()))} in seen[
        "self_approved"
    ]
    history = _person(as_user, "Sophie Garnier").get(f"/api/projects/{m365}/activity").json()
    assert any(
        "validée par la personne elle-même" in json.dumps(h, ensure_ascii=False) for h in history
    )


def test_programme_budget_says_how_many_drafts_it_leaves_out(as_user):
    """Vérification 0.5.0 : « Hébergement hors cloud Microsoft », brouillon d'Autonomie numérique
    (lancé), est hors du cumul ; l'onglet le dit au lieu de l'exclure sans un mot."""
    sophie = _person(as_user, "Sophie Garnier")
    programme = named(sophie, "Autonomie numérique")
    got = sophie.get(f"/api/projects/{programme['id']}/budget/programme").json()
    assert got["drafts"] >= 1
    assert "Hébergement hors cloud Microsoft" not in {p["name"] for p in got["projects"]}


def test_my_week_has_one_row_per_task_logged_on_several_days(as_user):
    """Vérification 0.5.0 : une tâche saisie deux jours de la même semaine, sans y être affectée,
    donnait deux lignes identiques dans « Ma semaine »."""
    julie = _person(as_user, "Julie Bernard")
    _, task = m365_task(julie, "Retour d'expérience")
    day = last_weekday() - timedelta(days=7)
    monday = day - timedelta(days=day.weekday())
    for d in (monday, monday + timedelta(days=1)):
        body = {"task_id": task["id"], "day": d.isoformat(), "half_days": 1}
        assert julie.put("/api/time", json=body).status_code == 200
    rows = julie.get(f"/api/me/time?start={monday.isoformat()}").json()["rows"]
    assert [r["task_id"] for r in rows].count(task["id"]) == 1
