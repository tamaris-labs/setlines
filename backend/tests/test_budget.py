"""Budget et achats (V1) : prévu, engagé, réalisé ; marchés, commandes, factures ; droits."""

from datetime import date

import pytest

from app.budget.rules import (
    OrderFacts,
    committed,
    consolidate,
    contract_state,
    contract_terms,
    vat_split,
)


def flat(projects):
    out = []
    for p in projects:
        out += [p, *flat(p["children"])]
    return out


def pid(client, name):
    return next(p["id"] for p in flat(client.get("/api/projects").json()) if p["name"] == name)


# --- Calculs ---


def test_committed_follows_order_status():
    assert committed(OrderFacts(100, "ordered", 40, 2027, "investment")) == 100
    assert committed(OrderFacts(100, "closed", 40, 2027, "investment")) == 40  # reste dégagé
    assert committed(OrderFacts(100, "cancelled", 0, 2027, "investment")) == 0


def test_consolidation_by_year_and_section():
    rows = consolidate(
        [(2027, "investment", 300), (2027, "operating", 50), (2028, "investment", 100)],
        [
            OrderFacts(120, "ordered", 60, 2027, "investment"),
            OrderFacts(30, "closed", 20, 2027, "operating"),
            OrderFacts(10, "ordered", 0, 2027, None),
        ],
    )
    assert rows == [
        {"fiscal_year": 2027, "section": "investment", "planned": 300, "committed": 120,
         "spent": 60, "paid": 0, "available": 180},
        {"fiscal_year": 2027, "section": "operating", "planned": 50, "committed": 20,
         "spent": 20, "paid": 0, "available": 30},
        {"fiscal_year": 2027, "section": "unassigned", "planned": 0, "committed": 10,
         "spent": 0, "paid": 0, "available": -10},
        {"fiscal_year": 2028, "section": "investment", "planned": 100, "committed": 0,
         "spent": 0, "paid": 0, "available": 100},
    ]  # fmt: skip
    assert [contract_state(None, 9e9), contract_state(100, 79), contract_state(100, 85)] == [
        "open",
        "open",
        "near",
    ]
    assert contract_state(100, 100) == "reached"


# --- Projet ---


@pytest.fixture()
def julie(as_user):
    return as_user("Julie Bernard")


def test_demo_budget_of_a_project(julie):
    m365 = pid(julie, "Messagerie et agendas")
    b = julie.get(f"/api/projects/{m365}/budget").json()
    assert b["labels"]["investment"] == "Investissement" and b["unit"] == "TTC"
    assert b["planned"] == 260_000 and b["committed"] == 170_000 and b["spent"] == 125_000
    assert not b["manual"] and b["can_edit"]
    assert {r["section"] for r in b["rows"]} == {"investment", "operating"}
    order = next(o for o in b["orders"] if o["label"].startswith("Migration"))
    assert order["contract"]["title"].startswith("Accord-cadre") and order["invoiced"] == 65_000
    # La fiche et le portefeuille reprennent les montants calculés
    p = julie.get(f"/api/projects/{m365}").json()
    assert p["budget_committed"] == 170_000 and p["budget_spent"] == 125_000


def test_lines_orders_and_invoices(julie):
    m365 = pid(julie, "Messagerie et agendas")
    b = julie.post(
        f"/api/projects/{m365}/budget/lines",
        json={"section": "operating", "fiscal_year": 2027, "label": "Formation", "amount": 15_000},
    ).json()
    assert b["planned"] == 275_000
    refused = julie.patch(f"/api/projects/{m365}", json={"budget_planned": 1})
    assert refused.status_code == 409 and "lignes de budget" in refused.json()["detail"]
    line = next(x for x in b["lines"] if x["label"] == "Formation")
    b = julie.post(
        f"/api/projects/{m365}/orders",
        json={"number": "BC-1", "label": "Formation des agents", "amount": 12_000,
              "ordered_on": "2027-01-10", "budget_line_id": line["id"]},
    ).json()  # fmt: skip
    assert b["committed"] == 182_000
    order = next(o for o in b["orders"] if o["number"] == "BC-1")
    too_much = julie.post(
        f"/api/orders/{order['id']}/invoices",
        json={"number": "F1", "amount": 13_000, "invoice_date": "2027-02-01"},
    )
    assert too_much.status_code == 422 and "augmentez la commande" in too_much.json()["detail"]
    b = julie.post(
        f"/api/orders/{order['id']}/invoices",
        json={"number": "F1", "amount": 9_000, "invoice_date": "2027-02-01"},
    ).json()
    assert b["spent"] == 134_000
    assert (
        julie.patch(f"/api/orders/{order['id']}", json={"status": "cancelled"}).status_code == 409
    )
    assert julie.delete(f"/api/orders/{order['id']}").status_code == 409
    b = julie.patch(f"/api/orders/{order['id']}", json={"status": "closed"}).json()
    assert b["committed"] == 179_000  # soldée : 3 000 € dégagés
    assert julie.delete(f"/api/budget-lines/{line['id']}").status_code == 409
    under = julie.patch(f"/api/orders/{order['id']}", json={"amount": 5_000})
    assert under.status_code == 422


