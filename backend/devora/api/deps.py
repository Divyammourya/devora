"""FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from devora.api.container import Container
from devora.db.base import get_session
from devora.db.models import Project, Task
from devora.db.repositories import get_project, get_task

SessionDep = Annotated[Session, Depends(get_session)]


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


def project_or_404(session: Session, project_id: int) -> Project:
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Project {project_id} not found")
    return project


def task_or_404(session: Session, task_id: int) -> Task:
    task = get_task(session, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Task {task_id} not found")
    return task
