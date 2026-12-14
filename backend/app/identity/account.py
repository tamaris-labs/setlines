"""Connexion, session et profils de démonstration (cahier des charges, section 8 bis)."""

from __future__ import annotations

from datetime import date
from html import escape
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select

from app.arbitrage.arbitrage import can_read_peak, can_simulate
from app.core import background
from app.core.access import Actor, capped, highest
from app.core.auth import (
    COOKIE,
    Context,
    Ctx,
    SettingsDep,
    SystemSession,
    aware,
    digest,
    load_actor,
    login_link,
    membership_for,
    now,
    open_session,
    organisations_of,
    send_mail,
)
from app.core.config import Settings
from app.core.db import scope, system_scope
from app.core.i18n import clean, lang_of, t
from app.core.refusals import forbidden
from app.governance.committee import can_read as committee_readable
from app.identity.assisted import open_grants
from app.identity.demo_access import PREFIX, record_visit
from app.identity.invitations import InviteCookie, demo_closed, require_demo_access, tester
from app.identity.menu_flags import has_skills, reads_procurement
from app.identity.second_factor import (
    CodeIn,
    admin_due,
    asked_at_login,
    attempt,
    enroll_due,
    equipped,
    refuse,
    verify_code,
)
from app.identity.security import check_login_rate, record
from app.models import (
    AccountType,
    LoginToken,
    Membership,
    OrgUnit,
    Portfolio,
    Project,
    RequestStatus,
    Role,
    RoleAssignment,
    Scope,
    SsoProvider,
    Team,
    TeamMember,
    Tenant,
    User,
    UserSession,
)
from app.models import (
    Request as NeedRequest,
)
from app.organisation.modules import TO_CHOOSE, hidden_of, initial_hidden, preset_of
from app.platform.platform import AUDIT_FACTORS, is_platform_admin, is_platform_auditor
from app.schemas import (
    AssistedBrief,
    CompanyOut,
    DemoLoginIn,
    LanguageIn,
    LoginIn,
    LoginSent,
    MeOut,
    OrganisationOut,
    OrganisationSwitch,
    PersonaOut,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["connexion"])

ROLE_LABEL = {
    Role.admin: "Administrateur",
    Role.pilot: "Pilote",
    Role.manager: "Responsable",
    Role.contributor: "Contributeur",
    Role.reader: "Lecteur",
}
ACCOUNT_LABEL = {
    AccountType.member: "Membre",
    AccountType.guest: "Invité",
    AccountType.vendor: "Prestataire",
}


def set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_days * 86_400,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def usable(session, membership: Membership | None) -> bool:
    """Le compte peut se connecter : accès en cours et organisation non suspendue."""
    if membership is None or not load_actor(session, membership).valid(date.today()):
        return False
    from app.identity.assisted import over

    if over(membership):
        return False
    tenant = session.get(Tenant, membership.tenant_id)
    return tenant is not None and tenant.suspended_at is None


#: Demandes encore en cours pour leur demandeur (N41) : déposée, instruite, à arbitrer, en attente
OPEN_REQUEST_STATUSES = (
    RequestStatus.submitted,
    RequestStatus.review,
    RequestStatus.arbitration,
    RequestStatus.on_hold,
)


