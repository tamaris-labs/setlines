"""Mesure de GET /projects et GET /dashboard sur une base PostgreSQL jetable (rc.18).

Dans le processus, sans réseau : temps médian et p95, nombre de requêtes SQL par appel, pour
plusieurs profils de la démonstration. Crée des données : base jetable seulement.

    cd backend
    SETLINE_DATABASE_URL=postgresql+psycopg://setline:setline@localhost:55432/setline \
        alembic upgrade heads
    SETLINE_DATABASE_URL=… python scripts/mesure_charge.py --projects 150 --rounds 30

`--projects` est le nombre de projets de charge voulus au total (on complète ce qui manque).
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "tests")]
os.environ.setdefault("SETLINE_DEMO_LOGIN", "true")
os.environ.setdefault("SETLINE_LINKS_IN_LOG", "true")

URL = os.environ.get("SETLINE_DATABASE_URL", "")
if not URL.startswith("postgresql") or not any(h in URL for h in ("localhost", "127.0.0.1")):
    sys.exit("Base PostgreSQL locale et jetable seulement (SETLINE_DATABASE_URL)")

from charge_data import add_projects  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event, func, select  # noqa: E402

import app as _package  # noqa: E402
from app.core.db import SessionLocal, engine, system  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Project  # noqa: E402
from demo.seed import demo_tenant  # noqa: E402

# Le paquet peut être installé en mode éditable depuis un autre dossier : mesurer ce code-ci
assert Path(_package.__file__).resolve().parent == HERE.parent / "app", _package.__file__

PROFILES = {
    "administratrice": "Sophie Garnier",
    "lectrice": "Nadia Haddad",
    "responsable": "Julie Bernard",
}
#: Les quatre listes du portefeuille (B-24, rc.26)
ROUTES = ("/api/projects", "/api/portfolio/summary", "/api/dashboard", "/api/map")

queries = 0


@event.listens_for(engine, "before_cursor_execute")
def _count(*_args):
    global queries
    queries += 1


#: Requêtes de l'appel en cours, avec leur durée (option --explain)
trace: list | None = None


@event.listens_for(engine, "before_cursor_execute")
def _start(conn, _cursor, statement, parameters, _context, _many):
    conn.info.setdefault("started", []).append(time.perf_counter())


@event.listens_for(engine, "after_cursor_execute")
def _stop(conn, _cursor, statement, parameters, _context, _many):
    elapsed = (time.perf_counter() - conn.info["started"].pop()) * 1000
    if trace is not None:
        trace.append((elapsed, statement, parameters))


def explain(routes, top: int = 3) -> None:
    """Plan d'exécution des requêtes les plus lentes de chaque liste, profil administratrice."""
    global trace
    with TestClient(app) as c:
        login(c, PROFILES["administratrice"])
        for route in routes:
            c.get(route)
            trace = []
            assert c.get(route).status_code == 200
            calls, trace = trace, None
            total = sum(t for t, _, _ in calls)
            print(f"\n## {route} : {len(calls)} requêtes, {total:.0f} ms en base")
            for elapsed, statement, parameters in sorted(calls, key=lambda x: -x[0])[:top]:
                with engine.connect() as conn:
                    conn.exec_driver_sql("select set_config('setline.bypass', 'on', false)")
                    plan = conn.exec_driver_sql(
                        "EXPLAIN (ANALYZE, BUFFERS) " + statement, parameters
                    ).scalars()
                    print(f"\n{elapsed:.1f} ms : {' '.join(statement.split())[:300]}")
                    print("\n".join("    " + line for line in plan))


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


def login(c: TestClient, name: str) -> None:
    personas = c.get("/api/auth/personas").json()
    user_id = next(p["user"]["id"] for p in personas if p["user"]["name"] == name)
    assert c.post("/api/auth/demo", json={"user_id": user_id}).status_code == 200


def measure(rounds: int) -> list[dict]:
    global queries
    out = []
    for label, name in PROFILES.items():
        with TestClient(app) as c:
            login(c, name)
            for route in ROUTES:
                c.get(route)  # premier appel : chauffe
                times, counts = [], []
                for _ in range(rounds):
                    queries = 0
                    start = time.perf_counter()
                    r = c.get(route)
                    times.append((time.perf_counter() - start) * 1000)
                    counts.append(queries)
                    assert r.status_code == 200, r.text
                times.sort()
                out.append(
                    {
                        "profil": label,
                        "route": route.removeprefix("/api"),
                        "p50_ms": round(statistics.median(times)),
                        "p95_ms": round(times[min(len(times) - 1, int(0.95 * len(times)))]),
                        "sql": max(counts),
                        "octets": len(r.content),
                    }
                )
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects", type=int, default=150)
    parser.add_argument("--rounds", type=int, default=30)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--explain", action="store_true", help="plans des requêtes les plus lentes")
    args = parser.parse_args()
    with TestClient(app):  # démarrage : jeu de démonstration
        pass
    total = fill(args.projects)
    if args.explain:
        explain(ROUTES)
        return
    rows = measure(args.rounds)
    if args.json:
        print(json.dumps({"projets": total, "mesures": rows}, ensure_ascii=False))
        return
    print(f"{total} projets dans l'organisation (sous-projets compris), {args.rounds} appels")
    print("| Profil | Route | p50 (ms) | p95 (ms) | Requêtes SQL | Octets |")
    print("| --- | --- | --- | --- | --- | --- |")
    for r in rows:
        print(
            f"| {r['profil']} | `{r['route']}` | {r['p50_ms']} | {r['p95_ms']} | {r['sql']} "
            f"| {r['octets']} |"
        )


if __name__ == "__main__":
    main()
