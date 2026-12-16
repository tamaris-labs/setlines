"""0.5.1 « budget importé et pluriannuel » (plan 0.5.1) : le fonctionnement.

Les droits par profil des routes nouvelles sont dans `test_rights.py`.
"""

from __future__ import annotations

import io
import uuid
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook
from test_rights import named

from app.budget import ap as calc
from app.budget import import_read as rd

M365 = "Messagerie et agendas"
VIDEO = "Vidéoprotection, phase 2"


# --- Lot 2 et 3 : calculs purs ---


def test_carryovers_move_credits_without_changing_the_total():
    voted = {2026: 400_000, 2027: 500_000}
    carries = [calc.Carry(2026, 2027, 40_000)]
    assert calc.in_force(voted, carries) == {2026: 360_000, 2027: 540_000}
    paid = {2026: 312_400}
    assert calc.carry_room(voted, carries, paid, 2026) == 47_600
    assert calc.check_carry(voted, carries, paid, 2026, 2027, 47_600) is None
    assert "47 600,00" in calc.check_carry(voted, carries, paid, 2026, 2027, 50_000)
    assert calc.check_carry(voted, carries, paid, 2026, 2028, 1) is not None  # N vers N+1
    out = calc.schedule(1_200_000, voted, carries, {2026: {"committed": 402_000, "paid": 312_400}})
    y26 = out["credits"][0]
    assert (y26["voted"], y26["carried_out"], y26["amount"]) == (400_000, 40_000, 360_000)
    assert y26["over"] == 42_000 and y26["remaining"] == 47_600
    assert out["credits"][1]["carried_in"] == 40_000
    assert out["credits_total"] == 900_000 and out["remaining"] == 1_200_000 - 312_400


def test_cancelling_or_revising_keeps_what_was_carried_covered():
    voted = {2026: 100, 2027: 0, 2028: 0}
    first, second = calc.Carry(2026, 2027, 60), calc.Carry(2027, 2028, 50)
    carries = [first, second]
    # 2027 a déjà reporté 50 en 2028 : annuler le premier report laisserait 2027 à −50
    assert calc.in_force(voted, [second])[2027] == -50
    assert calc.check_cancel(voted, carries, {2027: 1}, first) == 2027
    assert calc.check_cancel(voted, carries, {}, second) is None
    # Réviser à la baisse le CP de 2026 sous ce qui en est parti : refusé
    assert calc.check_revision({2026: 30}, [first], {}) == 2026
    assert calc.check_revision({2026: 60}, [first], {}) is None


def test_programme_ap_covers_leaves_without_their_own_ap():
    a, b, c, d = (calc.Node(x) for x in "abcd")
    c.has_ap = True
    d.draft = True
    sub = calc.Node("sub", children=[b])
    root = calc.Node("root", children=[a, sub, c, d])
    covered, own = calc.coverage(root, launched=True)
    assert [n.id for n in covered] == ["a", "b"] and [n.id for n in own] == ["c"]
    covered, _ = calc.coverage(root, launched=False)
    assert "d" in [n.id for n in covered]  # programme en préparation : ses brouillons comptent


# --- Lot 2 : AP d'un programme, enveloppe du privé ---


def _children(client, name):
    return named(client, name)["children"]


