"""Lot SB (rc.21.1) : feuille de route et journal de sécurité tirés du dépôt (app/publie/)."""

from datetime import date

from app.models import RoadmapItem, SecurityNote
from app.platform import published


def test_the_published_files_parse_in_both_languages():
    for lang in ("fr", "en"):
        road = published.roadmap(lang)
        notes = published.notes(lang)
        assert road and notes, lang
        assert {r["status"] for r in road} <= {"in_progress", "planned", "released"}
        assert [r["status"] for r in road] == sorted(
            (r["status"] for r in road), key=["in_progress", "planned", "released"].index
        )
        assert all(n["kind"] in ("securite", "conformite", "mise-a-jour") for n in notes)
        assert notes == sorted(notes, key=lambda n: n["published_on"], reverse=True)
    # Même nombre de lignes dans les deux langues : une traduction oubliée se voit
    assert len(published.roadmap("fr")) == len(published.roadmap("en"))
    assert len(published.notes("fr")) == len(published.notes("en"))


def test_table_parsing_ignores_bad_rows():
    text = """# Titre

| État | Élément | Horizon | Détail |
| --- | --- | --- | --- |
| Prévu | Intégration A \\| B | V2 | — |
| Inconnu | Rien | — | — |
| Livré | ab | — | trop court |
"""
    rows = published.parse_roadmap(text)
    assert [r["title"] for r in rows] == ["Intégration A | B"]
    assert rows[0]["detail"] is None and rows[0]["horizon"] == "V2"
    notes = published.parse_notes(
        "| Date | Version | Nature | Titre | Détail |\n| - | - | - | - | - |\n"
        "| — | — | Conformité | Registre à jour | Fait. |\n"
    )
    assert notes[0]["published_on"] == "" and notes[0]["version"] is None


def test_entries_typed_before_stay_readable(db, as_user, operator):
    """Les éléments saisis dans la console avant la rc.21.1 suivent ceux du dépôt, et la console
    peut encore les retirer une fois reportés."""
    with db() as s:
        item = RoadmapItem(title="Ancien élément saisi", status="planned", position=99)
        s.add(item)
        s.add(
            SecurityNote(
                published_on=date(2026, 10, 1),
                kind="securite",
                title="Ancienne note",
                detail="Saisie avant.",
                author="op",
            )
        )
        s.commit()
        item_id = item.id
    reader = as_user("Nadia Haddad")
    road = reader.get("/api/auth/product-roadmap").json()
    assert road[-1]["title"] == "Ancien élément saisi" and road[-1]["source"] == "console"
    journal = reader.get("/api/auth/security-journal").json()
    assert journal[-1]["title"] == "Ancienne note" and journal[-1]["source"] == "console"
    assert operator.delete(f"/api/platform/roadmap/{item_id}").status_code == 200
    assert not any(
        r["title"] == "Ancien élément saisi" for r in reader.get("/api/auth/product-roadmap").json()
    )


def test_released_versions_run_from_newest_to_oldest():
    """1.1.9, retour du propriétaire du 16/12 : la feuille de route de l'Aide mêlait les versions.
    Les fichiers publiés gardent leurs lignes livrées de la plus récente à la plus ancienne (une
    publication insère la sienne en tête) ; l'API les rend dans cet ordre quoi qu'il arrive."""
    from app.platform.published import ROOT, parse_roadmap, roadmap, version_key

    for lang, name in (("fr", "feuille-de-route.md"), ("en", "feuille-de-route.en.md")):
        rows = parse_roadmap((ROOT / name).read_text(encoding="utf-8"))
        done = [r["horizon"] for r in rows if r["status"] == "released"]
        assert done and done == sorted(done, key=version_key, reverse=True), name
        served = [r["horizon"] for r in roadmap(lang) if r["status"] == "released"]
        assert served == sorted(served, key=version_key, reverse=True), lang
    assert version_key("1.1.10") > version_key("1.1.9") > version_key("1.1.2")
    assert version_key("0.1.0") > version_key("0.1.0-rc.21.1") > version_key("0.1.0-rc.3")
