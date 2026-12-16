"""Équipage d'un projet (Crew) et administration de l'organisation (section 8 bis).

- Équipage : qui a un rôle sur le projet et d'où vient ce rôle ; invitations d'extérieurs
  (invités, prestataires) ; éléments du planning confiés à une entreprise.
- Administration : personnes, rôles sur l'organisation, sièges, journal global.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import replace as with_values
from datetime import date

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.core.access import CEILING, LEVEL, Seat, capped, highest, seat_of
from app.core.auth import Context, Ctx, SettingsDep, load_actor, login_link, send_mail
from app.core.i18n import lang_of, translate
from app.core.i18n import t as say
from app.core.refusals import Refusal, invalid
from app.identity.account import ACCOUNT_LABEL
from app.identity.profile_summary import ROLE_LABEL
from app.models import (
    AccountType,
    ActivityLog,
    Company,
    CompanyKind,
    Membership,
    OrgUnit,
    Portfolio,
    Project,
    Request,
    Role,
    RoleAssignment,
    Scope,
    TaskKind,
    Team,
    User,
)
from app.organisation.joining import ask_consent, attach, reopen, shown_name, waiting, withdraw
from app.projects.projects import forbidden, log, project_for
from app.schemas import (
    CompanyOut,
    CompanyShare,
    CompanyTasksIn,
    CrewIn,
    CrewMember,
    CrewOut,
    CrewUserOut,
    DirectoryOut,
    GlobalActivityOut,
    InviteIn,
    InviteOut,
    MemberIn,
    NamedRef,
    PersonOut,
    PersonPatch,
    SeatsOut,
    UserOut,
)

router = APIRouter(prefix="/api", tags=["équipage"])


# --- Équipage d'un projet ---


def _sources(ctx: Context, project: Project) -> dict[tuple[Scope, uuid.UUID | None], str]:
    """Périmètres qui couvrent le projet, avec leur libellé (« Ce projet », « Programme X »…)."""
    session = ctx.session
    place = ctx.directory.place(project.id)
    labels: dict[tuple[Scope, uuid.UUID | None], str] = {}
    for i, pid in enumerate(place.project_ids):
        labels[(Scope.project, pid)] = (
            "Ce projet" if i == 0 else f"Programme {session.get(Project, pid).name}"
        )
    if place.portfolio_id:
        labels[(Scope.portfolio, place.portfolio_id)] = (
            f"Portefeuille {session.get(Portfolio, place.portfolio_id).name}"
        )
    for unit_id in place.org_unit_ids:
        labels[(Scope.org_unit, unit_id)] = session.get(OrgUnit, unit_id).name
    labels[(Scope.tenant, None)] = "Toute l'organisation"
    return labels


def crew_out(ctx: Context, project: Project) -> CrewOut:
    session = ctx.session
    access = ctx.access(project.id)
    labels = _sources(ctx, project)
    memberships = {
        m.user_id: m
        for m in session.scalars(select(Membership).where(Membership.tenant_id == ctx.tenant.id))
    }
    rows = session.scalars(
        select(RoleAssignment).where(RoleAssignment.tenant_id == ctx.tenant.id)
    ).all()
    members: list[CrewMember] = []
    # D10 : le demandeur du projet, suivi en contributeur, en est le référent métier
    requesters = set(
        session.scalars(
            select(Request.requester_id).where(
                Request.tenant_id == ctx.tenant.id, Request.project_id == project.id
            )
        )
    )
    for r in rows:
        source = labels.get((r.scope, r.scope_id))
        if source is None:
            continue
        m = memberships.get(r.user_id) if r.user_id else None
        if r.user_id and m is None:
            continue
        here = r.scope == Scope.project and r.scope_id == project.id
        # Invité extérieur (client lecteur) : l'équipe du projet seule, sans courriel (R1, 0.2.1)
        if access.external_view and not here:
            continue
        user = CrewUserOut.model_validate(r.user) if r.user else None
        if user and m is not None and m.invited_at is not None:
            # Invitation pas encore prise : le nom saisi, rien du compte (1.0.4)
            user.name, user.title = shown_name(m), None
        if user and access.external_view:
            user.email = None
        members.append(
            CrewMember(
                assignment_id=r.id,
                user=user,
                team=NamedRef(id=r.team.id, name=r.team.name) if r.team else None,
                account_type=m.account_type if m else None,
                company=CompanyOut.model_validate(m.company) if m and m.company else None,
                expires_on=m.expires_on if m else None,
                # Le rôle affiché est le rôle effectif : plafonné par le type de compte
                role=capped(r.role, m.account_type) if m else r.role,
                source=source,
                removable=here and access.can_manage_team,
                business_referent=bool(
                    here and r.user_id in requesters and r.role == Role.contributor
                ),
            )
        )
    order = list(labels.values())
    members.sort(key=lambda c: (order.index(c.source), -LEVEL[c.role], _name(c)))
    shares: dict[uuid.UUID, list[uuid.UUID]] = {}
    for t in project.tasks:
        if t.company_id:
            shares.setdefault(t.company_id, []).append(t.id)
    companies = [
        CompanyShare(company=CompanyOut.model_validate(session.get(Company, cid)), task_ids=ids)
        for cid, ids in shares.items()
    ]
    companies.sort(key=lambda c: c.company.name)
    return CrewOut(
        visibility=project.visibility,
        can_manage=access.can_manage_team,
        members=members,
        companies=companies,
    )


def _name(c: CrewMember) -> str:
    return c.user.name if c.user else c.team.name if c.team else ""


def _crew_project(ctx: Context, project_id: uuid.UUID, manage: bool = False) -> Project:
    """L'équipage se consulte par les membres et les invités, se gère par le responsable."""
    project, access = project_for(ctx, project_id, "team" if manage else "read")
    if access.vendor_view:
        raise forbidden("L'équipe du projet n'est pas partagée avec les prestataires")
    return project


