"""Pièces jointes de démonstration (retour du 12 novembre)."""

from demo.files import documents, homepage_mockup, pdf


def _project(c, name):
    def flat(ps):
        for p in ps:
            yield p
            yield from flat(p.get("children", []))

    return next(p for p in flat(c.get("/api/projects").json()) if p["name"] == name)


def test_demo_threads_carry_light_documents(client):
    roof = _project(client, "Toiture du gymnase")
    thread = client.get(f"/api/threads/project/{roof['id']}").json()
    names = {a["filename"] for a in thread["attachments"]}
    assert "PV de réception - lot couverture (modèle).pdf" in names
    assert all(a["size"] < 20_000 for a in thread["attachments"])
    pv = next(a for a in thread["attachments"] if a["filename"].startswith("PV"))
    got = client.get(pv["url"])
    assert got.status_code == 200 and got.content.startswith(b"%PDF-1.4")


def test_generated_files_are_well_formed():
    data = pdf("Titre", ["Ligne accentuée : é à ç"])
    assert data.startswith(b"%PDF") and data.rstrip().endswith(b"%%EOF")
    assert homepage_mockup().startswith(b"\x89PNG")
    # 7 documents d'origine et 13 du programme « Autonomie numérique » (#389)
    assert len(documents()) == 20
