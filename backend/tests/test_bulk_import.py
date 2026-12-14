"""Imports en nombre (0.1.10, E22 et E23) : chaque ligne fautive est signalée, jamais d'erreur 500
ni de valeur remplacée en silence (audit administrateur 0.1.10)."""

from sqlalchemy import select

from app.models import ActivityLog, Membership, Tenant, User
from app.organisation import bulk_import, joining

HEAD = "Projet;Portefeuille;Début;Fin;Budget prévu;Engagé;Avancement\n"


def _portfolio(c) -> str:
    return next(
        p["portfolio"]["name"]
        for p in c.get("/api/projects").json()
        if p.get("portfolio") and not p["masked"]
    )


def _send(c, kind: str, text: str, apply: bool):
    files = {"file": (f"{kind}.csv", text.encode(), "text/csv")}
    r = c.post(f"/api/import/{kind}", files=files, data={"apply": "true" if apply else "false"})
    assert r.status_code == 200, r.text
    return r.json()


def _lines(body) -> dict[str, dict]:
    return {line["name"]: line for line in body["lines"]}


def test_unreadable_dates_are_refused_line_by_line(client):
    pf = _portfolio(client)
    text = HEAD + (
        f"Date bonne;{pf};01/02/2027;30/11/2027;;;\n"
        f"Date du 31 février;{pf};31/02/2027;;;;\n"
        f"Date américaine;{pf};01/02/2027;03/13/2027;;;\n"
        f"Date en mots;{pf};bientôt;;;;\n"
    )
    for apply in (False, True):
        body = _send(client, "projects", text, apply)
        assert (body["created"], body["errors"]) == (1, 3), body
        lines = _lines(body)
        assert "début illisible" in lines["Date du 31 février"]["message"]
        assert "31/02/2027" in lines["Date du 31 février"]["message"]
        assert "fin illisible" in lines["Date américaine"]["message"]
        assert "bientôt" in lines["Date en mots"]["message"]


def test_missing_dates_are_announced(client):
    pf = _portfolio(client)
    body = _send(client, "projects", HEAD + f"Sans dates;{pf};;;;;\n", False)
    message = _lines(body)["Sans dates"]["message"]
    assert body["created"] == 1 and "dates absentes" in message and "31/12/" in message


def test_progress_is_checked_at_the_trial(client):
    pf = _portfolio(client)
    text = HEAD + (
        f"Avancement lettres;{pf};;;;;abc\n"
        f"Avancement trop grand;{pf};;;;;150\n"
        f"Avancement juste;{pf};;;;;40 %\n"
    )
    for apply in (False, True):
        body = _send(client, "projects", text, apply)
        assert (body["created"], body["errors"]) == (1, 2), body
        lines = _lines(body)
        assert "Avancement illisible" in lines["Avancement lettres"]["message"]
        assert "entre 0 et 100" in lines["Avancement trop grand"]["message"]
    made = next(p for p in client.get("/api/projects").json() if p["name"] == "Avancement juste")
    assert made["progress"] == 40


def test_faulty_amounts_are_refused_never_zero(client):
    pf = _portfolio(client)
    text = HEAD + (
        f"Montant absent;{pf};;;n/a;;\n"
        f"Montant négatif;{pf};;;-500;;\n"
        f"Engagé illisible;{pf};;;1000;beaucoup;\n"
        f"Milliers au point;{pf};;;1.250.000,00;;\n"
        f"Milliers à l'espace;{pf};;;12 500,00 €;;\n"
        f"Milliers à l'anglaise;{pf};;;1,250,000.50;;\n"
    )
    body = _send(client, "projects", text, False)
    assert (body["created"], body["errors"]) == (3, 3), body
    lines = _lines(body)
    assert "Budget prévu illisible" in lines["Montant absent"]["message"]
    assert "n/a" in lines["Montant absent"]["message"]
    assert "négatif" in lines["Montant négatif"]["message"]
    assert "Engagé illisible" in lines["Engagé illisible"]["message"]
    _send(client, "projects", text, True)
    budgets = {p["name"]: p["budget_planned"] for p in client.get("/api/projects").json()}
    assert budgets["Milliers au point"] == 1_250_000
    assert budgets["Milliers à l'espace"] == 12_500
    assert budgets["Milliers à l'anglaise"] == 1_250_000.5


def test_amount_reading():
    read = bulk_import._amount
    assert read("") is None
    assert read("85000") == 85_000
    assert read("85 000") == 85_000
    assert read("1.5") == 1.5
    assert read("1,5") == 1.5
    assert read("12.500") == 12_500
    for wrong in ("n/a", "-500", "1.2.3", "12,50,0", "€", "10 k"):
        try:
            read(wrong)
        except ValueError:
            continue
        raise AssertionError(wrong)


def test_journal_counts_without_parentheses(client, db):
    pf = _portfolio(client)
    _send(client, "projects", HEAD + f"Seul projet;{pf};;;;;\n", True)
    _send(client, "projects", HEAD + f"Premier;{pf};;;;;\nSecond;{pf};;;;;\n", True)
    people = "Nom;Courriel\nUne Personne;une.personne@exemple.fr\n"
    _send(client, "people", people, True)
    with db() as session:
        summaries = set(session.scalars(select(ActivityLog.summary)))
    assert "Import de projets : 1 créé" in summaries
    assert "Import de projets : 2 créés" in summaries
    assert "Import de personnes : 1 ajoutée" in summaries
    assert not [s for s in summaries if "(s)" in s and s.startswith("Import de")]


def test_tenant_role_from_the_file_is_announced(client):
    body = _send(client, "people", "Nom;Courriel;Rôle\nPia Pilote;pia@exemple.fr;pilote\n", False)
    assert "toute l'organisation" in body["lines"][0]["message"]


def test_account_of_another_organisation_is_announced_and_told(client, db, monkeypatch):
    """Audit droits A5, puis test d'intrusion 0.8.1 (C1 bis, 1.0.4) : l'essai ne dit plus qu'une
    adresse existe ailleurs ; une personne inscrite ailleurs reçoit une invitation à accepter,
    un compte sans organisation est rattaché et prévenu."""
    with db() as session:
        other = Tenant(name="Ailleurs")
        session.add_all([other, User(email="ailleurs@exemple.fr", name="Nom d'ailleurs")])
        known = User(email="inscrite@exemple.fr", name="Nom inscrit")
        session.add(known)
        session.flush()
        session.add(Membership(tenant_id=other.id, user_id=known.id, account_type="member"))
        session.commit()
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(
        bulk_import, "send_mail", lambda settings, to, subject, body: sent.append((to, body))
    )
    asked: list[str] = []
    monkeypatch.setattr(joining, "send_mail", lambda settings, to, subject, body: asked.append(to))
    text = (
        "Nom;Courriel\nNom du fichier;ailleurs@exemple.fr\nNouvelle;nouvelle@exemple.fr\n"
        "Inscrite;inscrite@exemple.fr\n"
    )
    trial = _send(client, "people", text, False)
    lines = _lines(trial)
    assert lines["Nom du fichier"]["message"] == lines["Nouvelle"]["message"]
    assert lines["Inscrite"]["message"] == lines["Nouvelle"]["message"]
    assert sent == [] and asked == []
    done = _send(client, "people", text, True)
    assert done["created"] == 3
    assert asked == ["inscrite@exemple.fr"]
    assert [to for to, _ in sent] == ["ailleurs@exemple.fr"]  # le nouveau compte : aucun courriel