def _check_grantable(ctx: Context, project_id: uuid.UUID, role: Role) -> None:
    """On ne donne pas plus que ce qu'on a : un responsable donne au plus « Responsable »."""
    own = ctx.access(project_id).role
    if own is None or LEVEL[role] > LEVEL[own]:
        raise forbidden("Vous ne pouvez pas donner un rôle supérieur au vôtre")


@router.get("/projects/{project_id}/crew", response_model=CrewOut)
def read_crew(project_id: uuid.UUID, ctx: Ctx) -> CrewOut:
    return crew_out(ctx, _crew_project(ctx, project_id))


@router.post("/projects/{project_id}/crew", response_model=CrewOut, status_code=201)
def add_to_crew(project_id: uuid.UUID, body: CrewIn, ctx: Ctx) -> CrewOut:
    project = _crew_project(ctx, project_id, manage=True)
    _check_grantable(ctx, project.id, body.role)
    session = ctx.session
    if body.user_id:
        membership = session.scalar(
            select(Membership).where(
                Membership.tenant_id == ctx.tenant.id, Membership.user_id == body.user_id
            )
        )
        # Invitation pas encore acceptée : personne inconnue, comme pour planifier (1.0.4)
        if membership is None or waiting(membership):
            raise invalid("Personne inconnue", field="user_id")
        ceiling = CEILING[membership.account_type]
        if LEVEL[body.role] > LEVEL[ceiling]:
            raise Refusal(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "member.role_above_ceiling",
                "Un compte {account_label} est au plus {role_label}",
                {
                    "account_label": ACCOUNT_LABEL[membership.account_type].lower(),
                    "role_label": ROLE_LABEL[ceiling].lower(),
                },
            )
        who = shown_name(membership)
    else:
        team = session.get(Team, body.team_id)
        if team is None or team.tenant_id != ctx.tenant.id:
            raise invalid("Équipe inconnue", field="team_id")
        who = f"équipe {team.name}"
    existing = session.scalar(
        select(RoleAssignment).where(
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id == project.id,
            RoleAssignment.user_id == body.user_id
            if body.user_id
            else RoleAssignment.team_id == body.team_id,
        )
    )
    if existing is not None:
        before = existing.role
        existing.role = body.role
        summary = f"Équipe : {who}, {ROLE_LABEL[before].lower()} → {ROLE_LABEL[body.role].lower()}"
    else:
        session.add(
            RoleAssignment(
                tenant_id=ctx.tenant.id,
                user_id=body.user_id,
                team_id=body.team_id,
                scope=Scope.project,
                scope_id=project.id,
                role=body.role,
            )
        )
        summary = f"Équipe : {who} ajouté comme {ROLE_LABEL[body.role].lower()}"
    # Un seul « Responsable » (audit administrateur, C26) : le rôle donné à une personne remplace
    # le nom affiché en tête de fiche s'il est vide ou s'il est celui de qui le donne (le créateur)
    if (
        body.user_id
        and body.role == Role.manager
        and (not project.manager or project.manager == ctx.user.name)
        and project.manager != who
    ):
        project.manager = who
        summary += f" ; responsable affiché : {who}"
    log(ctx, project, "crew", summary)
    session.flush()
    ctx.reset()
    return crew_out(ctx, project)


