"""Nombre de processus de l'API selon la machine (0.1.15, etudes/performances.md).

`SETLINE_WORKERS=auto` (défaut) : un processus par cœur laissé à l'API, borné par la mémoire et par
les connexions qu'accepte PostgreSQL. Un nombre écrit dans .env reste prioritaire.

    python -m app.core.workers      écrit le nombre retenu (lu par demarrer.sh)
"""

import math
import os
import sys
from pathlib import Path

#: Mémoire prévue par processus (mesure : 170 Mo sous charge), avec marge
MB_PER_WORKER = 250
#: Connexions de PostgreSQL (100 par défaut), moins celles de la veille, des réponses par
#: courriel, de la sauvegarde et de l'administration
CONNECTIONS = 100 - 15
#: Au-delà, le gain se mesure d'abord (étude : base à 80 % d'un cœur avec 4 processus)
MAX_WORKERS = 8
#: Requêtes à la fois par processus quand rien ne le fixe (db.Admission, réservoir de la base)
DEFAULT_POOL = 16


def cores(root: Path = Path("/sys/fs/cgroup")) -> int:
    """Cœurs laissés au conteneur : quota de Docker (`cpus:`), sinon ceux visibles."""
    visible = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    try:
        quota, period = (root / "cpu.max").read_text().split()
        if quota != "max":
            return max(1, min(visible or 1, math.floor(int(quota) / int(period))))
    except (OSError, ValueError):
        pass
    return max(1, visible or 1)


def memory_mb(root: Path = Path("/sys/fs/cgroup"), meminfo: Path = Path("/proc/meminfo")) -> int:
    """Mémoire disponible : limite du conteneur s'il y en a une, sinon celle de la machine."""
    try:
        limit = (root / "memory.max").read_text().strip()
        if limit != "max":
            return int(limit) // 2**20
    except (OSError, ValueError):
        pass
    try:
        for line in meminfo.read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return MB_PER_WORKER


def choose(cores: int, memory_mb: int, pool: int) -> int:
    """Un par cœur, sans dépasser la moitié de la mémoire ni les connexions de la base."""
    by_memory = (memory_mb // 2) // MB_PER_WORKER
    by_connections = CONNECTIONS // (pool + 4)
    return max(1, min(cores, by_memory, by_connections, MAX_WORKERS))


def plan(
    cores: int, memory_mb: int, pool: int | None = None, workers: int | None = None
) -> tuple[int, int, str]:
    """Processus, requêtes à la fois par processus, et ce qui a borné le nombre de processus.

    Audit 1.0.5 : avec un réservoir fixe de 16 (+ 4), les 100 connexions de PostgreSQL bornaient
    l'API à 4 processus quels que soient les cœurs. Sans réservoir fixé (`auto`), le nombre de
    processus suit les cœurs et la mémoire, et c'est le réservoir de chacun qui se partage les
    connexions (16 jusqu'à 4 processus, 10 à 6, 6 à 8) : un processus n'a qu'un cœur, quelques
    requêtes à la fois l'occupent déjà. `max_connections` de PostgreSQL reste à 100 : chaque
    connexion coûte de la mémoire à la base, et le réglage vaut chez tous les clients sans toucher
    à leur base. Un réservoir fixé dans .env l'emporte, et borne alors les processus comme avant."""
    by_memory = (memory_mb // 2) // MB_PER_WORKER
    if workers:
        n, reason = workers, "réglé (SETLINE_WORKERS)"
    else:
        limits = [(cores, "cœurs"), (by_memory, "mémoire"), (MAX_WORKERS, "plafond")]
        if pool:
            limits.append((CONNECTIONS // (pool + 4), "connexions de la base"))
        n, reason = min(limits, key=lambda x: x[0])
        n = max(1, n)
    per = pool or max(1, min(DEFAULT_POOL, CONNECTIONS // n - 4))
    return n, per, reason


def main() -> None:
    wanted = os.environ.get("SETLINE_WORKERS", "auto").strip().lower()
    fixed = os.environ.get("SETLINE_DB_POOL_SIZE", "auto").strip().lower()
    workers = None if wanted in ("", "auto") else int(wanted)
    pool = None if fixed in ("", "auto") else int(fixed)
    c, m = cores(), memory_mb()
    n, per, reason = plan(c, m, pool, workers)
    line = f"Processus de l'API : {n}, {per} requêtes à la fois chacun ({c} cœur(s), {m} Mo"
    if reason == "mémoire" and n < c:
        line += f" ; limité par la mémoire, {MB_PER_WORKER} Mo par processus, moitié au reste"
    elif reason == "connexions de la base" and n < c:
        line += f" ; limité par la base, SETLINE_DB_POOL_SIZE={pool} fixé dans .env"
    elif reason == "plafond" and n < c:
        line += f" ; plafond de {MAX_WORKERS}"
    elif workers:
        line += " ; nombre réglé dans .env"
    print(line + ")", file=sys.stderr)
    # Lu par demarrer.sh : processus, puis réservoir de chacun
    print(n, per)


if __name__ == "__main__":
    main()
