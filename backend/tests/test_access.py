"""Moteur de droits : matrice des cas de la section 8 bis."""

import uuid
from datetime import date

from app.core.access import Actor, Grant, Place, Seat, access, capped, seat_of, strictest
from app.models import AccountType, Role, Scope, Visibility

TODAY = date(2027, 3, 1)
PROJECT, PROGRAM, PORTFOLIO, UNIT, OTHER = (uuid.uuid4() for _ in range(5))


def place(visibility=Visibility.open):
    return Place(
        project_ids=(PROJECT, PROGRAM),
        portfolio_id=PORTFOLIO,
        org_unit_ids=(UNIT,),
        visibility=visibility,
    )


def actor(*grants, kind=AccountType.member, **kw):
    return Actor(user_id=uuid.uuid4(), name="X", account_type=kind, grants=grants, **kw)


def g(scope, role, scope_id=None):
    return Grant(scope=scope, scope_id=scope_id, role=role)


def test_member_reads_open_projects_by_default():
    a = access(actor(), place(), TODAY)
    assert a.role == Role.reader and not a.can_edit and not a.can_see_amounts


def test_roles_apply_downwards_and_the_highest_wins():
    pilot = actor(g(Scope.portfolio, Role.pilot, PORTFOLIO), g(Scope.project, Role.reader, PROJECT))
    assert access(pilot, place(), TODAY).role == Role.pilot
    # un rôle sur le programme vaut pour ses sous-projets
    manager = actor(g(Scope.project, Role.manager, PROGRAM))
    assert access(manager, place(), TODAY).can_edit
    # un rôle ailleurs ne compte pas
    elsewhere = actor(g(Scope.project, Role.manager, OTHER), g(Scope.portfolio, Role.pilot, OTHER))
    assert access(elsewhere, place(), TODAY).role == Role.reader


def test_direction_scope_covers_its_portfolios():
    a = access(actor(g(Scope.org_unit, Role.pilot, UNIT)), place(), TODAY)
    assert a.can_rank and a.can_see_amounts


def test_restricted_keeps_the_team_and_upper_pilots_only():
    restricted = place(Visibility.restricted)
    assert access(actor(), restricted, TODAY).role is None
    upper_reader = actor(g(Scope.tenant, Role.contributor))
    assert access(upper_reader, restricted, TODAY).role is None
    assert access(actor(g(Scope.tenant, Role.pilot)), restricted, TODAY).role == Role.pilot
    team = actor(g(Scope.project, Role.contributor, PROJECT))
    assert access(team, restricted, TODAY).role == Role.contributor


def test_confidential_shows_a_masked_line_to_upper_pilots():
    confidential = place(Visibility.confidential)
    pilot = access(actor(g(Scope.tenant, Role.admin)), confidential, TODAY)
    assert pilot.role is None and pilot.masked and pilot.can_see_amounts and not pilot.can_read
    assert not access(actor(), confidential, TODAY).masked
    team = access(actor(g(Scope.project, Role.reader, PROJECT)), confidential, TODAY)
    assert team.can_read and not team.masked


def test_account_type_caps_roles():
    assert capped(Role.admin, AccountType.guest) == Role.manager
    assert capped(Role.manager, AccountType.vendor) == Role.contributor
    amo = actor(g(Scope.project, Role.manager, PROJECT), kind=AccountType.guest)
    assert access(amo, place(), TODAY).can_edit
    vendor = actor(g(Scope.project, Role.manager, PROJECT), kind=AccountType.vendor)
    a = access(vendor, place(), TODAY)
    assert a.role == Role.contributor and a.vendor_view
    assert not a.can_see_amounts and not a.can_see_risks and not a.can_check_milestones


def test_externals_see_nothing_without_a_project_role():
    for kind in (AccountType.guest, AccountType.vendor):
        assert access(actor(kind=kind), place(), TODAY).role is None
        # un rôle large donné par erreur à un externe ne lui ouvre pas le portefeuille
        assert access(actor(g(Scope.tenant, Role.pilot), kind=kind), place(), TODAY).role is None


def test_expired_or_inactive_accounts_lose_everything():
    grant = g(Scope.project, Role.manager, PROJECT)
    expired = actor(grant, kind=AccountType.guest, expires_on=date(2027, 2, 28))
    assert access(expired, place(), TODAY).role is None
    assert access(actor(grant, active=False), place(), TODAY).role is None
    still = actor(grant, kind=AccountType.guest, expires_on=TODAY)
    assert access(still, place(), TODAY).can_edit


def test_strictest_visibility_is_inherited():
    assert strictest([Visibility.open, Visibility.confidential]) == Visibility.confidential
    assert strictest([]) == Visibility.open


def test_seats():
    assert seat_of(actor(), TODAY) == Seat.reader
    assert seat_of(actor(g(Scope.project, Role.reader, PROJECT)), TODAY) == Seat.reader
    assert seat_of(actor(g(Scope.project, Role.contributor, PROJECT)), TODAY) == Seat.paid
    assert seat_of(actor(g(Scope.tenant, Role.admin)), TODAY) == Seat.paid
    assert seat_of(actor(kind=AccountType.guest), TODAY) == Seat.guest
    assert seat_of(actor(kind=AccountType.vendor), TODAY) == Seat.vendor
    assert seat_of(actor(g(Scope.tenant, Role.admin), active=False), TODAY) == Seat.inactive