@router.delete("/projects/{project_id}/crew/{assignment_id}", response_model=CrewOut)
def remove_from_crew(project_id: uuid.UUID, assignment_id: uuid.UUID, ctx: Ctx) -> CrewOut:
    project = _crew_project(ctx, project_id, manage=True)
    row = ctx.session.get(RoleAssignment, assignment_id)
    if row is None or row.scope != Scope.project or row.scope_id != project.id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Ce rôle n'est pas donné sur ce projet : retirez-le à sa source",
        )
    if row.user_id == ctx.user.id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Vous ne pouvez pas vous retirer vous-même"
        )
    who = row.user.name if row.user else f"équipe {row.team.name}"
    ctx.session.delete(row)
    log(ctx, project, "crew", f"Équipe : {who} retiré")
    ctx.session.flush()
    ctx.reset()
    return crew_out(ctx, project)


@router.post("/projects/{project_id}/invite", response_model=InviteOut, status_code=201)
def invite(project_id: uuid.UUID, body: InviteIn, ctx: Ctx, settings: SettingsDep) -> InviteOut:
    """Invite un extérieur sur le projet : un invité (partenaire) ou un prestataire."""
    project = _crew_project(ctx, project_id, manage=True)
    session = ctx.session
    if body.account_type == AccountType.member:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Les membres de l'organisation s'ajoutent depuis l'administration",
        )
    from app.platform.quotas import check_members

    check_members(ctx)
    if body.expires_on <= date.today():
        raise invalid("La fin d'accès doit être dans le futur", field="expires_on")
    role = capped(body.role, body.account_type)
    _check_grantable(ctx, project.id, role)

    kind = CompanyKind.supplier if body.account_type == AccountType.vendor else CompanyKind.partner
    company_name = body.company_name.strip()
    company = session.scalar(
        select(Company).where(
            Company.tenant_id == ctx.tenant.id,
            func.lower(Company.name) == company_name.lower(),
        )
    )
    if company is None:
        company = Company(tenant_id=ctx.tenant.id, kind=kind, name=company_name)
        session.add(company)
        session.flush()

    email = body.email.strip().lower()
    user = session.scalar(select(User).where(func.lower(User.email) == email))
    new = user is None
    if user is None:
        user = User(email=email, name=body.name.strip())
        session.add(user)
        session.flush()
    membership = session.scalar(
        select(Membership).where(
            Membership.tenant_id == ctx.tenant.id, Membership.user_id == user.id
        )
    )
    asked = False
    if membership is None:
        # Compte déjà ouvert ailleurs : rattaché seulement après son accord (1.0.4, C1 bis)
        membership = attach(
            ctx,
            settings,
            user,
            body.name,
            body.account_type,
            company_id=company.id,
            expires_on=body.expires_on,
            new=new,
        )
    elif membership.account_type != body.account_type:
        raise Refusal(
            status.HTTP_409_CONFLICT,
            "member.account_exists",
            "{name} a déjà un compte {account_label}",
            {
                "name": shown_name(membership),
                "account_label": ACCOUNT_LABEL[membership.account_type].lower(),
            },
        )
    else:
        # Une nouvelle invitation prolonge l'accès et le réactive (jamais sans son accord)
        asked = reopen(ctx, settings, membership)
        membership.company_id = company.id
        if membership.expires_on is None or membership.expires_on < body.expires_on:
            membership.expires_on = body.expires_on

    existing = session.scalar(
        select(RoleAssignment).where(
            RoleAssignment.user_id == user.id,
            RoleAssignment.scope == Scope.project,
            RoleAssignment.scope_id == project.id,
        )
    )
    if existing is None:
        session.add(
            RoleAssignment(
                tenant_id=ctx.tenant.id,
                user_id=user.id,
                scope=Scope.project,
                scope_id=project.id,
                role=role,
            )
        )
    else:
        existing.role = role

    if body.task_ids:
        _share(project, company.id, body.task_ids, replace=False)

    label = ACCOUNT_LABEL[body.account_type].lower()
    log(
        ctx,
        project,
        "crew",
        f"Invitation : {shown_name(membership)} ({label}, {company.name}), "
        f"{ROLE_LABEL[role].lower()} jusqu'au {body.expires_on:%d/%m/%Y}",
    )
    if waiting(membership):
        if not asked:
            ask_consent(ctx, settings, user)
        ctx.reset()
        return InviteOut(crew=crew_out(ctx, project), link=None)
    link = login_link(session, settings, user)
    session.commit()  # commit volontaire : durable avant le courriel d'invitation
    lang = lang_of(user)  # sans langue de compte : celle de l'écran qui invite (lot LB)
    send_mail(
        settings,
        user.email,
        say(
            lang,
            "{inviter} vous invite sur le projet « {project} »",
            inviter=ctx.user.name,
            project=project.name,
        ),
        say(
            lang,
            "Bonjour {name},\n\n{inviter} vous invite à suivre le projet « {project} » dans "
            "Setlines, jusqu'au {day}.\n\nPour vous connecter (lien valable {minutes} minutes) :"
            "\n{link}\n\nEnsuite, demandez un nouveau lien depuis la page de connexion avec votre "
            "adresse.",
            name=user.name,
            inviter=ctx.user.name,
            project=project.name,
            day=f"{body.expires_on:%d/%m/%Y}",
            minutes=settings.login_link_minutes,
            link=link,
        ),
    )
    ctx.reset()
    return InviteOut(crew=crew_out(ctx, project), link=link if settings.demo_login else None)


