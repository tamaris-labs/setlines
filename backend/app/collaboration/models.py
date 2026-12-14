"""Modèles du domaine « collaboration » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import _now, _tenant, _uuid


class FeedbackKind(enum.StrEnum):
    bug = "bug"  # quelque chose ne marche pas
    idea = "idea"  # demande d'évolution
    question = "question"


class FeedbackStatus(enum.StrEnum):
    new = "new"
    triaged = "triaged"  # lu et qualifié
    sent = "sent"  # transformé en issue GitHub
    done = "done"
    rejected = "rejected"


class Feedback(Base):
    """Retour d'un utilisateur, avec le contexte utile pour le traiter (export ou issue GitHub)."""

    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    kind: Mapped[FeedbackKind] = mapped_column(Enum(FeedbackKind, native_enum=False, length=20))
    status: Mapped[FeedbackStatus] = mapped_column(
        Enum(FeedbackStatus, native_enum=False, length=20), default=FeedbackStatus.new, index=True
    )
    title: Mapped[str] = mapped_column(String(140))
    message: Mapped[str] = mapped_column(Text)
    author: Mapped[str | None] = mapped_column(String(120))
    page: Mapped[str | None] = mapped_column(String(300))
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    github_issue_url: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    #: Lien personnel de démonstration de la session (rc.23, #196) : la Console Setlines rattache
    #: le retour au prospect ; jamais le lien lui-même, son identifiant seul
    link_id: Mapped[str | None] = mapped_column(String(40))


class Notification(Base):
    """Notification d'une personne : centre de notifications, résumé quotidien, alerte urgente."""

    __tablename__ = "notification"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    # Clé de dédoublonnage : une même alerte n'est envoyée qu'une fois
    key: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Projet concerné, s'il y en a un (regroupement d'« À traiter ») ; son nom n'est jamais
    # gardé : il se relit à chaque lecture, selon les droits du moment (lot DI, rc.10)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="SET NULL"), index=True
    )
    # Fil d'échanges où répondre (même repérage que les échanges : project, task, meeting,
    # request) ; vide si la notification n'appelle pas de réponse
    thread_type: Mapped[str | None] = mapped_column(String(20))
    thread_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class ChannelHook(Base):
    """Canal Teams ou Slack qui reçoit des nouvelles de l'organisation ou d'un projet."""

    __tablename__ = "channel_hook"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    # Vide : canal de l'organisation (projets ouverts seulement)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))  # teams, slack
    name: Mapped[str] = mapped_column(String(120))
    # Adresse du webhook chiffrée : elle vaut droit d'écrire dans le canal
    url_enc: Mapped[str] = mapped_column(Text)
    events: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(300))


class MailboxSetting(Base):
    """Boîte aux lettres existante relevée en IMAP : les réponses aux mentions (lot DN)."""

    __tablename__ = "mailbox_setting"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), unique=True, index=True
    )
    address: Mapped[str] = mapped_column(String(254))
    host: Mapped[str] = mapped_column(String(253))
    port: Mapped[int] = mapped_column(Integer, default=993)
    username: Mapped[str] = mapped_column(String(254))
    # Mot de passe chiffré (app/core/crypto.py) : jamais réaffiché ni exporté
    password_enc: Mapped[str | None] = mapped_column(Text)
    folder: Mapped[str] = mapped_column(String(200), default="INBOX")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_by: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_summary: Mapped[str | None] = mapped_column(String(200))
    last_error: Mapped[str | None] = mapped_column(String(300))


# --- Échanges et documents (V1) ---


