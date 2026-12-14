from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.produit import PRODUIT


class Settings(BaseSettings):
    """Configuration lue dans l'environnement (préfixe SETLINE_)."""

    model_config = SettingsConfigDict(env_prefix="SETLINE_", env_file=".env", extra="ignore")

    #: Nature de l'installation (B-08, rc.25) : « production » rend bloquants tous les contrôles
    #: de démarrage (app/core/checks.py) ; « development » seul publie /docs et /openapi.json
    env: str = ""

    database_url: str = "postgresql+psycopg://setline:setline@localhost:5432/setline"
    #: Compte propriétaire des tables (B-19, rc.26) : migrations et droits seulement ; l'API,
    #: elle, se connecte par database_url avec un login sans privilège. Vide : database_url
    migration_database_url: str = ""
    #: Charge (0.1.15, etudes/performances.md) : requêtes admises à la fois par processus
    #: (db.Admission). Le réservoir de connexions à la base les suit (ce nombre, plus une marge de
    #: quatre) : une requête en trop attend son tour à l'entrée, sans rien tenir, au lieu de
    #: bloquer les autres. Le nombre de processus se règle par SETLINE_WORKERS (demarrer.sh) ;
    #: PostgreSQL accepte 100 connexions par défaut. « auto » (défaut des fichiers compose) :
    #: 16, puis demarrer.sh pose la part de chaque processus au-delà de quatre (audit 1.0.5).
    db_pool_size: int = 16

    @field_validator("db_pool_size", mode="before")
    @classmethod
    def _auto_pool(cls, value):
        """« auto » ou vide : la valeur par défaut, que demarrer.sh remplace par la part de chaque
        processus de l'API (app/core/workers.py)."""
        if isinstance(value, str) and value.strip().lower() in ("", "auto"):
            return 16
        return value

    cors_origins: list[str] = ["http://localhost:5173"]
    seed_demo: bool = True

    # Retours utilisateurs
    github_token: str | None = None  # jeton « fine-grained » limité aux issues du dépôt
    github_repo: str | None = None  # ex. « tamaris-labs/setlines »
    #: Adresse de l'éditeur : « Transmettre à l'éditeur » prépare un courriel vers elle
    editor_email: str | None = None

    # Comptes et connexion (section 8 bis)
    admin_email: str | None = None  # premier administrateur, créé au démarrage s'il manque
    admin_name: str = "Administrateur"
    organisation: str = "Mon organisation"  # nom de l'organisation créée avec ce premier compte
    #: Opérateurs de la plateforme (adresses séparées par des virgules) : créent et suspendent
    #: les organisations hébergées. Vide pour une installation propre à une seule organisation.
    platform_admins: str = ""
    #: Auditeurs de la console (lot AU3, rc.21) : lecture seule, et seulement avec une session
    #: passée par le double facteur. Jamais destinataires des courriels de la plateforme.
    platform_auditors: str = ""
    public_url: str = "http://localhost:5173"  # adresse de l'interface, pour les liens envoyés
    demo_login: bool = False  # connexion sans courriel avec les profils de démonstration
    #: Jeu de démonstration : ses dates glissent avec la date du jour (exercice en cours) ;
    #: false fige l'exercice 2027 tel qu'écrit (tests, captures reproductibles)
    demo_sliding: bool = True
    #: Deuxième démonstration, « Service numérique » en mode Équipe (petite structure)
    demo_team: bool = True
    #: Troisième démonstration, ETI fictive de services et d'ingénierie (secteur privé, rc.20)
    demo_company: bool = True
    #: Démonstration ouverte sur une base qui contient de vraies organisations (déconseillé)
    allow_demo_with_real_data: bool = False
    session_days: int = 30
    #: Session fermée après tant d'heures sans activité (0 : jamais), audit RSSI du 12 novembre
    session_idle_hours: int = 12
    login_link_minutes: int = 20
    cookie_secure: bool = False  # à activer derrière HTTPS
    #: API publique, serveur MCP et OAuth des assistants (0.3.3) : false ferme tout sur ce serveur,
    #: métadonnées comprises, quelle que soit la politique choisie par chaque organisation
    api_enabled: bool = True
    smtp_host: str | None = None  # sans serveur SMTP, le lien de connexion est écrit au journal
    #: Sans SMTP, écrire les liens de connexion au journal : à déclarer explicitement (kit
    #: d'évaluation, premier accès) ; sinon le serveur refuse de démarrer hors démonstration.
    #: Quiconque lit le journal peut alors se connecter à la place des personnes.
    links_in_log: bool = False
    # Réponse par courriel à une mention (lot CL) : domaine de réception et secret du relais
    inbound_domain: str = ""
    #: Fond de la carte des sites (lot CO) : « ign » (Géoplateforme, par défaut), « osm », une
    #: adresse https complète, ou vide (aucun fond, aucun tiers). Le navigateur charge ces tuiles
    #: directement ; nginx ajoute leur origine aux images de la CSP (frontend/csp-tuiles.sh).
    map_tiles: str = "ign"
    #: Mention du fond de carte ; vide : celle du serveur choisi par mot-clé
    map_attribution: str = ""
    inbound_secret: str = ""
    #: Recette, tests : la connexion unique obligatoire d'une organisation n'empêche pas les liens
    #: par courriel (la démonstration, SETLINE_DEMO_LOGIN, la contourne toujours)
    sso_bypass: bool = False
    #: Appels sortants (connexion unique, IA) vers le réseau interne : oui en auto-hébergement
    #: (annuaire, modèle local) ; non quand le serveur héberge plusieurs organisations
    outbound_allow_private: bool = True
    #: Autorités de certification de l'organisation (1.0.2) : fichiers .pem ou .crt de ce dossier,
    #: ajoutés aux autorités publiques pour les appels sortants (ADFS, Nextcloud internes)
    outbound_ca_dir: str | None = None
    #: Dossier réseau au nom de chaque personne (1.0.8, app/core/kerberos.py) : royaume de
    #: l'Active Directory (AD.EXEMPLE.FR). Vide : désactivé, le panneau montre le chemin à copier
    kerberos_realm: str = ""
    #: Contrôleurs de domaine, noms complets séparés par des virgules ; vide : trouvés par le DNS
    kerberos_kdcs: str = ""
    #: Nom sous lequel les personnes ouvrent Setlines, porté par le compte de service
    #: (`HTTP/<nom>`) ; vide : celui de SETLINE_PUBLIC_URL
    kerberos_service_host: str = ""
    #: Table de clés du compte de service, déposée par l'organisation (kit : dossier kerberos/)
    kerberos_keytab: str = "/kerberos/setlines.keytab"
    #: Serveurs de fichiers joignables, noms complets séparés par des virgules : ceux vers
    #: lesquels la délégation est déclarée ; aucun autre n'est joint
    smb_servers: str = ""
    smtp_port: int = 587
    #: Connexion au serveur de messagerie (0.2.3, A6) : « starttls » (port 587, par défaut),
    #: « ssl » (TLS direct, port 465) ou « aucun » (sans chiffrement : adresse locale seulement,
    #: relais interne)
    smtp_security: str = "starttls"
    smtp_user: str | None = None
    smtp_password: str | None = None
    #: Authentification au serveur SMTP (0.6.0, lot 0) : « password » (identifiant et mot de
    #: passe, par défaut) ou « oauth2 » (Microsoft 365 : jeton d'application d'Entra ID, flux
    #: « client credentials », présenté par XOAUTH2 ; SETLINE_SMTP_USER est la boîte d'envoi)
    smtp_auth: str = "password"
    smtp_oauth_tenant: str | None = None
    smtp_oauth_client_id: str | None = None
    smtp_oauth_client_secret: str | None = None
    smtp_from: str = f"{PRODUIT} <no-reply@setline.local>"
    guest_quota_per_seat: float = 1.0
    # Instances (lot L8) : enregistrements des séances, hors base de données
    storage_dir: str = "./storage"
    recording_max_mb: int = 200
    # Pièces jointes (V1), rangées avec les enregistrements, hors base
    attachment_max_mb: int = 25
    #: Antivirus des fichiers déposés (lot RE, rc.18) : service clamd (ClamAV). Vide : non
    #: disponible sur ce serveur, l'option reste grisée dans les Réglages
    clamav_host: str = ""
    clamav_port: int = 3310
    #: Délai maximal d'une analyse (secondes) ; dépassé, le dépôt est refusé (« réessayez »)
    clamav_timeout: float = 30.0
    #: Antivirus piloté depuis la console (rc.20, #159) : dossier partagé avec le serveur, où la
    #: console écrit sa demande (demande.json) et relit l'état appliqué (etat.json, écrit par
    #: deploy/ovh/antivirus.sh). Vide : l'antivirus dépend seulement de clamav_host.
    antivirus_dir: str = ""
    # Fuseau des heures saisies et affichées (séances, invitations)
    timezone: str = "Europe/Paris"
    # Document retiré : restaurable pendant ce nombre de jours, puis effacé du stockage
    attachment_retention_days: int = 30
    vendor_quota_per_seat: float = 3.0
    # Assistants IA (lot L10) : clé de chiffrement des clés de fournisseur enregistrées en base,
    # et réglage par défaut d'une installation (l'administrateur le change par organisation)
    secret_key: str | None = None
    #: Clé précédente, gardée le temps d'une rotation (0.6.1, #280) : elle déchiffre encore,
    #: jamais elle ne chiffre ; `python -m app.core.crypto rechiffrer` passe tout sous la
    #: nouvelle, puis on la retire (docs/exploitation-reprise.md)
    secret_key_old: str | None = Field(default=None, repr=False)
    #: Phrase de chiffrement des sauvegardes (SETLINE_BACKUP_PASSPHRASE, transmise à l'api par le
    #: kit) : montrée à l'administrateur dans Réglages (0.2.3, S5). Jamais dans un export, un
    #: journal ni une représentation de la configuration (repr=False).
    backup_passphrase: str = Field(
        default="",
        repr=False,
        validation_alias=AliasChoices("BACKUP_PASSPHRASE", "SETLINE_BACKUP_PASSPHRASE"),
    )
    ai_provider: str = "none"  # none, anthropic, openai
    ai_base_url: str | None = None
    ai_model: str | None = None
    ai_api_key: str | None = None
    ai_timeout: float = 60.0
    #: Silence toléré du fournisseur d'IA, avant sa première réponse et entre deux morceaux de la
    #: réponse en flux (1.0.6, E4 de l'audit 1.0.5) : un fournisseur muet est coupé en 20 s
    ai_first_response: float = 20.0
    #: Appels simultanés au fournisseur d'IA par processus (1.0.4) : au-delà, l'appel attend
    #: quelques secondes une place, puis renonce avec un message ; les dépôts de fichiers gardent
    #: le reste des places lentes (`Admission.LONG`)
    ai_concurrency: int = 2
    #: Recherche web proposée par les experts (Anthropic seulement) : activée sur la démo,
    #: désactivée par défaut dans une installation livrée (rc.14)
    ai_web_search: bool = False
    #: Plafond de questions à l'assistant par personne et par jour (0 : sans limite) ; dans la
    #: démonstration, la personne est le testeur invité (rc.14)
    ai_daily_questions: int = 0
    #: Démonstration sur invitation (rc.14) : « prénom:empreinte SHA-256 du jeton, … ». Non vide :
    #: l'assistant de la démonstration est réservé aux testeurs invités. Jetons créés par
    #: deploy/ovh/invitation-demo.sh ; seule leur empreinte est gardée.
    demo_invites: str = ""
    #: Avec des invitations : toute la démonstration (et non seulement l'assistant) est réservée
    demo_invite_all: bool = False
    #: Démonstration sur demande (rc.19) : secret partagé entre la Console Setlines, qui signe
    #: les liens personnels (rc.22, lot CF ; l'essai avant), et la démonstration, qui les vérifie
    #: hors réseau. Renseigné dans la démonstration : elle n'est ouverte qu'avec un lien valable
    #: (ou une invitation rc.14).
    demo_link_secret: str = ""
    #: Adresse de la démonstration dans les liens envoyés par l'essai
    demo_link_url: str = "https://demo.setlines.fr"
    #: Validité d'un lien personnel de démonstration, en jours
    demo_link_days: int = 30
    #: État de la démonstration (assistant ouvert, liens révoqués) : écrit par la démonstration
    #: elle-même quand la Console Setlines le lui demande (`PUT /api/management/demo-state`,
    #: rc.22, lot CF). Vide : assistant selon le serveur, aucun lien révoqué.
    demo_state_file: str = ""
    #: Adresse du site (liens dans les courriels)
    site_url: str = "https://setlines.fr"
    #: Relevés de la démonstration publique pour la console (une ligne JSON par nuit) ; vide : aucun
    demo_usage_file: str = ""
    #: Visites des liens personnels en direct (rc.21.1) : la démonstration y ajoute une ligne par
    #: visite, la console de l'essai la lit ; vide : visites relevées seulement chaque nuit
    demo_visits_file: str = ""
    #: Copie des documents du dépôt pour le suivi interne de la console (copier-suivi.sh)
    suivi_dir: str = ""
    #: État des sauvegardes pour la console (backup.sh, envoyer-sauvegardes.sh) ; vide : aucun
    backup_state_dir: str = ""
    #: Exploitation depuis la console (rc.21.1, lot SD) : demandes et résultats partagés avec
    #: deploy/ovh/exploitation.sh ; vide : actions d'exploitation indisponibles
    operations_dir: str = ""
    #: L'IA de l'installation seulement pour les organisations autorisées par la console : l'essai
    #: hébergé ne paie pas la clé de tout le monde. Faux : elle vaut pour toutes, sans limite.
    ai_platform_requires_grant: bool = False
    #: Connexion de gestion (rc.22, lot CD de #177) : jeton que l'agent de la machine présente
    #: à /api/management/* ; vide : seul un jeton créé par l'administrateur (Réglages ›
    #: Hébergement) ouvre la connexion. Comparé par son empreinte, jamais écrit au journal.
    management_token: str = ""
    #: Portées accordées par la configuration (démo, essai : « nous »), séparées par des
    #: virgules : observer, alerter, assister, operer. Vide (kit, client) : rien sans l'accord
    #: de l'administrateur dans Réglages › Hébergement.
    management_scopes: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