def me_out(ctx: Context, settings: Settings) -> MeOut:
    membership = ctx.membership
    return MeOut(
        user=UserOut.model_validate(ctx.user),
        tenant=ctx.tenant.name,
        sector=ctx.tenant.sector or "public",
        currency=ctx.tenant.currency or "EUR",
        proposed_style=ctx.tenant.proposed_style,
        account_type=membership.account_type,
        company=CompanyOut.model_validate(membership.company) if membership.company else None,
        expires_on=membership.expires_on,
        tenant_role=ctx.actor.tenant_role(),
        top_role=capped(highest(g.role for g in ctx.actor.grants), ctx.actor.account_type),
        is_admin=ctx.actor.is_admin,
        is_member=ctx.actor.is_member,
        can_arbitrate=can_simulate(ctx),
        can_read_peak=can_read_peak(ctx),
        can_read_committees=committee_readable(ctx),
        in_team=ctx.actor.is_member
        and ctx.session.scalar(
            select(TeamMember.team_id)
            .join(Team, Team.id == TeamMember.team_id)
            .where(Team.tenant_id == ctx.tenant.id, TeamMember.user_id == ctx.user.id)
            .limit(1)
        )
        is not None,
        has_open_requests=ctx.actor.is_member
        and ctx.session.scalar(
            select(NeedRequest.id)
            .where(
                NeedRequest.tenant_id == ctx.tenant.id,
                NeedRequest.requester_id == ctx.user.id,
                NeedRequest.status.in_(OPEN_REQUEST_STATUSES),
            )
            .limit(1)
        )
        is not None,
        reads_procurement=reads_procurement(ctx),
        has_skills=has_skills(ctx),
        demo=settings.demo_login,
        demo_organisation=ctx.tenant.is_demo,
        # Jamais dans une organisation de démonstration (décision du 30 octobre)
        # Second facteur passé, pour l'opérateur comme pour l'auditeur (B-01, rc.25, #208)
        platform_admin=(
            is_platform_admin(settings, ctx.user.email)
            or is_platform_auditor(settings, ctx.user.email)
        )
        and ctx.factor in AUDIT_FACTORS
        and not ctx.tenant.is_demo,
        platform_read_only=is_platform_auditor(settings, ctx.user.email),
        hidden_modules=sorted(hidden_of(ctx.tenant)),
        discussion_mode=ctx.tenant.discussion_mode or "internal",
        discussion_tool=ctx.tenant.discussion_tool
        if ctx.tenant.discussion_mode == "delegated"
        else None,
        organisations=[
            OrganisationOut(id=i, name=n, current=i == ctx.tenant.id) for i, n in ctx.organisations
        ],
        second_factor_enabled=equipped(ctx.user),
        second_factor_due=admin_due(settings, ctx.tenant, ctx.actor.is_admin, ctx.factor),
        second_factor_enroll_due=ctx.second_factor_enroll_due,
        assisted_until=membership.assisted_until,
        assisted_open=[
            AssistedBrief(name=n, until=u) for n, u in open_grants(ctx.session, ctx.tenant.id)
        ]
        if ctx.actor.is_admin
        else [],
        language=None if ctx.tenant.is_demo else ctx.user.language,
        session_idle_hours=settings.session_idle_hours,
    )


def describe(session, actor: Actor, membership: Membership, lang: str = "fr") -> str:
    """Résumé d'un profil : « Pilote · Direction des systèmes d'information ». En anglais pour la
    démonstration anglaise (lot SC, rc.21.1) : les noms viennent déjà traduits de la base."""
    if not actor.grants:
        base = "Lecteur · tous les projets ouverts" if actor.is_member else "Aucun projet"
        return t(lang, base)
    top = highest(g.role for g in actor.grants)
    grant = next(g for g in actor.grants if g.role == top)
    where = {
        Scope.tenant: lambda _: t(lang, "toute l'organisation"),
        Scope.org_unit: lambda i: session.get(OrgUnit, i).name,
        Scope.portfolio: lambda i: t(
            lang, "portefeuille {name}", name=session.get(Portfolio, i).name
        ),
        Scope.project: lambda i: session.get(Project, i).name,
    }[grant.scope](grant.scope_id)
    # Un périmètre par projet, même tenu à titre personnel et par une équipe, sans les accès en
    # lecture : le résumé suit « Équipe et droits » (0.2.1, F6 : « +13 » pour dix projets)
    count = len(
        {(g.scope, g.scope_id) for g in actor.grants if g.role != Role.reader or top == Role.reader}
    )
    more = f" (+{count - 1})" if count > 1 else ""
    label = t(lang, ROLE_LABEL[top])
    if membership.company:
        return f"{label} · {where}{more} · {membership.company.name}"
    return f"{label} · {where}{more}"


