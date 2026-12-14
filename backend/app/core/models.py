"""Modèles du domaine « core » (A3.4), sortis de `app/models.py`."""

import threading
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import (
    Date,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _tenant() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)


_clock = threading.Lock()


_last_moment = datetime.min.replace(tzinfo=UTC)


def _now() -> datetime:
    """Horodatage strictement croissant dans le processus. Une horloge grossière (machine
    virtuelle, WSL) rend parfois deux fois la même valeur : le journal, les fils d'échange et
    les déclarations de météo, triés par date, sortaient alors dans un ordre au hasard (tests
    instables du 12 novembre). Une microseconde de plus suffit à les départager."""
    global _last_moment
    with _clock:
        moment = datetime.now(UTC)
        if moment <= _last_moment:
            moment = _last_moment + timedelta(microseconds=1)
        _last_moment = moment
        return moment


class ErrorTally(Base):
    """Compteurs des réponses en erreur, par jour, statut et code stable (0.8.1, Solidité serveur,
    lot 4d). Table d'instance : ni organisation, ni personne, ni adresse, seulement des nombres ;
    lue par l'agent de la machine (portée « observer »). Chaque processus compte en mémoire et
    verse ses nombres ici (`app/core/observability.py`) ; 30 jours gardés."""

    __tablename__ = "error_tally"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    status: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(80), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class TenantCounter(Base):
    """Dernier numéro donné, par organisation et par type d'objet (0.8.4, codes lisibles P-12,
    T-12…). Une ligne par (organisation, type) ; `last` ne redescend jamais : un numéro n'est pas
    réutilisé, même après suppression. Écrit seulement par `app/core/codes.py`, dans la
    transaction de création ; supprimé avec l'organisation (clé étrangère en cascade). Aucune
    donnée personnelle : hors des exports (`privacy.SKIPPED`)."""

    __tablename__ = "tenant_counter"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    last: Mapped[int] = mapped_column(Integer, default=0)
