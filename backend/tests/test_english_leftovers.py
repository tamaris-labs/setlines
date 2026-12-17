"""Restes de français de l'organisation anglaise (0.1.12, N30)."""

import ast
from pathlib import Path

from app.core.i18n import EN, REQUEST_LANG, translate
from demo.seed_company_en import EN as DEMO_EN

APP = Path(__file__).resolve().parents[1] / "app"


def test_every_assumption_of_the_arbitration_has_its_english():
    tree = ast.parse((APP / "arbitrage" / "arbitrage.py").read_text(encoding="utf-8"))
    templates = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_h" and n.args:
            parts = ast.literal_eval(n.args[0])
            templates.append(parts)
    assert templates
    assert [t for t in templates if t not in EN] == []


def test_assumptions_follow_the_language_of_the_screen():
    from app.arbitrage.arbitrage import _h

    token = REQUEST_LANG.set("en")
    try:
        assert _h("Capacité identique chaque mois : aucun congé ni renfort saisi.").startswith(
            "Same capacity"
        )
    finally:
        REQUEST_LANG.reset(token)
    assert _h("Capacité identique chaque mois : aucun congé ni renfort saisi.").startswith(
        "Capacité"
    )


def test_escalation_notifications_are_translated():
    body = (
        "Toiture · attendu de Marc depuis le 3 nov., demandé par Léa · "
        "inscrit au Copil du 29/10/2026"
    )
    assert "steering committee of 29/10/2026" in translate(body, "en")


def test_demo_baseline_reason_and_scrum_definitions_are_translated():
    assert DEMO_EN["Plan de référence initial"] == "Initial baseline"
    assert DEMO_EN["La story est estimée en points"]


def test_quality_findings_and_dates_follow_the_language():
    """0.2.1, L3 : le contrôle de qualité parlait français dans l'interface anglaise."""
    from datetime import date

    from app.models import ProjectStatus, TaskKind
    from app.projects.quality import ProjectFacts, TaskFact, check

    facts = ProjectFacts(
        name="ERP",
        status=ProjectStatus.active,
        objective="",
        manager="",
        start=date(2026, 1, 5),
        end=date(2026, 10, 2),
        progress=40,
        weather_set=True,
        has_children=False,
        has_plan=True,
        budget_planned=None,
        budget_committed=None,
        stale_days=None,
        tasks=[
            TaskFact(
                kind=TaskKind.milestone,
                name="Go-live",
                start=date(2026, 9, 1),
                end=date(2026, 9, 1),
                progress=0,
                done=False,
                protected=False,
                due=None,
            )
        ],
    )
    en = [f.message for f in check(facts, date(2026, 11, 17), "en")]
    assert "End date passed (2 Oct 2026) at 40%: replan or close" in en
    assert "Milestone “Go-live” passed (1 Sep 2026) and not ticked" in en
    assert not [m for m in en if any(ch in m for ch in "éèàç«")]
    fr = [f.message for f in check(facts, date(2026, 11, 17))]
    assert "Date de fin dépassée (02/10/2026) à 40 % : replanifier ou clore" in fr


def test_request_criteria_of_the_english_demo_are_translated():
    """Vérification de la 0.8.3 (1.2.0) : critères de priorisation d'Orvane restés en français."""
    from app.requests.scoring import PRIVATE_CRITERIA

    # Orvane est une entreprise : ses critères sont ceux du privé (seed_company_extra)
    for name, description, _ in PRIVATE_CRITERIA:
        assert name in DEMO_EN, name
        assert description in DEMO_EN, description
