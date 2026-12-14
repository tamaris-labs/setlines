"""Imports de personnes et de projets (0.1.12, N24) : rôle et équipe par défaut, « Déjà membre »
expliqué, correspondance des colonnes montrée avant d'importer."""

from test_bulk_import import _lines, _send


def _people(c, text: str, apply: bool, **extra):
    files = {"file": ("personnes.csv", text.encode(), "text/csv")}
    data = {"apply": "true" if apply else "false", **extra}
    return c.post("/api/import/people", files=files, data=data)


def test_member_already_there_says_what_the_file_did_not_change(client):
    """Une personne « Déjà membre » garde son compte ; le rapport dit que rôle, fonction et
    équipe du fichier ne sont pas appliqués, sans le taire."""
    text = (
        "Nom;Courriel;Fonction;Rôle;Équipe\n"
        "Thomas Roux;thomas.roux@demo.setline.fr;Technicien;pilote;Infrastructure\n"
        "Thomas Roux bis;thomas.roux@demo.setline.fr;;;\n"
    )
    lines = _people(client, text, False).json()["lines"]
    assert lines[0]["outcome"] == "kept"
    message = lines[0]["message"]
    assert message.startswith("Déjà membre") and "non appliqués" in message
    assert all(w in message for w in ("rôle", "fonction", "équipe"))
    assert lines[1]["message"] == "Déjà membre"  # le fichier n'apportait rien de plus


def test_default_role_and_team_apply_to_rows_without_their_own(client):
    text = (
        "Nom;Courriel;Rôle\n"
        "Alice Défaut;alice.defaut@exemple.fr;\n"
        "Bob Propre;bob@exemple.fr;lecteur\n"
    )
    extra = {"default_role": "contributeur", "default_team": "Infrastructure"}
    trial = _people(client, text, False, **extra)
    assert trial.status_code == 200, trial.text
    lines = _lines(trial.json())
    assert "« contributeur »" in lines["Alice Défaut"]["message"]
    assert "« lecteur »" in lines["Bob Propre"]["message"]
    done = _people(client, text, True, **extra)
    assert done.json()["created"] == 2
    team = next(t for t in client.get("/api/teams").json() if t["name"] == "Infrastructure")
    members = {m["name"] for m in client.get(f"/api/teams/{team['id']}").json()["members"]}
    assert {"Alice Défaut", "Bob Propre"} <= members


def test_unknown_default_role_or_team_is_refused(client):
    text = "Nom;Courriel\nCarl Test;carl@exemple.fr\n"
    assert _people(client, text, False, default_role="chef suprême").status_code == 422
    assert _people(client, text, False, default_team="Inconnue").status_code == 422


def test_columns_matching_is_reported_before_importing(client):
    text = "Nom;Courriel;Service;Surnom\nDora Test;dora@exemple.fr;Infrastructure;Do\n"
    body = _people(client, text, False).json()
    mapped = {c["field"]: c["header"] for c in body["columns"]}
    assert mapped["Nom"] == "Nom" and mapped["Courriel"] == "Courriel"
    assert mapped["Équipe"] == "Service" and mapped["Fonction"] is None
    assert body["ignored"] == ["Surnom"]
    projects = _send(client, "projects", "Intitulé;Budget;Autre\nP;;\n", False)
    mapped = {c["field"]: c["header"] for c in projects["columns"]}
    assert mapped["Projet"] == "Intitulé" and mapped["Budget prévu"] == "Budget"
    assert projects["ignored"] == ["Autre"]


def test_default_role_is_for_administration_only(as_user):
    text = "Nom;Courriel\nZoé Test;zoe@exemple.fr\n"
    for name in ("Marc Lefèvre", "Thomas Roux", "Karim Benali", "Hélène Vidal"):
        r = _people(as_user(name), text, True, default_role="pilote")
        assert r.status_code == 403, name
