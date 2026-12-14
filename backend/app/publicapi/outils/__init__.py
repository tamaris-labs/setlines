"""Outils du serveur MCP (0.3.4, `docs/etudes/mcp-usages.md`), rangés par thème :

- `lecture` : whoami, my_day, portfolio ;
- `projet` : project, governance ;
- `equipes` : capacity, requests, search, security, search_help ;
- `echanges` : exchanges, read_document (seulement sous « Outils de l'entreprise ») ;
- écriture : propose_changes, submit_request, de la version Pro (`app/pro/mcp_write.py`), inscrits
  au registre d'extensions ; sans elle ou sans licence, ils disparaissent de la liste.
"""

from __future__ import annotations

from app.core.auth import Context, write_refusal
from app.core.extensions import REGISTRY
from app.publicapi.outils import echanges, equipes, lecture, projet
from app.publicapi.outils.base import Tool

TOOLS: list[Tool] = [
    *lecture.TOOLS,
    *projet.TOOLS,
    *equipes.TOOLS,
    *echanges.TOOLS,
]


class _ByName(dict):
    """Outils par nom, ceux de la Pro compris s'ils sont inscrits (lus à chaque appel)."""

    def get(self, name, default=None):
        return next((t for t in all_tools() if t.name == name), default)


def all_tools() -> list[Tool]:
    return [*TOOLS, *REGISTRY.mcp_tools]


BY_NAME = _ByName()

#: Refus d'un outil de contenu libre hors de la politique « Outils de l'entreprise »
INTERNAL_ONLY = (
    "Échanges et documents lisibles par un assistant seulement si l'organisation a choisi "
    "« Outils de l'entreprise »"
)


def tools_for(ctx: Context) -> list[Tool]:
    """Écriture : jeton qui peut écrire (portée « write », organisation qui ne s'est pas limitée à
    la lecture, jamais un outil interne sans OAuth : `write_refusal`, 0.4.0). Échanges et
    documents : politique « internal »."""
    writes = ctx.token is not None and write_refusal(ctx.tenant, ctx.token) is None
    internal = ctx.tenant.api_policy == "internal"
    return [t for t in all_tools() if (writes or not t.write) and (internal or not t.internal)]
