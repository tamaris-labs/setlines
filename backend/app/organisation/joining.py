"""Rattacher une personne à l'organisation (1.0.4, test d'intrusion 0.8.1, C1 bis).

Une adresse déjà inscrite dans une autre organisation du serveur n'est plus rattachée d'office :
l'appartenance naît **en attente de son accord** (`active` faux, `invited_at`), elle reçoit un
courriel qui l'invite à accepter, et rien ne lui est ouvert ici avant (`identity/joining.py`).

L'administration ne doit pas apprendre qu'une adresse existe ailleurs : une personne neuve et une
personne invitée se montrent de même, « invitation envoyée » sous le nom saisi, jusqu'à ce que la
première se connecte ou que la seconde accepte. Une adresse connue sans aucune organisation
(compte orphelin) est rattachée comme une personne neuve.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.core import background
from app.core.auth import Context, send_mail
from app.core.config import Settings
from app.core.elsewhere import elsewhere
from app.core.i18n import lang_of
from app.core.i18n import t as say
from app.models import AccountType, Membership, User


def attach(
    ctx: Context,
    settings: Settings,
    user: User,
    name: str,
    account_type: AccountType,
    *,
    company_id=None,
    expires_on: date | None = None,
    new: bool,
) -> Membership:
    """Appartenance nouvelle : ouverte pour un compte neuf (`new`) ou orphelin, en attente
    d'accord pour un compte qui a déjà une organisation ailleurs."""
    waiting = not new and elsewhere(ctx.session, user.id, ctx.tenant.id)
    membership = Membership(
        tenant_id=ctx.tenant.id,
        user_id=user.id,
        account_type=account_type,
        company_id=company_id,
        expires_on=expires_on,
        active=not waiting,
        awaiting_consent=waiting,
        invited_at=datetime.now(UTC),
        invited_name=name.strip()[:120] or None,
    )
    ctx.session.add(membership)
    ctx.session.flush()
    return membership


def waiting(membership: Membership) -> bool:
    """En attente de l'accord de la personne (compte déjà ouvert ailleurs)."""
    return bool(membership.awaiting_consent) and not membership.active


def reopen(ctx: Context, settings: Settings, membership: Membership) -> bool:
    """Réactiver une appartenance (réactivation, nouvelle invitation) : une personne jamais
    venue ici et inscrite ailleurs doit de nouveau donner son accord, comme à l'invitation ; sinon
    l'appartenance se rouvre. L'administration voit les deux cas pareils. Rend vrai si le
    courriel d'invitation vient de partir."""
    if membership.active or waiting(membership):
        return False
    if membership.invited_at is not None and elsewhere(
        ctx.session, membership.user_id, ctx.tenant.id
    ):
        membership.awaiting_consent = True
        ask_consent(ctx, settings, membership.user)
        return True
    membership.active = True
    return False


def withdraw(membership: Membership) -> None:
    """Désactiver : l'invitation en attente est retirée, « Accepter » n'y rouvre plus rien."""
    membership.active = False
    membership.awaiting_consent = False


def shown_name(membership: Membership) -> str:
    """Nom montré à l'organisation : celui qu'elle a saisi tant que l'invitation n'est pas
    prise, jamais celui du compte de la personne ailleurs."""
    if membership.invited_at is not None and membership.invited_name:
        return membership.invited_name
    return membership.user.name


def ask_consent(ctx: Context, settings: Settings, user: User) -> None:
    """Courriel d'invitation à accepter, sans lien de connexion : la personne se connecte comme
    d'habitude et accepte ou refuse depuis son espace."""
    lang = lang_of(user, fallback_to_request=False)
    to = user.email
    subject = say(lang, "Invitation à rejoindre « {organisation} »", organisation=ctx.tenant.name)
    text = say(
        lang,
        "Bonjour,\n\n« {organisation} » vous invite à rejoindre son espace dans Setlines. "
        "Rien ne vous y est ouvert sans votre accord : connectez-vous comme d'habitude, puis "
        "acceptez ou refusez l'invitation.\n\n{url}\n\nSi vous ne connaissez pas cette "
        "organisation, refusez-la.",
        organisation=ctx.tenant.name,
        url=settings.public_url,
    )
    background.mail(ctx.session, lambda: send_mail(settings, to, subject, text))