def test_spent_counts_every_invoice_paid_or_not(julie, as_user):
    """Réalisé = facturé : une facture compte dès son enregistrement, payée ou non (audit A01)."""
    m365 = pid(julie, "Messagerie et agendas")
    b = julie.post(
        f"/api/projects/{m365}/orders",
        json={"number": "BC-P", "label": "Licences", "amount": 10_000, "ordered_on": "2027-01-10"},
    ).json()
    order = next(o for o in b["orders"] if o["number"] == "BC-P")
    before = b["spent"]
    b = julie.post(
        f"/api/orders/{order['id']}/invoices",
        json={"number": "FP", "amount": 3_000, "invoice_date": "2027-02-01",
              "paid_on": "2027-03-01"},
    ).json()  # fmt: skip
    b = julie.post(
        f"/api/orders/{order['id']}/invoices",
        json={"number": "FU", "amount": 2_000, "invoice_date": "2027-02-15"},
    ).json()
    invoices = {
        i["number"]: i for i in next(o for o in b["orders"] if o["number"] == "BC-P")["invoices"]
    }
    assert invoices["FP"]["paid_on"] == "2027-03-01" and invoices["FU"]["paid_on"] is None
    assert b["spent"] == before + 5_000  # la facture à payer compte aussi
    after = julie.patch(f"/api/invoices/{invoices['FU']['id']}", json={"paid_on": "2027-04-01"})
    assert after.json()["spent"] == b["spent"]  # la payer ne change pas le facturé
    assert julie.get(f"/api/projects/{m365}").json()["budget_spent"] == b["spent"]
    # Un profil sans accès aux montants ne lit pas le réalisé
    nadia = as_user("Nadia Haddad")
    assert nadia.get(f"/api/projects/{m365}").json()["budget_spent"] is None
    assert nadia.get(f"/api/projects/{m365}/budget").status_code == 403


def test_contract_ceiling_is_enforced(julie):
    m365 = pid(julie, "Messagerie et agendas")
    b = julie.get(f"/api/projects/{m365}/budget").json()
    contract = next(c for c in b["contracts"] if c["title"].startswith("Accord-cadre"))
    # 110 000 € déjà engagés sur 200 000 €
    over = julie.post(
        f"/api/projects/{m365}/orders",
        json={"number": "BC-2", "label": "Vague 2", "amount": 100_000,
              "ordered_on": "2027-01-10", "contract_id": contract["id"]},
    )  # fmt: skip
    assert over.status_code == 422 and "90 000,00 €" in over.json()["detail"]
    ok = julie.post(
        f"/api/projects/{m365}/orders",
        json={"number": "BC-2", "label": "Vague 2", "amount": 90_000,
              "ordered_on": "2027-01-10", "contract_id": contract["id"]},
    )  # fmt: skip
    assert ok.status_code == 201
    assert next(o for o in ok.json()["orders"] if o["number"] == "BC-2")["company"]["name"] == (
        "Hexa Réseaux"
    )


def test_budget_rights_by_profile(as_user, client):
    m365 = pid(client, "Messagerie et agendas")
    portail = pid(client, "Portail citoyen")
    nadia = as_user("Nadia Haddad")  # lectrice : montants masqués
    assert nadia.get(f"/api/projects/{m365}/budget").status_code == 403
    procurement = nadia.get("/api/procurement").json()
    assert procurement["contracts"] and "amount_max" not in procurement["contracts"][0]
    assert not procurement["can_manage"] and not procurement["can_add_supplier"]
    karim = as_user("Karim Benali")
    assert karim.get(f"/api/projects/{m365}/budget").status_code == 403
    assert karim.get("/api/procurement").status_code == 403
    paul = as_user("Paul Mercier")
    assert paul.get("/api/procurement").status_code == 403
    thomas = as_user("Thomas Roux")  # contributeur : pas de saisie budgétaire
    line = {"section": "investment", "fiscal_year": 2027, "label": "Essai", "amount": 1}
    assert thomas.post(f"/api/projects/{m365}/budget/lines", json=line).status_code == 403
    marc = as_user("Marc Lefèvre")  # pilote : tient les marchés
    out = marc.get("/api/procurement").json()
    assert out["can_manage"]
    reseaux = next(c for c in out["contracts"] if c["title"].startswith("Accord-cadre"))
    assert reseaux["amount_max"] == 200_000
    # R3 (0.2.1) : un pilote de BU ne lit que la consommation de ses projets, sans le reste
    shown = sum(p["committed"] for p in reseaux["projects"])
    assert reseaux["others"] == 0 and reseaux["consumed"] == shown < 110_000
    assert marc.get(f"/api/projects/{portail}/budget").status_code == 404