def sso_required_for(session, settings: Settings, membership, email: str) -> str | None:
    """Libellé du fournisseur dont la connexion unique est obligatoire pour cette adresse.

    La démonstration et la recette (SETLINE_SSO_BYPASS) gardent les liens par courriel.
    """
    if membership is None or settings.demo_login or settings.sso_bypass:
        return None
    domain = email.rsplit("@", 1)[-1].lower()
    for p in session.scalars(
        select(SsoProvider).where(
            SsoProvider.tenant_id == membership.tenant_id,
            SsoProvider.enabled,
            SsoProvider.required,
        )
    ):
        domains = {d.strip().lower().lstrip("@") for d in (p.allowed_domains or "").split(",")}
        if domain in domains:
            return p.label
    return None


@router.post("/login", response_model=LoginSent)
def request_link(
    body: LoginIn,
    request: Request,
    session: SystemSession,
    settings: SettingsDep,
    invite: InviteCookie = None,
) -> LoginSent:
    """Envoie un lien de connexion. La réponse est la même que l'adresse soit connue ou non."""
    require_demo_access(settings, invite)
    email = body.email.strip().lower()
    check_login_rate(request, email, session)
    user = session.scalar(select(User).where(func.lower(User.email) == email))
    link = None
    if user is not None:
        membership = membership_for(session, user)
        required = sso_required_for(session, settings, membership, user.email)
        # Langue du courriel (lot LB) : celle du compte, sinon celle de la page de connexion
        lang = clean(user.language) or body.lang or "fr"
        # Courriel en arrière-plan (1.0.4) : la réponse ne dépend ni du serveur de courriel (ni
        # délai ni erreur 500 en cas de panne) ni de l'existence de l'adresse
        to = user.email
        if required and usable(session, membership):
            # Connexion unique obligatoire : pas de lien, un courriel qui l'explique
            subject = t(lang, "Connexion à Setlines")
            text = t(
                lang,
                "Bonjour {name},\n\nVotre organisation demande de vous connecter à Setlines "
                "avec « {provider} » : utilisez ce bouton sur la page de connexion.\n\n"
                "Si vous n'avez rien demandé, ignorez ce message.",
                name=user.name,
                provider=required,
            )
            background.mail(session, lambda: send_mail(settings, to, subject, text), login=True)
        elif usable(session, membership):
            link = login_link(session, settings, user)
            session.commit()
            subject = t(lang, "Votre lien de connexion à Setlines")
            text = t(
                lang,
                "Bonjour {name},\n\nPour vous connecter à Setlines, ouvrez ce lien "
                "(valable {minutes} minutes, une seule fois) :\n\n{link}\n\n"
                "Si vous n'avez rien demandé, ignorez ce message.",
                name=user.name,
                minutes=settings.login_link_minutes,
                link=link,
            )
            background.mail(session, lambda: send_mail(settings, to, subject, text), login=True)
    return LoginSent(sent=True, link=link if settings.demo_login else None)


def _host_of(value: str) -> str:
    """`hôte:port` en minuscules, port implicite retiré (80 pour http, 443 pour https)."""
    from urllib.parse import urlsplit

    parts = urlsplit(value if "//" in value else f"//{value}")
    host = (parts.hostname or "").lower()
    default = {"http": 80, "https": 443}.get(parts.scheme)
    if parts.port and parts.port != default:
        return f"{host}:{parts.port}"
    return host


def misconfigured_address(request: Request, settings: SettingsDep) -> tuple[str, str] | None:
    """(adresse utilisée, adresse réglée) quand la page est ouverte par une autre adresse que
    SETLINE_PUBLIC_URL : le renvoi qui suit le clic serait bloqué par la CSP (0.2.3, A3).
    Derrière le proxy du kit, l'adresse d'origine est dans X-Forwarded-Host."""
    used = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    used = used.split(",")[0].strip()
    scheme = (request.headers.get("x-forwarded-proto") or request.url.scheme).split(",")[0].strip()
    expected = _host_of(settings.public_url)
    if not used or not expected:
        return None
    if _host_of(f"{scheme}://{used}") == expected:
        return None
    return used, settings.public_url.rstrip("/")


