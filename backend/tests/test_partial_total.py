"""Total partiel (audit 0.1.18, P5) : qui lit toute l'organisation sans lire un projet confidentiel
(la DGS) l'apprend au portefeuille, au tableau de bord et au Panorama, comme au comité. Aucun droit
ne change : ni nom ni montant du projet, et rien pour qui n'a de droit que sur une partie."""

from conftest import login


def _figures(c):
    summary = c.get("/api/portfolio/summary").json()
    dashboard = c.get("/api/dashboard").json()
    panorama = c.get("/api/map").json()
    return summary, dashboard, panorama


def test_the_dgs_reads_a_partial_total(anonymous):
    summary, dashboard, panorama = _figures(login(anonymous, "Hélène Vidal"))
    assert summary["hidden"] >= 1 and summary["masked"] == 0
    assert dashboard["counts"]["hidden"] == summary["hidden"]
    assert panorama["hidden"] == summary["hidden"]
    assert all(p["name"] != "Projet confidentiel" for p in panorama["projects"])


def test_who_reads_everything_or_a_part_reads_no_partial_total(anonymous):
    # L'administratrice lit tout (le confidentiel masqué est compté et dit à part)
    summary, dashboard, panorama = _figures(login(anonymous, "Sophie Garnier"))
    assert summary["hidden"] == 0 and panorama["hidden"] == 0
    assert dashboard["counts"].get("hidden", 0) == 0
    # Un chef de projet n'a de droit que sur ses projets : son périmètre n'est pas un total partiel
    summary, _, panorama = _figures(login(anonymous, "Julie Bernard"))
    assert summary["hidden"] == 0 and panorama["hidden"] == 0


def test_an_elected_member_reading_part_of_a_programme_is_told(anonymous):
    """L'élu lit un sous-projet d'« Autonomie numérique » : la ligne du programme le dit."""
    from demo.seed_autonomy import PROGRAMME

    def programme(who):
        roots = login(anonymous, who).get("/api/projects").json()
        return next(p for p in roots if p["name"] == PROGRAMME)

    bernard = programme("Bernard Lacroix")
    assert 0 < len(bernard["children"]) < bernard["children_total"]
    assert programme("Sophie Garnier")["children_total"] is None
