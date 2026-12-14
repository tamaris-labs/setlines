"""Modèles du domaine « identity » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import _now, _tenant, _uuid
from app.organisation.models import Team

# --- Comptes, droits et traçabilité (cahier des charges, section 8 bis) ---


class AccountType(enum.StrEnum):
    member = "member"  # agent ou salarié de l'organisation
    guest = "guest"  # invité extérieur : partenaire, AMO, élu, co-financeur
    vendor = "vendor"  # prestataire externe, rattaché à une entreprise


class Role(enum.StrEnum):
    reader = "reader"
    contributor = "contributor"
    manager = "manager"  # responsable de projet
    pilot = "pilot"
    admin = "admin"


class Scope(enum.StrEnum):
    tenant = "tenant"
    org_unit = "org_unit"
    portfolio = "portfolio"
    project = "project"  # vaut aussi pour ses sous-projets


class CompanyKind(enum.StrEnum):
    supplier = "supplier"  # fournisseur, sous-traitant
    partner = "partner"  # partenaire, AMO, autre collectivité


class User(Base):
    """Une personne ; ses droits dépendent de l'organisation (voir Membership)."""

    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = _uuid()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    title: Mapped[str | None] = mapped_column(String(120))  # fonction, affichée à côté du nom
    #: Langue choisie (lot LA, rc.21) : « fr » ou « en » ; vide tant qu'elle n'a pas été choisie
    #: (le navigateur décide alors). Elle règle l'interface à la connexion, les notifications et
    #: les courriels de la personne.
    language: Mapped[str | None] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Second facteur (lot EK, rc.12) : application d'authentification (TOTP, RFC 6238). Le
    # secret est chiffré et jamais renvoyé après l'enrôlement ; les codes de secours ne sont
    # gardés que par leur empreinte (exclus des exports, comme toute colonne …_enc ou …_hash)
    totp_secret_enc: Mapped[str | None] = mapped_column(String(300))
    #: Vide tant que le premier code n'a pas été vérifié
    totp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Dernier pas de temps accepté : un code ne sert qu'une fois
    totp_last_step: Mapped[int | None] = mapped_column(Integer)
    totp_recovery_hash: Mapped[list | None] = mapped_column(JSON)


class Company(Base):
    """Entreprise extérieure : fournisseur (prestataires) ou partenaire (invités)."""

    __tablename__ = "company"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    kind: Mapped[CompanyKind] = mapped_column(Enum(CompanyKind, native_enum=False, length=20))
    name: Mapped[str] = mapped_column(String(200))
    siret: Mapped[str | None] = mapped_column(String(14))
    contact_name: Mapped[str | None] = mapped_column(String(120))
    contact_email: Mapped[str | None] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(30))


