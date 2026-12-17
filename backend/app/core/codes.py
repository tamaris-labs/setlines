"""Codes lisibles des objets (0.8.4, `docs/plan-0.8.4.md`) : P-12, T-12, S-12, R-12, DC-12, A-12,
E-12, F-12 et D-12, numérotés par organisation et par type.

- Le numéro (`number`) est en base ; le code se calcule à la lecture (`format_code`), avec des
  préfixes identiques dans toutes les langues : un code est un identifiant, pas un libellé.
- Le numéro est donné **une fois, à l'écriture en base**, par l'écouteur `_number_new_object` :
  aucun chemin de création ne peut l'oublier (écran, import, modèle, démo, tests). Il réserve un
  bloc par type et par organisation dans `tenant_counter`, par une seule requête
  `INSERT … ON CONFLICT DO UPDATE … RETURNING`, dans la transaction de création : deux créations
  simultanées ne reçoivent jamais le même numéro (le verrou de ligne les fait passer l'une après
  l'autre), et un retour arrière annule aussi la réservation. Les insertions suivent l'ordre des
  dépendances entre tables, le même pour toutes les écritures : pas d'interblocage entre types.
- Un numéro donné à la main (démo, restauration) est gardé, et le compteur monte jusqu'à lui.
- Les types s'enregistrent par l'attribut de classe `__code_kind__` (aucun import des domaines
  ici, `scripts/structure.py imports`). Risques de projet et transverses partagent `risk`
  (« A », 06/12) ; phases, tâches et jalons partagent `task`.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from sqlalchemy import Connection, event, inspect
from sqlalchemy.orm import object_session

from app.core.models import TenantCounter

if TYPE_CHECKING:
    from sqlalchemy import Table

#: Préfixe de chaque type ; « D » reste celui des demandes (numéro existant depuis la 0.1)
PREFIXES: dict[str, str] = {
    "project": "P",
    "task": "T",
    "story": "S",
    "risk": "R",
    "decision": "DC",
    "action": "A",
    "epic": "E",
    "feature": "F",
    "request": "D",
    # Tous les objets cités (1.2.1, propriétaire, 17/12 : « Oui retiens cette liste », puis « DA »)
    "portfolio": "PF",
    "benefit": "B",
    "committee": "CO",
    "meeting": "SE",
    "arbitration": "DA",
    "sprint": "SP",
    "increment": "PI",
    "contract": "M",
    "purchase_order": "BC",
    "invoice": "FA",
}
KINDS: dict[str, str] = {prefix: kind for kind, prefix in PREFIXES.items()}
#: Table → type de compteur : risques de projet et transverses partagent une suite (« A », 06/12)
TABLE_KINDS: dict[str, str] = {
    "project": "project",
    "task": "task",
    # Tâches de story et sous-tâches : suite des tâches (1.2.1)
    "work_item": "task",
    "story": "story",
    "risk": "risk",
    "cross_risk": "risk",
    "decision": "decision",
    "action": "action",
    "epic": "epic",
    "feature": "feature",
    "request": "request",
    "portfolio": "portfolio",
    "benefit": "benefit",
    "committee": "committee",
    "meeting": "meeting",
    "arbitration_request": "arbitration",
    "sprint": "sprint",
    "program_increment": "increment",
    "contract": "contract",
    "purchase_order": "purchase_order",
    "invoice": "invoice",
}
#: Colonne du numéro quand ce n'est pas `number` (déjà pris par le numéro du fournisseur, 1.2.1)
TABLE_ATTRS: dict[str, str] = {"purchase_order": "code_number", "invoice": "code_number"}
#: « dc-12 », « P12 », « t - 4 » : casse et espaces ignorés ; préfixes de deux lettres d'abord
#: (DC avant D, PF et PI avant P, BC avant B…)
_CODE = re.compile(
    r"^\s*(" + "|".join(sorted(KINDS, key=len, reverse=True)) + r")\s*-?\s*(\d{1,9})\s*$",
    re.IGNORECASE,
)


def format_code(kind: str, number: int | None) -> str | None:
    """« P-12 » ; rien tant que l'objet n'a pas de numéro (pas encore écrit en base)."""
    if number is None:
        return None
    return f"{PREFIXES[kind]}-{number}"


def with_code(code: str | None, name: str) -> str:
    """« T-45 Recette » : le code devant le nom, partout où un objet est cité en texte (1.2.0,
    exports, comités, courriels) ; le nom seul tant que l'objet n'a pas de code."""
    return f"{code} {name}" if code else name


def parse_code(text: str) -> tuple[str, int] | None:
    """(type, numéro) si `text` a la forme d'un code, sinon rien."""
    m = _CODE.match(text or "")
    if m is None:
        return None
    number = int(m.group(2))
    if number <= 0:
        return None
    return KINDS[m.group(1).upper()], number


