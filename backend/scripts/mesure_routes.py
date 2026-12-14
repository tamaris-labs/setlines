"""Passe complète sur les performances de l'API (0.2.2) : toutes les lectures, profil par profil.

Dans le processus, sans réseau, sur une base PostgreSQL locale et jetable : pour chaque route GET
de l'API (paramètres remplacés par un projet, une équipe… de la démonstration), temps médian, p95,
nombre de requêtes SQL et taille de la réponse, pour cinq profils. Sert à trouver les routes lentes
et à comparer deux versions sur la même base (`--json`, puis `compare`).

    cd backend
    SETLINE_DATABASE_URL=postgresql+psycopg://setline:setline@localhost:55432/setline \
        alembic upgrade heads
    SETLINE_DATABASE_URL=… python scripts/mesure_routes.py --projects 60 --big 1000 --json > a.json
    python scripts/mesure_routes.py compare a.json b.json

`--projects` complète l'organisation de démonstration jusqu'à ce nombre de projets de charge ;
`--big` ajoute un projet au planning de N tâches liées en chaînes (les deux une seule fois).
`--save DIR` écrit les réponses, pour vérifier octet par octet qu'une optimisation ne change rien.
`--programme-equipes N` (0.6.6) ajoute un programme de N projets Scrum avec leurs sprints et
stories, en fait le programme mesuré, et y active Agile à l'échelle quand la version la connaît.
Crée des données : base jetable seulement.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent


def compare(a_file: str, b_file: str) -> None:
    """Deux mesures côte à côte : routes plus lentes de 20 % et de 10 ms au moins, puis le reste."""
    a = {(r["profil"], r["route"]): r for r in json.loads(Path(a_file).read_text())["mesures"]}
    b = {(r["profil"], r["route"]): r for r in json.loads(Path(b_file).read_text())["mesures"]}
    rows = []
    for key in sorted(set(a) & set(b)):
        x, y = a[key], b[key]
        rows.append((y["p50_ms"] - x["p50_ms"], key, x, y))
    rows.sort(key=lambda r: -r[0])
    print("| Profil | Route | p50 avant | p50 après | SQL avant | SQL après |")
    print("| --- | --- | --- | --- | --- | --- |")
    for delta, (profil, route), x, y in rows:
        if abs(delta) >= 10 and abs(delta) >= 0.2 * max(x["p50_ms"], 1) or x["sql"] != y["sql"]:
            cells = (profil, f"`{route}`", x["p50_ms"], y["p50_ms"], x["sql"], y["sql"])
            print("| " + " | ".join(str(c) for c in cells) + " |")
    only = sorted(set(b) - set(a))
    if only:
        print(f"\nNouvelles routes : {len(only)} ({', '.join(sorted({r for _, r in only})[:30])})")


if len(sys.argv) > 1 and sys.argv[1] == "compare":
    compare(sys.argv[2], sys.argv[3])
    sys.exit(0)

sys.path[:0] = [str(HERE.parent), str(HERE.parent / "tests")]
os.environ.setdefault("SETLINE_DEMO_LOGIN", "true")
os.environ.setdefault("SETLINE_LINKS_IN_LOG", "true")

URL = os.environ.get("SETLINE_DATABASE_URL", "")
if not URL.startswith("postgresql") or not any(
    h in URL for h in ("localhost", "127.0.0.1", "host.docker.internal", "@pg")
):
    sys.exit("Base PostgreSQL locale et jetable seulement (SETLINE_DATABASE_URL)")

from charge_data import add_projects  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event, func, select  # noqa: E402

from app.core.db import SessionLocal, engine, system  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    Dependency,
    Method,
    Portfolio,
    Project,
    ProjectKind,
    ProjectStatus,
    Sprint,
    SprintStatus,
    Story,
    StoryStatus,
    Task,
    TaskKind,
    Team,
)
from demo.seed import demo_tenant  # noqa: E402

#: Cinq profils de la Commune : direction, responsable, contributeur, référente métier, prestataire
PROFILES = {
    "administratrice": "Sophie Garnier",
    "responsable": "Julie Bernard",
    "contributeur": "Thomas Roux",
    "référente": "Nadia Haddad",
    "prestataire": "Karim Benali",
}
BIG = "Planning de charge (mesure)"
TEAMS = "Programme à {n} équipes (mesure)"

#: Routes laissées de côté : écritures déguisées, fichiers, flux, plateforme, assistant, auth
SKIP = re.compile(
    r"(\.xlsx|\.csv|\.pdf|\.ics|\.png|\.zip|/export|/download|/stream|/events|/auth/|/platform"
    r"|/ai/|/assistant|/health|/version|/demo|/onboarding|/oauth|/sso|/scim|/webhook|/feed"
    r"|/backup|/privacy|/admin/export|/attachments/|/files/|/openapi|/docs)"
)

queries = 0


@event.listens_for(engine, "before_cursor_execute")
def _count(*_args):
    global queries
    queries += 1


def add_big_plan(tasks: int) -> None:
    """Un projet de `tasks` tâches liées en chaînes de 50, dans le premier portefeuille."""
    with system(SessionLocal()) as s:
        tenant = demo_tenant(s)
        if s.scalar(select(Project).where(Project.tenant_id == tenant.id, Project.name == BIG)):
            return
        portfolio = s.scalar(select(Portfolio).where(Portfolio.tenant_id == tenant.id))
        start = date.today() - timedelta(days=120)
        p = Project(
            tenant_id=tenant.id,
            portfolio_id=portfolio.id,
            kind=ProjectKind.project,
            method=Method.waterfall,
            status=ProjectStatus.active,
            name=BIG,
            manager="Julie Bernard",
            start_date=start,
            end_date=start + timedelta(days=400),
        )
        s.add(p)
        s.flush()
        rows = []
        for i in range(tasks):
            chain, step = divmod(i, 50)
            d = start + timedelta(days=step * 7)
            rows.append(
                Task(
                    tenant_id=tenant.id,
                    project_id=p.id,
                    kind=TaskKind.task,
                    name=f"Tâche {chain}.{step}",
                    start_date=d,
                    end_date=d + timedelta(days=5),
                    progress=100 if d + timedelta(days=5) < date.today() else 0,
                    effort=3.0,
                    sort_order=i,
                )
            )
        s.add_all(rows)
        s.flush()
        s.add_all(
            Dependency(
                tenant_id=tenant.id,
                project_id=p.id,
                predecessor_id=rows[i - 1].id,
                successor_id=rows[i].id,
            )
            for i in range(1, tasks)
            if i % 50
        )
        s.commit()


def add_team_programme(n: int) -> None:
    """Un programme de `n` projets Scrum : six sprints de deux semaines chacun (trois clos, un
    actif, deux prévus), deux stories par sprint. Agile à l'échelle activé si la version le
    connaît (0.6.6), par l'API, au nom de l'administratrice."""
    name = TEAMS.format(n=n)
    with system(SessionLocal()) as s:
        tenant = demo_tenant(s)
        if s.scalar(select(Project).where(Project.tenant_id == tenant.id, Project.name == name)):
            return
        portfolio = s.scalar(select(Portfolio).where(Portfolio.tenant_id == tenant.id))
        today = date.today()
        first = today - timedelta(days=today.weekday() + 7 + 3 * 14)  # lundi, sprint 1
        common = {"tenant_id": tenant.id, "portfolio_id": portfolio.id, "manager": "Julie Bernard"}
        prog = Project(
            **common,
            kind=ProjectKind.program,
            method=Method.waterfall,
            status=ProjectStatus.active,
            name=name,
            start_date=first,
            end_date=first + timedelta(days=365),
        )
        s.add(prog)
        s.flush()
        for t in range(n):
            team = Project(
                **common,
                parent_id=prog.id,
                kind=ProjectKind.project,
                method=Method.scrum,
                status=ProjectStatus.active,
                name=f"Équipe {t + 1} (mesure)",
                start_date=first,
                end_date=first + timedelta(days=365),
            )
            s.add(team)
            s.flush()
            for k in range(6):
                a = first + timedelta(days=14 * k)
                state = SprintStatus.closed if k < 3 else SprintStatus.active if k == 3 else None
                sprint = Sprint(
                    tenant_id=tenant.id,
                    project_id=team.id,
                    name=f"Sprint {k + 1}",
                    start_date=a,
                    end_date=a + timedelta(days=13),
                    status=state or SprintStatus.planned,
                    committed_points=20 if k <= 3 else None,
                    done_points=18 if k < 3 else None,
                )
                s.add(sprint)
                s.flush()
                for j in range(2):
                    done = k < 3 or k == 3 and j == 0
                    s.add(
                        Story(
                            tenant_id=tenant.id,
                            project_id=team.id,
                            sprint_id=sprint.id,
                            title=f"Story {k + 1}.{j + 1}",
                            points=5,
                            rank=2 * k + j,
                            status=StoryStatus.done if done else StoryStatus.todo,
                        )
                    )
        if hasattr(Project, "agile_scale"):
            tenant.shown_modules = sorted({*(tenant.shown_modules or []), "agile_scale"})
            tenant.hidden_modules = [m for m in tenant.hidden_modules or [] if m != "agile_scale"]
        s.commit()
        prog_id = prog.id
    if hasattr(Project, "agile_scale"):
        with TestClient(app) as c:
            login(c, PROFILES["administratrice"])
            body = {"enabled": True, "cadence_start": (first + timedelta(days=14)).isoformat()}
            r = c.put(f"/api/projects/{prog_id}/scale", json=body)
            assert r.status_code == 200, r.text


def fill(wanted: int) -> int:
    with system(SessionLocal()) as s:
        tenant = demo_tenant(s)
        have = s.scalar(
            select(func.count())
            .select_from(Project)
            .where(
                Project.tenant_id == tenant.id,
                Project.parent_id.is_(None),
                Project.name.like("% de charge %"),
            )
        )
        if wanted > have:
            add_projects(s, tenant, wanted - have, seed=18 + have)
            s.commit()
        return s.scalar(
            select(func.count()).select_from(Project).where(Project.tenant_id == tenant.id)
        )


def samples(teams: int = 0) -> dict[str, str]:
    """Valeurs des paramètres d'adresse : un projet courant, le gros planning, une équipe…"""
    with system(SessionLocal()) as s:
        tenant = demo_tenant(s)
        t = tenant.id
        typical = s.scalar(
            select(Project).where(Project.tenant_id == t, Project.name == "Messagerie et agendas")
        )
        big = s.scalar(select(Project).where(Project.tenant_id == t, Project.name == BIG))
        # Toujours le même programme : un tirage au hasard changeait les routes mesurées d'une
        # exécution à l'autre (467 ou 542, profil contributeur), donc le budget de la CI (A2.7)
        program = s.scalar(
            select(Project)
            .where(Project.tenant_id == t, Project.kind == ProjectKind.program)
            .order_by(Project.name, Project.id)
            .limit(1)
        )
        if teams:
            program = s.scalar(
                select(Project).where(Project.tenant_id == t, Project.name == TEAMS.format(n=teams))
            )
        child = program and s.scalar(
            select(Project).where(Project.parent_id == program.id).order_by(Project.name).limit(1)
        )
        team = s.scalar(select(Team).where(Team.tenant_id == t, Team.name == "Applications"))
        return {
            "child": str(child.id) if child else "",
            "project": str(typical.id),
            "big": str(big.id) if big else str(typical.id),
            "program": str(program.id) if program else str(typical.id),
            "team": str(team.id) if team else "",
        }


