"""Secrets enregistrés : un secret illisible est traité comme absent, journalisé une fois (#280) ;
rotation de la clé à recouvrement et rechiffrement de toutes les colonnes `…_enc` (0.6.1)."""

from __future__ import annotations

import enum
import logging
import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    Integer,
    Numeric,
    Uuid,
    create_engine,
    insert,
    select,
)
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import Settings
from app.core.db import Base


def test_secret_illisible_journalise_une_fois_sans_sa_valeur(caplog):
    chiffre = crypto.encrypt(Settings(secret_key="clé-d-origine"), "sk-valeur-secrete")
    autre = Settings(secret_key="autre-clé")
    with caplog.at_level(logging.WARNING, logger="setline.crypto"):
        assert crypto.decrypt(autre, chiffre) is None
        assert crypto.decrypt(autre, chiffre) is None
    messages = [r.getMessage() for r in caplog.records if r.name == "setline.crypto"]
    assert len(messages) == 1
    assert "illisible" in messages[0] and "clé différente" in messages[0]
    # Repère compté par l'agent de la console (deploy/agent/setline-agent.py)
    assert messages[0].startswith(crypto.UNREADABLE)
    assert "sk-valeur-secrete" not in messages[0] and chiffre not in messages[0]


def test_secret_lisible_sans_message(caplog):
    reglages = Settings(secret_key="clé")
    with caplog.at_level(logging.WARNING, logger="setline.crypto"):
        assert crypto.decrypt(reglages, crypto.encrypt(reglages, "valeur")) == "valeur"
        assert crypto.decrypt(reglages, None) is None
    assert not [r for r in caplog.records if r.name == "setline.crypto"]


# --- Rotation de la clé (0.6.1, #280, #299) ---

ANCIENNE = "ancienne-cle-de-chiffrement-0123456789abcdef"
NOUVELLE = "nouvelle-cle-de-chiffrement-0123456789abcdef"


def test_rotation_l_ancienne_cle_dechiffre_la_nouvelle_chiffre():
    chiffre = crypto.encrypt(Settings(secret_key=ANCIENNE), "secret-sso")
    pendant = Settings(secret_key=NOUVELLE, secret_key_old=ANCIENNE)
    assert crypto.decrypt(pendant, chiffre) == "secret-sso"
    neuf = crypto.encrypt(pendant, "autre")
    assert crypto.current_only(pendant, neuf) and not crypto.current_only(pendant, chiffre)
    assert crypto.decrypt(Settings(secret_key=NOUVELLE), neuf) == "autre"
    assert "ancienne" not in repr(pendant)


def _value(column, n: int):
    """Valeur factice d'une colonne obligatoire, selon son type."""
    kind = column.type
    if isinstance(kind, Uuid):
        return uuid.uuid4()
    if isinstance(kind, Enum):
        if isinstance(kind.enum_class, type) and issubclass(kind.enum_class, enum.Enum):
            return next(iter(kind.enum_class))
        return kind.enums[0]
    if isinstance(kind, Boolean):
        return False
    if isinstance(kind, DateTime):
        return datetime.now(UTC)
    if isinstance(kind, Date):
        return date.today()
    if isinstance(kind, Integer | Float | Numeric):
        return n
    if isinstance(kind, JSON):
        return []
    return f"v{n}"


def test_aucune_colonne_enc_ne_reste_sous_l_ancienne_cle():
    """Une ligne dans chaque table à colonne `…_enc` (socle et Pro), chiffrée sous l'ancienne clé ;
    après le rechiffrement, la nouvelle clé seule lit tout. Une colonne `…_enc` ajoutée plus tard
    est prise d'office : le test échoue si le rechiffrement la laisse sous l'ancienne clé."""
    tables = crypto.encrypted_columns()
    names = {t.name for t, _ in tables}
    assert {"ai_settings", "sso_provider", "channel_hook", "app_user"} <= names
    engine = create_engine("sqlite://")  # sans clés étrangères : une ligne isolée par table
    Base.metadata.create_all(engine)
    old = Settings(secret_key=ANCIENNE)
    with Session(engine) as session:
        for n, (table, columns) in enumerate(tables):
            row = {}
            for column in table.columns:
                if column.name in columns:
                    row[column.name] = crypto.encrypt(old, f"secret-{table.name}-{column.name}")
                elif column.primary_key or (
                    not column.nullable and column.default is None and column.server_default is None
                ):
                    row[column.name] = _value(column, n)
            session.execute(insert(table).values(**row))
        rotation = Settings(secret_key=NOUVELLE, secret_key_old=ANCIENNE)
        avant = crypto.reencrypt(session, rotation, write=False)
        assert sum(c["rewritten"] for c in avant.values()) == sum(len(c) for _, c in tables)
        crypto.reencrypt(session, rotation)
        apres = crypto.reencrypt(session, rotation, write=False)
        assert all(c["rewritten"] == 0 and c["unreadable"] == 0 for c in apres.values())
        nouvelle = Settings(secret_key=NOUVELLE)
        for table, columns in tables:
            for name in columns:
                value = session.scalar(select(table.c[name]))
                assert crypto.current_only(nouvelle, value), f"{table.name}.{name}"
                assert crypto.decrypt(nouvelle, value) == f"secret-{table.name}-{name}"


def test_secret_illisible_compte_et_laisse_tel_quel():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    table = next(t for t, cols in crypto.encrypted_columns() if t.name == "ai_settings")
    with Session(engine) as session:
        row = {
            c.name: _value(c, 1)
            for c in table.columns
            if c.primary_key or (not c.nullable and c.default is None and c.server_default is None)
        }
        row["api_key_enc"] = crypto.encrypt(Settings(secret_key="une-troisieme-cle"), "x")
        session.execute(insert(table).values(**row))
        report = crypto.reencrypt(session, Settings(secret_key=NOUVELLE, secret_key_old=ANCIENNE))
        assert report["ai_settings"]["unreadable"] == 1
        assert session.scalar(select(table.c.api_key_enc)) == row["api_key_enc"]
    with pytest.raises(crypto.SecretMissing):
        crypto.encrypt(Settings(), "x")
