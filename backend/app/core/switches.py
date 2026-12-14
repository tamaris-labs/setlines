"""État d'un module, lu côté serveur (0.5.3) : un module coupé ne répond plus, au lieu d'être
seulement retiré des menus. Sans dépendre de `organisation` (les réglages vivent dans
`organisation/modules.py`, qui lit ces mêmes règles).

- `scoring` : coupé quand l'organisation l'a masqué (taille Équipe ou Structure, ou réglage) ;
- `compliance` : coupé quand elle l'a masqué, ou en taille Équipe tant qu'elle ne l'a pas montré
  (une organisation déjà en taille Équipe ne voit rien de nouveau).
"""

from __future__ import annotations

from fastapi import HTTPException, status

#: Modules montrés par défaut sauf en taille Équipe, où l'administration les montre
OFF_IN_TEAM = frozenset({"compliance"})

REFUSALS = {
    "scoring": "La notation est coupée dans cette organisation",
    "compliance": "La conformité est coupée dans cette organisation",
}


def team_default_off(tenant) -> set[str]:
    """Modules coupés d'office en taille Équipe, faute d'avoir été montrés."""
    if getattr(tenant, "size", None) != "equipe":
        return set()
    return set(OFF_IN_TEAM - set(getattr(tenant, "shown_modules", None) or []))


def module_off(tenant, module: str) -> bool:
    if tenant is None:
        return False
    if module in (tenant.hidden_modules or []):
        return True
    return module in team_default_off(tenant)


def require_module(tenant, module: str) -> None:
    """Refus (403) d'une écriture d'un module coupé."""
    if module_off(tenant, module):
        raise HTTPException(status.HTTP_403_FORBIDDEN, REFUSALS[module])