def test_programme_ap_consolidates_its_operations(as_user):
    sophie = as_user("Sophie Garnier")
    video = named(sophie, VIDEO)
    leaves = [c for c in video["children"] if not c["children"] and c["status"] != "draft"]
    assert len(leaves) >= 2
    own, other = leaves[0], leaves[1]
    url = f"/api/projects/{video['id']}/authorisation"
    # L'AP de la démonstration (jeu d'essai 0.5.1) laisse la place à celle de l'essai
    assert sophie.delete(url).status_code == 200
    # Une opération garde son AP propre
    put = sophie.put(
        f"/api/projects/{own['id']}/authorisation",
        json={"reference": "AP-2025-11", "amount": 50_000, "credits": []},
    )
    assert put.status_code == 200, put.text
    # Une dépense d'investissement payée en 2026 sur une autre opération
    line = sophie.post(
        f"/api/projects/{other['id']}/budget/lines",
        json={"section": "investment", "fiscal_year": 2026, "label": "Caméras", "amount": 90_000,
              "reason": "Essai"},
    )  # fmt: skip
    assert line.status_code == 201, line.text
    line_id = next(x["id"] for x in line.json()["lines"] if x["label"] == "Caméras")
    order = sophie.post(
        f"/api/projects/{other['id']}/orders",
        json={"number": "BC-V1", "label": "Mâts", "amount": 80_000, "ordered_on": "2026-02-01",
              "budget_line_id": line_id},
    ).json()  # fmt: skip
    order_id = next(o["id"] for o in order["orders"] if o["number"] == "BC-V1")
    paid = sophie.post(
        f"/api/orders/{order_id}/invoices",
        json={"number": "F-V1", "amount": 30_000, "invoice_date": "2026-03-01",
              "paid_on": "2026-03-20"},
    )  # fmt: skip
    assert paid.status_code == 201
    body = {"reference": "AP-2026-07", "amount": 1_200_000, "voted_on": "2026-02-12",
            "credits": [{"fiscal_year": 2026, "amount": 400_000},
                        {"fiscal_year": 2027, "amount": 500_000}]}  # fmt: skip
    got = sophie.put(url, json=body)
    assert got.status_code == 200, got.text
    ap = sophie.get(f"/api/projects/{video['id']}/budget").json()["authorisation"]
    assert ap["coverage"]["own"] == [
        {"id": own["id"], "name": own["name"], "reference": "AP-2025-11"}
    ]
    assert ap["coverage"]["covered"] == len(leaves) - 1
    y26 = next(c for c in ap["credits"] if c["fiscal_year"] == 2026)
    assert y26["committed"] >= 80_000 and y26["paid"] >= 30_000
    # Report : au plus le non consommé (CP − mandaté), avec un motif
    carry = f"{url}/carryovers"
    too_much = sophie.post(carry, json={"from_year": 2026, "amount": 400_000, "reason": "Retard"})
    assert too_much.status_code == 422
    assert (
        sophie.post(carry, json={"from_year": 2026, "amount": 1, "reason": ""}).status_code == 422
    )
    done = sophie.post(
        carry, json={"from_year": 2026, "amount": 40_000, "reason": "Retard des mâts"}
    )
    assert done.status_code == 201, done.text
    ap = done.json()["authorisation"]
    rows = {c["fiscal_year"]: c for c in ap["credits"]}
    assert rows[2026]["amount"] == 360_000 and rows[2027]["carried_in"] == 40_000
    assert ap["credits_total"] == 900_000 and ap["carryovers"][0]["reason"] == "Retard des mâts"
    # Pas de report vers un exercice sans CP : l'API suit l'écran (vérification par profils)
    beyond = sophie.post(carry, json={"from_year": 2027, "amount": 1_000, "reason": "Retard"})
    assert beyond.status_code == 422 and "2028" in beyond.json()["detail"]
    # Réviser l'AP garde le report ; descendre le CP 2026 sous le reporté est refusé
    kept = sophie.put(url, json={**body, "amount": 1_300_000}).json()["authorisation"]
    assert len(kept["carryovers"]) == 1
    low = {**body, "credits": [{"fiscal_year": 2026, "amount": 30_000}]}
    assert sophie.put(url, json=low).status_code == 422
    journal = sophie.get(f"/api/projects/{video['id']}/activity").json()
    assert any("reportés de 2026 à 2027" in str(e) for e in journal)
    # Annuler le report
    cancelled = sophie.delete(f"/api/carryovers/{kept['carryovers'][0]['id']}")
    assert cancelled.status_code == 200 and cancelled.json()["authorisation"]["carryovers"] == []


def test_private_envelope_lives_on_a_programme_only(as_user):
    sophie = as_user("Sophie Garnier")
    sophie.put("/api/admin/sector", json={"sector": "private"})
    video = named(sophie, VIDEO)["id"]
    m365 = named(sophie, M365)["id"]
    sophie.delete(f"/api/projects/{video}/authorisation")  # celle de la démonstration
    body = {"reference": "ENV-1", "amount": 850_000,
            "credits": [{"fiscal_year": 2026, "amount": 300_000}]}  # fmt: skip
    assert sophie.put(f"/api/projects/{m365}/authorisation", json=body).status_code == 422
    out = sophie.put(f"/api/projects/{video}/authorisation", json=body)
    assert out.status_code == 200, out.text
    assert out.json()["authorisation"]["amount"] == 850_000 and out.json()["can_manage_ap"]
    over = {**body, "credits": [{"fiscal_year": 2026, "amount": 900_000}]}
    assert "tranches" in sophie.put(f"/api/projects/{video}/authorisation", json=over).text
    sophie.put("/api/admin/sector", json={"sector": "public"})


# --- Lot 1 : import Excel du budget ---