class Membership(Base):
    """Appartenance d'une personne à une organisation, avec son type de compte."""

    __tablename__ = "membership"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    account_type: Mapped[AccountType] = mapped_column(
        Enum(AccountType, native_enum=False, length=20)
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company.id", ondelete="SET NULL")
    )
    expires_on: Mapped[date | None] = mapped_column(
        Date
    )  # obligatoire pour invités et prestataires
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    #: Invitation pas encore prise (1.0.4, test d'intrusion 0.8.1, C1 bis). Avec `active` faux :
    #: la personne a déjà un compte ailleurs sur le serveur et doit accepter ; avec `active` vrai :
    #: compte neuf, pas encore ouvert. L'administration voit les deux cas pareils, « invitation
    #: envoyée », sous le nom qu'elle a saisi (`invited_name`), jamais celui du compte.
    invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invited_name: Mapped[str | None] = mapped_column(String(120))
    #: En attente de l'accord de la personne : posé à l'invitation d'un compte ouvert ailleurs,
    #: retiré par son accord ou par la désactivation (l'invitation est alors retirée). Distinct de
    #: `active` faux seul : un compte désactivé ne se réactive jamais par « Accepter ».
    awaiting_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Notifications (lot L8) : résumé quotidien par courriel, alertes urgentes immédiates
    #: Nom Windows de la personne dans cette organisation (1.0.8, dossier réseau) : nom Kerberos
    #: complet (`jdupont@AD.EXEMPLE.FR`), saisi par l'administration ou repris de l'UPN donné
    #: par la connexion unique. Seul un ticket à ce nom ouvre le dossier réseau en son nom ;
    #: vide : son adresse, si c'est son nom Windows. Donnée personnelle, exportée et effacée.
    kerberos_name: Mapped[str | None] = mapped_column(String(256))
    notify_digest: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    notify_urgent: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    #: Rappel du lundi des feuilles de temps (0.4.3) : semaine à envoyer, semaines à valider
    notify_timesheet: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    #: Référent conformité (0.5.3, L12 : RSSI, DPO) : coche les points de conformité des projets
    #: qu'il lit, sans autre droit d'écriture ; désigné par l'administration
    compliance_referent: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    #: Compte externe inactif (0.1.2) : avertissement d'effacement envoyé ; effacé par la reprise
    inactive_warned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Accès accompagné temporaire (0.2.6, G13) : fin à l'heure près, accordé par l'administrateur
    assisted_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Prise en main (lot L10) : étapes faites par la personne
    onboarding: Mapped[dict | list | None] = mapped_column(JSON)
    # Tableau de bord composable (lot EI) : {"order": [...], "hidden": [...]}, à la personne
    dashboard: Mapped[dict | None] = mapped_column(JSON)
    #: API et assistants extérieurs (0.3.2) : autorisation donnée par l'administrateur jusqu'à
    #: cette date (vide : pas autorisée), et charte acceptée par la personne
    api_allowed_until: Mapped[date | None] = mapped_column(Date)
    api_charter_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Calendrier de la personne (0.4.2), facultatif : quotité (temps partiel, en %) et jours
    #: travaillés (« 12345 » : lundi à vendredi). Vides : la quotité de ses équipes et le
    #: calendrier de l'organisation
    work_pct: Mapped[int | None] = mapped_column(Integer)
    work_days: Mapped[str | None] = mapped_column(String(7))

    user: Mapped[User] = relationship(lazy="joined")
    company: Mapped[Company | None] = relationship(lazy="joined")


class RoleAssignment(Base):
    """Un rôle donné à une personne ou à une équipe sur un périmètre."""

    __tablename__ = "role_assignment"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("team.id", ondelete="CASCADE"), index=True
    )
    scope: Mapped[Scope] = mapped_column(Enum(Scope, native_enum=False, length=20))
    scope_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)  # vide pour l'organisation
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    #: Donné par un groupe de l'annuaire lu à la connexion (0.6.1) : retiré quand le groupe
    #: n'est plus transmis ; un rôle donné à la main ne l'est jamais
    from_directory: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    user: Mapped[User | None] = relationship(lazy="joined")
    team: Mapped[Team | None] = relationship(lazy="joined")


class LoginToken(Base):
    """Lien de connexion envoyé par courriel : usage unique, durée courte."""

    __tablename__ = "login_token"

    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserSession(Base):
    """Session ouverte ; le navigateur ne garde que le jeton, la base n'en garde que l'empreinte."""

    __tablename__ = "user_session"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Journal des connexions (V1) : d'où et comment la session a été ouverte
    method: Mapped[str | None] = mapped_column(String(40))
    ip: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Second facteur (lot EK) : « pending » (code attendu, la session n'ouvre rien d'autre),
    #: « totp », « recovery » (code de secours), « sso » ; vide sinon
    factor: Mapped[str | None] = mapped_column(String(20))


# --- Intégrations (lot L11) ---


