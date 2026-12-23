"""Thin repository helpers so routes never build queries inline."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from devora.db.models import Approval, Message, Project, Task, ToolInvocation


def slugify(name: str) -> str:
    """Lowercase, hyphenated, filesystem-safe slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "project"


def create_project(session: Session, name: str, root_path: str) -> Project:
    slug = slugify(name)
    base, n = slug, 1
    while session.scalar(select(Project).where(Project.slug == slug)):
        n += 1
        slug = f"{base}-{n}"
    project = Project(name=name, slug=slug, root_path=root_path)
    session.add(project)
    session.flush()
    return project


def list_projects(session: Session) -> list[Project]:
    return list(session.scalars(select(Project).order_by(Project.id.desc())))


def get_project(session: Session, project_id: int) -> Project | None:
    return session.get(Project, project_id)


def create_task(session: Session, project_id: int, goal: str) -> Task:
    task = Task(project_id=project_id, goal=goal)
    session.add(task)
    session.flush()
    return task


def get_task(session: Session, task_id: int) -> Task | None:
    return session.get(Task, task_id)


def add_message(session: Session, task_id: int, role: str, content: str) -> Message:
    message = Message(task_id=task_id, role=role, content=content)
    session.add(message)
    return message


def record_tool_call(
    session: Session,
    task_id: int,
    tool_name: str,
    arguments: str,
    status: str,
    summary: str,
    duration_ms: int,
) -> ToolInvocation:
    invocation = ToolInvocation(
        task_id=task_id,
        tool_name=tool_name,
        arguments=arguments,
        status=status,
        summary=summary[:4000],
        duration_ms=duration_ms,
    )
    session.add(invocation)
    return invocation


def create_approval(
    session: Session, task_id: int, action: str, details: str
) -> Approval:
    approval = Approval(task_id=task_id, action=action, details=details)
    session.add(approval)
    session.flush()
    return approval