def _book(lines=(), orders=(), invoices=(), formula=False) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    sheets = (
        ("Lignes", ["Référence", "Projet (facultatif)", "Section", "Exercice", "Libellé",
                    "Montant TTC"], lines),
        ("Commandes", ["Référence", "Ligne (sa référence)", "N°", "Libellé",
                       "Fournisseur (nom ou SIRET)", "Marché (n°, facultatif)", "Montant TTC",
                       "TVA %", "Date", "Exercice (facultatif)"], orders),
        ("Factures", ["Référence", "Commande (sa référence)", "N°", "Montant TTC",
                      "TVA % (facultatif)", "Date", "Payée le (facultatif)"], invoices),
    )  # fmt: skip
    for title, head, rows in sheets:
        ws = wb.create_sheet(title)
        ws.append(head)
        for r in rows:
            ws.append(list(r))
    if formula:
        wb["Lignes"]["F2"] = "=1+1"  # jamais calculée : openpyxl n'écrit pas de valeur
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _send(client, project_id, content, apply=False):
    return client.post(
        f"/api/projects/{project_id}/budget/import",
        files={"file": ("budget.xlsx", content, "application/octet-stream")},
        data={"apply": "true" if apply else "false"},
    )


def test_import_is_tried_then_applied_without_doubling(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, M365)["id"]
    before = julie.get(f"/api/projects/{m365}/budget").json()
    supplier = before["suppliers"][0]["name"]
    content = _book(
        lines=[("L-IMP-1", "", "Investissement", 2027, "Serveurs importés", 20_000)],
        orders=[
            (
                "C-IMP-1",
                "L-IMP-1",
                "BC-IMP-1",
                "Serveurs",
                supplier,
                "",
                12_000,
                20,
                date(2027, 2, 1),
                "",
            ),
            (
                "C-IMP-2",
                "L-IMP-1",
                "BC-IMP-2",
                "Câbles",
                "Fournisseur Fantôme",
                "",
                1_000,
                20,
                date(2027, 2, 1),
                "",
            ),
        ],  # fmt: skip
        invoices=[
            ("F-IMP-1", "C-IMP-1", "FA-1", 5_000, "", date(2027, 3, 1), date(2027, 3, 20)),
            ("F-IMP-2", "C-IMP-2", "FA-2", 500, "", date(2027, 3, 1), ""),
            ("F-IMP-3", "C-IMP-1", "FA-3", 99_000, "", date(2027, 3, 1), ""),
        ],
    )
    tried = _send(julie, m365, content)
    assert tried.status_code == 200, tried.text
    out = tried.json()
    assert not out["applied"] and out["ready"] == 3 and out["refused"] == 3
    by_ref = {r["reference"]: r for r in out["rows"]}
    assert "Fournisseur Fantôme" in by_ref["C-IMP-2"]["detail"]
    assert "Sa commande C-IMP-2 est refusée" == by_ref["F-IMP-2"]["detail"]
    assert "reste de la commande" in by_ref["F-IMP-3"]["detail"]
    assert by_ref["C-IMP-1"]["detail"] == "Exercice 2027"
    # Rien n'est écrit par l'essai
    assert julie.get(f"/api/projects/{m365}/budget").json()["lines"] == before["lines"]
    done = _send(julie, m365, content, apply=True).json()
    assert done["applied"] and done["sheets"]["lines"]["created"] == 1
    b = julie.get(f"/api/projects/{m365}/budget").json()
    line = next(x for x in b["lines"] if x["external_ref"] == "L-IMP-1")
    order = next(o for o in b["orders"] if o["external_ref"] == "C-IMP-1")
    assert line["amount"] == 20_000 and order["committed"] == 12_000
    assert order["invoices"][0]["paid_on"] == "2027-03-20"
    journal = julie.get(f"/api/projects/{m365}/activity").json()
    assert any("Import du budget : 1 ligne, 1 commande, 1 facture" in str(e) for e in journal)
    # Réimporter le même fichier ne double rien ; un montant changé met à jour
    again = _send(julie, m365, content, apply=True).json()
    assert again["sheets"]["lines"] == {"created": 0, "updated": 0, "same": 1, "refused": 0}
    changed = _send(
        julie, m365, _book(lines=[("L-IMP-1", "", "Investissement", 2027, "Serveurs importés",
                                   25_000)]), apply=True
    ).json()  # fmt: skip
    assert changed["rows"][0]["status"] == "updated" and "montant" in changed["rows"][0]["detail"]
    b = julie.get(f"/api/projects/{m365}/budget").json()
    assert len([x for x in b["lines"] if x["external_ref"] == "L-IMP-1"]) == 1


