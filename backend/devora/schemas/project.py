"""Project-related request/response models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    create_workspace: bool = True


class ProjectRead(BaseModel):
    id: int
    name: str
    slug: str
    root_path: str
    created_at: datetime

    model_config = {"from_attributes": True}


class StackInfo(BaseModel):
    languages: dict[str, int] = Field(default_factory=dict)
    frameworks: list[str] = Field(default_factory=list)
    manifests: list[str] = Field(default_factory=list)
    file_count: int = 0


class ProjectIndex(BaseModel):
    project_id: int
    root_path: str
    tree: list[dict]
    stack: StackInfo