def _share(project: Project, company_id: uuid.UUID, task_ids, replace: bool) -> None:
    wanted = set(task_ids)
    tasks = {t.id: t for t in project.tasks}
    unknown = wanted - tasks.keys()
    if unknown:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément du planning introuvable")
    for t in project.tasks:
        if t.id in wanted:
            if t.kind != TaskKind.task:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "Seules des tâches se confient"
                )
            t.company_id, t.vendor = company_id, True
        elif replace and t.company_id == company_id:
            t.company_id, t.vendor = None, False


@router.put("/projects/{project_id}/companies/{company_id}/tasks", response_model=CrewOut)
def share_tasks(
    project_id: uuid.UUID, company_id: uuid.UUID, body: CompanyTasksIn, ctx: Ctx
) -> CrewOut:
    """Les tâches confiées à une entreprise : ses prestataires les voient et les mettent à jour."""
    project, _ = project_for(ctx, project_id, "edit")
    company = ctx.session.get(Company, company_id)
    if company is None or company.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entreprise inconnue")
    _share(project, company.id, body.task_ids, replace=True)
    log(ctx, project, "crew", f"Tâches confiées à {company.name} : {len(body.task_ids)}")
    ctx.session.flush()
    return crew_out(ctx, project)


@router.get("/directory", response_model=DirectoryOut)
def directory(ctx: Ctx) -> DirectoryOut:
    """Personnes et équipes de l'organisation, pour composer un équipage (membres seulement)."""
    ctx.require_member()
    session = ctx.session
    people = session.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == ctx.tenant.id, Membership.active)
        .order_by(User.name)
    ).all()
    teams = session.scalars(
        select(Team).where(Team.tenant_id == ctx.tenant.id).order_by(Team.name)
    ).all()
    return DirectoryOut(
        people=[UserOut.model_validate(u) for u in people],
        teams=[NamedRef(id=t.id, name=t.name) for t in teams],
    )


