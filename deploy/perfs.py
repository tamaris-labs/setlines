#!/usr/bin/env python3
"""Performance of an instance, read from its web server log.

    docker compose logs --no-log-prefix --since 1h web | python3 deploy/perfs.py
    ... | python3 deploy/perfs.py --apdex 500 --lentes 10

API only: number of calls, median, p95, p99, Apdex (satisfied <= T, tolerating <= 4 T,
frustrated beyond that or on a 5xx error), error rate, then the slowest routes at p95.
Reads the `setline` log format of frontend/nginx.conf; other lines are ignored. Nothing is written.
"""

import argparse
import re
import sys
from collections import defaultdict

LINE = re.compile(r'"(?P<method>[A-Z]+) (?P<path>/api/\S*)" (?P<status>\d{3}) \d+ rt=(?P<rt>[\d.]+)')
ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def summary(rows: list[tuple[float, int]], apdex: float) -> dict:
    times = [ms for ms, status in rows if status < 500]
    errors = sum(1 for _, status in rows if status >= 500)
    satisfied = sum(1 for ms in times if ms <= apdex)
    tolerating = sum(1 for ms in times if apdex < ms <= 4 * apdex)
    return {
        "appels": len(rows),
        "p50": round(percentile(times, 0.5)) if times else None,
        "p95": round(percentile(times, 0.95)) if times else None,
        "p99": round(percentile(times, 0.99)) if times else None,
        "apdex": round((satisfied + tolerating / 2) / len(rows), 2) if rows else None,
        "erreurs %": round(100 * errors / len(rows), 2) if rows else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apdex", type=float, default=500, help="Apdex threshold T, in ms")
    parser.add_argument("--lentes", type=int, default=8, help="number of slow routes shown")
    args = parser.parse_args()
    routes: dict[str, list[tuple[float, int]]] = defaultdict(list)
    for line in sys.stdin:
        m = LINE.search(line)
        if m and m["path"] != "/api/health":
            route = f"{m['method']} {ID.sub('{id}', m['path'])}"
            routes[route].append((float(m["rt"]) * 1000, int(m["status"])))
    every = [row for rows in routes.values() for row in rows]
    if not every:
        print("Aucun appel de l'API dans ce journal.")
        return
    s = summary(every, args.apdex)
    print(
        f"{s['appels']} appels · médiane {s['p50']} ms · p95 {s['p95']} ms · p99 {s['p99']} ms · "
        f"Apdex {s['apdex']} (T = {args.apdex:.0f} ms) · erreurs {s['erreurs %']} %"
    )
    slow = sorted(
        ((route, summary(rows, args.apdex)) for route, rows in routes.items() if len(rows) >= 5),
        key=lambda item: item[1]["p95"] or 0,
        reverse=True,
    )
    print("\nRoutes les plus lentes (p95, au moins 5 appels) :")
    for route, r in slow[: args.lentes]:
        print(f"  {r['p95']:>6} ms  {r['appels']:>6} appels  {route}")


if __name__ == "__main__":
    main()
