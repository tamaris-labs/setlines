"""Version annoncée par /api/health hors image publiée (1.1.5).

L'essai local du README (`docker compose up --build`) construit l'API sans étiquette de release :
elle annonçait la 0.1.0 du paquet alors que le dépôt était en 1.1.4. La version du paquet est
celle du dépôt, et c'est elle que l'API annonce.
"""

import importlib
import importlib.metadata
import re
import tomllib
from pathlib import Path

from packaging.version import Version

import app.core.version as version_module

BACKEND = Path(__file__).resolve().parents[1]


def _version_du_paquet() -> str:
    paquet = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))
    return paquet["project"]["version"]


def test_api_annonce_la_version_du_depot(monkeypatch):
    monkeypatch.delenv("SETLINE_RELEASE", raising=False)
    try:
        annoncee = importlib.reload(version_module).VERSION
        # 1.1.5-rc.1 s'installe en 1.1.5rc1 (PEP 440) : même version
        assert Version(annoncee) == Version(_version_du_paquet()), "pip install --no-deps -e ."
    finally:
        monkeypatch.undo()
        importlib.reload(version_module)


def test_sans_paquet_installe_la_version_du_depot(monkeypatch):
    """Socle seul de la CI : le paquet est désinstallé, la version vient de pyproject.toml."""

    def absent(_nom):
        raise importlib.metadata.PackageNotFoundError(_nom)

    monkeypatch.delenv("SETLINE_RELEASE", raising=False)
    monkeypatch.setattr(importlib.metadata, "version", absent)
    try:
        assert importlib.reload(version_module).VERSION == _version_du_paquet()
    finally:
        monkeypatch.undo()
        importlib.reload(version_module)


def test_image_publiee_garde_son_etiquette(monkeypatch):
    monkeypatch.setenv("SETLINE_RELEASE", "9.9.9")
    try:
        assert importlib.reload(version_module).VERSION == "9.9.9"
    finally:
        monkeypatch.undo()
        importlib.reload(version_module)


def test_paquet_a_la_version_du_site():
    """Le site porte la version de référence : le paquet suit (absent du dépôt public)."""
    site = BACKEND.parent / "site" / "construire.py"
    if not site.exists():
        return
    ref = re.search(r'^VERSION = "(.*)"', site.read_text(encoding="utf-8"), re.M)
    assert ref and _version_du_paquet() == ref.group(1)
