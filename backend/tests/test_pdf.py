"""Générateur PDF du serveur (0.3.0) : fichier lisible par une bibliothèque tierce, français
et euros rendus, cellules à la ligne, en-tête des tableaux répété, pied « page n sur N »."""

import io

from pypdf import PdfReader

from app.core.pdf import Cell, Pdf, say, width, wrap


def read(content: bytes) -> list[str]:
    return [p.extract_text() for p in PdfReader(io.BytesIO(content)).pages]


def test_text_wraps_within_the_room():
    lines = wrap("Requalification de l’avenue de la République et de ses abords", 10, 120)
    assert len(lines) > 1
    assert all(width(line, 10) <= 120 for line in lines)
    # Un mot plus long que la place est coupé, jamais perdu
    assert "".join(wrap("x" * 200, 10, 50)) == "x" * 200


def test_document_reads_back_with_french_and_euros():
    pdf = Pdf("Dossier · Médiathèque")
    pdf.heading("Médiathèque « Les Tilleuls »", 0)
    pdf.facts([("Budget prévu", "1 250 000 €"), ("Vide", None)])
    pdf.table(["Projet", "Météo"], [["Écoles numériques", Cell("Houle", sea="swell")]])
    pages = read(pdf.output())
    assert len(pages) == 1
    text = pages[0]
    for expected in ("Médiathèque", "« Les Tilleuls »", "1 250 000 €", "Écoles", "Houle"):
        assert expected in text, expected
    assert "Vide" not in text
    assert "page 1 sur 1" in text


def test_long_table_repeats_its_header_on_every_page():
    pdf = Pdf("Planning", landscape=True)
    pdf.table(["Tâche", "Fin"], [[f"Tâche {i}", "01/01/2027"] for i in range(120)])
    pages = read(pdf.output())
    assert len(pages) > 1
    for i, text in enumerate(pages, start=1):
        assert "Tâche" in text.split("\n")[0] or text.count("Tâche") > 1
        assert f"page {i} sur {len(pages)}" in text


def test_labels_follow_the_language():
    assert say("en", "Fin prévue") == "Planned end"
    assert say("fr", "Fin prévue") == "Fin prévue"
    assert say("en", "Libellé inconnu") == "Libellé inconnu"


def test_document_declares_its_language_and_shows_its_title():
    """RGAA 13.3 (0.9.1) : la langue et le titre se lisent avant le contenu."""
    for lang, expected in ((None, "fr-FR"), ("en", "en-GB")):
        reader = PdfReader(io.BytesIO(Pdf("Dossier · Médiathèque", lang=lang).output()))
        assert reader.trailer["/Root"]["/Lang"] == expected
        assert bool(reader.trailer["/Root"]["/ViewerPreferences"]["/DisplayDocTitle"])
        assert reader.metadata.title == "Dossier · Médiathèque"