def routes(values: dict[str, str]) -> list[tuple[str, str]]:
    """(libellé, adresse) des lectures mesurées ; un projet paramétré l'est trois fois."""
    out: list[tuple[str, str]] = []
    # Par le schéma OpenAPI : les routeurs inclus ne sont plus dépliés dans `app.routes`
    for path, ops in app.openapi()["paths"].items():
        if "get" not in ops or SKIP.search(path):
            continue
        params = re.findall(r"\{(\w+)\}", path)
        if not params:
            out.append((path, path))
        elif params == ["project_id"] or params == ["id"] and path.startswith("/api/projects/"):
            name = params[0]
            for kind in ("project", "big", "program"):
                out.append((f"{path} [{kind}]", path.replace("{" + name + "}", values[kind])))
        elif params == ["team_id"] and values["team"]:
            out.append((path, path.replace("{team_id}", values["team"])))
        elif params == ["project_id", "child_id"] and values["child"]:
            p = path.replace("{project_id}", values["program"]).replace(
                "{child_id}", values["child"]
            )
            out.append((f"{path} [program]", p))
    return sorted(set(out))


def login(c: TestClient, name: str) -> None:
    personas = c.get("/api/auth/personas").json()
    user_id = next(
        p["user"]["id"]
        for p in personas
        if p["user"]["name"] == name and p["organisation"] == "Commune de démonstration"
    )
    assert c.post("/api/auth/demo", json={"user_id": user_id}).status_code == 200