def test_programme_budget_is_entered_on_sub_projects(client):
    ecoles = pid(client, "Rénovation énergétique des écoles")
    line = {"section": "investment", "fiscal_year": 2027, "label": "Essai", "amount": 1}
    out = client.post(f"/api/projects/{ecoles}/budget/lines", json=line)
    assert out.status_code == 422 and "sous-projets" in out.json()["detail"]


def test_suppliers_contracts_and_sector(as_user):
    julie = as_user("Julie Bernard")  # responsable : ajoute un fournisseur, pas un marché
    added = julie.post(
        "/api/suppliers", json={"name": "Atelier Numérique", "siret": "12345678900011"}
    )
    assert added.status_code == 201
    supplier = next(s for s in added.json()["suppliers"] if s["name"] == "Atelier Numérique")
    contract = {"company_id": supplier["id"], "reference": "2027-001", "title": "Maintenance"}
    assert julie.post("/api/contracts", json=contract).status_code == 403
    assert julie.post("/api/suppliers", json={"name": "atelier numérique"}).status_code == 409
    sophie = as_user("Sophie Garnier")
    made = sophie.post("/api/contracts", json={**contract, "amount_max": 50_000})
    assert made.status_code == 201
    assert sophie.post("/api/suppliers", json={"name": "X", "siret": "123"}).status_code == 422
    private = sophie.put("/api/admin/sector", json={"sector": "private"}).json()
    assert private["unit"] == "HT"
    m365 = pid(sophie, "Messagerie et agendas")
    assert sophie.get(f"/api/projects/{m365}/budget").json()["labels"]["investment"] == "CAPEX"
    julie = as_user("Julie Bernard")
    assert julie.put("/api/admin/sector", json={"sector": "public"}).status_code == 403


# --- TVA et avenants (lot AC) ---


def test_vat_split_follows_the_unit_of_the_organisation():
    assert vat_split(1200, 20, "TTC") == {"ht": 1000.0, "vat": 200.0, "ttc": 1200.0}
    assert vat_split(1000, 20, "HT") == {"ht": 1000.0, "vat": 200.0, "ttc": 1200.0}
    assert vat_split(1055, 5.5, "TTC")["ht"] == 1000.0
    assert vat_split(500, 0, "TTC") == {"ht": 500.0, "vat": 0.0, "ttc": 500.0}


def test_contract_terms_after_amendments():
    end = date(2027, 6, 30)
    assert contract_terms(100.0, end, []) == (100.0, end, 0.0)
    terms = contract_terms(100.0, end, [(12.0, None), (None, date(2028, 6, 30)), (-2.0, None)])
    assert terms == (110.0, date(2028, 6, 30), 10.0)
    assert contract_terms(None, None, [(None, date(2028, 1, 1))]) == (None, date(2028, 1, 1), 0.0)


def test_orders_carry_their_vat_rate(julie):
    m365 = pid(julie, "Messagerie et agendas")
    b = julie.post(
        f"/api/projects/{m365}/orders",
        json={"number": "BC-T", "label": "Livres pour la médiathèque", "amount": 1_055,
              "vat_rate": 5.5, "ordered_on": "2027-01-10"},
    ).json()  # fmt: skip
    order = next(o for o in b["orders"] if o["number"] == "BC-T")
    assert order["vat_rate"] == 5.5 and order["vat"] == {"ht": 1000.0, "vat": 55.0, "ttc": 1055.0}
    b = julie.post(
        f"/api/orders/{order['id']}/invoices",
        json={"number": "F-T", "amount": 1_055, "invoice_date": "2027-02-01"},
    ).json()
    invoice = next(o for o in b["orders"] if o["number"] == "BC-T")["invoices"][0]
    assert invoice["vat_rate"] == 5.5  # le taux de la commande, par défaut
    assert b["vat_totals"]["committed_ttc"] > b["vat_totals"]["committed_ht"] > 0
    b = julie.patch(f"/api/orders/{order['id']}", json={"vat_rate": 20}).json()
    assert next(o for o in b["orders"] if o["number"] == "BC-T")["vat"]["ht"] == 879.17