class SsoProvider(Base):
    """Authentification unique d'une organisation : Entra ID, ProConnect ou tout OpenID Connect."""

    __tablename__ = "sso_provider"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    kind: Mapped[str] = mapped_column(String(20))  # entra, proconnect, oidc
    label: Mapped[str] = mapped_column(String(80))  # texte du bouton
    issuer: Mapped[str] = mapped_column(String(300))
    client_id: Mapped[str] = mapped_column(String(200))
    # Secret chiffré (SETLINE_SECRET_KEY) ; jamais renvoyé par l'API
    client_secret_enc: Mapped[str | None] = mapped_column(Text)
    scopes: Mapped[str] = mapped_column(String(300), default="openid email profile")
    # Domaines de courriel acceptés, séparés par des virgules ; vide : tous
    allowed_domains: Mapped[str | None] = mapped_column(String(500))
    # Créer le compte (membre, lecteur des projets ouverts) à la première connexion
    auto_create: Mapped[bool] = mapped_column(Boolean, default=False)
    # Le fournisseur garantit les adresses (annuaire interne) : liaison par courriel sans
    # « email_verified » (audit T-01) ; ProConnect les garantit toujours
    trust_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Connexion unique obligatoire pour les adresses des domaines acceptés : plus de lien par
    # courriel pour elles (sauf démonstration et SETLINE_SSO_BYPASS en recette)
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Fin d'accès sans SCIM (0.6.1) : une session ouverte par ce fournisseur dure ce nombre
    #: d'heures, puis la personne repasse par lui ; un compte qu'il ne reconnaît plus est refusé
    session_hours: Mapped[int] = mapped_column(Integer, default=12, server_default="12")
    #: Comptes créés à la première connexion : membre, invité, ou prestataire rattaché à
    #: `company_id` (un fournisseur par partenaire, demande du 26/11)
    account_type: Mapped[AccountType] = mapped_column(
        Enum(AccountType, native_enum=False, length=20),
        default=AccountType.member,
        server_default=AccountType.member.value,
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company.id", ondelete="SET NULL")
    )
    updated_by: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class DirectoryGroupMap(Base):
    """Groupe de l'annuaire (revendication `groups` d'OpenID Connect, ou groupe SCIM) relié à un
    rôle sur l'organisation et, ou, à une équipe (0.6.1). Seuls les groupes reliés ici comptent :
    les autres ne sont ni lus ni gardés (un nom de groupe peut révéler une donnée sensible)."""

    __tablename__ = "directory_group_map"
    __table_args__ = (UniqueConstraint("provider_id", "group_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sso_provider.id", ondelete="CASCADE"), index=True
    )
    #: Identifiant transmis par le fournisseur (Entra ID : l'identifiant d'objet du groupe)
    group_id: Mapped[str] = mapped_column(String(255))
    #: Nom affiché à l'administration, saisi par elle
    label: Mapped[str] = mapped_column(String(120))
    role: Mapped[Role | None] = mapped_column(Enum(Role, native_enum=False, length=20))
    team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("team.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LoginAttempt(Base):
    """Demande de connexion récente, pour la limitation partagée entre processus (audit T-06).

    Clé hachée (adresse IP ou courriel) : rien de lisible n'est gardé ; purgée chaque jour.
    """

    __tablename__ = "login_attempt"

    id: Mapped[uuid.UUID] = _uuid()
    key_hash: Mapped[str] = mapped_column(String(64), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class Passkey(Base):
    """Passkey (WebAuthn) d'une personne (0.7.0) : clé publique d'un authentificateur.

    Portée par la personne, comme le TOTP, et non par une organisation : un authentificateur ne
    garde qu'une passkey par (domaine, personne), elle vaut donc pour toutes ses organisations.
    Pas de `tenant_id` ni de RLS (comme `login_token`) ; toute lecture filtre sur la personne
    connectée, sauf l'identification à la connexion. Identifiant et clé publique en base64url :
    données publiques, hors de l'export (seuls nom, dates et algorithme y figurent).
    """

    __tablename__ = "passkey"

    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    credential_id: Mapped[str] = mapped_column(String(1400), unique=True)
    public_key: Mapped[str] = mapped_column(Text)
    #: Algorithme COSE : -7 (ES256), -8 (EdDSA), -257 (RS256)
    algorithm: Mapped[int] = mapped_column(Integer)
    #: Compteur de l'authentificateur (0 pour les passkeys synchronisées) : un recul est refusé
    sign_count: Mapped[int] = mapped_column(BigInteger, default=0)
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WebauthnChallenge(Base):
    """Défi d'une cérémonie de passkey : usage unique, deux minutes, purgé chaque jour."""

    __tablename__ = "webauthn_challenge"

    id: Mapped[uuid.UUID] = _uuid()
    #: « register », « login » (sans lien) ou « second-factor » (après un lien)
    purpose: Mapped[str] = mapped_column(String(16))
    challenge: Mapped[str] = mapped_column(String(64))
    #: Personne attendue (enregistrement, second facteur) ; vide pour la connexion sans lien
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class SsoIdentity(Base):
    """Identité d'un fournisseur liée à une personne : (fournisseur, sujet) → personne.

    Audit T-01 : après la première liaison (adresse vérifiée), la personne est reconnue par le
    sujet stable du fournisseur, jamais plus par son courriel ; un autre compte du fournisseur
    portant la même adresse ne peut pas prendre sa place.
    """

    __tablename__ = "sso_identity"
    __table_args__ = (UniqueConstraint("provider_id", "subject"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sso_provider.id", ondelete="CASCADE")
    )
    subject: Mapped[str] = mapped_column(String(255))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SsoState(Base):
    """Connexion en cours : état, nonce et vérificateur PKCE, à usage unique et de courte durée."""

    __tablename__ = "sso_state"

    id: Mapped[uuid.UUID] = _uuid()
    state_hash: Mapped[str] = mapped_column(String(64), unique=True)
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sso_provider.id", ondelete="CASCADE")
    )
    nonce: Mapped[str] = mapped_column(String(100))
    code_verifier: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginEvent(Base):
    """Journal des connexions : réussites, échecs, déconnexions, sessions révoquées."""

    __tablename__ = "login_event"

    id: Mapped[uuid.UUID] = _uuid()
    # Vide pour un échec qu'on ne peut rattacher à aucune organisation
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    name: Mapped[str | None] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))  # login, failure, logout, revoked, platform
    method: Mapped[str | None] = mapped_column(String(40))  # lien, démonstration, SSO…
    detail: Mapped[str | None] = mapped_column(String(200))
    ip: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class DemoVisit(Base):
    """Visites de la démonstration par lien personnel (rc.19) : un compteur par jour et par profil.

    Vit dans la base de la démonstration, effacée chaque nuit : relevé avant la remise à zéro
    (`releve-demo.sql`). Aucun contenu, seulement des faits d'usage.
    """

    __tablename__ = "demo_visit"
    __table_args__ = (UniqueConstraint("link_id", "day", "profile"),)

    id: Mapped[uuid.UUID] = _uuid()
    link_id: Mapped[str] = mapped_column(String(32))
    day: Mapped[date] = mapped_column(Date)
    #: Profil de démonstration ouvert ; « lien » pour l'ouverture du lien lui-même
    profile: Mapped[str] = mapped_column(String(120))
    count: Mapped[int] = mapped_column(Integer, default=0)
    first_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ManagementToken(Base):
    """Connexion de gestion (rc.22, lot CD de #177) : jeton d'instance créé par un administrateur
    dans Réglages › Hébergement, montré une fois, gardé haché. Un seul actif à la fois. Table
    d'instance, sans tenant_id : la connexion vaut pour l'installation entière."""

    __tablename__ = "management_token"

    id: Mapped[uuid.UUID] = _uuid()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ManagementGrant(Base):
    """Une portée de la connexion de gestion (observer, alerter, assister, operer) : demandée par
    la console, accordée, refusée ou retirée par un administrateur. Table d'instance."""

    __tablename__ = "management_grant"

    id: Mapped[uuid.UUID] = _uuid()
    scope: Mapped[str] = mapped_column(String(20), unique=True)
    #: requested, granted, refused ou revoked
    state: Mapped[str] = mapped_column(String(12))
    #: Raison donnée par la console avec la demande
    note: Mapped[str | None] = mapped_column(String(300))
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )


