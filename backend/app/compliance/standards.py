"""Check-lists standard de conformité (0.5.3, L12), proposées selon le secteur.

Jamais insérées d'office : l'administration en copie une dans l'organisation au premier
« Ajouter », puis la modifie (points, porte, mode, portée). Mots propres à chaque secteur.
NIS 2 : d'après le projet de loi « résilience » adopté par l'Assemblée nationale le
17 novembre 2026 en première lecture (texte non définitif, vérifié le 29/11/2026) ; la
check-list reste réglable, car le texte peut encore bouger.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.compliance.schemas import Gate, ScopeKind

#: (libellé, aide, obligatoire, pièce attendue)
Point = tuple[str, str | None, bool, bool]


@dataclass(frozen=True)
class Standard:
    key: str
    name: str
    #: None : les deux secteurs
    sector: str | None
    gate: Gate
    scope: ScopeKind
    summary: str
    points: tuple[Point, ...]


NIS2_NOTE = (
    "D'après le projet de loi adopté par l'Assemblée nationale le 17 novembre 2026, texte non "
    "définitif : à ajuster si le texte change."
)

STANDARDS: tuple[Standard, ...] = (
    Standard(
        "aipd",
        "Analyse d'impact (AIPD)",
        "public",
        "launch",
        # Projets numériques seulement, comme l'homologation (0.8.6, propriétaire, 06/12 : « A ») :
        # la démo de la Commune la demandait sur des chantiers de bâtiment. Une organisation qui
        # l'a déjà adoptée garde sa portée.
        "digital",
        "Analyse d'impact relative à la protection des données, avant de lancer le projet.",
        (
            (
                "Traitements de données personnelles recensés",
                "Au registre des traitements.",
                True,
                False,
            ),
            (
                "Nécessité d'une analyse d'impact évaluée",
                "Critères de la CNIL : données sensibles, à grande échelle, croisement…",
                True,
                False,
            ),
            ("Analyse d'impact réalisée et validée par le DPO", None, True, True),
            ("Mentions d'information rédigées", None, True, False),
            ("Durées de conservation fixées", None, False, False),
        ),
    ),
    Standard(
        "homologation",
        "Homologation de sécurité",
        "public",
        "closeout",
        "digital",
        "Les neuf étapes de l'ANSSI (RGS), jusqu'à la décision d'homologation.",
        (
            (
                "Système à homologuer et cadre définis",
                "Étape 1 : périmètre, enjeux, référentiels applicables.",
                True,
                False,
            ),
            (
                "Démarche d'homologation choisie",
                "Étape 2 : démarche simple, intermédiaire ou approfondie.",
                True,
                False,
            ),
            ("Acteurs désignés, dont l'autorité d'homologation", "Étape 3.", True, False),
            (
                "Organisation du projet d'homologation arrêtée",
                "Étape 4 : calendrier, commission d'homologation.",
                True,
                False,
            ),
            ("Analyse des risques réalisée", "Étape 5.", True, True),
            ("Dossier d'homologation réalisé et validé", "Étape 6.", True, True),
            ("Mesures de sécurité mises en œuvre", "Étape 7.", True, False),
            ("Homologation prononcée", "Étape 8 : décision signée par l'autorité.", True, True),
            (
                "Suivi de l'homologation prévu",
                "Étape 9 : maintien en condition de sécurité, renouvellement.",
                False,
                False,
            ),
        ),
    ),
    Standard(
        "rgpd",
        "RGPD",
        "private",
        "launch",
        "all",
        "Registre, base légale et analyse d'impact si besoin, avant de lancer le projet.",
        (
            ("Traitement inscrit au registre", None, True, False),
            (
                "Base légale identifiée",
                "Contrat, intérêt légitime, consentement, obligation légale…",
                True,
                False,
            ),
            (
                "Analyse d'impact réalisée si nécessaire",
                "Si le traitement présente un risque élevé.",
                True,
                True,
            ),
            ("Information des personnes prévue", None, True, False),
            ("Sous-traitants encadrés par contrat", "Article 28 du RGPD.", True, False),
        ),
    ),
    Standard(
        "iso27001",
        "ISO 27001",
        "private",
        "closeout",
        "digital",
        "Actifs, risques et mesures de l'annexe A retenues, avant de clore le projet.",
        (
            ("Actifs du projet inventoriés", None, True, False),
            ("Risques de sécurité appréciés", None, True, False),
            (
                "Mesures de l'annexe A retenues",
                "Déclaration d'applicabilité mise à jour.",
                True,
                True,
            ),
            ("Mesures mises en œuvre et vérifiées", None, True, False),
            ("Risques résiduels acceptés par leur propriétaire", None, True, False),
        ),
    ),
    Standard(
        "nis2",
        "NIS 2 : sécurité des projets numériques",
        None,
        "launch",
        "digital",
        "Sécurité dès l'achat et le développement, fournisseurs. " + NIS2_NOTE,
        (
            (
                "Exigences de sécurité dans le marché ou le contrat",
                "Clauses et exigences au fournisseur.",
                True,
                True,
            ),
            (
                "Analyse de risques du projet réalisée",
                "Sécurité dès le développement.",
                True,
                False,
            ),
            ("Accès et sous-traitance du fournisseur encadrés", None, True, False),
            ("Réversibilité prévue", "Sortie du contrat, restitution des données.", True, False),
            ("Revue de sécurité prévue avant la mise en service", None, True, False),
            ("Sauvegardes et reprise prévues pour le service", None, False, False),
        ),
    ),
)

BY_KEY = {s.key: s for s in STANDARDS}


def for_sector(sector: str) -> list[Standard]:
    """Check-lists proposées à une organisation de ce secteur."""
    return [s for s in STANDARDS if s.sector in (None, sector)]
