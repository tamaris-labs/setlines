"""Départ d'une personne et stockage de l'entreprise (1.0.2, relecture sécurité de l'étude).

Ses jetons chez la source (Nextcloud, Microsoft 365) sont supprimés par chaque chemin qui lui
retire l'accès. Toute désactivation ou suppression d'un membre (fiche de la personne, accès
accompagné retiré, import en masse, chemins à venir) passe par l'écouteur `_departures`, au
moment d'écrire en base : aucun chemin ne peut l'oublier. S'y ajoutent les appels explicites de
l'effacement, des sessions fermées par l'administration et de la connexion unique qui ne
reconnaît plus le compte. Nextcloud et Microsoft 365 n'offrent pas de révocation d'un jeton
délégué par l'application seule : supprimer le jeton chiffré suffit à ce que Setlines ne puisse
plus rien faire en son nom.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, event
from sqlalchemy.orm import Session, attributes

from app.models import DocumentAccount, DocumentState, Membership


def disconnect_all(session: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> int:
    """Supprime les comptes de la personne chez la source de cette organisation, et ses
    connexions en cours. Renvoie le nombre de comptes supprimés."""
    session.execute(
        delete(DocumentState).where(
            DocumentState.tenant_id == tenant_id, DocumentState.user_id == user_id
        )
    )
    result = session.execute(
        delete(DocumentAccount).where(
            DocumentAccount.tenant_id == tenant_id, DocumentAccount.user_id == user_id
        )
    )
    return getattr(result, "rowcount", 0) or 0


@event.listens_for(Session, "before_flush")
def _departures(session: Session, _context, _instances) -> None:
    """Membre désactivé ou retiré : ses jetons partent dans la même écriture."""
    gone = [m for m in session.deleted if isinstance(m, Membership)]
    for m in session.dirty:
        if isinstance(m, Membership) and m.active is False:
            if attributes.get_history(m, "active").deleted:
                gone.append(m)
    for m in gone:
        disconnect_all(session, m.tenant_id, m.user_id)