# --- Administration ---


def _people(ctx: Context) -> list[PersonOut]:
    session = ctx.session
    memberships = session.scalars(
        select(Membership).where(Membership.tenant_id == ctx.tenant.id)
    ).all()
    out = []
    for m in memberships:
        actor = load_actor(session, m)
        if waiting(m):
            # Montrée comme un compte neuf pas encore ouvert : ni « inactif » ni rien qui dise
            # que l'adresse existe ailleurs
            actor = with_values(actor, active=True)
        user = UserOut.model_validate(m.user)
        if m.invited_at is not None:
            # Invitation pas encore prise : rien du compte de la personne (1.0.4, C1 bis)
            user = UserOut(id=m.user_id, name=shown_name(m), email=m.user.email, title=None)
        out.append(
            PersonOut(
                membership_id=m.id,
                user=user,
                invited=m.invited_at is not None,
                account_type=m.account_type,
                company=CompanyOut.model_validate(m.company) if m.company else None,
                expires_on=m.expires_on,
                active=m.active or waiting(m),
                tenant_role=actor.tenant_role(),
                highest_role=capped(highest(g.role for g in actor.grants), m.account_type),
                projects=len({g.scope_id for g in actor.grants if g.scope == Scope.project}),
                seat=seat_of(actor, ctx.today),
                kerberos_name=None if m.invited_at is not None else m.kerberos_name,
            )
        )
    order = {Seat.paid: 0, Seat.reader: 1, Seat.guest: 2, Seat.vendor: 3, Seat.inactive: 4}
    out.sort(key=lambda p: (order[p.seat], p.user.name))
    return out


@router.get("/admin/people", response_model=list[PersonOut])
def list_people(ctx: Ctx) -> list[PersonOut]:
    ctx.require_admin()
    return _people(ctx)


@router.post("/admin/people", response_model=list[PersonOut], status_code=201)
def add_member(body: MemberIn, ctx: Ctx, settings: SettingsDep) -> list[PersonOut]:
    ctx.require_admin()
    from app.platform.quotas import check_members

    check_members(ctx)
    session = ctx.session
    email = body.email.strip().lower()
    user = session.scalar(select(User).where(func.lower(User.email) == email))
    new = user is None
    if user is None:
        user = User(email=email, name=body.name.strip(), title=body.title)
        session.add(user)
        session.flush()
    else:
        present = session.scalar(
            select(Membership).where(
                Membership.tenant_id == ctx.tenant.id, Membership.user_id == user.id
            )
        )
        if present is not None:
            raise Refusal(
                status.HTTP_409_CONFLICT,
                "member.already_member",
                "{name} fait déjà partie de l'organisation",
                {"name": shown_name(present)},
            )
    # Compte déjà ouvert ailleurs : rattaché seulement après son accord (1.0.4, C1 bis)
    membership = attach(ctx, settings, user, body.name, AccountType.member, new=new)
    if body.tenant_role:
        session.add(
            RoleAssignment(
                tenant_id=ctx.tenant.id, user_id=user.id, scope=Scope.tenant, role=body.tenant_role
            )
        )
    ctx.log("people", f"Membre ajouté : {shown_name(membership)}")
    if waiting(membership):
        ask_consent(ctx, settings, user)
        return _people(ctx)
    link = login_link(session, settings, user)
    session.commit()  # commit volontaire : durable avant le courriel
    lang = lang_of(user)
    send_mail(
        settings,
        user.email,
        say(lang, "Bienvenue dans Setlines ({organisation})", organisation=ctx.tenant.name),
        say(
            lang,
            "Bonjour {name},\n\nVotre compte Setlines est ouvert. Pour vous connecter (lien "
            "valable {minutes} minutes, une seule fois) :\n{link}\n\nEnsuite, demandez un nouveau "
            "lien depuis la page de connexion avec votre adresse.",
            name=user.name,
            link=link,
            minutes=settings.login_link_minutes,
        ),
    )
    return _people(ctx)