class Coded:
    """Mélange des modèles numérotés : `__code_kind__` et la propriété `code`. La colonne
    `number` et la contrainte `UNIQUE (tenant_id, number)` sont déclarées dans chaque modèle.
    `__code_attr__` : nom de la colonne du numéro quand `number` est déjà pris (bon de commande
    et facture, dont `number` est le numéro du fournisseur, 1.2.1)."""

    __code_kind__: str
    __code_attr__: str = "number"

    @property
    def code(self) -> str | None:
        return format_code(self.__code_kind__, getattr(self, self.__code_attr__, None))


def _reserve(connection: Connection, tenant_id, kind: str, count: int, floor: int) -> int:
    """Réserve `count` numéros ; rend le dernier. `floor` : plus grand numéro donné à la main
    dans cette écriture (le compteur ne redescend jamais sous lui)."""
    from sqlalchemy import case
    from sqlalchemy.dialects import postgresql, sqlite

    insert = postgresql.insert if connection.dialect.name == "postgresql" else sqlite.insert
    table = cast("Table", TenantCounter.__table__)
    values = insert(table).values(tenant_id=tenant_id, kind=kind, last=floor + count)
    current = case((table.c.last > floor, table.c.last), else_=floor)
    stmt = values.on_conflict_do_update(
        index_elements=[table.c.tenant_id, table.c.kind],
        set_={"last": current + count},
    ).returning(table.c.last)
    return int(connection.execute(stmt).scalar_one())


def next_number(connection: Connection, tenant_id, table: str) -> int:
    """Un numéro neuf, hors de l'ORM : ligne figée de la corbeille sans numéro (restaurée
    telle quelle par une insertion directe, sans l'écouteur ci-dessous)."""
    return _reserve(connection, tenant_id, TABLE_KINDS[table], 1, 0)


def _transaction(connection: Connection) -> tuple[object, object]:
    """Transaction et point de sauvegarde en cours : identité de la réservation d'un bloc."""
    return (connection.get_transaction(), connection.get_nested_transaction())


@event.listens_for(Coded, "before_insert", propagate=True)
def _number_new_object(_mapper, connection, obj) -> None:
    """Juste avant l'insertion de la ligne, donc après celle de son organisation (une organisation
    créée avec ses premiers objets dans la même écriture : plateforme, démo). Le premier objet
    neuf d'un (organisation, type) réserve le bloc de tous ses semblables de l'écriture : un
    import de 500 tâches fait une seule requête ; les suivants ont déjà leur numéro."""
    kind = type(obj).__code_kind__
    # Numéro réservé avec le premier de ses semblables, dans cette transaction même : après un
    # retour arrière (transaction ou point de sauvegarde), la réservation est perdue et le numéro
    # repasse par le compteur, comme un numéro donné à la main
    if obj.__dict__.pop("_code_reserved", None) == _transaction(connection):
        return
    attr = type(obj).__code_attr__
    if getattr(obj, attr) is not None:
        _reserve(connection, obj.tenant_id, kind, 0, getattr(obj, attr))
        return
    session = object_session(obj)
    siblings = [
        o
        for o in (session.new if session is not None else ())
        if getattr(type(o), "__code_kind__", None) == kind
        and o.tenant_id == obj.tenant_id
        and getattr(o, attr) is None
    ]
    if obj not in siblings:
        siblings.append(obj)
    siblings.sort(key=lambda o: inspect(o).insert_order or 0)
    last = _reserve(connection, obj.tenant_id, kind, len(siblings), 0)
    for offset, other in enumerate(siblings):
        setattr(other, attr, last - len(siblings) + 1 + offset)
        if other is not obj:
            other.__dict__["_code_reserved"] = _transaction(connection)