def test_import_refuses_what_the_person_cannot_edit_and_formulas(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, M365)["id"]
    content = _book(
        lines=[
            ("L-X-1", "Projet qui n'existe pas", "Investissement", 2027, "Essai", 1),
            ("L-X-2", VIDEO, "Investissement", 2027, "Essai", 1),
            ("L-X-3", "", "Autre", 2027, "Essai", 1),
            ("L-X-3", "", "Investissement", 2027, "Essai", 1),
        ]
    )
    rows = _send(julie, m365, content).json()["rows"]
    details = [r["detail"] for r in rows]
    assert "introuvable" in details[0]
    assert rows[1]["status"] == "refused"  # programme ou projet qu'elle ne modifie pas
    assert "Section" in details[2] and "déjà vue" not in details[2]
    assert "déjà vue ligne 4" in details[3]  # une référence ne sert qu'une fois par feuille
    formula = _send(julie, m365, _book(lines=[("L-F", "", "Investissement", 2027, "F", 0)],
                                       formula=True)).json()  # fmt: skip
    assert "formule sans valeur" in formula["rows"][0]["detail"]
    bad = julie.post(
        f"/api/projects/{m365}/budget/import",
        files={"file": ("budget.xlsx", b"pas un classeur", "application/octet-stream")},
    )
    assert bad.status_code == 422 and "illisible" in bad.json()["detail"]


def test_import_follows_the_credit_control(as_user):
    sophie = as_user("Sophie Garnier")
    sophie.put("/api/admin/credit-control", json={"mode": "block"})
    m365 = named(sophie, M365)["id"]
    supplier = sophie.get(f"/api/projects/{m365}/budget").json()["suppliers"][0]["name"]
    content = _book(
        lines=[("L-B-1", "", "Fonctionnement", 2027, "Licences", 1_000)],
        orders=[
            ("C-B-1", "L-B-1", "BC-B", "Licences", supplier, "", 3_000, 20, date(2027, 1, 5), "")
        ],
    )
    rows = _send(sophie, m365, content).json()["rows"]
    assert rows[0]["status"] == "created" and rows[1]["status"] == "refused"
    assert "bloque les dépassements" in rows[1]["detail"]
    sophie.put("/api/admin/credit-control", json={"mode": "warn"})
    rows = _send(sophie, m365, content).json()["rows"]
    assert rows[1]["status"] == "created" and "dépasse" in rows[1]["warning"]


def test_import_template_has_the_three_sheets_and_the_sector_unit(as_user):
    julie = as_user("Julie Bernard")
    m365 = named(julie, M365)["id"]
    got = julie.get(f"/api/projects/{m365}/budget/import-template.xlsx")
    assert got.status_code == 200
    wb = load_workbook(io.BytesIO(got.content))
    assert wb.sheetnames == ["Mode d'emploi", "Lignes", "Commandes", "Factures"]
    assert (
        wb["Lignes"]["F1"].value == "Montant TTC" and wb["Lignes"]["C2"].value == "Investissement"
    )
    # Le modèle se relit tel quel : son exemple passe l'essai
    rows = rd.read_book(got.content)
    assert [r.kind for r in rows] == ["lines", "orders", "invoices"]
    assert all(r.error is None for r in rows)


# --- Lecture selon les droits ; assistant branché (MCP) ---


def test_programme_ap_counts_a_confidential_operation_without_naming_it(db, as_user):
    """Opération masquée (confidentielle) : comptée sans nom ; non lue : ni nommée ni comptée."""
    from types import SimpleNamespace

    from app.budget.ap_view import covered_orders
    from app.core.access import Access
    from app.models import Project, Role

    admin = as_user("Sophie Garnier")
    video = named(admin, VIDEO)
    leaves = [c for c in video["children"] if not c["children"] and c["status"] != "draft"]
    secret, hidden = leaves[0], leaves[1]
    ap = {"reference": "AP-SECRETE", "amount": 10_000, "credits": []}
    assert admin.put(f"/api/projects/{hidden['id']}/authorisation", json=ap).status_code == 200
    rules = {
        secret["id"]: Access(role=None, masked=True),
        hidden["id"]: Access(role=None),
    }
    with db() as s:
        programme = s.get(Project, uuid.UUID(video["id"]))
        ctx = SimpleNamespace(
            session=s,
            tenant=SimpleNamespace(id=programme.tenant_id),
            access=lambda pid: rules.get(str(pid), Access(role=Role.reader)),
        )
        _, _, info = covered_orders(ctx, programme)
    assert info["confidential"] == 1 and info["own"] == [] and info["own_hidden"] == 1
    assert secret["name"] not in str(info) and hidden["name"] not in str(info)


