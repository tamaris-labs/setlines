"""Admission des requêtes (0.1.15) : au plus N à la fois par processus, les autres attendent."""

import anyio

from app.core.db import Admission


def _run(limit: int, requests: int, path: str = "/api/projects") -> int:
    """Lance `requests` requêtes à la fois ; rend le plus grand nombre vues ensemble."""
    seen = {"now": 0, "max": 0}

    async def inner(scope, receive, send):
        seen["now"] += 1
        seen["max"] = max(seen["max"], seen["now"])
        await anyio.sleep(0.01)
        seen["now"] -= 1

    async def main():
        app = Admission(inner, limit)
        async with anyio.create_task_group() as group:
            for _ in range(requests):
                group.start_soon(app, {"type": "http", "path": path}, None, None)

    anyio.run(main)
    return seen["max"]


def test_no_more_than_the_limit_at_once():
    assert _run(limit=4, requests=30) == 4


def test_health_is_never_queued():
    assert _run(limit=2, requests=10, path="/api/health") == 10


def test_the_pool_follows_the_limit():
    from app.core.config import get_settings
    from app.core.db import make_engine

    engine = make_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")
    assert engine.pool.size() == get_settings().db_pool_size


def _mixed(slow_requests: int, fast_requests: int) -> tuple[int, int]:
    """Traitements longs et écrans ordinaires mêlés : le plus grand nombre de chacun à la fois."""
    seen = {"slow": 0, "fast": 0, "max_slow": 0, "max_fast": 0}

    async def inner(scope, receive, send):
        k = "slow" if scope["path"].startswith("/api/ai/") else "fast"
        seen[k] += 1
        seen["max_" + k] = max(seen["max_" + k], seen[k])
        await anyio.sleep(0.05 if k == "slow" else 0.01)
        seen[k] -= 1

    async def main():
        app = Admission(inner, 4)
        async with anyio.create_task_group() as group:
            for _ in range(slow_requests):
                group.start_soon(
                    app, {"type": "http", "method": "POST", "path": "/api/ai/ask"}, None, None
                )
            for _ in range(fast_requests):
                group.start_soon(
                    app, {"type": "http", "method": "GET", "path": "/api/projects"}, None, None
                )

    anyio.run(main)
    return seen["max_slow"], seen["max_fast"]


def test_long_work_waits_in_its_own_line():
    # Vingt questions à l'assistant à la fois n'occupent jamais les places des écrans ordinaires
    assert _mixed(slow_requests=20, fast_requests=20) == (Admission.LONG, 4)


def test_what_counts_as_long():
    from app.core.db import slow

    upload = [(b"content-type", b"multipart/form-data; boundary=x")]
    assert slow({"method": "POST", "path": "/api/ai/ask"})
    assert slow({"method": "POST", "path": "/api/projects/1/files", "headers": upload})
    assert not slow(
        {
            "method": "POST",
            "path": "/api/projects/1/plan",
            "headers": [(b"content-type", b"application/json")],
        }
    )
    assert not slow({"method": "GET", "path": "/api/ai/settings"})
