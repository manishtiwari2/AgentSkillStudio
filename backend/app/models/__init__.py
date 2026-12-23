"""SQLAlchemy models for AgentSkill Studio.

Normalized schema: skills → skill_versions; benchmark tasks → experiments →
runs; executions → logs; optimization candidates → skill versions.
API credentials are never stored here (ADR-007).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    skills: Mapped[list["Skill"]] = relationship(back_populates="category")


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False, index=True)
    author: Mapped[str] = mapped_column(String(200), default="")
    license: Mapped[str] = mapped_column(String(40), default="MIT")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    category: Mapped[Category] = relationship(back_populates="skills")
    versions: Mapped[list["SkillVersion"]] = relationship(back_populates="skill", cascade="all, delete-orphan")

    @property
    def latest_version(self) -> "SkillVersion | None":
        published = [v for v in self.versions if v.status == "published"]
        pool = published or self.versions
        if not pool:
            return None
        return sorted(pool, key=lambda v: v.created_at)[-1]


class SkillVersion(Base):
    __tablename__ = "skill_versions"
    __table_args__ = (UniqueConstraint("skill_id", "version", name="uq_skill_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False)  # semver
    body: Mapped[str] = mapped_column(Text, nullable=False)           # full SKILL.md text
    frontmatter: Mapped[dict] = mapped_column(JSON, default=dict)     # parsed YAML frontmatter
    checksum: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)  # draft|published|deprecated
    parent_version_id: Mapped[int | None] = mapped_column(ForeignKey("skill_versions.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    skill: Mapped[Skill] = relationship(back_populates="versions")

    @staticmethod
    def compute_checksum(body: str) -> str:
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


class BenchmarkTask(Base):
    __tablename__ = "benchmark_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(40), default="python", index=True)
    difficulty: Mapped[str] = mapped_column(String(24), default="medium")
    split: Mapped[str] = mapped_column(String(24), default="dev", index=True)  # dev | heldout
    fixture_files: Mapped[dict] = mapped_column(JSON, default=dict)   # path -> content
    test_files: Mapped[dict] = mapped_column(JSON, default=dict)      # path -> content
    tags: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BenchmarkExperiment(Base):
    __tablename__ = "benchmark_experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    task_id: Mapped[int] = mapped_column(ForeignKey("benchmark_tasks.id"), nullable=False, index=True)
    skill_version_id: Mapped[int | None] = mapped_column(ForeignKey("skill_versions.id"), nullable=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # repeats, provider, model, budget…
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    task: Mapped[BenchmarkTask] = relationship()
    skill_version: Mapped[SkillVersion | None] = relationship()
    runs: Mapped[list["BenchmarkRun"]] = relationship(back_populates="experiment", cascade="all, delete-orphan")


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(ForeignKey("benchmark_experiments.id"), nullable=False, index=True)
    condition: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # baseline | skill_assisted
    provider: Mapped[str] = mapped_column(String(40), default="mock")
    model: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    # queued | running | completed | failed | timeout | cancelled
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    test_pass_rate: Mapped[float] = mapped_column(Float, default=0.0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    output_text: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    environment: Mapped[dict] = mapped_column(JSON, default=dict)  # reproducibility record
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    experiment: Mapped[BenchmarkExperiment] = relationship(back_populates="runs")


class EvaluationMetric(Base):
    __tablename__ = "evaluation_metrics"
    __table_args__ = (UniqueConstraint("run_id", "name", name="uq_run_metric"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    skill_version_ids: Mapped[list] = mapped_column(JSON, default=list)
    provider: Mapped[str] = mapped_column(String(40), default="mock")
    model: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    output_text: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExecutionLog(Base):
    __tablename__ = "execution_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    execution_id: Mapped[int | None] = mapped_column(ForeignKey("agent_executions.id"), nullable=True, index=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("benchmark_runs.id"), nullable=True, index=True)
    level: Mapped[str] = mapped_column(String(16), default="info")
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OptimizationCandidate(Base):
    __tablename__ = "optimization_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    skill_version_id: Mapped[int] = mapped_column(ForeignKey("skill_versions.id"), nullable=False, index=True)
    proposed_version: Mapped[str] = mapped_column(String(32), nullable=False)
    proposed_body: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="proposed", index=True)
    # proposed | approved | rejected | published | rolled_back
    benchmark_delta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(120), default="optimizer")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BenchmarkReport(Base):
    __tablename__ = "benchmark_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(ForeignKey("benchmark_experiments.id"), nullable=False, index=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def json_default(obj):
    if isinstance(obj, dt.datetime):
        return obj.isoformat()
    return str(obj)


def dumps(obj) -> str:
    return json.dumps(obj, default=json_default)