def test_ap_and_import_need_the_detailed_budget(as_user, client, db):
    """Sans le budget détaillé (taille Équipe, options coupées), ni AP, ni report, ni import
    (vérification par profils 0.5.1)."""
    from app.models import Tenant

    sophie = as_user("Sophie Garnier")
    video = named(sophie, VIDEO)
    assert sophie.get(f"/api/projects/{video['id']}/budget").json()["can_import"] is True
    name = client.get("/api/auth/me").json()["tenant"]
    with db() as s:
        tenant = s.query(Tenant).filter(Tenant.name == name).one()
        tenant.hidden_modules = [*(tenant.hidden_modules or []), "budget_detail"]
        s.commit()
    budget = sophie.get(f"/api/projects/{video['id']}/budget").json()
    assert budget["can_manage_ap"] is False and budget["can_import"] is False
    url = f"/api/projects/{video['id']}/authorisation"
    body = {"reference": "AP-X", "amount": 1_000, "credits": []}
    assert sophie.put(url, json=body).status_code == 403
    carry = {"from_year": 2026, "amount": 1, "reason": "Essai"}
    assert sophie.post(f"{url}/carryovers", json=carry).status_code == 403


def test_mcp_contributor_reads_neither_ap_nor_carryovers(db, anonymous):
    from conftest import login
    from fastapi.testclient import TestClient
    from sqlalchemy import update
    from test_rights_034 import CONTRIBUTOR, MANAGER, NAMES, ok, open_for

    from app.main import app
    from app.models import Tenant

    people = {name: login(TestClient(app), name) for name in NAMES}
    with db() as s:
        s.execute(update(Tenant).values(is_demo=False))
        s.commit()
    admin = people["Sophie Garnier"]
    m365 = named(admin, M365)["id"]
    body = {"reference": "AP-M365", "amount": 900_000,
            "credits": [{"fiscal_year": 2026, "amount": 100_000},
                        {"fiscal_year": 2027, "amount": 100_000}]}  # fmt: skip
    assert admin.put(f"/api/projects/{m365}/authorisation", json=body).status_code == 200
    carry = {"from_year": 2026, "amount": 1_000, "reason": "Essai de report"}
    assert (
        admin.post(f"/api/projects/{m365}/authorisation/carryovers", json=carry).status_code == 201
    )
    seen = str(ok(open_for(people, db, CONTRIBUTOR), "project", project=M365, include=["budget"]))
    assert "AP-M365" not in seen and "Essai de report" not in seen
    # La responsable du projet lit l'AP et ses reports, comme à l'écran
    seen = str(ok(open_for(people, db, MANAGER), "project", project=M365, include=["budget"]))
    assert "AP-M365" in seen and "Essai de report" in seen


# --- Lot 4 : budget de la demande simulée (P14) ---


def test_simulated_request_budget_is_spread_by_year(client):
    teams = client.get("/api/peak").json()["teams"]
    infra = next(t["id"] for t in teams if t["name"] == "Infrastructure")
    extra = {"key": "x1", "name": "Portail famille", "team_id": infra, "days_per_month": 10,
             "months": 6, "start": "2027-10-01", "rank": 1}  # fmt: skip
    without = client.post("/api/peak/simulate", json={"extras": [extra]}).json()["budget"]
    assert all(r["extras"] == 0 for r in without)
    sim = client.post("/api/peak/simulate", json={"extras": [{**extra, "budget": 60_000}]})
    rows = {r["year"]: r for r in sim.json()["budget"]}
    assert rows["2027"]["extras"] + rows["2028"]["extras"] == 60_000
    assert 0 < rows["2027"]["extras"] < 60_000  # trois mois sur six en 2027
    before = {r["year"]: r["scenario"] for r in without}
    assert rows["2028"]["scenario"] == before.get("2028", 0) + rows["2028"]["extras"]


# --- Lot 5 : temps du week-end ---


@pytest.fixture()
def today(monkeypatch):
    """Fixe la date du jour de l'organisation : today.set(date(…))."""
    import app.core.auth

    class Clock:
        value: date | None = None

        def set(self, value: date) -> None:
            self.value = value

    clock = Clock()
    real = app.core.auth.org_today
    monkeypatch.setattr(app.core.auth, "org_today", lambda *a, **k: clock.value or real(*a, **k))
    return clock


