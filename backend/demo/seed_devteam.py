"""Équipes de développement dans les démonstrations (0.3.1, N29) : dépôt de code relié et comptes
de stagiaires, avec des données factices.

Aucun appel réseau : les dépôts pointent vers des adresses d'exemple (`.example`, réservées),
les références (commits, demandes de fusion, tickets) sont écrites en base, comme le ferait une
lecture du dépôt, et le jeton est absent. Le lien avec le dépôt de code est actif dans ces
organisations (démonstration, essai) tant que l'activation par licence n'existe pas.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccountType,
    CodeLink,
    CodeRef,
    CodeRepo,
    Membership,
    Project,
    Role,
    RoleAssignment,
    Scope,
    Task,
    Tenant,
    TrainingAccount,
    User,
)

#: (tâche, type, identifiant, titre, état, il y a combien de jours) ; `{ref}` devient la référence
Refs = list[tuple[str, str, str, str, str | None, int]]


def seed_code_link(
    session: Session,
    tenant: Tenant,
    project_name: str,
    *,
    kind: str,
    name: str,
    url: str,
    refs: Refs,
    today: date,
) -> CodeRepo | None:
    """Relie un projet à un dépôt fictif et y pose des références sur ses tâches. Sans effet si
    le projet ou les tâches n'existent pas (jeu en place) ou si le dépôt est déjà déclaré."""
    from app.agile.task_refs import task_ref

    t = tenant.id
    project = session.scalar(
        select(Project).where(Project.tenant_id == t, Project.name == project_name)
    )
    if project is None:
        return None
    if session.scalar(select(CodeRepo).where(CodeRepo.tenant_id == t, CodeRepo.url == url)):
        return None
    tenant.code_link_enabled = True
    repo = CodeRepo(
        id=uuid.uuid4(),
        tenant_id=t,
        kind=kind,
        name=name,
        url=url,
        allow_private=False,
        last_sync_at=datetime.combine(today, datetime.min.time(), UTC) + timedelta(hours=8),
    )
    session.add(repo)
    session.flush()
    session.add(CodeLink(id=uuid.uuid4(), tenant_id=t, project_id=project.id, repo_id=repo.id))
    tasks = {
        task.name: task
        for task in session.scalars(select(Task).where(Task.project_id == project.id))
    }
    for task_name, ref_kind, external_id, title, state, ago in refs:
        task = tasks.get(task_name)
        if task is None:
            continue
        base = url.rstrip("/")
        path = {"commit": "commit", "merge_request": "pulls", "issue": "issues"}[ref_kind]
        session.add(
            CodeRef(
                id=uuid.uuid4(),
                tenant_id=t,
                repo_id=repo.id,
                task_id=task.id,
                kind=ref_kind,
                external_id=external_id,
                title=title.replace("{ref}", task_ref(task.id)),
                url=f"{base}/{path}/{external_id.lstrip('#')}",
                state=state,
                occurred_at=datetime.combine(today - timedelta(days=ago), datetime.min.time(), UTC)
                + timedelta(hours=15),
            )
        )
    session.flush()
    return repo


def seed_training(
    session: Session,
    tenant: Tenant,
    domain: str,
    session_name: str,
    groups: dict[str, int],
) -> int:
    """Une session de formation d'exemple : des comptes de stagiaires par profil (reader,
    contributor, manager), sans lien de connexion. Renvoie le nombre de comptes créés."""
    t = tenant.id
    if session.scalar(
        select(TrainingAccount).where(
            TrainingAccount.tenant_id == t, TrainingAccount.session_name == session_name
        )
    ):
        return 0
    labels = {"reader": "lecteur", "contributor": "contributeur", "manager": "responsable"}
    created = 0
    for role, count in groups.items():
        for number in range(1, count + 1):
            email = f"stagiaire.{labels[role]}.{number}@{domain}"
            user = session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    email=email,
                    name=f"Stagiaire {labels[role]} {number} ({session_name})"[:120],
                    title="Formation",
                )
                session.add(user)
                session.flush()
            session.add(Membership(tenant_id=t, user_id=user.id, account_type=AccountType.member))
            session.add(
                RoleAssignment(tenant_id=t, user_id=user.id, scope=Scope.tenant, role=Role(role))
            )
            session.add(
                TrainingAccount(
                    id=uuid.uuid4(),
                    tenant_id=t,
                    session_name=session_name,
                    role=role,
                    user_id=user.id,
                )
            )
            created += 1
    session.flush()
    return created
