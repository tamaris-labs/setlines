"""Modèles du domaine « organisation » (A3.4), sortis de `app/models.py`."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid


class Tenant(Base):
    __tablename__ = "tenant"

    id: Mapped[uuid.UUID] = _uuid()
    name: Mapped[str] = mapped_column(String(200))
    default_style: Mapped[str] = mapped_column(String(20), default="editorial")  # jamais lue
    #: Style d'affichage proposé par l'organisation (0.1.2) ; vide : celui de l'application.
    #: Une personne qui a choisi le sien dans Affichage le garde.
    proposed_style: Mapped[str | None] = mapped_column(String(20))
    # Secteur : vocabulaire budgétaire (public : investissement / fonctionnement, montants TTC ;
    # privé : CAPEX / OPEX, montants HT)
    sector: Mapped[str] = mapped_column(String(10), default="public", server_default="public")
    #: VAN et TRI dans le retour sur investissement (rc.21.1, lot SH) : désactivés par défaut,
    #: « non recommandés » pour le secteur public ; taux d'actualisation (0,04 = 4 %), vide : 4 %
    roi_npv: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    roi_discount_rate: Mapped[float | None] = mapped_column(Float)
    #: Calendrier ouvré du planning (0.3.1, P15) : « metropole » ou « alsace-moselle » (Vendredi
    #: saint et 26 décembre en plus), et jours non travaillés réglés par l'organisation
    #: (["AAAA-MM-JJ", …]). Un seul calendrier par organisation (app/core/holidays.py).
    work_region: Mapped[str] = mapped_column(
        String(20), default="metropole", server_default="metropole"
    )
    work_days_off: Mapped[list | None] = mapped_column(JSON, default=list, server_default="[]")
    #: Comptes externes inactifs (0.1.2, #164) : invités et prestataires sans connexion depuis
    #: `external_warn_days` jours sont avertis, puis effacés `external_erase_days` jours plus
    #: tard s'ils ne reviennent pas. Désactivé par défaut.
    external_cleanup: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Dossier réseau au nom de chaque personne (1.0.8) : le panneau Fichiers ouvre le partage
    #: relié au projet avec les droits Windows de la personne (délégation Kerberos), quand le
    #: serveur est réglé pour (SETLINE_KERBEROS_REALM). Désactivé par défaut : chemin à copier.
    network_folder: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    external_warn_days: Mapped[int] = mapped_column(Integer, default=365, server_default="365")
    external_erase_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    #: Accord du commanditaire (0.1.2, #164) : au-delà de `sponsor_days` jours de recul ou de
    #: `sponsor_budget_pct` % de hausse du budget prévu, une demande d'arbitrage lui est ouverte.
    #: Désactivé par défaut. Voir app/projects/sponsor.py.
    sponsor_check: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    sponsor_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    sponsor_budget_pct: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    # Plan pluriannuel : plan de mandat (public) ou plan stratégique (privé) ; vide = par défaut
    plan_name: Mapped[str | None] = mapped_column(String(120))
    plan_start: Mapped[date | None] = mapped_column(Date)
    plan_end: Mapped[date | None] = mapped_column(Date)
    #: Jalons du mandat ou du plan (lot CN) : [{"date": "AAAA-MM-JJ", "label": "…"}]
    plan_milestones: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # Modules masqués (usage Pilotage / Gestion de projets et taille ; app/organisation/modules.py)
    # : affichage
    # seulement, aucun droit ni aucune donnée ne change
    hidden_modules: Mapped[list | None] = mapped_column(JSON)
    #: Statut NIS 2 de l'organisation (0.5.3) : essential, important, not_concerned ou unknown
    nis2_status: Mapped[str] = mapped_column(
        String(20), default="unknown", server_default="unknown"
    )
    #: Modules coupés par défaut hors Portefeuille (0.4.3 : compétences, import des absences)
    #: que l'administration a montrés ; vide : la taille décide (`modules.hidden_of`)
    shown_modules: Mapped[list | None] = mapped_column(JSON)
    #: Flux iCal des absences (0.4.3, Pro) : adresse relue chaque nuit, date et état de la
    #: dernière lecture (« 12 absences », ou la raison d'un échec)
    #: Chiffrée : l'adresse d'un flux de SIRH porte souvent un jeton
    absence_feed_url_enc: Mapped[str | None] = mapped_column(Text)
    absence_feed_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    absence_feed_status: Mapped[str | None] = mapped_column(String(200))
    #: Taille déclarée (0.3.1) : equipe, structure ou portefeuille ; vide pour une organisation
    #: antérieure, dont la taille se lit alors dans les modules masqués
    size: Mapped[str | None] = mapped_column(String(12))
    #: Seuil d'alerte de surcharge (0.4.2) : une personne dont la charge d'une semaine dépasse
    #: ce pourcentage de sa capacité est signalée ; 100 % par défaut, réglé par l'organisation
    load_alert_pct: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    #: Lien avec le dépôt de code (0.3.1, E26, Pro) : coupé par défaut, l'administration l'active
    code_link_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Arbitrages adressés à une instance (0.5.3) : coupés par défaut, quelle que soit la taille ;
    #: l'administration les active en Paramétrage › Fonctions
    bodies_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: API publique et assistants extérieurs (0.3.2) : coupée par défaut, l'administration
    #: l'active ; jamais dans une organisation de démonstration
    api_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Politique des assistants et de l'API (0.3.3, etudes/oauth-assistants.md § 4) : « off »
    #: (interdit, par défaut), « internal » (outils de l'entreprise seulement : applications
    #: déclarées par l'administration) ou « external » (outils externes permis, sauf bloqués).
    #: api_enabled en reste le reflet (vrai hors « off ») une version, pour les anciens lecteurs
    api_policy: Mapped[str] = mapped_column(String(10), default="off", server_default="off")
    #: Contrôle des crédits à la commande (0.5.0, lot 3) : `off`, `warn` (par défaut, décision 2 du
    #: 27/11) ou `block` (sans passage outre, décision 3) ; ne joue qu'avec le budget détaillé
    credit_control: Mapped[str] = mapped_column(String(10), default="warn", server_default="warn")
    #: Réglages communs : lecture seule imposée, projets confidentiels exclus, durée maximale
    #: d'un accès (jours), réseaux permis (CIDR séparés par des virgules ; vide : partout)
    api_read_only: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    api_exclude_confidential: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    api_max_days: Mapped[int] = mapped_column(Integer, default=90, server_default="90")
    api_networks: Mapped[str | None] = mapped_column(String(500))
    #: Outil interne sans OAuth (politique « internal » seulement) : jetons personnels permis,
    #: lecture seule, 30 jours au plus, depuis les réseaux de l'organisation
    api_internal_tokens: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=lambda: _now()
    )
    # Suspendue par l'opérateur de la plateforme : plus aucune connexion, données conservées
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: L'administrateur a confirmé avoir rangé la phrase des sauvegardes (0.2.3, S5) : une date,
    #: jamais la phrase
    backup_phrase_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suspended_reason: Mapped[str | None] = mapped_column(String(300))
    # Console de la plateforme (lot CK) : quotas et démonstration de prospect à durée limitée
    max_members: Mapped[int | None] = mapped_column(Integer)
    max_storage_mb: Mapped[int | None] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Organisation de démonstration : la seule où la connexion sans courriel est possible
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Abonnement aux agendas (lot DL) : lien iCal personnel ; l'organisation peut le couper
    calendar_feeds: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    #: Jeu d'exemple chargé depuis la console (app/organisation/sample_data.py) : seul cas où on
    #: peut la vider
    sample_dataset: Mapped[str | None] = mapped_column(String(20))
    #: Questions par mois à l'IA de la plateforme, réglées par l'opérateur (hors clé de l'orga)
    ai_monthly_questions: Mapped[int | None] = mapped_column(Integer)
    #: L'assistant agit (rc.23, #198) : modules où il propose des écritures validées par la
    #: personne (app/ai/actions.py) ; vide : lecture seule, comme avant
    ai_actions: Mapped[list | None] = mapped_column(JSON)

    # Discussions (lot DK, rc.10) : « internal » (les fils d'échanges seulement) ou « delegated »
    # à un outil de l'organisation (Teams, Slack, Mattermost, autre), ouvert par « Discuter »
    discussion_mode: Mapped[str] = mapped_column(
        String(20), default="internal", server_default="internal"
    )
    discussion_tool: Mapped[str | None] = mapped_column(String(20))
    #: Modèle de lien (Slack, Mattermost, autre) : https seulement, variables {emails} {topic} {url}
    discussion_template: Mapped[str | None] = mapped_column(String(500))
    #: Double facteur obligatoire pour l'administration hors connexion unique (lot EK, rc.12) ;
    #: activé par défaut, ignoré en démonstration
    admin_second_factor: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    #: Double facteur pour toute l'organisation (0.2.6, S2) : date d'activation, vide = désactivé ;
    #: seules les sessions ouvertes depuis le demandent (« à la connexion suivante »)
    second_factor_all_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Antivirus des fichiers déposés (lot RE, rc.18) : désactivé par défaut ; effectif seulement
    #: si le serveur déclare un service ClamAV (SETLINE_CLAMAV_HOST)
    file_scan: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Refus des fichiers à macros au dépôt (0.2.6, S3) : désactivé par défaut
    macro_files_refused: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    #: Organisation d'essai (0.2.6) : jeux d'exemple et remise à zéro ouverts à son administrateur,
    #: indépendamment de la date de fin ; case de la console de la plateforme
    is_trial: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Devise des montants (lot PB, rc.20) : code ISO 4217, EUR par défaut ; affichage seulement,
    #: aucune conversion
    currency: Mapped[str] = mapped_column(String(3), default="EUR", server_default="EUR")


class OrgUnit(Base):
    __tablename__ = "org_unit"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("org_unit.id"))
    name: Mapped[str] = mapped_column(String(200))
    #: Icône facultative (nom Tabler Icons, lot CH), affichée avant le nom
    icon: Mapped[str | None] = mapped_column(String(40))
    #: Nature de l'entité (lot PB, rc.20) : direction ou service (vide, public), filiale ou
    #: business unit (privé). Même axe du portefeuille et des droits, seul le libellé change.
    kind: Mapped[str | None] = mapped_column(String(20))


class Team(Base):
    __tablename__ = "team"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    org_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("org_unit.id"))
    name: Mapped[str] = mapped_column(String(200))
    monthly_capacity_days: Mapped[int] = mapped_column(Integer, default=40)
    # Part réservée à l'activité courante (run, support) : non disponible pour les projets
    reserve_pct: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    #: Maintenance et demandes récurrentes des progiciels (E11), en j/h par mois : déduites de la
    #: capacité après la réserve, et nommées à part d'elle
    recurring_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    #: Capacité au forfait (« flat », monthly_capacity_days) ou calculée depuis les membres
    #: (« people » : jours ouvrés hors fériés, quotités, absences), le forfait en secours (N1)
    capacity_source: Mapped[str] = mapped_column(String(10), default="flat", server_default="flat")


class ProjectType(Base):
    __tablename__ = "project_type"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(100))
    color: Mapped[str | None] = mapped_column(String(9))
    #: Type numérique (0.5.3, L12) : ses projets portent les check-lists « projets numériques »
    digital: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Theme(Base):
    __tablename__ = "theme"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("theme.id"))
    name: Mapped[str] = mapped_column(String(100))
    color: Mapped[str | None] = mapped_column(String(9))
    icon: Mapped[str | None] = mapped_column(String(40))


class Portfolio(Coded, Base):
    __tablename__ = "portfolio"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_portfolio_number"),)
    __code_kind__ = "portfolio"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    org_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("org_unit.id"))
    name: Mapped[str] = mapped_column(String(200))
    fiscal_year: Mapped[int] = mapped_column(Integer)


class TeamMember(Base):
    __tablename__ = "team_member"

    team_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("team.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    #: Responsable de l'équipe (0.1.8) : gère ses membres et leurs absences, voit le détail
    lead: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Quotité (0.1.9) : part du temps de la personne, 100 % par défaut (temps partiel : 80 %)
    allocation_pct: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    #: Ajouté par un groupe de l'annuaire lu à la connexion (0.6.1) : retiré avec le groupe
    from_directory: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Favorite(Base):
    """Écran épinglé par une personne en haut de sa barre de navigation (lot CC) : une vue d'un
    projet (« Kanban de X ») ou un écran global. Propre à la personne, suivi d'un appareil à
    l'autre ; un favori vers un projet devenu invisible n'est plus montré."""

    __tablename__ = "favorite"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    view: Mapped[str] = mapped_column(String(30))
    #: Vue enregistrée (lot CM) : son nom et ses réglages (« l=org&e=theme »)
    name: Mapped[str | None] = mapped_column(String(80))
    query: Mapped[str | None] = mapped_column(String(400))
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Label(Base):
    """Étiquette de l'organisation (lot CH) : posée sur les tâches, cartes et stories, gérée par
    les responsables ; sert de filtre dans le Kanban, le backlog et les lots."""

    __tablename__ = "label"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_label_name"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(40))
    #: Teinte parmi les jetons : neutral, accent, calm, swell, rough
    tone: Mapped[str] = mapped_column(String(10), default="neutral")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Location(Base):
    """Site de l'organisation (lot CO) : école, gymnase, mairie annexe… placé sur la carte des
    sites ; un site porte plusieurs projets, un projet peut toucher plusieurs sites."""

    __tablename__ = "location"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_location_name"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(String(250))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    icon: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
