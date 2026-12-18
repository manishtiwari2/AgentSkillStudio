"""Pydantic request/response schemas (API contract layer)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SkillCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=160)
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    category: str = "general"
    author: str = ""
    license: str = "MIT"
    version: str = "0.1.0"
    body: str = Field(min_length=1)  # full SKILL.md text
    status: str = "draft"


class SkillUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    author: str | None = None
    license: str | None = None


class SkillVersionCreate(BaseModel):
    version: str
    body: str = Field(min_length=1)
    status: str = "draft"


class SkillImport(BaseModel):
    body: str = Field(min_length=1)  # raw SKILL.md content
    category: str | None = None
    status: str = "draft"


class RecommendRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=20)


class ExecutionCreate(BaseModel):
    task: str = Field(min_length=1, max_length=8000)
    skill_ids: list[int] = Field(default_factory=list)
    provider: str = "mock"
    model: str = ""
    max_retries: int = Field(default=1, ge=0, le=5)


class BenchmarkCreate(BaseModel):
    task_slug: str
    skill_version_id: int | None = None
    repeats: int = Field(default=1, ge=1, le=10)
    provider: str = "mock"
    model: str = ""
    name: str = ""


class OptimizeRequest(BaseModel):
    skill_version_id: int
    created_by: str = "optimizer"


class CandidateDecision(BaseModel):
    decision: str  # approve | reject | publish | rollback


class ProviderStatus(BaseModel):
    name: str
    available: bool
    detail: str = ""