def test_amendments_raise_the_ceiling_and_renewals_extend(as_user):
    sophie = as_user("Sophie Garnier")
    proc = sophie.get("/api/procurement").json()
    contract = next(c for c in proc["contracts"] if c["title"].startswith("Accord-cadre"))
    assert contract["amount_max"] == 200_000 and contract["amendments"] == []
    url = f"/api/contracts/{contract['id']}/amendments"
    empty = sophie.post(url, json={"kind": "amendment", "signed_on": "2026-10-01"})
    assert empty.status_code == 422
    below = sophie.post(
        url, json={"kind": "amendment", "signed_on": "2026-10-01", "amount_delta": -150_000}
    )
    assert below.status_code == 409  # 110 000 € déjà engagés : état figé (0.7.1)
    raised = sophie.post(
        url,
        json={"kind": "amendment", "signed_on": "2026-10-01", "amount_delta": 20_000,
              "note": "Sites supplémentaires"},
    )  # fmt: skip
    assert raised.status_code == 201, raised.text
    row = next(c for c in raised.json()["contracts"] if c["id"] == contract["id"])
    assert row["amount_max"] == 220_000 and row["amount_initial"] == 200_000
    assert row["change_pct"] == 10.0 and row["amendments"][0]["number"] == 1
    later = (date.fromisoformat(row["end_date"]).replace(year=2030)).isoformat()
    renewed = sophie.post(
        url, json={"kind": "renewal", "signed_on": "2026-10-02", "end_date": later}
    )
    row = next(c for c in renewed.json()["contracts"] if c["id"] == contract["id"])
    assert row["end_date"] == later and len(row["amendments"]) == 2
    # Le nouveau maximum vaut pour les commandes : 110 000 engagés, 110 000 disponibles
    julie = as_user("Julie Bernard")
    m365 = pid(julie, "Messagerie et agendas")
    order = {"number": "BC-A", "label": "Vague 2", "amount": 110_000, "ordered_on": "2027-01-10",
             "contract_id": contract["id"]}  # fmt: skip
    assert julie.post(f"/api/projects/{m365}/orders", json=order).status_code == 201
    # Seul le dernier avenant se retire ; sans le premier, le marché serait dépassé
    sophie = as_user("Sophie Garnier")  # les clients partagent la session
    first, last = row["amendments"][0]["id"], row["amendments"][1]["id"]
    assert sophie.delete(f"/api/amendments/{first}").status_code == 409
    assert sophie.delete(f"/api/amendments/{last}").status_code == 200
    assert sophie.delete(f"/api/amendments/{first}").status_code == 409


# --- AP/CP et imputation (lot AD) ---


def test_budget_lines_carry_their_imputation(julie):
    m365 = pid(julie, "Messagerie et agendas")
    b = julie.post(
        f"/api/projects/{m365}/budget/lines",
        json={"section": "investment", "fiscal_year": 2027, "label": "Serveurs", "amount": 5_000,
              "chapter": "21", "nature": "2183", "function_code": "020"},
    ).json()  # fmt: skip
    line = next(x for x in b["lines"] if x["label"] == "Serveurs")
    assert (line["chapter"], line["nature"], line["function_code"]) == ("21", "2183", "020")
    b = julie.patch(f"/api/budget-lines/{line['id']}", json={"function_code": ""}).json()
    assert next(x for x in b["lines"] if x["id"] == line["id"])["function_code"] is None
    bad = julie.patch(f"/api/budget-lines/{line['id']}", json={"nature": "21 83 !"})
    assert bad.status_code == 422


