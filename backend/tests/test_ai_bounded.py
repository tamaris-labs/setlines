"""Contexte de l'assistant sur un gros portefeuille (0.3.1, #383) : résumé borné, mêmes droits."""

from datetime import date
from types import SimpleNamespace

from app.ai import tools


def _project(i, weather="calm", late=False):
    return {
        "id": f"p{i}",
        "name": f"Projet {i:03d}",
        "masked": False,
        "status": "active" if i % 2 else "paused",
        "weather": weather,
        "protected_milestone_at_risk": late,
    }


def test_a_big_portfolio_is_listed_with_a_bounded_summary(monkeypatch):
    rows = [_project(i) for i in range(200)]
    rows[150] = _project(150, "rough")
    rows[199] = _project(199, "calm", late=True)
    monkeypatch.setattr(tools, "visible_projects", lambda ctx: rows)
    ctx = SimpleNamespace(today=date(2027, 1, 4))
    out = tools.t_list_projects(ctx, {})
    assert len(out["projects"]) == tools.MAX_PROJECTS
    assert out["total"] == 200 and out["omitted"] == 200 - tools.MAX_PROJECTS
    assert out["by_weather"] == {"calm": 199, "rough": 1} and sum(out["by_status"].values()) == 200
    # Ce qui demande l'attention passe d'abord : jalon protégé menacé, puis grosse mer
    assert [p["id"] for p in out["projects"][:2]] == ["p199", "p150"]
    assert "Liste bornée" in out["note_bounded"]
    # Un filtre ramène les autres
    found = tools.t_list_projects(ctx, {"search": "Projet 042"})
    assert [p["id"] for p in found["projects"]] == ["p42"] and "omitted" not in found
    rough = tools.t_list_projects(ctx, {"weather": "rough"})
    assert [p["id"] for p in rough["projects"]] == ["p150"]


def test_a_small_portfolio_is_listed_as_before(monkeypatch):
    monkeypatch.setattr(tools, "visible_projects", lambda ctx: [_project(i) for i in range(5)])
    out = tools.t_list_projects(SimpleNamespace(today=date(2027, 1, 4)), {})
    assert len(out["projects"]) == 5 and "total" not in out and "omitted" not in out


def test_a_masked_project_is_never_found_by_name(monkeypatch):
    hidden = {**_project(1), "name": "Projet confidentiel", "masked": True}
    monkeypatch.setattr(tools, "visible_projects", lambda ctx: [hidden, _project(2)])
    out = tools.t_list_projects(SimpleNamespace(today=date(2027, 1, 4)), {"search": "confid"})
    assert out["projects"] == []


def test_a_big_plan_keeps_phases_milestones_and_open_tasks(monkeypatch):
    tasks = [{"id": "ph", "kind": "phase", "name": "Phase", "end_date": "2027-12-31"}]
    tasks += [
        {
            "id": f"t{i}",
            "kind": "task",
            "name": f"Tâche {i:03d}",
            "end_date": f"2027-{1 + i % 12:02d}-15",
            "progress": 100 if i < 100 else 0,
        }
        for i in range(300)
    ]
    tasks.append({"id": "m", "kind": "milestone", "name": "Jalon", "end_date": "2027-06-01"})
    deps = [
        {"predecessor_id": "t150", "successor_id": "t151"},
        {"predecessor_id": "t1", "successor_id": "t2"},  # terminées : retirées avec elles
    ]

    class Plan:
        def model_dump(self, mode="json"):
            return {"tasks": tasks, "dependencies": deps, "board_columns": [1]}

    monkeypatch.setattr(tools, "resolve_project", lambda ctx, ref: "pid")
    monkeypatch.setattr(tools.plan, "read_plan", lambda pid, ctx: Plan())
    out = tools.t_plan(SimpleNamespace(), {"project": "x"})
    kept = {t["id"] for t in out["tasks"]}
    assert len(out["tasks"]) == tools.MAX_TASKS and {"ph", "m"} <= kept
    assert not any(t["progress"] == 100 for t in out["tasks"] if t["kind"] == "task")
    assert out["omitted_tasks"] == len(tasks) - tools.MAX_TASKS
    assert all(
        d["predecessor_id"] in kept and d["successor_id"] in kept for d in out["dependencies"]
    )
    assert "Planning borné" in out["note_bounded"]