@router.get("/verify", response_class=HTMLResponse)
def confirm(
    token: str, request: Request, session: SystemSession, settings: SettingsDep
) -> HTMLResponse:
    """Le lien reçu par courriel n'ouvre rien à lui seul : une page « Se connecter » dont le
    bouton envoie le jeton en POST. Les passerelles de messagerie qui ouvrent les liens pour les
    analyser (Safe Links) ne le consomment plus à la place de la personne (audit RSSI)."""
    row = session.scalar(select(LoginToken).where(LoginToken.token_hash == digest(token)))
    user = session.get(User, row.user_id) if row else None
    lang = lang_of(user)
    title = t(lang, "Connexion à Setlines")
    text = t(lang, "Ce lien est valable une seule fois. Cliquez pour ouvrir votre session.")
    button = t(lang, "Se connecter")
    wrong = misconfigured_address(request, settings)
    warning = ""
    if wrong:
        warning = (
            "<p class=warn>"
            + escape(
                t(
                    lang,
                    "Cette page est ouverte par l'adresse {used}, mais Setlines est réglé sur "
                    "{wanted} : après le clic, votre navigateur sera renvoyé vers cette autre "
                    "adresse et bloqué. Ouvrez Setlines par cette dernière, ou demandez à votre "
                    "administrateur de corriger SETLINE_PUBLIC_URL.",
                    used=wrong[0],
                    wanted=wrong[1],
                )
            )
            + "</p>"
        )
    page = f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>{escape(title)}</title>
