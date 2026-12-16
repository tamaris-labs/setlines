"""1.1.7 : bornes des incréments au fuseau de l'organisation, sur PostgreSQL (B20).

Demande une base PostgreSQL (SETLINE_TEST_PG_URL) : la CI le joue dans l'étape PostgreSQL, avec
le login de l'API (`ci-postgresql.yml`, `scripts/tests-locaux.sh migration`). Une story terminée
le 1er juillet 2026 à 0 h 30 à Paris (30 juin, 22 h 30 UTC) tombe dans l'incrément de juillet, quel
que soit le fuseau de la session PostgreSQL (UTC sur un serveur, Europe/Paris sur un autre) :
la colonne est un `timestamptz`, comme `story.done_at`, et la requête est celle de
`agile/scale.py` et `pro/capacity_split.py` (`done_at >= low`, `done_at < high`).
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Column, DateTime, Integer, MetaData, Table, func, select, text

from app.core.auth import day_bounds

URL = os.environ.get("SETLINE_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not URL, reason="SETLINE_TEST_PG_URL non défini")

JUNE = (date(2026, 6, 1), date(2026, 6, 30))
JULY = (date(2026, 7, 1), date(2026, 7, 31))
DECEMBER = (date(2026, 12, 1), date(2026, 12, 31))
JANUARY = (date(2027, 1, 1), date(2027, 1, 31))

meta = MetaData()
# Table temporaire de même type que story.done_at (DateTime(timezone=True) : timestamptz)
done = Table(
    "fuseau_b20",
    meta,
    Column("id", Integer, primary_key=True),
    Column("done_at", DateTime(timezone=True)),
    prefixes=["TEMPORARY"],
)


@pytest.fixture(scope="module")
def engine():
    from app.core.db import make_engine

    engine = make_engine(URL)
    yield engine
    engine.dispose()


def count(conn, period: tuple[date, date]) -> int:
    low, high = day_bounds(*period, "Europe/Paris")
    query = select(func.count()).where(done.c.done_at >= low, done.c.done_at < high)
    return conn.execute(query).scalar_one()


@pytest.mark.parametrize("session_zone", ["UTC", "Europe/Paris"])
@pytest.mark.parametrize(
    "moment, before, after, expected",
    [
        # Été : 1er juillet 0 h 30 à Paris → juillet ; 30 juin 23 h 30 → juin
        (datetime(2026, 6, 30, 22, 30, tzinfo=UTC), JUNE, JULY, (0, 1)),
        (datetime(2026, 6, 30, 21, 30, tzinfo=UTC), JUNE, JULY, (1, 0)),
        # Hiver : 1er janvier 0 h 30 à Paris → janvier ; 31 décembre 23 h 30 → décembre
        (datetime(2026, 12, 31, 23, 30, tzinfo=UTC), DECEMBER, JANUARY, (0, 1)),
        (datetime(2026, 12, 31, 22, 30, tzinfo=UTC), DECEMBER, JANUARY, (1, 0)),
    ],
)
def test_story_done_around_local_midnight_on_postgresql(
    engine, session_zone, moment, before, after, expected
):
    with engine.connect() as conn:
        conn.execute(text(f"SET TIME ZONE '{session_zone}'"))
        meta.create_all(conn)
        conn.execute(done.insert().values(id=1, done_at=moment))
        assert (count(conn, before), count(conn, after)) == expected
        conn.rollback()
