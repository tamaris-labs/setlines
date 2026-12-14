"""Référentiels des experts (rc.14) : trouver les passages utiles, jamais tout envoyer.

Deux sources, cherchées de la même façon :
- **le référentiel de l'éditeur**, livré avec l'application dans
  ``app/ai/referentiels/<expert>/`` : des fiches courtes en Markdown et un ``sources.md``. Il
  n'est ni affiché dans l'interface, ni modifiable par l'organisation ;
- **les documents de l'organisation** (table ``expert_document``), cherchés en plein texte par
  PostgreSQL (index GIN en français) puis découpés en passages.

Un référentiel apporte du savoir, jamais de droits : il ne contient aucune donnée de Setlines.
Pas de recherche sémantique : elle demanderait un modèle de plus sur le serveur (cadrage, § 2).
Les fonctions de découpage et de classement sont pures et testées sans base.
"""

from __future__ import annotations

import math
import re
import unicodedata
import uuid
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import ExpertDocument

ROOT = Path(__file__).parent / "referentiels"
MAX_PASSAGE = 1500  # caractères par passage
DEFAULT_LIMIT = 4

#: Mots trop fréquents pour départager deux passages
STOPWORDS = set(
    """
    les des une un le la de du et en au aux pour par sur dans avec sans que qui quoi est sont
    ont pas plus moins tout tous toute toutes son ses leur leurs nos vos notre votre cette ces
    cet elle il ils elles nous vous on se sa ne ni ou mais donc car comme quand faire fait
    entre vers chez etre avoir peut doit afin ainsi alors aussi tres bien quel quelle quels
    """.split()
)


@dataclass(frozen=True)
class Passage:
    source: str  # titre de la fiche ou du document
    origin: str  # « éditeur » ou « organisation »
    text: str

    def render(self) -> str:
        return f"[{self.source}]\n{self.text}"


# --- Fonctions pures ---


def fold(value: str) -> str:
    """Minuscules sans accents."""
    decomposed = unicodedata.normalize("NFKD", value.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def stem(word: str) -> str:
    """Racine grossière, suffisante pour rapprocher pluriels et dérivés courants."""
    for suffix in ("ements", "ement", "ations", "ation", "ites", "ite", "eurs", "eur", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def terms(value: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", fold(value))
    return [stem(w) for w in words if len(w) >= 3 and w not in STOPWORDS]


def split_passages(source: str, body: str, origin: str) -> list[Passage]:
    """Découpe un texte par sections (titres Markdown), puis par paragraphes si trop long."""
    sections = re.split(r"\n(?=#{2,3} )", body.strip())
    out: list[Passage] = []
    for section in sections:
        section = section.strip()
        if not section:
            continue
        chunk = ""
        for paragraph in re.split(r"\n\s*\n", section):
            if chunk and len(chunk) + len(paragraph) > MAX_PASSAGE:
                out.append(Passage(source, origin, chunk.strip()))
                chunk = ""
            chunk += paragraph.strip()[:MAX_PASSAGE] + "\n\n"
        if chunk.strip():
            out.append(Passage(source, origin, chunk.strip()))
    return out


def rank(query: str, passages: list[Passage], limit: int = DEFAULT_LIMIT) -> list[Passage]:
    """Classe les passages : termes de la question présents, pondérés par leur rareté."""
    wanted = set(terms(query))
    if not wanted or not passages:
        return []
    bags = [(p, set(terms(p.text)) | set(terms(p.source))) for p in passages]
    df = {t: sum(1 for _, bag in bags if t in bag) for t in wanted}
    n = len(bags)
    scored = []
    for index, (p, bag) in enumerate(bags):
        score = sum(math.log(1 + n / df[t]) for t in wanted if t in bag)
        score += 0.5 * len(wanted & set(terms(p.source)))  # la fiche porte le sujet dans son titre
        if score > 0:
            scored.append((score, -index, p))
    scored.sort(reverse=True)
    return [p for _, _, p in scored[:limit]]


def fts_query(query: str) -> str:
    """Requête ``to_tsquery`` « un des mots » : sûre (mots alphanumériques seulement)."""
    words = [w for w in re.findall(r"[a-z0-9]+", fold(query)) if len(w) >= 3]
    words = [w for w in words if w not in STOPWORDS][:12]
    return " | ".join(words)


# --- Référentiel de l'éditeur (fichiers livrés) ---


def title_of(path: Path, body: str) -> str:
    first = body.lstrip().splitlines()[0] if body.strip() else ""
    return first.lstrip("# ").strip() if first.startswith("#") else path.stem


@cache
def publisher_passages(key: str) -> tuple[Passage, ...]:
    """Toutes les fiches d'un expert de l'éditeur, découpées (lues une fois par processus)."""
    folder = ROOT / key
    if not folder.is_dir():
        return ()
    out: list[Passage] = []
    for path in sorted(folder.glob("*.md")):
        if path.name in ("sources.md", "README.md"):
            continue
        body = path.read_text(encoding="utf-8")
        out += split_passages(title_of(path, body), body, "éditeur")
    return tuple(out)


def publisher_fiches(key: str) -> list[str]:
    folder = ROOT / key
    if not folder.is_dir():
        return []
    skip = ("sources.md", "README.md")
    return [p.name for p in sorted(folder.glob("*.md")) if p.name not in skip]


# --- Documents de l'organisation ---


def organisation_passages(
    session: Session, tenant_id: uuid.UUID, expert_id: uuid.UUID, query: str
) -> list[Passage]:
    """Passages des documents de l'organisation pour un expert, préfiltrés en plein texte."""
    stmt = select(ExpertDocument).where(
        ExpertDocument.tenant_id == tenant_id, ExpertDocument.expert_id == expert_id
    )
    q = fts_query(query)
    if session.get_bind().dialect.name == "postgresql":
        if not q:
            return []
        vector = "to_tsvector('french', expert_document.title || ' ' || expert_document.content)"
        stmt = (
            stmt.where(text(f"{vector} @@ to_tsquery('french', :q)"))
            .order_by(text(f"ts_rank({vector}, to_tsquery('french', :q)) DESC"))
            .params(q=q)
        )
    docs = session.scalars(stmt.limit(20)).all()
    out: list[Passage] = []
    for doc in docs:
        out += split_passages(doc.title, doc.content, "organisation")
    return out


def search(
    session: Session,
    tenant_id: uuid.UUID,
    query: str,
    *,
    publisher_key: str | None,
    expert_id: uuid.UUID | None,
    limit: int = DEFAULT_LIMIT,
) -> list[Passage]:
    passages: list[Passage] = list(publisher_passages(publisher_key)) if publisher_key else []
    if expert_id is not None:
        passages += organisation_passages(session, tenant_id, expert_id, query)
    return rank(query, passages, limit)