def test_program_authorisation_and_payment_credits(as_user):
    sophie = as_user("Sophie Garnier")
    m365 = pid(sophie, "Messagerie et agendas")
    assert sophie.get(f"/api/projects/{m365}/budget").json()["authorisation"] is None
    url = f"/api/projects/{m365}/authorisation"
    body = {"reference": "AP-2026-03", "amount": 300_000, "voted_on": "2026-03-28",
            "credits": [{"fiscal_year": 2026, "amount": 180_000},
                        {"fiscal_year": 2027, "amount": 80_000}]}  # fmt: skip
    over = {**body, "credits": [*body["credits"], {"fiscal_year": 2028, "amount": 50_000}]}
    assert sophie.put(url, json=over).status_code == 422  # CP > AP
    b = sophie.put(url, json=body)
    assert b.status_code == 200, b.text
    ap = b.json()["authorisation"]
    assert ap["unscheduled"] == 40_000 and ap["credits_total"] == 260_000
    year = next(c for c in ap["credits"] if c["fiscal_year"] == 2026)
    assert year["amount"] == 180_000 and year["committed"] > 0  # investissement engagé en 2026
    # Révision : l'échéancier est remplacé, le journal garde l'avant
    revised = sophie.put(url, json={**body, "amount": 260_000}).json()["authorisation"]
    assert revised["unscheduled"] == 0
    # Un responsable lit l'AP, ne la modifie pas ; le privé n'en a pas
    julie = as_user("Julie Bernard")
    assert julie.get(f"/api/projects/{m365}/budget").json()["authorisation"]["amount"] == 260_000
    assert julie.put(url, json=body).status_code == 403
    sophie = as_user("Sophie Garnier")
    sophie.put("/api/admin/sector", json={"sector": "private"})
    assert sophie.get(f"/api/projects/{m365}/budget").json()["authorisation"] is None
    assert sophie.put(url, json=body).status_code == 422
    sophie.put("/api/admin/sector", json={"sector": "public"})
    assert sophie.delete(url).json()["authorisation"] is None


# --- Sous-traitance déclarée (lot AE) ---


def test_subcontracts_are_declared_on_orders(julie):
    m365 = pid(julie, "Messagerie et agendas")
    b = julie.get(f"/api/projects/{m365}/budget").json()
    order = next(o for o in b["orders"] if o["status"] == "ordered")
    url = f"/api/orders/{order['id']}/subcontracts"
    too_much = {"name": "Câblage Sud", "scope": "Câblage", "amount": order["amount"] + 1}
    assert julie.post(url, json=too_much).status_code == 422
    sent = julie.post(
        url, json={"name": "Câblage Sud", "siret": "12345678900011", "scope": "Câblage des baies",
                   "amount": 8_000}
    )  # fmt: skip
    assert sent.status_code == 201, sent.text
    row = next(o for o in sent.json()["orders"] if o["id"] == order["id"])["subcontracts"][0]
    # Public, 600 € TTC ou plus : paiement direct attendu et proposé par défaut
    assert row["direct_payment"] and row["direct_payment_expected"] and row["accepted_on"] is None
    b = julie.patch(f"/api/subcontracts/{row['id']}", json={"accepted_on": "2026-10-20"}).json()
    row = next(o for o in b["orders"] if o["id"] == order["id"])["subcontracts"][0]
    assert row["accepted_on"] == "2026-10-20"
    small = julie.post(url, json={"name": "Petit artisan", "scope": "Retouches", "amount": 400})
    assert not next(o for o in small.json()["orders"] if o["id"] == order["id"])["subcontracts"][1][
        "direct_payment"
    ]
    b = julie.delete(f"/api/subcontracts/{row['id']}").json()
    assert len(next(o for o in b["orders"] if o["id"] == order["id"])["subcontracts"]) == 1


# --- Partenaires visibles dans Achats et marchés (0.1.3) ---


def test_partners_are_listed_next_to_suppliers_and_can_hold_contracts(as_user):
    sophie = as_user("Sophie Garnier")
    out = sophie.get("/api/procurement").json()
    partners = {p["name"]: p for p in out["partners"]}
    assert "Azur Conseil" in partners and partners["Azur Conseil"]["kind"] == "partner"
    assert not {p["name"] for p in out["partners"]} & {s["name"] for s in out["suppliers"]}
    hexa = next(s for s in out["suppliers"] if s["name"] == "Hexa Réseaux")
    assert hexa["people"] >= 1  # Karim Benali, prestataire
    added = sophie.post("/api/suppliers", json={"name": "Syndicat des eaux", "kind": "partner"})
    assert added.status_code == 201
    assert "Syndicat des eaux" in {p["name"] for p in added.json()["partners"]}
    # Un partenaire (AMO) peut tenir un marché et apparaît parmi les titulaires d'une commande
    amo = partners["Azur Conseil"]["id"]
    contract = {"company_id": amo, "reference": "AMO-1", "title": "Assistance à maîtrise d'ouvrage"}
    assert sophie.post("/api/contracts", json=contract).status_code == 201
    m365 = pid(sophie, "Messagerie et agendas")
    holders = sophie.get(f"/api/projects/{m365}/budget").json()["suppliers"]
    assert {"supplier", "partner"} <= {h["kind"] for h in holders}
    assert holders[0]["kind"] == "supplier"  # fournisseurs d'abord
    # Passer une société de partenaire à fournisseur
    moved = sophie.patch(f"/api/suppliers/{amo}", json={"name": "Azur Conseil", "kind": "supplier"})
    assert "Azur Conseil" in {s["name"] for s in moved.json()["suppliers"]}