<style>body{{font:16px system-ui,sans-serif;margin:0;display:grid;place-items:center;
min-height:100vh;background:#f6f7f9;color:#1d2433}}main{{max-width:24rem;padding:2rem;
background:#fff;border-radius:12px;box-shadow:0 1px 4px #0002}}
h1{{font-size:1.3rem;margin:0 0 .5rem}}
.warn{{background:#fff4e5;border:1px solid #c77700;border-radius:8px;padding:.6rem .8rem}}
button{{font:inherit;margin-top:1rem;padding:.7rem 1.4rem;border:0;border-radius:8px;
background:#1f5fae;color:#fff;cursor:pointer;min-height:44px}}</style></head>
<body><main><h1>{escape(title)}</h1><p>{escape(text)}</p>{warning}
<form method="post" action="verify"><input type="hidden" name="token" value="{escape(token)}">
<button type="submit">{escape(button)}</button></form></main></body></html>"""
    return HTMLResponse(
        page,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        },
    )


@router.post("/verify")
def verify(
    token: Annotated[str, Form()],
    request: Request,
    session: SystemSession,
    settings: SettingsDep,
    invite: InviteCookie = None,
) -> RedirectResponse:
    """Le lien reçu par courriel : ouvre la session puis renvoie vers l'application."""
    base = settings.public_url.rstrip("/")
    if demo_closed(settings, invite):
        # La page de connexion demande le lien d'invitation ; ce lien-ci reste utilisable
        return RedirectResponse(f"{base}/#/connexion", status_code=303)
    row = session.scalar(select(LoginToken).where(LoginToken.token_hash == digest(token)))
    if row is None or row.used_at is not None or aware(row.expires_at) < now():
        user = session.get(User, row.user_id) if row else None
        membership = membership_for(session, user) if user else None
        reason = "lien inconnu" if row is None else "lien déjà utilisé ou expiré"
        record(
            session,
            "failure",
            request=request,
            tenant_id=membership.tenant_id if membership else None,
            user=user,
            method="lien",
            detail=reason,
        )
        session.commit()
        return RedirectResponse(f"{base}/#/connexion?lien=expire", status_code=303)
    row.used_at = now()
    user = session.get(User, row.user_id)
    membership = membership_for(session, user) if user else None
    if user is not None and sso_required_for(session, settings, membership, user.email):
        # Lien émis avant que la connexion unique devienne obligatoire
        session.commit()
        return RedirectResponse(f"{base}/#/connexion?sso=obligatoire", status_code=303)
    if not usable(session, membership):
        record(
            session,
            "failure",
            request=request,
            tenant_id=membership.tenant_id if membership else None,
            user=user,
            method="lien",
            detail="accès expiré ou retiré",
        )
        session.commit()
        return RedirectResponse(f"{base}/#/connexion?lien=expire", status_code=303)
    tenant = session.get(Tenant, membership.tenant_id)
    if asked_at_login(settings, tenant, user):
        # Second facteur (lot EK) : une session d'attente, qui n'ouvre que la saisie du code
        cookie = open_session(
            session, settings, membership, request, "lien par courriel", factor="pending"
        )
        session.commit()
        response = RedirectResponse(f"{base}/#/connexion?code=1", status_code=303)
        set_cookie(response, settings, cookie)
        return response
    cookie = open_session(session, settings, membership, request, "lien par courriel")
    # Plusieurs organisations : l'écran de choix avant tout écran d'une organisation
    several = len(organisations_of(session, user.id)) > 1
    session.commit()
    target = "choix" if several else "accueil"
    response = RedirectResponse(f"{base}/#/?{target}", status_code=303)
    set_cookie(response, settings, cookie)
    return response


def pending_session(session, request: Request) -> tuple[UserSession, User, Membership]:
    """Session d'attente du second facteur (après un lien), sa personne et son appartenance ;
    401 si elle est expirée ou si l'accès ne vaut plus (code ou passkey, 0.7.0)."""
    token = request.cookies.get(COOKIE)
    row = (
        session.scalar(select(UserSession).where(UserSession.token_hash == digest(token)))
        if token
        else None
    )
    if row is None or row.factor != "pending" or aware(row.expires_at) < now():
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Connexion expirée : demandez un nouveau lien"
        )
    user = session.get(User, row.user_id)
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == row.tenant_id, Membership.user_id == row.user_id
        )
    )
    if user is None or not usable(session, membership):
        session.delete(row)
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Accès expiré ou retiré")
    assert user is not None and membership is not None
    return row, user, membership


@router.post("/second-factor", response_model=MeOut)
def second_factor_login(
    body: CodeIn,
    request: Request,
    response: Response,
    session: SystemSession,
    settings: SettingsDep,
) -> MeOut:
    """Fin de la connexion : le code de l'application (ou un code de secours) remplace la session
    d'attente par une vraie session."""
    row, user, membership = pending_session(session, request)
    attempt(session, request, user)
    factor = verify_code(settings, user, body.code)
    if factor is None:
        refuse(session, request, row.tenant_id, user, "code incorrect")
    method = "lien par courriel + " + ("code de secours" if factor == "recovery" else "code")
    session.delete(row)
    cookie = open_session(session, settings, membership, request, method, factor=factor)
    session.commit()
    set_cookie(response, settings, cookie)
    tenant = session.get(Tenant, membership.tenant_id)
    actor = load_actor(session, membership)
    ctx = Context(
        session=session,
        tenant=tenant,
        user=user,
        membership=membership,
        actor=actor,
        factor=factor,
    )
    return me_out(ctx, settings)


@router.get("/personas", response_model=list[PersonaOut])
def personas(
    session: SystemSession, settings: SettingsDep, invite: InviteCookie = None
) -> list[PersonaOut]:
    """Démonstration : les profils proposés à la connexion, pour voir l'outil sous chaque angle."""
    if not settings.demo_login:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Connexion de démonstration désactivée")
    require_demo_access(settings, invite)
    # Toutes les organisations de démonstration : la commune d'abord, puis la petite structure
    demos = session.scalars(select(Tenant).where(Tenant.is_demo).order_by(Tenant.created_at)).all()
    if not demos:
        return []
    position = {d.id: i for i, d in enumerate(demos)}
    names = {d.id: d.name for d in demos}
    hidden = {d.id: hidden_of(d) for d in demos}
    memberships = session.scalars(
        select(Membership).where(Membership.tenant_id.in_(position), Membership.active)
    ).all()
    order = {AccountType.member: 0, AccountType.guest: 1, AccountType.vendor: 2}
    # Seules les personnes de la graine : pas les comptes d'essai des visiteurs (audit A07)
    from demo.seed import DEMO_DOMAIN, RECOMMENDED, TRAINEES, reference_emails
    from demo.seed_company_en import NAME as EN_NAME

    reference = reference_emails()
    out = []
    for m in memberships:
        if m.user.email.lower() not in reference:
            continue
        actor = load_actor(session, m)
        if not actor.valid(date.today()):
            continue
        top = highest(g.role for g in actor.grants)
        rank = list(ROLE_LABEL).index(top) if top else len(ROLE_LABEL)
        trainee = m.user.name in TRAINEES and m.user.email.lower().endswith("@" + DEMO_DOMAIN)
        out.append(
            (
                position[m.tenant_id],
                order[m.account_type],
                rank,
                m.user.name,
                PersonaOut(
                    user=UserOut.model_validate(m.user),
                    account_type=m.account_type,
                    company=m.company.name if m.company else None,
                    summary=describe(
                        session, actor, m, "en" if names[m.tenant_id] == EN_NAME else "fr"
                    ),
                    organisation=names[m.tenant_id],
                    preset=preset_of(hidden[m.tenant_id]),
                    recommended=RECOMMENDED.get(m.user.email.lower()),
                    group="formation" if trainee else None,
                    practice=TRAINEES.get(m.user.name) if trainee else None,
                    lang="en" if names[m.tenant_id] == EN_NAME else "fr",
                ),
            )
        )
    return [p for *_, p in sorted(out, key=lambda t: t[:4])]


@router.post("/demo", response_model=MeOut)
def demo_login(
    body: DemoLoginIn,
    request: Request,
    response: Response,
    session: SystemSession,
    settings: SettingsDep,
    invite: InviteCookie = None,
) -> MeOut:
    """Démonstration : se connecter directement sous un profil, sans courriel."""
    if not settings.demo_login:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Connexion de démonstration désactivée")
    require_demo_access(settings, invite)
    user = session.get(User, body.user_id)
    membership = membership_for(session, user) if user else None
    tenant = session.get(Tenant, membership.tenant_id) if membership else None
    # Seuls les profils d'une organisation de démonstration : jamais un compte réel
    if membership is None or tenant is None or not tenant.is_demo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profil inconnu")
    actor = load_actor(session, membership)
    if not actor.valid(date.today()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Accès expiré ou retiré")
    _close(session, request.cookies.get(COOKIE))
    cookie = open_session(session, settings, membership, request, "démonstration")
    # Visite par lien personnel (rc.19) : le profil ouvert, rien de ce qui y est fait
    who = tester(settings, invite)
    if who is not None and who.startswith(PREFIX):
        record_visit(session, who.removeprefix(PREFIX), user.name, settings)
    session.commit()
    set_cookie(response, settings, cookie)
    tenant = session.get(Tenant, membership.tenant_id)
    ctx = Context(session=session, tenant=tenant, user=user, membership=membership, actor=actor)
    return me_out(ctx, settings)


@router.get("/me", response_model=MeOut)
def me(ctx: Ctx, settings: SettingsDep) -> MeOut:
    return me_out(ctx, settings)


def _close(session, token: str | None, request: Request | None = None) -> None:
    if token:
        row = session.scalar(select(UserSession).where(UserSession.token_hash == digest(token)))
        if row is not None:
            if request is not None:
                record(
                    session,
                    "logout",
                    request=request,
                    tenant_id=row.tenant_id,
                    user=session.get(User, row.user_id),
                )
            session.delete(row)


@router.put("/me/language", response_model=MeOut)
def set_language(body: LanguageIn, ctx: Ctx, settings: SettingsDep) -> MeOut:
    """Langue du compte (lot LA, rc.21). En démonstration, un profil sert à plusieurs visiteurs :
    rien n'est enregistré, la langue reste celle du navigateur."""
    if not ctx.tenant.is_demo:
        ctx.user.language = body.language
        ctx.session.commit()
    return me_out(ctx, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, session: SystemSession) -> Response:
    _close(session, request.cookies.get(COOKIE), request)
    session.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE, path="/")
    return response


def ensure_admin(session, settings: Settings) -> None:
    """Installation réelle : crée l'organisation et son premier administrateur s'ils manquent.

    Ensuite, l'administrateur ajoute les membres depuis l'écran Équipage et reçoit son lien de
    connexion avec son adresse.
    """
    if not settings.admin_email:
        return
    tenant = session.scalars(
        select(Tenant).where(Tenant.is_demo.is_(False)).order_by(Tenant.created_at)
    ).first()
    if tenant is None:
        # Taille et secteur demandés à l'administration dans ses premiers pas (0.6.0, P1)
        tenant = Tenant(
            name=settings.organisation, hidden_modules=initial_hidden(None), size=TO_CHOOSE
        )
        session.add(tenant)
        session.flush()
        from app.organisation.setup import first_portfolio

        first_portfolio(session, tenant)
    email = settings.admin_email.strip().lower()
    user = session.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        user = User(email=email, name=settings.admin_name)
        session.add(user)
        session.flush()
    exists = session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    if exists is None:
        session.add(
            Membership(tenant_id=tenant.id, user_id=user.id, account_type=AccountType.member)
        )
        session.add(
            RoleAssignment(
                tenant_id=tenant.id, user_id=user.id, scope=Scope.tenant, role=Role.admin
            )
        )
    session.commit()


@router.post("/organisation", response_model=MeOut)
def switch_organisation(
    body: OrganisationSwitch,
    request: Request,
    response: Response,
    ctx: Ctx,
    settings: SettingsDep,
) -> MeOut:
    """Changer d'organisation (audit T-05) : une nouvelle session, dans l'autre organisation.

    La session actuelle est fermée ; rien de l'organisation quittée ne passe dans l'autre.
    """
    if body.tenant_id not in {i for i, _ in ctx.organisations}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
    if ctx.factor == "sso" and body.tenant_id != ctx.tenant.id:
        # La connexion unique ne vaut que pour l'organisation de son fournisseur : l'autre
        # organisation demande sa propre connexion (verrou entre organisations)
        raise forbidden(
            "Connectez-vous à cette organisation : la connexion unique ne vaut que pour la sienne"
        )
    user_id = ctx.user.id
    with system_scope(ctx.session):
        membership = ctx.session.scalar(
            select(Membership).where(
                Membership.tenant_id == body.tenant_id, Membership.user_id == user_id
            )
        )
        if membership is None or not usable(ctx.session, membership):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
        _close(ctx.session, request.cookies.get(COOKIE))
        # Le second facteur passé (ou la connexion unique) vaut pour la nouvelle session
        cookie = open_session(
            ctx.session,
            settings,
            membership,
            request,
            "changement d'organisation",
            factor=ctx.factor if ctx.factor != "pending" else None,
        )
        tenant = ctx.session.get(Tenant, body.tenant_id)
        ctx.session.commit()
    set_cookie(response, settings, cookie)
    scope(ctx.session, tenant.id)
    actor = load_actor(ctx.session, membership)
    new = Context(
        session=ctx.session,
        tenant=tenant,
        user=membership.user,
        membership=membership,
        actor=actor,
        organisations=ctx.organisations,
        factor=ctx.factor,
        second_factor_enroll_due=enroll_due(
            settings, tenant, membership.user, ctx.factor if ctx.factor != "pending" else None, None
        ),
    )
    return me_out(new, settings)


@router.get("/security-journal")
def security_journal(ctx: Ctx) -> list[dict]:
    """Journal de sécurité et de conformité publié par l'équipe Setlines (lot CK) : ce qui a été
    appliqué, quand et pourquoi. Lisible par toute personne connectée. Depuis la rc.21.1 (lot SB),
    il vient du dépôt (`app/publie/securite.md`) ; les notes saisies avant suivent."""
    from app.core.i18n import lang_of
    from app.platform import published
    from app.platform.platform import notes

    own = [{**n, "id": str(n["id"]), "source": "depot"} for n in published.notes(lang_of(ctx.user))]
    legacy = [{**n.model_dump(), "source": "console"} for n in notes(ctx.session)]
    return own + legacy


@router.get("/product-roadmap")
def product_roadmap(ctx: Ctx) -> list[dict]:
    """Feuille de route du produit (lot CO), publiée par l'équipe Setlines : en cours, prévu,
    livré. Lisible par toute personne connectée. Depuis la rc.21.1 (lot SB), elle vient du dépôt
    (`app/publie/feuille-de-route.md`) ; les éléments saisis avant suivent."""
    from app.core.i18n import lang_of
    from app.platform import published
    from app.platform.platform import roadmap

    own = [
        {**r, "id": str(r["id"]), "source": "depot"} for r in published.roadmap(lang_of(ctx.user))
    ]
    legacy = [{**r.model_dump(mode="json"), "source": "console"} for r in roadmap(ctx.session)]
    return own + legacy
