"""Project endpoints: create, list, index, and edit files."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from devora.api.deps import ContainerDep, SessionDep, project_or_404
from devora.db import repositories as repo
from devora.project_intelligence.indexer import ProjectIndexer
from devora.schemas.project import ProjectCreate, ProjectIndex, ProjectRead

router = APIRouter(prefix="/api/projects", tags=["projects"])


class FileRead(BaseModel):
    path: str
    content: str


class FileWrite(BaseModel):
    path: str
    content: str


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate, session: SessionDep, container: ContainerDep
) -> ProjectRead:
    """Register a project and create its workspace directory."""
    slug = repo.slugify(payload.name)
    root = container.settings.workspace_path / slug
    root.mkdir(parents=True, exist_ok=True)
    project = repo.create_project(session, payload.name, str(root))
    session.commit()
    return ProjectRead.model_validate(project)


@router.get("", response_model=list[ProjectRead])
def list_projects(session: SessionDep) -> list[ProjectRead]:
    return [ProjectRead.model_validate(p) for p in repo.list_projects(session)]


@router.get("/{project_id}", response_model=ProjectRead)
def read_project(project_id: int, session: SessionDep) -> ProjectRead:
    return ProjectRead.model_validate(project_or_404(session, project_id))


@router.get("/{project_id}/index", response_model=ProjectIndex)
def index_project(
    project_id: int, session: SessionDep, container: ContainerDep
) -> ProjectIndex:
    """Scan the workspace and report its structure and stack."""
    project = project_or_404(session, project_id)
    index = ProjectIndexer(container.workspace(project.root_path)).index()
    return index.model_copy(update={"project_id": project.id})


@router.get("/{project_id}/files", response_model=FileRead)
def read_file(
    project_id: int, path: str, session: SessionDep, container: ContainerDep
) -> FileRead:
    project = project_or_404(session, project_id)
    workspace = container.workspace(project.root_path)
    try:
        return FileRead(path=path, content=workspace.read_text(path))
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.put("/{project_id}/files", response_model=FileRead)
def write_file(
    project_id: int,
    payload: FileWrite,
    session: SessionDep,
    container: ContainerDep,
) -> FileRead:
    """Save editor contents back into the workspace."""
    project = project_or_404(session, project_id)
    workspace = container.workspace(project.root_path)
    try:
        written = workspace.write_text(payload.path, payload.content)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return FileRead(path=written, content=payload.content)
