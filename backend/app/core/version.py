"""Version de Setlines, affichée par /api/health et dans les journaux (support, mises à jour)."""

import os
import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

try:
    VERSION = version("setline-api")
except PackageNotFoundError:  # paquet non installé : son pyproject.toml (1.1.5)
    try:
        _paquet = Path(__file__).resolve().parents[2] / "pyproject.toml"
        VERSION = tomllib.loads(_paquet.read_text(encoding="utf-8"))["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        VERSION = "0.0.0"
#: Image publiée : la version de l'étiquette (ex. 0.1.0-rc.1) l'emporte sur celle du paquet
VERSION = os.environ.get("SETLINE_RELEASE") or VERSION

#: Commit de l'image (argument BUILD du Dockerfile) ; « dev » hors image
BUILD = os.environ.get("SETLINE_BUILD") or "dev"