class Comment(Base):
    """Message d'un fil d'échanges : sur un projet ou sur une tâche."""

    __tablename__ = "comment"
    __table_args__ = (Index("ix_comment_target", "target_type", "target_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    target_type: Mapped[str] = mapped_column(String(20))  # project, task
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    mentions: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Attachment(Base):
    """Pièce jointe d'un projet, d'une tâche ou d'une demande ; le fichier est hors base."""

    __tablename__ = "attachment"
    __table_args__ = (Index("ix_attachment_target", "target_type", "target_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    target_type: Mapped[str] = mapped_column(String(20))  # project, task, request
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(300))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Retiré : le fichier reste au stockage, restaurable jusqu'à la purge (corbeille)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[str | None] = mapped_column(String(120))
    # Purgé : le fichier est effacé du stockage ; seule la trace reste
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Fichiers du projet (lot CL) : dossier, et chaîne des versions (la précédente)
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("folder.id", ondelete="SET NULL"), index=True
    )
    previous_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("attachment.id", ondelete="SET NULL"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Remplacé par une version plus récente : n'apparaît plus dans la liste, reste consultable
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Analysé et sain à son dépôt (lot RE, rc.18) ; vide : déposé sans analyse
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Rangé dans le stockage de l'entreprise (1.0.2) : référence stable chez la source et
    #: adresse d'ouverture ; `storage_key` est alors vide, Setlines ne garde pas le contenu
    source_ref: Mapped[str | None] = mapped_column(String(300))
    source_url: Mapped[str | None] = mapped_column(String(500))


class Folder(Base):
    """Dossier des fichiers d'un projet (lot CL) ; « partagé » : ouvrable à des externes."""

    __tablename__ = "folder"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("folder.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ShareLink(Base):
    """Partage nominatif d'un dossier avec une personne extérieure (lot CL) : lien à durée
    limitée, révocable, ouvert par un code envoyé à son adresse ; chaque accès est journalisé."""

    __tablename__ = "share_link"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    folder_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("folder.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(120))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    can_upload: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code_hash: Mapped[str | None] = mapped_column(String(64))
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_hash: Mapped[str | None] = mapped_column(String(64))
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ShareAccess(Base):
    """Journal des accès d'un partage : ouverture, consultation, téléchargement, dépôt."""

    __tablename__ = "share_access"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    share_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("share_link.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    action: Mapped[str] = mapped_column(String(20))  # code, open, download, upload
    filename: Mapped[str | None] = mapped_column(String(255))
    ip: Mapped[str | None] = mapped_column(String(45))


class DocumentSource(Base):
    """Stockage de l'entreprise d'une organisation (1.0.2) : Nextcloud au socle, Microsoft 365
    en Pro. Activé, il remplace les fichiers de Setlines dans les projets ; chaque personne s'y
    connecte avec son propre compte (délégation OAuth), jamais par un compte de service."""

    __tablename__ = "document_source"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), unique=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # nextcloud, graph
    #: Adresse du serveur (Nextcloud) ; les appels ne vont qu'à cet hôte
    base_url: Mapped[str | None] = mapped_column(String(300))
    #: Annuaire Entra (Graph) : identifiant du locataire
    directory: Mapped[str | None] = mapped_column(String(100))
    client_id: Mapped[str] = mapped_column(String(200))
    # Secret chiffré (SETLINE_SECRET_KEY) ; jamais renvoyé par l'API
    client_secret_enc: Mapped[str | None] = mapped_column(Text)
    #: Dossier sous lequel se crée le dossier de chaque projet : référence stable, nom, adresse
    root_ref: Mapped[str | None] = mapped_column(String(300))
    root_name: Mapped[str | None] = mapped_column(String(255))
    root_url: Mapped[str | None] = mapped_column(String(500))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class DocumentAccount(Base):
    """Compte d'une personne chez la source (1.0.2) : ses jetons, chiffrés, jamais partagés ni
    utilisés pour une autre personne ; supprimés à son départ (`disconnect_all`)."""

    __tablename__ = "document_account"
    __table_args__ = (UniqueConstraint("source_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_source.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    #: Nom du compte chez la source (identifiant Nextcloud, adresse Microsoft)
    account_name: Mapped[str] = mapped_column(String(200))
    refresh_token_enc: Mapped[str | None] = mapped_column(Text)
    access_token_enc: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class DocumentState(Base):
    """Connexion d'une personne à la source en cours : état et vérificateur PKCE, à usage
    unique ; le retour n'est accepté que dans la session de cette même personne."""

    __tablename__ = "document_state"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    state_hash: Mapped[str] = mapped_column(String(64), unique=True)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_source.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"))
    code_verifier: Mapped[str] = mapped_column(String(128))
    #: Projet d'où la connexion est partie, pour y revenir
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FolderLink(Base):
    """Dossier d'un projet chez la source (1.0.2) : référence stable, jamais le contenu ni la
    liste ; ou chemin d'un partage réseau Samba (`smb`), que Setlines ne lit pas."""

    __tablename__ = "folder_link"
    __table_args__ = (UniqueConstraint("project_id", "kind"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # nextcloud, graph, smb
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document_source.id", ondelete="CASCADE")
    )
    #: Référence stable : `fileid` (Nextcloud), `driveId!itemId` (Graph) ; vide pour Samba
    ref: Mapped[str | None] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(255))
    #: Adresse d'ouverture normalisée (https, hôte de la source) ; pour Samba, le chemin
    #: `\\serveur\partage\…` est dans `path`
    web_url: Mapped[str | None] = mapped_column(String(500))
    path: Mapped[str | None] = mapped_column(String(500))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class VendorFolder(Base):
    """Dossier d'un projet partagé avec ses prestataires (1.0.4, choix « A » du 11/12) : un
    dossier de Setlines (`folder_id`, sous-dossiers compris) ou un dossier du stockage de
    l'entreprise (`source_ref`, sa référence stable). Un prestataire ne voit et ne dépose que
    là, rien d'autre des fichiers du projet."""

    __tablename__ = "vendor_folder"
    __table_args__ = (
        UniqueConstraint("project_id", "folder_id"),
        UniqueConstraint("project_id", "source_ref"),
    )

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("folder.id", ondelete="CASCADE"), index=True
    )
    source_ref: Mapped[str | None] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