def test_weekend_day_is_shown_when_timed_or_worked():
    from types import SimpleNamespace

    from app.core.holidays import WorkCalendar
    from app.resources.timesheet import shown_day

    saturday, monday = date(2026, 11, 21), date(2026, 11, 16)
    assert shown_day(WorkCalendar(), monday, False)
    assert not shown_day(WorkCalendar(), saturday, False)
    assert shown_day(WorkCalendar(), saturday, True)
    assert shown_day(SimpleNamespace(is_working=lambda d: True), saturday, False)


def test_weekend_time_is_refused_unless_already_there(db, as_user, today):
    from sqlalchemy import select
    from test_timesheet import m365_task

    from app.models import Project, TimeEntry, User

    today.set(date(2026, 11, 25))  # un mercredi
    thomas = as_user("Thomas Roux")
    project, task = m365_task(thomas, "Retour d'expérience")
    saturday = "2026-11-21"
    refused = thomas.put("/api/time", json={"task_id": task["id"], "day": saturday, "half_days": 2})
    # Sans type depuis la 1.1.8 (étude interventions exceptionnelles)
    assert refused.status_code == 422 and "type d'intervention" in refused.json()["detail"]
    week = thomas.get("/api/me/time?start=2026-11-16").json()
    assert week["days"] == ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"]
    assert week["weekend"] == ["2026-11-21", "2026-11-22"]
    # Un temps déjà saisi un samedi (avant la 0.5.1) se montre et se corrige
    with db() as s:
        user = s.scalar(select(User).where(User.name == "Thomas Roux"))
        tenant = s.get(Project, uuid.UUID(project)).tenant_id
        s.add(TimeEntry(tenant_id=tenant,
                        project_id=uuid.UUID(project), task_id=uuid.UUID(task["id"]),
                        user_id=user.id, person_name=user.name, day=date(2026, 11, 21),
                        half_days=1))  # fmt: skip
        s.commit()
    week = thomas.get("/api/me/time?start=2026-11-16").json()
    assert "2026-11-21" in week["days"] and "2026-11-22" not in week["days"]
    assert "2026-11-21" not in week["missing"]
    fixed = thomas.put("/api/time", json={"task_id": task["id"], "day": saturday, "half_days": 2})
    assert fixed.status_code == 200, fixed.text
    # Le temps d'avant la 1.1.8 garde son type « normal »
    assert next(e for e in fixed.json()["mine"] if e["day"] == saturday)["kind"] == "normal"
    # Effacer reste toujours possible
    assert thomas.put("/api/time", json={"task_id": task["id"], "day": saturday,
                                         "half_days": 0}).status_code == 200  # fmt: skip


def test_a_weekday_holiday_is_never_missing(as_user, today):
    """1.1.8 (relecture) : un férié en semaine est non travaillé, jamais incomplet."""
    today.set(date(2026, 11, 13))  # un vendredi ; le mercredi 11 novembre est férié
    week = as_user("Thomas Roux").get("/api/me/time?start=2026-11-09").json()
    assert "2026-11-11" in week["off_days"] and "2026-11-11" in week["days"]
    assert "2026-11-11" not in week["missing"]


def test_demo_has_a_programme_ap_with_a_carryover(as_user):
    """Jeux d'essai (0.5.1) : la Commune, où le propriétaire fait ses essais, montre l'AP de
    « Vidéoprotection, phase 2 » et son report ; les opérations gardent leurs montants."""
    sophie = as_user("Sophie Garnier")
    video = named(sophie, VIDEO)
    ap = sophie.get(f"/api/projects/{video['id']}/budget").json()["authorisation"]
    assert ap and ap["reference"].startswith("AP-") and len(ap["credits"]) == 3
    assert ap["amount"] == ap["credits_total"] and ap["unscheduled"] == 0
    (carry,) = ap["carryovers"]
    assert carry["to_year"] == carry["from_year"] + 1 and carry["reason"]
    assert ap["coverage"]["covered"] >= 2 and ap["committed"] > 0 and ap["paid"] > 0
    cameras = next(c for c in video["children"] if c["name"] == "Caméras du centre-ville")
    budget = sophie.get(f"/api/projects/{cameras['id']}/budget").json()
    assert budget["planned"] == 220_000 and len(budget["lines"]) == 1 and len(budget["orders"]) == 1