def measure(rounds: int, only: str | None, save: Path | None, teams: int = 0) -> list[dict]:
    global queries
    values = samples(teams)
    todo = [(label, path) for label, path in routes(values) if not only or only in label]
    out = []
    for profil, name in PROFILES.items():
        with TestClient(app) as c:
            login(c, name)
            for label, path in todo:
                r = c.get(path)  # chauffe ; une route refusée à ce profil n'est pas mesurée
                if r.status_code != 200:
                    continue
                times, counts = [], []
                for _ in range(rounds):
                    queries = 0
                    start = time.perf_counter()
                    r = c.get(path)
                    times.append((time.perf_counter() - start) * 1000)
                    counts.append(queries)
                times.sort()
                if save:
                    save.mkdir(parents=True, exist_ok=True)
                    slug = re.sub(r"[^\w]+", "_", label).strip("_")
                    (save / f"{profil}__{slug}.json").write_bytes(r.content)
                out.append(
                    {
                        "profil": profil,
                        "route": label.removeprefix("/api"),
                        "p50_ms": round(statistics.median(times), 1),
                        "p95_ms": round(times[min(len(times) - 1, int(0.95 * len(times)))], 1),
                        "sql": max(counts),
                        "octets": len(r.content),
                    }
                )
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects", type=int, default=60)
    parser.add_argument("--big", type=int, default=1000)
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--only", help="seulement les routes dont le libellé contient ce texte")
    parser.add_argument("--save", type=Path, help="écrire les réponses dans ce dossier")
    parser.add_argument("--programme-equipes", type=int, default=0, dest="teams")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--top", type=int, default=40)
    args = parser.parse_args()
    with TestClient(app):  # démarrage : jeu de démonstration
        pass
    total = fill(args.projects)
    if args.big:
        add_big_plan(args.big)
    if args.teams:
        add_team_programme(args.teams)
    rows = measure(args.rounds, args.only, args.save, args.teams)
    if args.json:
        print(json.dumps({"projets": total, "mesures": rows}, ensure_ascii=False))
        return
    print(f"{total} projets, {len(rows)} mesures, {args.rounds} appels chacune")
    print("| Profil | Route | p50 (ms) | p95 (ms) | Requêtes SQL | Octets |")
    print("| --- | --- | --- | --- | --- | --- |")
    for r in sorted(rows, key=lambda r: -r["p50_ms"])[: args.top]:
        print(
            f"| {r['profil']} | `{r['route']}` | {r['p50_ms']} | {r['p95_ms']} | {r['sql']} "
            f"| {r['octets']} |"
        )


if __name__ == "__main__":
    main()