class ManagementEvent(Base):
    """Journal de la connexion de gestion, que l'administrateur voit : demandes, accords, refus,
    retraits, jetons, actions de la console et appels refusés. Table d'instance."""

    __tablename__ = "management_event"

    id: Mapped[uuid.UUID] = _uuid()
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    kind: Mapped[str] = mapped_column(String(20))
    scope: Mapped[str | None] = mapped_column(String(20))
    detail: Mapped[str] = mapped_column(String(300), default="")
    #: Administrateur à l'origine (vide : la console, par l'agent)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )


class TrainingAccount(Base):
    """Compte de stagiaire d'une session de formation (0.3.1, E39) : créé en lot par
    l'administration, réinitialisé ou effacé (avec ses données) à la fin de la session."""

    __tablename__ = "training_account"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    session_name: Mapped[str] = mapped_column(String(120), index=True)
    #: Profil du stagiaire sur toute l'organisation : reader, contributor ou manager
    role: Mapped[str] = mapped_column(String(20))
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ApiToken(Base):
    """Jeton d'accès personnel à l'API et aux assistants extérieurs (0.3.2) : il agit au nom de
    la personne, avec ses droits, jamais plus. Montré une fois à la création, gardé haché ;
    portée lecture ou écriture (Pro), expiration obligatoire, révocable par la personne et par
    l'administration."""

    __tablename__ = "api_token"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    #: Nom donné par la personne (« Assistant du poste », « Tableur du service »)
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    #: Début du jeton, affiché pour le reconnaître (jamais assez pour s'en servir)
    prefix: Mapped[str] = mapped_column(String(12))
    #: read ou write (écriture : version Pro)
    scope: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: personal (jeton copié par la personne) ou oauth (délivré à une application après son
    #: consentement, 0.3.3) ; un jeton OAuth est court et se renouvelle sur la même ligne
    kind: Mapped[str] = mapped_column(String(10), default="personal", server_default="personal")
    grant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("oauth_grant.id", ondelete="CASCADE"), index=True
    )
    #: Ressource pour laquelle le jeton OAuth a été émis (adresse de l'instance)
    audience: Mapped[str | None] = mapped_column(String(300))
    refresh_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    #: Empreinte du renouvellement précédent : s'il revient, le jeton a été volé (rejeu)
    previous_refresh_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthClient(Base):
    """Application qui se branche par OAuth (0.3.3) : un fait de l'instance, pas une donnée
    d'organisation. Enregistrée seule (« dynamic », client public, PKCE seul) ou déclarée par
    l'administration d'une organisation (« declared », réservée à cette organisation, avec un
    secret si elle est confidentielle). Aucune donnée personnelle ; une application dynamique
    sans consentement est purgée au bout de sept jours."""

    __tablename__ = "oauth_client"

    id: Mapped[uuid.UUID] = _uuid()
    client_id: Mapped[str] = mapped_column(String(64), unique=True)
    #: Nom déclaré par l'application : jamais vérifié, montré comme tel
    name: Mapped[str] = mapped_column(String(80))
    redirect_uris: Mapped[list] = mapped_column(JSON, default=list)
    kind: Mapped[str] = mapped_column(String(10))
    secret_hash: Mapped[str | None] = mapped_column(String(64))
    #: Organisation qui l'a déclarée (vide : enregistrée seule)
    owner_tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthGrant(Base):
    """Consentement d'une personne à une application, pour une organisation (0.3.3) : portée,
    plafond de durée, révocation. Les jetons de l'application en dépendent : retirer le
    consentement les coupe tous."""

    __tablename__ = "oauth_grant"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("oauth_client.id", ondelete="CASCADE"), index=True
    )
    #: read ou write (écriture : version Pro)
    scope: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    #: Au-delà, l'application doit redemander le consentement
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthCode(Base):
    """Code d'autorisation (0.3.3) : soixante secondes, usage unique, lié à l'application, à
    l'adresse de retour, au défi PKCE et à la ressource. Seule son empreinte est gardée."""

    __tablename__ = "oauth_code"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    grant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("oauth_grant.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    challenge: Mapped[str] = mapped_column(String(128))
    redirect_uri: Mapped[str] = mapped_column(String(500))
    resource: Mapped[str] = mapped_column(String(300))
    scope: Mapped[str] = mapped_column(String(10))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthBlock(Base):
    """Application bloquée par une organisation (politique « outils externes permis »)."""

    __tablename__ = "oauth_block"
    __table_args__ = (UniqueConstraint("tenant_id", "client_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("oauth_client.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class OAuthApproval(Base):
    """Application enregistrée seule, demandée ou approuvée par une organisation (1.0.4, test
    d'intrusion 0.8.1, M4) : son nom et son adresse de retour sont libres, donc personne n'y
    consent avant que l'administration l'ait approuvée. `approved_at` vide : demande en attente,
    née quand une personne de l'organisation a voulu l'autoriser."""

    __tablename__ = "oauth_approval"
    __table_args__ = (UniqueConstraint("tenant_id", "client_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("oauth_client.id", ondelete="CASCADE"), index=True
    )
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApiUsage(Base):
    """Journal de chaque usage d'un jeton (0.3.2) : quand, quoi, par quelle voie (API ou
    assistant), accepté ou refusé. Vu par l'administration et par la personne ; purgé à un an."""

    __tablename__ = "api_usage"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    token_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("api_token.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    #: api ou mcp
    channel: Mapped[str] = mapped_column(String(8))
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(200))
    #: Outil d'assistant appelé (MCP), vide sinon
    tool: Mapped[str | None] = mapped_column(String(60))
    #: Vide : accepté ; sinon la raison du refus (« écriture non permise », « débit dépassé »)
    refused: Mapped[str | None] = mapped_column(String(120))
