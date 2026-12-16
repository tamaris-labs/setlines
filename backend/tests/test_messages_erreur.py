"""Refus du serveur (0.7.1, lot 4 ; cahier des composants, § 5).

Un refus nouveau passe par `app/core/refusals.py` : un code par situation, le champ fautif en
en-tête `X-Setline-Field`, un texte qui a son entrée anglaise (`test_textes_affiches.py`, qui
lit aussi ces fonctions). Les refus écrits à la main sont gelés fichier par fichier : le
nombre ne fait que baisser. Un fichier qui en perd baisse sa ligne dans la même PR.
"""

import ast
import re
import uuid
from collections import Counter
from pathlib import Path

from conftest import PRO

from app.core.refusals import (
    FIELD_HEADER,
    conflict,
    forbidden,
    invalid,
    not_found,
    too_large,
)

APP = Path(__file__).resolve().parents[1] / "app"
COMMON = "core/refusals.py"
#: Codes de l'API publique et du serveur MCP : ils engagent des intégrations (0.8)
PUBLIC = ("publicapi/", "pro/api_", "pro/idempotency.py")


def _name(n: ast.Call) -> str:
    return getattr(n.func, "id", getattr(n.func, "attr", ""))


def _calls():
    for f in sorted(APP.rglob("*.py")):
        rel = f.relative_to(APP).as_posix()
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call):
                yield rel, n


def written_by_hand() -> Counter:
    return Counter(rel for rel, n in _calls() if _name(n) == "HTTPException" and rel != COMMON)


def test_new_refusals_go_through_the_common_functions():
    now = written_by_hand()
    over = {f: (n, FROZEN.get(f, 0)) for f, n in now.items() if n > FROZEN.get(f, 0)}
    assert over == {}, (
        "refus écrit à la main (fichier : (relevé, gelé)) : passer par app/core/refusals.py "
        f"(not_found, forbidden, conflict, invalid, too_large) : {over}"
    )


def test_frozen_list_only_goes_down():
    now = written_by_hand()
    # Socle seul (sans app/pro) : les lignes de la Pro n'y sont pas relevées, on ne les compare pas
    frozen = {f: n for f, n in FROZEN.items() if PRO or not f.startswith("pro/")}
    lower = {f: (n, now.get(f, 0)) for f, n in frozen.items() if now.get(f, 0) < n}
    assert lower == {}, f"refus migrés : baisser la liste gelée (gelé, relevé) : {lower}"


def test_not_found_says_so_with_404():
    wrong = []
    for rel, n in _calls():
        if _name(n) != "HTTPException" or len(n.args) < 2:
            continue
        text = n.args[1]
        if isinstance(text, ast.Constant) and str(text.value).endswith("introuvable"):
            if "404" not in ast.unparse(n.args[0]):
                wrong.append(f"{rel}:{n.lineno}")
    assert wrong == [], f"« introuvable » répond 404 (discrétion) : {wrong}"


def test_field_is_a_literal_name_of_the_request_body():
    wrong = []
    for rel, n in _calls():
        if _name(n) != "invalid":
            continue
        field = next((k.value for k in n.keywords if k.arg == "field"), None)
        field = field if field is not None else (n.args[1] if len(n.args) > 1 else None)
        if field is None:
            continue
        # Une fonction d'aide qui transmet le nom reçu en paramètre (`_check_ref`) est admise
        ok = isinstance(field, ast.Name) or (
            isinstance(field, ast.Constant) and re.fullmatch(r"[a-z][a-z0-9_]*", str(field.value))
        )
        if not ok:
            wrong.append(f"{rel}:{n.lineno}")
    assert wrong == [], f"`field` est un nom de champ écrit en clair (« due_date ») : {wrong}"


def test_one_spelling_for_422_and_413():
    old = re.compile(r"HTTP_422_UNPROCESSABLE_ENTITY|HTTP_413_REQUEST_ENTITY_TOO_LARGE")
    wrong = [
        f.relative_to(APP).as_posix()
        for f in sorted(APP.rglob("*.py"))
        if not f.relative_to(APP).as_posix().startswith(PUBLIC)
        and old.search(f.read_text(encoding="utf-8"))
    ]
    assert wrong == [], f"HTTP_422_UNPROCESSABLE_CONTENT et HTTP_413_CONTENT_TOO_LARGE : {wrong}"


