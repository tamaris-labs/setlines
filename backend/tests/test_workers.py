"""Nombre de processus de l'API selon la machine (0.1.15)."""

import subprocess
import sys

from app.core.config import Settings
from app.core.workers import choose, cores, memory_mb, plan


def test_one_per_core_within_the_database_connections():
    assert choose(cores=2, memory_mb=4000, pool=16) == 2
    assert choose(cores=4, memory_mb=8000, pool=16) == 4
    # 100 connexions : pas plus de quatre processus de 16 + 4 connexions
    assert choose(cores=16, memory_mb=64000, pool=16) == 4
    assert choose(cores=16, memory_mb=64000, pool=6) == 8


def test_small_memory_keeps_one_process():
    assert choose(cores=8, memory_mb=600, pool=16) == 1
    assert choose(cores=8, memory_mb=1500, pool=16) == 3


def test_reads_the_container_limits(tmp_path):
    (tmp_path / "cpu.max").write_text("200000 100000\n")
    (tmp_path / "memory.max").write_text(str(3 * 2**30))
    assert cores(tmp_path) == min(2, cores(tmp_path / "absent"))
    assert memory_mb(tmp_path) == 3072


def test_without_limits_reads_the_machine(tmp_path):
    (tmp_path / "cpu.max").write_text("max 100000\n")
    (tmp_path / "memory.max").write_text("max\n")
    info = tmp_path / "meminfo"
    info.write_text("MemTotal: 8000000 kB\nMemAvailable: 6144000 kB\n")
    assert cores(tmp_path) >= 1
    assert memory_mb(tmp_path, info) == 6000


def test_auto_follows_the_cores_beyond_four():
    """Audit 1.0.5 : sans réservoir fixé, les cœurs et la mémoire décident, plus les connexions."""
    assert plan(cores=2, memory_mb=4000) == (2, 16, "cœurs")
    assert plan(cores=4, memory_mb=8000) == (4, 16, "cœurs")
    assert plan(cores=6, memory_mb=12000) == (6, 10, "cœurs")
    assert plan(cores=8, memory_mb=16000) == (8, 6, "cœurs")
    assert plan(cores=16, memory_mb=64000) == (8, 6, "plafond")
    # La mémoire limite : 2 Go disponibles, la moitié pour l'API, font 4 processus sur 6 cœurs
    assert plan(cores=6, memory_mb=2000) == (4, 16, "mémoire")


def test_never_more_connections_than_postgresql_accepts():
    for c in range(1, 17):
        for workers in (None, c):
            n, per, _ = plan(cores=c, memory_mb=64000, workers=workers and min(workers, 8))
            assert n * (per + 4) <= 85, (c, n, per)


def test_a_fixed_pool_still_bounds_the_processes():
    assert plan(cores=16, memory_mb=64000, pool=16) == (4, 16, "connexions de la base")
    assert plan(cores=16, memory_mb=64000, pool=6) == (8, 6, "plafond")
    # Nombre de processus réglé : le réservoir se partage quand même
    assert plan(cores=2, memory_mb=4000, workers=6) == (6, 10, "réglé (SETLINE_WORKERS)")


def test_auto_pool_is_read_as_the_default(monkeypatch):
    monkeypatch.setenv("SETLINE_DB_POOL_SIZE", "auto")
    assert Settings().db_pool_size == 16
    monkeypatch.setenv("SETLINE_DB_POOL_SIZE", "10")
    assert Settings().db_pool_size == 10


def test_main_writes_processes_and_pool_for_demarrer():
    env = {"SETLINE_WORKERS": "6", "SETLINE_DB_POOL_SIZE": "auto", "PATH": ""}
    command = [sys.executable, "-m", "app.core.workers"]
    done = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["6", "10"]
    assert "6, 10 requêtes à la fois" in done.stderr