def _last_admin(ctx: Context, membership: Membership) -> bool:
    admins = ctx.session.scalars(
        select(RoleAssignment.user_id).where(
            RoleAssignment.tenant_id == ctx.tenant.id,
            RoleAssignment.scope == Scope.tenant,
            RoleAssignment.role == Role.admin,
        )
    ).all()
    return set(admins) == {membership.user_id}


@router.patch("/admin/people/{membership_id}", response_model=list[PersonOut])
def update_person(
    membership_id: uuid.UUID, body: PersonPatch, ctx: Ctx, settings: SettingsDep
) -> list[PersonOut]:
    ctx.require_admin()
    session = ctx.session
    m = session.get(Membership, membership_id)
    if m is None or m.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne inconnue")
    changes = []
    removing_admin = (
        body.active is False
        or body.clear_tenant_role
        or (body.tenant_role is not None and body.tenant_role != Role.admin)
    )
    if removing_admin and _last_admin(ctx, m):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Il faut garder au moins un administrateur"
        )
    # Une invitation en attente se montre active, comme une personne neuve (1.0.4) : la réactiver
    # ne change rien, la désactiver la retire ; réactiver une personne jamais venue et inscrite
    # ailleurs redemande son accord. Aucune réponse ne dit l'un ou l'autre cas.
    if body.active is not None and body.active != (m.active or waiting(m)):
        if body.active:
            reopen(ctx, settings, m)
        else:
            withdraw(m)
        changes.append("réactivé" if body.active else "désactivé")
    if body.expires_on is not None:
        m.expires_on = body.expires_on
        changes.append(f"accès jusqu'au {body.expires_on:%d/%m/%Y}")
    if body.tenant_role is not None or body.clear_tenant_role:
        if m.account_type != AccountType.member:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Invités et prestataires n'ont de rôle que projet par projet",
            )
        for row in session.scalars(
            select(RoleAssignment).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.user_id == m.user_id,
                RoleAssignment.scope == Scope.tenant,
            )
        ):
            session.delete(row)
        if body.tenant_role is not None and not body.clear_tenant_role:
            session.add(
                RoleAssignment(
                    tenant_id=ctx.tenant.id,
                    user_id=m.user_id,
                    scope=Scope.tenant,
                    role=body.tenant_role,
                )
            )
            changes.append(f"{ROLE_LABEL[body.tenant_role].lower()} sur toute l'organisation")
        else:
            changes.append("plus de rôle sur toute l'organisation")
    if changes:
        ctx.log("people", f"Droits de {shown_name(m)} : {', '.join(changes)}")
    session.flush()
    return _people(ctx)


@router.get("/admin/seats", response_model=SeatsOut)
def seats(ctx: Ctx, settings: SettingsDep) -> SeatsOut:
    """Compteur de sièges (proposition de facturation, section 8 bis)."""
    ctx.require_admin()
    people = _people(ctx)
    kinds = (Seat.paid, Seat.reader, Seat.guest, Seat.vendor, Seat.inactive)
    count = {s: sum(1 for p in people if p.seat == s) for s in kinds}
    paid = count[Seat.paid]
    return SeatsOut(
        paid=paid,
        readers=count[Seat.reader],
        guests=count[Seat.guest],
        guest_quota=math.floor(paid * settings.guest_quota_per_seat),
        vendors=count[Seat.vendor],
        vendor_quota=math.floor(paid * settings.vendor_quota_per_seat),
        inactive=count[Seat.inactive],
    )


@router.get("/admin/activity", response_model=list[GlobalActivityOut])
def global_activity(ctx: Ctx, limit: int = 100) -> list[GlobalActivityOut]:
    """Journal de toute l'organisation : modifications, connexions, invitations, droits."""
    ctx.require_admin()
    rows = ctx.session.execute(
        select(ActivityLog, Project.name)
        .outerjoin(Project, Project.id == ActivityLog.project_id)
        .where(ActivityLog.tenant_id == ctx.tenant.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(min(max(limit, 1), 500))
    ).all()
    lang = lang_of(ctx.user)  # journal écrit en français, relu dans la langue de chacun (1.1.3)
    return [
        GlobalActivityOut.model_validate(entry).model_copy(
            update={"project_name": name, "summary": translate(entry.summary, lang)}
        )
        for entry, name in rows
    ]