def test_each_function_has_its_code():
    assert (not_found("Projet").status_code, not_found("Projet").detail) == (
        404,
        "Projet introuvable",
    )
    assert forbidden("Réservé").status_code == 403
    assert conflict("Déjà tranché").status_code == 409
    assert too_large(5).status_code == 413
    assert too_large(5).detail == "Fichier trop lourd : 5 Mo au plus"
    plain = invalid("Choisissez un portefeuille")
    assert plain.status_code == 422 and not plain.headers
    named = invalid("Choisissez un portefeuille", field="portfolio_id")
    assert named.headers == {FIELD_HEADER: "portfolio_id"}
    assert named.detail == "Choisissez un portefeuille"


# --- Par l'API : la forme ne change pas, le champ arrive en en-tête ---


def _options(client) -> dict:
    return client.get("/api/projects/new/options").json()


def _project_body(client, **extra) -> dict:
    pf = _options(client)["portfolios"][0]["id"]
    body = {"name": "Refus nommés", "template_id": "simple", "start_date": "2027-01-04"}
    return {**body, "portfolio_id": pf, "draft": True, **extra}


def test_project_form_refusals_name_their_field(client):
    late = client.post("/api/projects", json=_project_body(client, end_date="2026-12-01"))
    assert late.status_code == 422
    assert late.json() == {
        "detail": "La fin ne peut pas précéder le début",
        "code": "dates.end_before_start",
        "field": "end_date",
    }
    assert late.headers[FIELD_HEADER] == "end_date"
    kind = client.post("/api/projects", json=_project_body(client, type_id=str(uuid.uuid4())))
    assert kind.status_code == 422 and kind.headers[FIELD_HEADER] == "type_id"
    # Un refus sans champ n'a pas l'en-tête ; la validation de FastAPI garde sa liste
    out = client.post("/api/projects", json={"name": "Sans date"})
    assert out.status_code == 422 and isinstance(out.json()["detail"], list)
    assert FIELD_HEADER not in out.headers
    created = client.post("/api/projects", json=_project_body(client))
    assert created.status_code == 201, created.text
    project = created.json()["id"]
    bad = client.patch(f"/api/projects/{project}", json={"type_id": str(uuid.uuid4())})
    assert bad.status_code == 422 and bad.headers[FIELD_HEADER] == "type_id"


def test_unknown_person_in_a_form_is_422_with_its_field(client):
    """Écart corrigé en 0.7.1 : la personne inconnue du corps répondait 404 dans l'équipe."""
    created = client.post("/api/projects", json=_project_body(client, name="Équipe nommée"))
    assert created.status_code == 201, created.text
    url = f"/api/projects/{created.json()['id']}/crew"
    who = client.post(url, json={"user_id": str(uuid.uuid4()), "role": "contributor"})
    assert who.status_code == 422, who.text
    assert who.json() == {
        "detail": "Personne inconnue",
        "code": "person.unknown",
        "field": "user_id",
    }
    assert who.headers[FIELD_HEADER] == "user_id"
    team = client.post(url, json={"team_id": str(uuid.uuid4()), "role": "contributor"})
    assert team.status_code == 422 and team.headers[FIELD_HEADER] == "team_id"
    # L'objet de l'adresse reste introuvable, sans champ
    gone = client.post(
        f"/api/projects/{uuid.uuid4()}/crew", json={"user_id": str(uuid.uuid4()), "role": "reader"}
    )
    assert gone.status_code == 404 and FIELD_HEADER not in gone.headers


