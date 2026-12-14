"""Version de Setlines, affichée par /api/health et dans les journaux (support, mises à jour)."""

import os
from importlib.metadata import PackageNotFoundError, version

try:
    VERSION = version("setline-api")
except PackageNotFoundError:  # code lancé sans installation du paquet
    VERSION = "0.0.0"
#: Image publiée : la version de l'étiquette (ex. 0.1.0-rc.1) l'emporte sur celle du paquet
VERSION = os.environ.get("SETLINE_RELEASE") or VERSION

#: Commit de l'image (argument BUILD du Dockerfile) ; « dev » hors image
BUILD = os.environ.get("SETLINE_BUILD") or "dev"