#: Refus écrits à la main, par fichier sous `app/` (relevé du 3 décembre 2026, lot 4 de la
#: 0.7.1). Ne fait que baisser : un refus migré vers `app/core/refusals.py` baisse sa ligne.
FROZEN = {
    "agile/backlog_import.py": 3,
    "agile/features.py": 11,
    "agile/poker.py": 4,
    "agile/retro.py": 2,
    "agile/scale.py": 10,
    "agile/sprint_planning.py": 2,
    "agile/sprints.py": 7,
    "agile/steering.py": 5,
    "agile/work_items.py": 9,
    "ai/expert_admin.py": 9,
    "ai/routes.py": 14,
    "arbitrage/arbitrage.py": 12,
    "arbitrage/escalation.py": 11,
    "arbitrage/reassign.py": 3,
    "arbitrage/replay.py": 1,
    "budget/authorisation.py": 6,
    "budget/budget.py": 25,
    "budget/budget_import.py": 3,
    "budget/funding.py": 2,
    "budget/programme_budget.py": 1,
    "budget/workbook.py": 1,
    "collaboration/channels.py": 5,
    "collaboration/discussion.py": 24,
    "collaboration/exchanges.py": 7,
    "collaboration/feedback.py": 3,
    "collaboration/files.py": 15,
    "collaboration/handover.py": 4,
    "collaboration/help.py": 1,
    "collaboration/inbound.py": 3,
    "collaboration/mailbox.py": 3,
    "collaboration/notify.py": 3,
    "collaboration/thread.py": 4,
    "compliance/routes.py": 9,
    "compliance/service.py": 3,
    "core/auth.py": 15,
    "core/concurrency.py": 2,
    "core/exports.py": 4,
    "core/privacy.py": 7,
    "core/switches.py": 1,
    "governance/agenda.py": 5,
    "governance/bodies.py": 10,
    "governance/committee.py": 6,
    "governance/committee_session.py": 7,
    "governance/instances.py": 13,
    "governance/recordings.py": 7,
    "identity/account.py": 8,
    "identity/api_access.py": 10,
    "identity/assisted.py": 4,
    "identity/backup_phrase.py": 2,
    "identity/directory.py": 6,
    "identity/invitations.py": 1,
    "identity/management.py": 9,
    "identity/oauth.py": 7,
    "identity/oauth_admin.py": 6,
    "identity/passkeys.py": 19,  # 0.7.0, écrit avant la règle
    "identity/second_factor.py": 11,
    "identity/security.py": 4,
    "identity/sso.py": 6,
    "identity/training.py": 6,
    "organisation/antivirus.py": 2,
    "organisation/bulk_import.py": 3,
    "organisation/crew.py": 9,
    "organisation/dashboard_layout.py": 2,
    "organisation/favorites.py": 4,
    "organisation/labels.py": 3,
    "organisation/modules.py": 4,
    "organisation/setup.py": 4,
    "organisation/trial_data.py": 3,
    "planning/actual.py": 1,
    "planning/assignments.py": 2,
    "planning/imports.py": 7,
    "planning/multi.py": 2,
    "planning/org_templates.py": 8,
    "planning/plan.py": 16,
    "planning/work_calendar.py": 1,
    "platform/platform.py": 31,
    "portfolio/alerts.py": 3,
    "portfolio/benefits.py": 6,
    "portfolio/project_links.py": 4,
    "portfolio/roadmap.py": 1,
    "portfolio/sites.py": 3,
    "portfolio/views.py": 5,
    "pro/absence_feed.py": 3,
    "pro/ai/apply.py": 1,
    "pro/ai/licence_gesture.py": 1,
    "pro/api_write_more.py": 7,
    "pro/capacity_split.py": 1,
    "pro/codelink.py": 9,
    "pro/deputy.py": 5,
    "pro/feature_dependencies.py": 7,
    "pro/groups.py": 13,
    "pro/guard.py": 1,
    "pro/idempotency.py": 2,
    "pro/jira.py": 10,
    "pro/licence_api.py": 4,
    "pro/scheduled_reports.py": 5,
    "pro/scim.py": 7,
    "pro/scim_tokens.py": 2,
    "pro/skills.py": 9,
    "pro/webhooks.py": 4,
    "projects/attach.py": 1,
    "projects/client.py": 3,
    "projects/create.py": 2,
    "projects/lifecycle.py": 3,
    "projects/projects.py": 18,
    "projects/relations.py": 7,
    "projects/sponsor.py": 1,
    "projects/trash.py": 2,
    "requests/completeness.py": 1,
    "requests/lineup.py": 7,
    "requests/project_scores.py": 7,
    "resources/absence_import.py": 1,
    "resources/approvals.py": 9,
    "resources/charge.py": 4,
    "resources/demand.py": 1,
    "resources/teams.py": 10,
    "resources/timesheet.py": 10,
    "risks/cross_risks.py": 4,
}
