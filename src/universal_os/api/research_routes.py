"""Rakshika dedicated research platform APIs (tenant-isolated, evidence-first)."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import io
import json
import re
from typing import Any, Literal
from uuid import uuid4
import zipfile

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from universal_os.ai.rag import search_research_rag
from universal_os.api.dependencies import get_current_user, require_any_permission
from universal_os.core.audit import write_audit_event
from universal_os.core.errors import ResourceNotFound
from universal_os.db import get_session
from universal_os.research_import import (
    ReferenceImportError,
    fetch_arxiv_feed,
    fetch_arxiv_metadata,
    fetch_crossref_doi,
    fetch_openalex_feed,
)
from universal_os.models import (
    AuditEvent,
    DocumentRecord,
    ResearchDataset,
    ResearchExperiment,
    ResearchNote,
    ResearchPaper,
    ResearchPaperComment,
    ResearchProject,
    ResearchSource,
    User,
    utc_now,
)

router = APIRouter(prefix="/research", tags=["Rakshika research platform"])


class StrictResearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------

def _project_payload(item: ResearchProject) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "status": item.status,
        "domain": item.domain,
        "objectives": item.objectives,
        "research_questions": item.research_questions,
        "hypotheses": item.hypotheses,
        "methodology_plan": item.methodology_plan,
        "milestones": item.milestones,
        "decisions": item.decisions,
        "created_by": item.created_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _source_payload(item: ResearchSource) -> dict[str, Any]:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "title": item.title,
        "authors": item.authors,
        "year": item.year,
        "venue": item.venue,
        "doi": item.doi,
        "url": item.url,
        "topic": item.topic,
        "source_type": item.source_type,
        "provenance": item.provenance,
        "abstract_notes": item.abstract_notes,
        "status": item.status,
        "created_by": item.created_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _note_payload(item: ResearchNote) -> dict[str, Any]:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "source_id": item.source_id,
        "title": item.title,
        "body": item.body,
        "category": item.category,
        "evidence_status": item.evidence_status,
        "tags": item.tags,
        "version": item.version,
        "created_by": item.created_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _experiment_payload(item: ResearchExperiment) -> dict[str, Any]:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "title": item.title,
        "methodology": item.methodology,
        "environment": item.environment,
        "authorized_env": item.authorized_env,
        "inputs": item.inputs_json,
        "outputs": item.outputs_json,
        "outcome": item.outcome,
        "limitations": item.limitations,
        "reproducibility_hash": item.reproducibility_hash,
        "version": item.version,
        "created_by": item.created_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _dataset_payload(item: ResearchDataset) -> dict[str, Any]:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "experiment_id": item.experiment_id,
        "name": item.name,
        "version": item.version,
        "classification": item.classification,
        "sha256_checksum": item.sha256_checksum,
        "schema_summary": item.schema_summary,
        "description": item.description,
        "created_by": item.created_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _paper_payload(item: ResearchPaper) -> dict[str, Any]:
    return {
        "id": item.id,
        "project_id": item.project_id,
        "title": item.title,
        "authors": item.authors,
        "status": item.status,
        "abstract": item.abstract,
        "introduction": item.introduction,
        "related_work": item.related_work,
        "methodology": item.methodology,
        "results": item.results,
        "discussion": item.discussion,
        "limitations": item.limitations,
        "conclusion": item.conclusion,
        "version": item.version,
        "created_by": item.created_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _ensure_project(session: Session, tenant_id: str, project_id: str | None) -> None:
    if not project_id:
        return
    found = session.scalar(
        select(ResearchProject.id).where(
            ResearchProject.id == project_id, ResearchProject.tenant_id == tenant_id
        )
    )
    if found is None:
        raise HTTPException(status_code=404, detail="Research project not found in this workspace.")


def _ensure_source(session: Session, tenant_id: str, source_id: str | None) -> None:
    if not source_id:
        return
    found = session.scalar(
        select(ResearchSource.id).where(
            ResearchSource.id == source_id, ResearchSource.tenant_id == tenant_id
        )
    )
    if found is None:
        raise HTTPException(status_code=404, detail="Research source not found in this workspace.")


def _ensure_experiment(session: Session, tenant_id: str, experiment_id: str | None) -> None:
    if not experiment_id:
        return
    found = session.scalar(
        select(ResearchExperiment.id).where(
            ResearchExperiment.id == experiment_id, ResearchExperiment.tenant_id == tenant_id
        )
    )
    if found is None:
        raise HTTPException(status_code=404, detail="Research experiment not found in this workspace.")


def _bibtex_key(src: ResearchSource) -> str:
    first_author = re.sub(r"[^a-z0-9]", "", (src.authors.split(",")[0].split(" ")[-1] or "ref").lower()) or "ref"
    year = str(src.year) if src.year else "nd"
    short_id = src.id.replace("-", "")[:6]
    return f"{first_author}{year}{short_id}"


def _bibtex_escape(value: str) -> str:
    return value.replace("{", "\\{").replace("}", "\\}").replace("\n", " ").strip()


def _latex_escape(value: str) -> str:
    replacements = (
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
    )
    out = value
    for src, dst in replacements:
        out = out.replace(src, dst)
    return out


# ---------------------------------------------------------------------------
# Dashboard & Reproducible Analytics
# ---------------------------------------------------------------------------

@router.get("/dashboard")
def research_dashboard(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    tid = user.tenant_id
    counts = {
        "projects": int(session.scalar(select(func.count()).select_from(ResearchProject).where(ResearchProject.tenant_id == tid)) or 0),
        "active_projects": int(session.scalar(select(func.count()).select_from(ResearchProject).where(ResearchProject.tenant_id == tid, ResearchProject.status == "active")) or 0),
        "sources": int(session.scalar(select(func.count()).select_from(ResearchSource).where(ResearchSource.tenant_id == tid)) or 0),
        "notes": int(session.scalar(select(func.count()).select_from(ResearchNote).where(ResearchNote.tenant_id == tid)) or 0),
        "experiments": int(session.scalar(select(func.count()).select_from(ResearchExperiment).where(ResearchExperiment.tenant_id == tid)) or 0),
        "datasets": int(session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.tenant_id == tid)) or 0),
        "papers": int(session.scalar(select(func.count()).select_from(ResearchPaper).where(ResearchPaper.tenant_id == tid)) or 0),
        "documents": int(session.scalar(select(func.count()).select_from(DocumentRecord).where(DocumentRecord.tenant_id == tid)) or 0),
    }
    recent_projects = [
        {"id": p.id, "title": p.title, "status": p.status, "domain": p.domain, "updated_at": p.updated_at.isoformat()}
        for p in session.scalars(
            select(ResearchProject).where(ResearchProject.tenant_id == tid).order_by(ResearchProject.updated_at.desc()).limit(5)
        ).all()
    ]
    recent_sources = [
        {"id": s.id, "title": s.title, "authors": s.authors, "year": s.year, "status": s.status}
        for s in session.scalars(
            select(ResearchSource).where(ResearchSource.tenant_id == tid).order_by(ResearchSource.created_at.desc()).limit(5)
        ).all()
    ]
    recent_experiments = [
        {"id": e.id, "title": e.title, "outcome": e.outcome, "version": e.version}
        for e in session.scalars(
            select(ResearchExperiment).where(ResearchExperiment.tenant_id == tid).order_by(ResearchExperiment.updated_at.desc()).limit(5)
        ).all()
    ]
    activity = [
        {
            "id": a.id,
            "action": a.action,
            "resource_type": a.resource_type,
            "created_at": a.created_at.isoformat(),
        }
        for a in session.scalars(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == tid, AuditEvent.action.like("research.%"))
            .order_by(AuditEvent.created_at.desc())
            .limit(8)
        ).all()
    ]
    return {
        "counts": counts,
        "recent_projects": recent_projects,
        "recent_sources": recent_sources,
        "recent_experiments": recent_experiments,
        "activity": activity,
    }


@router.get("/analysis")
def research_analysis(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    tid = user.tenant_id
    projects = session.scalars(select(ResearchProject).where(ResearchProject.tenant_id == tid)).all()
    sources = session.scalars(select(ResearchSource).where(ResearchSource.tenant_id == tid)).all()
    notes = session.scalars(select(ResearchNote).where(ResearchNote.tenant_id == tid)).all()
    experiments = session.scalars(select(ResearchExperiment).where(ResearchExperiment.tenant_id == tid)).all()
    datasets = session.scalars(select(ResearchDataset).where(ResearchDataset.tenant_id == tid)).all()

    return {
        "project_status": dict(Counter(p.status for p in projects)),
        "source_status": dict(Counter(s.status for s in sources)),
        "source_years": dict(sorted(Counter(str(s.year) for s in sources if s.year).items())),
        "source_topics": dict(Counter(s.topic or "Uncategorized" for s in sources).most_common(10)),
        "note_evidence": dict(Counter(n.evidence_status for n in notes)),
        "experiment_outcomes": dict(Counter(e.outcome for e in experiments)),
        "dataset_classification": dict(Counter(d.classification for d in datasets)),
        "totals": {
            "projects": len(projects),
            "sources": len(sources),
            "notes": len(notes),
            "experiments": len(experiments),
            "datasets": len(datasets),
        },
        "reproducibility_note": "All counts and distributions are computed directly from stored tenant records.",
    }


# ---------------------------------------------------------------------------
# Research Projects
# ---------------------------------------------------------------------------

class ProjectCreate(StrictResearchInput):
    title: str = Field(min_length=2, max_length=240)
    status: Literal["planning", "active", "review", "completed", "archived"] = "planning"
    domain: str = Field(default="", max_length=120)
    objectives: str = Field(default="", max_length=8000)
    research_questions: list[str] = Field(default_factory=list, max_length=50)
    hypotheses: list[str] = Field(default_factory=list, max_length=50)
    methodology_plan: str = Field(default="", max_length=12000)
    milestones: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    decisions: list[dict[str, Any]] = Field(default_factory=list, max_length=100)


class ProjectUpdate(StrictResearchInput):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    status: Literal["planning", "active", "review", "completed", "archived"] | None = None
    domain: str | None = Field(default=None, max_length=120)
    objectives: str | None = Field(default=None, max_length=8000)
    research_questions: list[str] | None = Field(default=None, max_length=50)
    hypotheses: list[str] | None = Field(default=None, max_length=50)
    methodology_plan: str | None = Field(default=None, max_length=12000)
    milestones: list[dict[str, Any]] | None = Field(default=None, max_length=50)
    decisions: list[dict[str, Any]] | None = Field(default=None, max_length=100)


@router.get("/projects")
def list_projects(
    q: str | None = Query(default=None, max_length=120),
    project_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    stmt = select(ResearchProject).where(ResearchProject.tenant_id == user.tenant_id)
    if project_status:
        stmt = stmt.where(ResearchProject.status == project_status)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(ResearchProject.title.ilike(pat), ResearchProject.domain.ilike(pat), ResearchProject.objectives.ilike(pat)))
    rows = session.scalars(stmt.order_by(ResearchProject.updated_at.desc(), ResearchProject.id).offset(offset).limit(limit + 1)).all()
    items = [_project_payload(r) for r in rows[:limit]]
    return {"items": items, "count": len(items), "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = ResearchProject(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        title=payload.title.strip(),
        status=payload.status,
        domain=payload.domain.strip(),
        objectives=payload.objectives.strip(),
        research_questions=[q.strip() for q in payload.research_questions if q.strip()],
        hypotheses=[h.strip() for h in payload.hypotheses if h.strip()],
        methodology_plan=payload.methodology_plan.strip(),
        milestones=payload.milestones,
        decisions=payload.decisions,
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.project.create", resource_type="research_project", resource_id=item.id, metadata={"status": item.status})
    session.commit()
    session.refresh(item)
    return _project_payload(item)


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = session.scalar(select(ResearchProject).where(ResearchProject.id == project_id, ResearchProject.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Research project")
    for field, val in payload.model_dump(exclude_unset=True).items():
        if isinstance(val, str):
            val = val.strip()
        setattr(item, field, val)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.project.update", resource_type="research_project", resource_id=item.id, metadata={"status": item.status})
    session.commit()
    session.refresh(item)
    return _project_payload(item)


@router.get("/projects/{project_id}/workspace")
def project_workspace_summary(
    project_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Return the full linked research lifecycle for one tenant-owned project."""
    project = session.scalar(
        select(ResearchProject).where(ResearchProject.id == project_id, ResearchProject.tenant_id == user.tenant_id)
    )
    if project is None:
        raise ResourceNotFound("Research project")
    tid = user.tenant_id
    sources = session.scalars(select(ResearchSource).where(ResearchSource.tenant_id == tid, ResearchSource.project_id == project_id)).all()
    notes = session.scalars(select(ResearchNote).where(ResearchNote.tenant_id == tid, ResearchNote.project_id == project_id)).all()
    experiments = session.scalars(select(ResearchExperiment).where(ResearchExperiment.tenant_id == tid, ResearchExperiment.project_id == project_id)).all()
    datasets = session.scalars(select(ResearchDataset).where(ResearchDataset.tenant_id == tid, ResearchDataset.project_id == project_id)).all()
    papers = session.scalars(select(ResearchPaper).where(ResearchPaper.tenant_id == tid, ResearchPaper.project_id == project_id)).all()
    return {
        "project": _project_payload(project),
        "sources": [_source_payload(s) for s in sources],
        "notes": [_note_payload(n) for n in notes],
        "experiments": [_experiment_payload(e) for e in experiments],
        "datasets": [_dataset_payload(d) for d in datasets],
        "papers": [_paper_payload(p) for p in papers],
    }


@router.get("/export-all")
def export_all_research_data(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    """Zero vendor lock-in: export all tenant research records as a portable JSON archive."""
    tid = user.tenant_id
    archive = {
        "format": "rakshika-workspace-export-v1",
        "tenant_id": tid,
        "projects": [_project_payload(r) for r in session.scalars(select(ResearchProject).where(ResearchProject.tenant_id == tid)).all()],
        "sources": [_source_payload(r) for r in session.scalars(select(ResearchSource).where(ResearchSource.tenant_id == tid)).all()],
        "notes": [_note_payload(r) for r in session.scalars(select(ResearchNote).where(ResearchNote.tenant_id == tid)).all()],
        "experiments": [_experiment_payload(r) for r in session.scalars(select(ResearchExperiment).where(ResearchExperiment.tenant_id == tid)).all()],
        "datasets": [_dataset_payload(r) for r in session.scalars(select(ResearchDataset).where(ResearchDataset.tenant_id == tid)).all()],
        "papers": [_paper_payload(r) for r in session.scalars(select(ResearchPaper).where(ResearchPaper.tenant_id == tid)).all()],
        "comments": [_comment_payload(r) for r in session.scalars(select(ResearchPaperComment).where(ResearchPaperComment.tenant_id == tid)).all()],
    }
    return Response(
        content=json.dumps(archive, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="rakshika-workspace-export.json"'},
    )


@router.delete("/projects/{project_id}", status_code=204, response_class=Response)
def delete_project(
    project_id: str,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> Response:
    item = session.scalar(select(ResearchProject).where(ResearchProject.id == project_id, ResearchProject.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Research project")
    session.delete(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.project.delete", resource_type="research_project", resource_id=project_id)
    session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Literature Review & Sources (+ BibTeX / RIS Export)
# ---------------------------------------------------------------------------

class SourceCreate(StrictResearchInput):
    project_id: str | None = None
    title: str = Field(min_length=2, max_length=400)
    authors: str = Field(default="", max_length=600)
    year: int | None = Field(default=None, ge=1800, le=2100)
    venue: str = Field(default="", max_length=240)
    doi: str = Field(default="", max_length=160)
    url: str = Field(default="", max_length=512)
    topic: str = Field(default="", max_length=120)
    source_type: Literal["paper", "preprint", "book", "dataset", "standard", "web", "report"] = "paper"
    provenance: str = Field(default="user_entered", max_length=240)
    abstract_notes: str = Field(default="", max_length=8000)
    status: Literal["to_read", "reading", "reviewed", "cited", "excluded"] = "to_read"


@router.get("/sources")
def list_sources(
    q: str | None = Query(default=None, max_length=120),
    project_id: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    stmt = select(ResearchSource).where(ResearchSource.tenant_id == user.tenant_id)
    if project_id:
        stmt = stmt.where(ResearchSource.project_id == project_id)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(ResearchSource.title.ilike(pat), ResearchSource.authors.ilike(pat), ResearchSource.topic.ilike(pat), ResearchSource.doi.ilike(pat)))
    rows = session.scalars(stmt.order_by(ResearchSource.created_at.desc(), ResearchSource.id).offset(offset).limit(limit + 1)).all()
    items = [_source_payload(r) for r in rows[:limit]]
    return {"items": items, "count": len(items), "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/sources", status_code=status.HTTP_201_CREATED)
def create_source(
    payload: SourceCreate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "documents:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    _ensure_project(session, user.tenant_id, payload.project_id)
    item = ResearchSource(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        project_id=payload.project_id or None,
        title=payload.title.strip(),
        authors=payload.authors.strip(),
        year=payload.year,
        venue=payload.venue.strip(),
        doi=payload.doi.strip(),
        url=payload.url.strip(),
        topic=payload.topic.strip(),
        source_type=payload.source_type,
        provenance=payload.provenance.strip(),
        abstract_notes=payload.abstract_notes.strip(),
        status=payload.status,
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.source.create", resource_type="research_source", resource_id=item.id, metadata={"source_type": item.source_type})
    session.commit()
    session.refresh(item)
    return _source_payload(item)


class SourceUpdate(StrictResearchInput):
    title: str | None = Field(default=None, min_length=2, max_length=400)
    authors: str | None = Field(default=None, max_length=600)
    year: int | None = Field(default=None, ge=1800, le=2100)
    venue: str | None = Field(default=None, max_length=240)
    doi: str | None = Field(default=None, max_length=160)
    topic: str | None = Field(default=None, max_length=120)
    abstract_notes: str | None = Field(default=None, max_length=8000)
    status: Literal["to_read", "reading", "reviewed", "cited", "excluded"] | None = None


@router.patch("/sources/{source_id}")
def update_source(
    source_id: str,
    payload: SourceUpdate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "documents:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = session.scalar(
        select(ResearchSource).where(ResearchSource.id == source_id, ResearchSource.tenant_id == user.tenant_id)
    )
    if item is None:
        raise ResourceNotFound("Research source")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, val.strip() if isinstance(val, str) else val)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="research.source.update",
        resource_type="research_source",
        resource_id=item.id,
        metadata={"status": item.status},
    )
    session.commit()
    session.refresh(item)
    return _source_payload(item)


@router.delete("/sources/{source_id}", status_code=204, response_class=Response)
def delete_source(
    source_id: str,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "documents:manage", "*")),
    session: Session = Depends(get_session),
) -> Response:
    item = session.scalar(select(ResearchSource).where(ResearchSource.id == source_id, ResearchSource.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Research source")
    session.delete(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.source.delete", resource_type="research_source", resource_id=source_id)
    session.commit()
    return Response(status_code=204)


@router.get("/sources/export")
def export_sources(
    fmt: Literal["bibtex", "ris"] = Query("bibtex", alias="format"),
    project_id: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    stmt = select(ResearchSource).where(ResearchSource.tenant_id == user.tenant_id)
    if project_id:
        stmt = stmt.where(ResearchSource.project_id == project_id)
    rows = session.scalars(stmt.order_by(ResearchSource.year.desc().nullslast(), ResearchSource.title)).all()
    if fmt == "bibtex":
        blocks = []
        for s in rows:
            entry_type = "article" if s.source_type == "paper" else ("book" if s.source_type == "book" else "misc")
            lines = [f"@{entry_type}{{{_bibtex_key(s)},", f"  title = {{{_bibtex_escape(s.title)}}},"]
            if s.authors:
                lines.append(f"  author = {{{_bibtex_escape(s.authors)}}},")
            if s.year:
                lines.append(f"  year = {{{s.year}}},")
            if s.venue:
                lines.append(f"  journal = {{{_bibtex_escape(s.venue)}}},")
            if s.doi:
                lines.append(f"  doi = {{{_bibtex_escape(s.doi)}}},")
            if s.url:
                lines.append(f"  url = {{{_bibtex_escape(s.url)}}},")
            lines.append("}")
            blocks.append("\n".join(lines))
        body = "\n\n".join(blocks) + ("\n" if blocks else "")
        return Response(content=body, media_type="application/x-bibtex; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="rakshika-references.bib"'})
    # RIS export
    blocks = []
    for s in rows:
        ty = "JOUR" if s.source_type == "paper" else ("BOOK" if s.source_type == "book" else "GEN")
        lines = [f"TY  - {ty}", f"TI  - {s.title}"]
        if s.authors:
            for author in [a.strip() for a in s.authors.split(",") if a.strip()]:
                lines.append(f"AU  - {author}")
        if s.year:
            lines.append(f"PY  - {s.year}")
        if s.venue:
            lines.append(f"JO  - {s.venue}")
        if s.doi:
            lines.append(f"DO  - {s.doi}")
        if s.url:
            lines.append(f"UR  - {s.url}")
        lines.append("ER  - ")
        blocks.append("\n".join(lines))
    body = "\n\n".join(blocks) + ("\n" if blocks else "")
    return Response(content=body, media_type="application/x-research-info-systems; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="rakshika-references.ris"'})


class SourceImportRequest(StrictResearchInput):
    kind: Literal["doi", "arxiv"]
    identifier: str = Field(min_length=4, max_length=240)
    project_id: str | None = None
    topic: str = Field(default="", max_length=120)


@router.post("/sources/import", status_code=status.HTTP_201_CREATED)
def import_source_metadata(
    payload: SourceImportRequest,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "documents:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Import real bibliographic metadata from Crossref (DOI) or arXiv API."""
    _ensure_project(session, user.tenant_id, payload.project_id)
    try:
        meta = (
            fetch_crossref_doi(payload.identifier)
            if payload.kind == "doi"
            else fetch_arxiv_metadata(payload.identifier)
        )
    except ReferenceImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    item = ResearchSource(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        project_id=payload.project_id or None,
        title=meta["title"],
        authors=meta["authors"],
        year=meta["year"],
        venue=meta["venue"],
        doi=meta["doi"],
        url=meta["url"],
        topic=payload.topic.strip(),
        source_type=meta["source_type"],
        provenance=meta["provenance"],
        abstract_notes=meta["abstract_notes"],
        status="to_read",
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="research.source.import",
        resource_type="research_source",
        resource_id=item.id,
        metadata={"kind": payload.kind, "provenance": item.provenance},
    )
    session.commit()
    session.refresh(item)
    return _source_payload(item)


# ---------------------------------------------------------------------------
# Research Notes & Evidence
# ---------------------------------------------------------------------------

class NoteCreate(StrictResearchInput):
    project_id: str | None = None
    source_id: str | None = None
    title: str = Field(min_length=2, max_length=240)
    body: str = Field(default="", max_length=20000)
    category: str = Field(default="observation", max_length=64)
    evidence_status: Literal["verified_fact", "source_derived", "hypothesis", "suggestion", "unknown"] = "unknown"
    tags: list[str] = Field(default_factory=list, max_length=25)


@router.get("/notes")
def list_notes(
    q: str | None = Query(default=None, max_length=120),
    project_id: str | None = None,
    evidence_status: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    stmt = select(ResearchNote).where(ResearchNote.tenant_id == user.tenant_id)
    if project_id:
        stmt = stmt.where(ResearchNote.project_id == project_id)
    if evidence_status:
        stmt = stmt.where(ResearchNote.evidence_status == evidence_status)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(ResearchNote.title.ilike(pat), ResearchNote.body.ilike(pat), ResearchNote.category.ilike(pat)))
    rows = session.scalars(stmt.order_by(ResearchNote.updated_at.desc(), ResearchNote.id).offset(offset).limit(limit + 1)).all()
    items = [_note_payload(r) for r in rows[:limit]]
    return {"items": items, "count": len(items), "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/notes", status_code=status.HTTP_201_CREATED)
def create_note(
    payload: NoteCreate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    _ensure_project(session, user.tenant_id, payload.project_id)
    _ensure_source(session, user.tenant_id, payload.source_id)
    item = ResearchNote(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        project_id=payload.project_id or None,
        source_id=payload.source_id or None,
        title=payload.title.strip(),
        body=payload.body.strip(),
        category=payload.category.strip(),
        evidence_status=payload.evidence_status,
        tags=[t.strip() for t in payload.tags if t.strip()],
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.note.create", resource_type="research_note", resource_id=item.id, metadata={"evidence_status": item.evidence_status})
    session.commit()
    session.refresh(item)
    return _note_payload(item)


@router.delete("/notes/{note_id}", status_code=204, response_class=Response)
def delete_note(
    note_id: str,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> Response:
    item = session.scalar(select(ResearchNote).where(ResearchNote.id == note_id, ResearchNote.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Research note")
    session.delete(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.note.delete", resource_type="research_note", resource_id=note_id)
    session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Experiments & Reproducibility
# ---------------------------------------------------------------------------

class ExperimentCreate(StrictResearchInput):
    project_id: str | None = None
    title: str = Field(min_length=2, max_length=240)
    methodology: str = Field(default="", max_length=12000)
    environment: str = Field(default="", max_length=240)
    authorized_env: bool = True
    inputs: dict[str, Any] = Field(default_factory=dict)
    outputs: dict[str, Any] = Field(default_factory=dict)
    outcome: Literal["planned", "running", "pass", "fail", "inconclusive"] = "planned"
    limitations: str = Field(default="", max_length=4000)


@router.get("/experiments")
def list_experiments(
    project_id: str | None = None,
    outcome: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    stmt = select(ResearchExperiment).where(ResearchExperiment.tenant_id == user.tenant_id)
    if project_id:
        stmt = stmt.where(ResearchExperiment.project_id == project_id)
    if outcome:
        stmt = stmt.where(ResearchExperiment.outcome == outcome)
    rows = session.scalars(stmt.order_by(ResearchExperiment.updated_at.desc(), ResearchExperiment.id).offset(offset).limit(limit + 1)).all()
    items = [_experiment_payload(r) for r in rows[:limit]]
    return {"items": items, "count": len(items), "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/experiments", status_code=status.HTTP_201_CREATED)
def create_experiment(
    payload: ExperimentCreate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    _ensure_project(session, user.tenant_id, payload.project_id)
    canonical = json.dumps(
        {
            "title": payload.title.strip(),
            "methodology": payload.methodology.strip(),
            "environment": payload.environment.strip(),
            "inputs": payload.inputs,
            "outputs": payload.outputs,
        },
        sort_keys=True,
    ).encode("utf-8")
    digest = sha256(canonical).hexdigest()
    item = ResearchExperiment(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        project_id=payload.project_id or None,
        title=payload.title.strip(),
        methodology=payload.methodology.strip(),
        environment=payload.environment.strip(),
        authorized_env=payload.authorized_env,
        inputs_json=payload.inputs,
        outputs_json=payload.outputs,
        outcome=payload.outcome,
        limitations=payload.limitations.strip(),
        reproducibility_hash=digest,
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.experiment.create", resource_type="research_experiment", resource_id=item.id, metadata={"outcome": item.outcome, "authorized_env": item.authorized_env})
    session.commit()
    session.refresh(item)
    return _experiment_payload(item)


@router.get("/experiments/compare")
def compare_experiments(
    ids: str = Query(..., min_length=1, max_length=400),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Compare two tenant-owned experiments side by side with numeric output deltas."""
    id_list = [part.strip() for part in ids.split(",") if part.strip()]
    if len(id_list) != 2:
        raise HTTPException(status_code=422, detail="Provide exactly two comma-separated experiment IDs.")
    rows = {
        row.id: row
        for row in session.scalars(
            select(ResearchExperiment).where(
                ResearchExperiment.tenant_id == user.tenant_id,
                ResearchExperiment.id.in_(id_list),
            )
        ).all()
    }
    if len(rows) != 2:
        raise ResourceNotFound("Research experiment")
    first, second = rows[id_list[0]], rows[id_list[1]]
    out_a, out_b = first.outputs_json or {}, second.outputs_json or {}
    metric_keys = sorted(set(out_a.keys()) | set(out_b.keys()))
    deltas: dict[str, dict[str, Any]] = {}
    for key in metric_keys:
        va, vb = out_a.get(key), out_b.get(key)
        delta = (
            round(float(vb) - float(va), 6)
            if isinstance(va, (int, float)) and not isinstance(va, bool)
            and isinstance(vb, (int, float)) and not isinstance(vb, bool)
            else None
        )
        deltas[key] = {"baseline": va, "candidate": vb, "delta": delta}
    return {
        "baseline": _experiment_payload(first),
        "candidate": _experiment_payload(second),
        "metric_deltas": deltas,
    }


@router.delete("/experiments/{experiment_id}", status_code=204, response_class=Response)
def delete_experiment(
    experiment_id: str,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> Response:
    item = session.scalar(select(ResearchExperiment).where(ResearchExperiment.id == experiment_id, ResearchExperiment.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Research experiment")
    session.delete(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.experiment.delete", resource_type="research_experiment", resource_id=experiment_id)
    session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Research Datasets
# ---------------------------------------------------------------------------

class DatasetCreate(StrictResearchInput):
    project_id: str | None = None
    experiment_id: str | None = None
    name: str = Field(min_length=2, max_length=240)
    version: str = Field(default="1.0.0", max_length=48)
    classification: Literal["public", "internal", "confidential"] = "internal"
    sha256_checksum: str = Field(default="", max_length=64)
    schema_summary: str = Field(default="", max_length=4000)
    description: str = Field(default="", max_length=4000)


@router.get("/datasets")
def list_datasets(
    project_id: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    stmt = select(ResearchDataset).where(ResearchDataset.tenant_id == user.tenant_id)
    if project_id:
        stmt = stmt.where(ResearchDataset.project_id == project_id)
    rows = session.scalars(stmt.order_by(ResearchDataset.updated_at.desc(), ResearchDataset.id).offset(offset).limit(limit + 1)).all()
    items = [_dataset_payload(r) for r in rows[:limit]]
    return {"items": items, "count": len(items), "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/datasets", status_code=status.HTTP_201_CREATED)
def create_dataset(
    payload: DatasetCreate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    _ensure_project(session, user.tenant_id, payload.project_id)
    _ensure_experiment(session, user.tenant_id, payload.experiment_id)
    item = ResearchDataset(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        project_id=payload.project_id or None,
        experiment_id=payload.experiment_id or None,
        name=payload.name.strip(),
        version=payload.version.strip(),
        classification=payload.classification,
        sha256_checksum=payload.sha256_checksum.strip().lower(),
        schema_summary=payload.schema_summary.strip(),
        description=payload.description.strip(),
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.dataset.create", resource_type="research_dataset", resource_id=item.id, metadata={"classification": item.classification})
    session.commit()
    session.refresh(item)
    return _dataset_payload(item)


@router.delete("/datasets/{dataset_id}", status_code=204, response_class=Response)
def delete_dataset(
    dataset_id: str,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> Response:
    item = session.scalar(select(ResearchDataset).where(ResearchDataset.id == dataset_id, ResearchDataset.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Research dataset")
    session.delete(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.dataset.delete", resource_type="research_dataset", resource_id=dataset_id)
    session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Research Papers (+ Markdown / LaTeX Overleaf Export)
# ---------------------------------------------------------------------------

class PaperCreate(StrictResearchInput):
    project_id: str | None = None
    title: str = Field(min_length=2, max_length=320)
    authors: str = Field(default="", max_length=600)
    status: Literal["draft", "review", "ready"] = "draft"
    abstract: str = Field(default="", max_length=8000)
    introduction: str = Field(default="", max_length=20000)
    related_work: str = Field(default="", max_length=20000)
    methodology: str = Field(default="", max_length=20000)
    results: str = Field(default="", max_length=20000)
    discussion: str = Field(default="", max_length=20000)
    limitations: str = Field(default="", max_length=8000)
    conclusion: str = Field(default="", max_length=12000)


@router.get("/papers")
def list_papers(
    project_id: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    stmt = select(ResearchPaper).where(ResearchPaper.tenant_id == user.tenant_id)
    if project_id:
        stmt = stmt.where(ResearchPaper.project_id == project_id)
    rows = session.scalars(stmt.order_by(ResearchPaper.updated_at.desc(), ResearchPaper.id).offset(offset).limit(limit + 1)).all()
    items = [_paper_payload(r) for r in rows[:limit]]
    return {"items": items, "count": len(items), "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/papers", status_code=status.HTTP_201_CREATED)
def create_paper(
    payload: PaperCreate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    _ensure_project(session, user.tenant_id, payload.project_id)
    item = ResearchPaper(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        project_id=payload.project_id or None,
        title=payload.title.strip(),
        authors=payload.authors.strip(),
        status=payload.status,
        abstract=payload.abstract.strip(),
        introduction=payload.introduction.strip(),
        related_work=payload.related_work.strip(),
        methodology=payload.methodology.strip(),
        results=payload.results.strip(),
        discussion=payload.discussion.strip(),
        limitations=payload.limitations.strip(),
        conclusion=payload.conclusion.strip(),
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.paper.create", resource_type="research_paper", resource_id=item.id, metadata={"status": item.status})
    session.commit()
    session.refresh(item)
    return _paper_payload(item)


class PaperUpdate(StrictResearchInput):
    title: str | None = Field(default=None, min_length=2, max_length=320)
    authors: str | None = Field(default=None, max_length=600)
    status: Literal["draft", "review", "ready"] | None = None
    abstract: str | None = Field(default=None, max_length=8000)
    introduction: str | None = Field(default=None, max_length=20000)
    related_work: str | None = Field(default=None, max_length=20000)
    methodology: str | None = Field(default=None, max_length=20000)
    results: str | None = Field(default=None, max_length=20000)
    discussion: str | None = Field(default=None, max_length=20000)
    limitations: str | None = Field(default=None, max_length=8000)
    conclusion: str | None = Field(default=None, max_length=12000)


@router.patch("/papers/{paper_id}")
def update_paper(
    paper_id: str,
    payload: PaperUpdate,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = session.scalar(
        select(ResearchPaper).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id)
    )
    if item is None:
        raise ResourceNotFound("Research paper")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, val.strip() if isinstance(val, str) else val)
    item.version += 1
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="research.paper.update",
        resource_type="research_paper",
        resource_id=item.id,
        metadata={"version": item.version, "status": item.status},
    )
    session.commit()
    session.refresh(item)
    return _paper_payload(item)


@router.get("/papers/{paper_id}/export")
def export_paper(
    paper_id: str,
    fmt: Literal["markdown", "latex", "overleaf_zip"] = Query("markdown", alias="format"),
    style: Literal["plain", "ieee", "acm", "apa"] = Query("plain"),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    paper = session.scalar(select(ResearchPaper).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id))
    if paper is None:
        raise ResourceNotFound("Research paper")
    sources = []
    if paper.project_id:
        sources = session.scalars(select(ResearchSource).where(ResearchSource.tenant_id == user.tenant_id, ResearchSource.project_id == paper.project_id)).all()
    if fmt == "markdown":
        sections = [
            f"# {paper.title}",
            f"*Authors: {paper.authors}*" if paper.authors else "",
            f"*Status: {paper.status} | Version: {paper.version}*",
            "> Note: Draft manuscript. Scientific validity requires independent human peer review and verified evidence.",
            f"## Abstract\n{paper.abstract}" if paper.abstract else "",
            f"## 1. Introduction\n{paper.introduction}" if paper.introduction else "",
            f"## 2. Related Work\n{paper.related_work}" if paper.related_work else "",
            f"## 3. Methodology\n{paper.methodology}" if paper.methodology else "",
            f"## 4. Results\n{paper.results}" if paper.results else "",
            f"## 5. Discussion\n{paper.discussion}" if paper.discussion else "",
            f"## 6. Limitations\n{paper.limitations}" if paper.limitations else "",
            f"## 7. Conclusion\n{paper.conclusion}" if paper.conclusion else "",
        ]
        if sources:
            ref_lines = ["## References"]
            for s in sources:
                year = f" ({s.year})" if s.year else ""
                doi = f" DOI: {s.doi}" if s.doi else ""
                ref_lines.append(f"- {s.authors}{year}. *{s.title}*. {s.venue}{doi}".strip())
            sections.append("\n".join(ref_lines))
        body = "\n\n".join(s for s in sections if s) + "\n"
        return Response(content=body, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{paper.id}.md"'})

    # Overleaf-compatible LaTeX export with conference/journal templates
    doc_class_map = {
        "plain": r"\documentclass[11pt]{article}",
        "ieee": r"\documentclass[conference]{IEEEtran}",
        "acm": r"\documentclass[sigconf]{acmart}",
        "apa": r"\documentclass[man]{apa7}",
    }
    lines = [
        doc_class_map[style],
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage{hyperref}",
        f"\\title{{{_latex_escape(paper.title)}}}",
        f"\\author{{{_latex_escape(paper.authors or 'Anonymous')}}}",
        r"\begin{document}",
        r"\maketitle",
    ]
    if paper.abstract:
        lines += [r"\begin{abstract}", _latex_escape(paper.abstract), r"\end{abstract}"]
    for heading, content in (
        ("Introduction", paper.introduction),
        ("Related Work", paper.related_work),
        ("Methodology", paper.methodology),
        ("Results", paper.results),
        ("Discussion", paper.discussion),
        ("Limitations", paper.limitations),
        ("Conclusion", paper.conclusion),
    ):
        if content:
            lines += [f"\\section{{{heading}}}", _latex_escape(content)]
    if sources:
        lines.append(r"\begin{thebibliography}{99}")
        for s in sources:
            lines.append(f"\\bibitem{{{_bibtex_key(s)}}} {_latex_escape(s.authors)} ({s.year or 'n.d.'}). \\textit{{{_latex_escape(s.title)}}}. {_latex_escape(s.venue)} {_latex_escape(s.doi)}")
        lines.append(r"\end{thebibliography}")
    lines.append(r"\end{document}")
    body = "\n\n".join(lines) + "\n"
    if fmt == "overleaf_zip":
        bib_blocks = []
        for s in sources:
            entry_type = "article" if s.source_type == "paper" else ("book" if s.source_type == "book" else "misc")
            bl = [f"@{entry_type}{{{_bibtex_key(s)},", f"  title = {{{_bibtex_escape(s.title)}}},"]
            if s.authors:
                bl.append(f"  author = {{{_bibtex_escape(s.authors)}}},")
            if s.year:
                bl.append(f"  year = {{{s.year}}},")
            if s.venue:
                bl.append(f"  journal = {{{_bibtex_escape(s.venue)}}},")
            if s.doi:
                bl.append(f"  doi = {{{_bibtex_escape(s.doi)}}},")
            if s.url:
                bl.append(f"  url = {{{_bibtex_escape(s.url)}}},")
            bl.append("}")
            bib_blocks.append("\n".join(bl))
        bib_content = "\n\n".join(bib_blocks) + ("\n" if bib_blocks else "")
        readme = (
            "Rakshika Overleaf Bundle\n"
            "========================\n"
            "1. Upload this ZIP directly to Overleaf (New Project -> Upload Project).\n"
            "2. Main document: main.tex\n"
            "3. References: references.bib\n"
            "Note: Draft export only. Verify all citations, calculations, and claims before submission.\n"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("main.tex", body)
            zf.writestr("references.bib", bib_content)
            zf.writestr("README.txt", readme)
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="rakshika-overleaf-{paper.id}.zip"'},
        )
    return Response(content=body, media_type="application/x-tex; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{paper.id}.tex"'})


@router.get("/papers/{paper_id}/checklist")
def paper_reproducibility_checklist(
    paper_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Compute a deterministic reproducibility and submission-readiness checklist from stored records."""
    paper = session.scalar(
        select(ResearchPaper).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id)
    )
    if paper is None:
        raise ResourceNotFound("Research paper")
    sources = (
        session.scalars(select(ResearchSource).where(ResearchSource.tenant_id == user.tenant_id, ResearchSource.project_id == paper.project_id)).all()
        if paper.project_id else []
    )
    experiments = (
        session.scalars(select(ResearchExperiment).where(ResearchExperiment.tenant_id == user.tenant_id, ResearchExperiment.project_id == paper.project_id)).all()
        if paper.project_id else []
    )
    datasets = (
        session.scalars(select(ResearchDataset).where(ResearchDataset.tenant_id == user.tenant_id, ResearchDataset.project_id == paper.project_id)).all()
        if paper.project_id else []
    )
    open_comments = int(
        session.scalar(
            select(func.count())
            .select_from(ResearchPaperComment)
            .where(
                ResearchPaperComment.tenant_id == user.tenant_id,
                ResearchPaperComment.paper_id == paper.id,
                ResearchPaperComment.status == "open",
            )
        ) or 0
    )
    items = [
        {"key": "abstract", "label": "Abstract provided", "passed": bool(paper.abstract.strip())},
        {"key": "methodology", "label": "Methodology documented", "passed": bool(paper.methodology.strip())},
        {"key": "results", "label": "Results section present", "passed": bool(paper.results.strip())},
        {"key": "limitations", "label": "Limitations & threats to validity documented", "passed": bool(paper.limitations.strip())},
        {"key": "sources", "label": "At least one linked literature reference", "passed": len(sources) > 0, "count": len(sources)},
        {"key": "experiments", "label": "Experiments logged with reproducibility SHA-256 hash", "passed": any(e.reproducibility_hash for e in experiments), "count": len(experiments)},
        {"key": "datasets_checksum", "label": "Linked dataset includes SHA-256 integrity checksum", "passed": any(d.sha256_checksum for d in datasets), "count": len(datasets)},
        {"key": "review_comments", "label": "All inline review comments resolved", "passed": open_comments == 0, "open_comments": open_comments},
    ]
    passed_count = sum(1 for i in items if i["passed"])
    return {
        "paper_id": paper.id,
        "title": paper.title,
        "passed": passed_count,
        "total": len(items),
        "items": items,
        "note": "Structural readiness check only; scientific validity requires independent peer review.",
    }


@router.get("/deployment-options")
def deployment_options(
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return honest configured status of free/local and optional paid/cloud integrations (no secrets)."""
    import os
    from universal_os.config import get_settings

    settings = get_settings()
    db_kind = "postgresql" if settings.database_url.startswith("postgresql") else "sqlite"
    google_configured = bool(
        os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET") and os.getenv("GOOGLE_REDIRECT_URI")
    )
    return {
        "mode": settings.app_env,
        "options": [
            {
                "component": "Database",
                "active": db_kind,
                "free_option": "SQLite / Self-hosted PostgreSQL",
                "optional_paid": "Managed PostgreSQL (Supabase, Neon, RDS)",
                "configured": True,
            },
            {
                "component": "Document Vault",
                "active": "local_aes256gcm",
                "free_option": "AES-256-GCM Encrypted Local Storage",
                "optional_paid": "S3 / Cloudflare R2 (BYO bucket)",
                "configured": True,
            },
            {
                "component": "RAG Search",
                "active": "local_hashed_embeddings",
                "free_option": "Local Offline Embeddings (zero external calls)",
                "optional_paid": "External Embedding API (opt-in only)",
                "configured": True,
            },
            {
                "component": "Google Sign-In",
                "active": "configured" if google_configured else "not_configured",
                "free_option": "Email/Password + TOTP MFA",
                "optional_paid": "Google OAuth 2.0 / Enterprise SSO",
                "configured": google_configured,
            },
            {
                "component": "AI Research Assistant",
                "active": "provider_registry",
                "free_option": "Local Ollama / Aelyrix",
                "optional_paid": "Cloud OpenAI-Compatible API (BYO key)",
                "configured": True,
            },
        ],
    }


@router.get("/graph")
def research_knowledge_graph(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Return real nodes and edges linking projects, topics, sources, notes, and papers."""
    tid = user.tenant_id
    projects = session.scalars(select(ResearchProject).where(ResearchProject.tenant_id == tid)).all()
    sources = session.scalars(select(ResearchSource).where(ResearchSource.tenant_id == tid)).all()
    notes = session.scalars(select(ResearchNote).where(ResearchNote.tenant_id == tid)).all()
    papers = session.scalars(select(ResearchPaper).where(ResearchPaper.tenant_id == tid)).all()

    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []
    seen_topics: set[str] = set()

    for p in projects:
        nodes.append({"id": f"project:{p.id}", "label": p.title, "kind": "project"})
    for s in sources:
        sid = f"source:{s.id}"
        nodes.append({"id": sid, "label": s.title, "kind": "source"})
        if s.project_id:
            edges.append({"from": f"project:{s.project_id}", "to": sid, "kind": "references"})
        if s.topic and s.topic.strip():
            tk = f"topic:{s.topic.strip().lower()}"
            if tk not in seen_topics:
                seen_topics.add(tk)
                nodes.append({"id": tk, "label": s.topic.strip(), "kind": "topic"})
            edges.append({"from": sid, "to": tk, "kind": "tagged_topic"})
    for n in notes:
        nid = f"note:{n.id}"
        nodes.append({"id": nid, "label": n.title, "kind": "note"})
        if n.project_id:
            edges.append({"from": f"project:{n.project_id}", "to": nid, "kind": "documents"})
        if n.source_id:
            edges.append({"from": f"source:{n.source_id}", "to": nid, "kind": "derived_from"})
    for paper in papers:
        pid = f"paper:{paper.id}"
        nodes.append({"id": pid, "label": paper.title, "kind": "paper"})
        if paper.project_id:
            edges.append({"from": f"project:{paper.project_id}", "to": pid, "kind": "produces"})

    return {"nodes": nodes, "edges": edges}


@router.post("/papers/{paper_id}/share-link")
def create_paper_share_link(
    paper_id: str,
    expires_hours: int = Query(default=168, ge=1, le=720),
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Create a signed, expiring, read-only share token for one specific manuscript."""
    from datetime import datetime, timedelta, timezone
    import jwt
    from universal_os.config import get_settings

    paper = session.scalar(
        select(ResearchPaper).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id)
    )
    if paper is None:
        raise ResourceNotFound("Research paper")
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(hours=expires_hours)
    token = jwt.encode(
        {
            "type": "rakshika_paper_share",
            "paper_id": paper.id,
            "tenant_id": user.tenant_id,
            "iat": now,
            "exp": exp,
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="research.paper.share_link.create",
        resource_type="research_paper",
        resource_id=paper.id,
        metadata={"expires_hours": expires_hours},
    )
    session.commit()
    return {
        "paper_id": paper.id,
        "expires_at": exp.isoformat(),
        "share_path": f"/api/v1/research/shared/{token}",
        "note": "Read-only single-paper link; never grants workspace access.",
    }


@router.get("/shared/{token}")
def read_shared_paper(
    token: str,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Read-only view of a single manuscript via a valid signed share token."""
    import jwt
    from universal_os.config import get_settings

    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["type", "paper_id", "tenant_id", "exp", "iat"]},
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired share link.") from exc
    if claims.get("type") != "rakshika_paper_share":
        raise HTTPException(status_code=401, detail="Invalid share token type.")
    paper = session.scalar(
        select(ResearchPaper).where(
            ResearchPaper.id == claims["paper_id"],
            ResearchPaper.tenant_id == claims["tenant_id"],
        )
    )
    if paper is None:
        raise ResourceNotFound("Research paper")
    return {
        "title": paper.title,
        "authors": paper.authors,
        "status": paper.status,
        "version": paper.version,
        "abstract": paper.abstract,
        "introduction": paper.introduction,
        "related_work": paper.related_work,
        "methodology": paper.methodology,
        "results": paper.results,
        "discussion": paper.discussion,
        "limitations": paper.limitations,
        "conclusion": paper.conclusion,
        "read_only": True,
    }


@router.delete("/papers/{paper_id}", status_code=204, response_class=Response)
def delete_paper(
    paper_id: str,
    user: User = Depends(require_any_permission("projects:manage", "research:manage", "*")),
    session: Session = Depends(get_session),
) -> Response:
    item = session.scalar(select(ResearchPaper).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Research paper")
    session.delete(item)
    write_audit_event(session, tenant_id=user.tenant_id, actor_user_id=user.id, action="research.paper.delete", resource_type="research_paper", resource_id=paper_id)
    session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Local RAG Source-Grounded Search
# ---------------------------------------------------------------------------

@router.get("/search")
def rag_search(
    q: str = Query(..., min_length=2, max_length=500),
    project_id: str | None = None,
    limit: int = Query(10, ge=1, le=50),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    _ensure_project(session, user.tenant_id, project_id)
    return search_research_rag(
        session,
        tenant_id=user.tenant_id,
        query=q,
        project_id=project_id,
        limit=limit,
    )


class GroundedQaRequest(StrictResearchInput):
    question: str = Field(..., min_length=3, max_length=1000)
    project_id: str | None = None
    limit: int = Field(default=6, ge=1, le=20)


@router.post("/qa")
def grounded_research_qa(
    payload: GroundedQaRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Raksha local source-grounded Q&A (zero external AI calls, zero fabrication)."""
    _ensure_project(session, user.tenant_id, payload.project_id)
    rag = search_research_rag(
        session,
        tenant_id=user.tenant_id,
        query=payload.question,
        project_id=payload.project_id,
        limit=payload.limit,
    )
    hits = rag.get("results") or []
    if not hits:
        return {
            "question": rag["query"],
            "answer_status": "unknown",
            "summary": "No matching sources, notes, or manuscripts were found in your workspace. Raksha never fabricates citations or unsupported claims.",
            "citations": [],
            "external_calls": False,
        }
    return {
        "question": rag["query"],
        "answer_status": "source_derived",
        "summary": f"Found {len(hits)} grounded evidence passage(s) in your workspace. Review each source below before citing.",
        "citations": hits,
        "external_calls": False,
    }


class BibtexImportRequest(StrictResearchInput):
    bibtex: str = Field(min_length=10, max_length=200_000)
    project_id: str | None = None


def _parse_bibtex_entries(raw: str) -> list[dict[str, Any]]:
    """Lightweight safe parser for standard @article/@inproceedings/@misc BibTeX entries."""
    entries: list[dict[str, Any]] = []
    blocks = re.split(r"(?=@[A-Za-z]+\s*\{)", raw or "")
    for block in blocks:
        m = re.match(r"@([A-Za-z]+)\s*\{\s*([^,]+)\s*,(.*)\}\s*$", block.strip(), re.DOTALL)
        if not m:
            continue
        entry_type = m.group(1).lower()
        body = m.group(3)
        fields: dict[str, str] = {}
        for fm in re.finditer(r"([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|([0-9]+))", body):
            key = fm.group(1).lower()
            val = fm.group(2) if fm.group(2) is not None else (fm.group(3) if fm.group(3) is not None else fm.group(4))
            fields[key] = re.sub(r"\s+", " ", (val or "").strip().strip("{}"))
        title = fields.get("title", "").strip()
        if not title:
            continue
        year_raw = fields.get("year", "")
        year = int(year_raw) if year_raw.isdigit() and 1800 <= int(year_raw) <= 2100 else None
        stype = "paper" if entry_type in ("article", "inproceedings", "conference") else ("book" if entry_type == "book" else "misc")
        entries.append(
            {
                "title": title[:400],
                "authors": fields.get("author", "")[:600],
                "year": year,
                "venue": (fields.get("journal") or fields.get("booktitle") or fields.get("publisher") or "")[:240],
                "doi": fields.get("doi", "").removeprefix("https://doi.org/").removeprefix("http://doi.org/")[:160],
                "url": fields.get("url", "")[:512],
                "source_type": stype,
                "provenance": f"bibtex:{m.group(2).strip()}"[:120],
            }
        )
        if len(entries) >= 100:
            break
    return entries


@router.post("/sources/import-bibtex", status_code=status.HTTP_201_CREATED)
def import_bibtex_sources(
    payload: BibtexImportRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Bulk-import real references from Zotero / Google Scholar BibTeX text."""
    _ensure_project(session, user.tenant_id, payload.project_id)
    parsed = _parse_bibtex_entries(payload.bibtex)
    if not parsed:
        raise HTTPException(status_code=422, detail="No valid BibTeX entries with a title were found.")
    existing = session.scalars(select(ResearchSource).where(ResearchSource.tenant_id == user.tenant_id)).all()
    seen_dois = {(s.doi or "").strip().lower() for s in existing if (s.doi or "").strip()}
    seen_titles = {re.sub(r"[^a-z0-9]+", " ", (s.title or "").lower()).strip() for s in existing}

    created = 0
    skipped = 0
    for item in parsed:
        norm_title = re.sub(r"[^a-z0-9]+", " ", item["title"].lower()).strip()
        doi_low = item["doi"].lower()
        if (doi_low and doi_low in seen_dois) or (norm_title and norm_title in seen_titles):
            skipped += 1
            continue
        row = ResearchSource(
            id=str(uuid4()),
            tenant_id=user.tenant_id,
            project_id=payload.project_id or None,
            title=item["title"],
            authors=item["authors"],
            year=item["year"],
            venue=item["venue"],
            doi=item["doi"],
            url=item["url"],
            topic="",
            source_type=item["source_type"],
            provenance=item["provenance"],
            abstract_notes="",
            status="to_read",
            created_by=user.id,
        )
        session.add(row)
        if doi_low:
            seen_dois.add(doi_low)
        if norm_title:
            seen_titles.add(norm_title)
        created += 1
    session.commit()
    return {"imported": created, "skipped_duplicates": skipped, "total_parsed": len(parsed)}


@router.get("/prisma")
def prisma_summary(
    project_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Compute real PRISMA systematic-review flow counts from saved references."""
    q = select(ResearchSource).where(ResearchSource.tenant_id == user.tenant_id)
    if project_id:
        q = q.where(ResearchSource.project_id == project_id)
    rows = session.scalars(q).all()
    counts = Counter(r.status for r in rows)
    identified = len(rows)
    excluded = counts.get("excluded", 0)
    screened = identified - counts.get("to_read", 0)
    included = counts.get("reviewed", 0) + counts.get("cited", 0)
    reading = counts.get("reading", 0)
    return {
        "identified": identified,
        "to_read": counts.get("to_read", 0),
        "screened": max(0, screened),
        "reading": reading,
        "included": included,
        "cited": counts.get("cited", 0),
        "excluded": excluded,
    }


# ---------------------------------------------------------------------------
# Research Paper Inline Commenting & Review Threads
# ---------------------------------------------------------------------------

_PAPER_SECTIONS = Literal[
    "general", "abstract", "introduction", "related_work",
    "methodology", "results", "discussion", "limitations", "conclusion",
]


class PaperCommentCreate(StrictResearchInput):
    section: _PAPER_SECTIONS = "general"
    anchor_text: str = Field(default="", max_length=500)
    body: str = Field(min_length=1, max_length=4000)
    parent_comment_id: str | None = None


class PaperCommentUpdate(StrictResearchInput):
    status: Literal["open", "resolved"] | None = None
    body: str | None = Field(default=None, min_length=1, max_length=4000)


def _comment_payload(item: ResearchPaperComment) -> dict[str, Any]:
    return {
        "id": item.id,
        "paper_id": item.paper_id,
        "parent_comment_id": item.parent_comment_id,
        "section": item.section,
        "anchor_text": item.anchor_text,
        "body": item.body,
        "status": item.status,
        "author_id": item.author_id,
        "resolved_by": item.resolved_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


@router.get("/papers/{paper_id}/comments")
def list_paper_comments(
    paper_id: str,
    comment_status: str | None = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    paper = session.scalar(
        select(ResearchPaper.id).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id)
    )
    if paper is None:
        raise ResourceNotFound("Research paper")
    stmt = select(ResearchPaperComment).where(
        ResearchPaperComment.paper_id == paper_id,
        ResearchPaperComment.tenant_id == user.tenant_id,
    )
    if comment_status:
        stmt = stmt.where(ResearchPaperComment.status == comment_status)
    rows = session.scalars(stmt.order_by(ResearchPaperComment.created_at.asc())).all()
    items = [_comment_payload(r) for r in rows]
    return {"items": items, "count": len(items)}


@router.post("/papers/{paper_id}/comments", status_code=status.HTTP_201_CREATED)
def create_paper_comment(
    paper_id: str,
    payload: PaperCommentCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    paper = session.scalar(
        select(ResearchPaper.id).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id)
    )
    if paper is None:
        raise ResourceNotFound("Research paper")
    if payload.parent_comment_id:
        parent = session.scalar(
            select(ResearchPaperComment.id).where(
                ResearchPaperComment.id == payload.parent_comment_id,
                ResearchPaperComment.paper_id == paper_id,
                ResearchPaperComment.tenant_id == user.tenant_id,
            )
        )
        if parent is None:
            raise HTTPException(status_code=404, detail="Parent comment thread not found on this paper.")
    item = ResearchPaperComment(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        paper_id=paper_id,
        parent_comment_id=payload.parent_comment_id or None,
        section=payload.section,
        anchor_text=payload.anchor_text.strip(),
        body=payload.body.strip(),
        status="open",
        author_id=user.id,
    )
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="research.paper.comment.create",
        resource_type="research_paper_comment",
        resource_id=item.id,
        metadata={"paper_id": paper_id, "section": item.section},
    )
    session.commit()
    session.refresh(item)
    return _comment_payload(item)


@router.patch("/papers/{paper_id}/comments/{comment_id}")
def update_paper_comment(
    paper_id: str,
    comment_id: str,
    payload: PaperCommentUpdate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = session.scalar(
        select(ResearchPaperComment).where(
            ResearchPaperComment.id == comment_id,
            ResearchPaperComment.paper_id == paper_id,
            ResearchPaperComment.tenant_id == user.tenant_id,
        )
    )
    if item is None:
        raise ResourceNotFound("Paper comment")
    if payload.body is not None:
        if item.author_id != user.id:
            raise HTTPException(status_code=403, detail="Only the comment author can edit the comment text.")
        item.body = payload.body.strip()
    if payload.status is not None:
        item.status = payload.status
        item.resolved_by = user.id if payload.status == "resolved" else None
    item.updated_at = utc_now()
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="research.paper.comment.update",
        resource_type="research_paper_comment",
        resource_id=item.id,
        metadata={"status": item.status},
    )
    session.commit()
    session.refresh(item)
    return _comment_payload(item)


# ---------------------------------------------------------------------------
# Subject-based real arXiv research feed (Home view)
# ---------------------------------------------------------------------------

@router.get("/feed")
def get_subject_feed(
    topic: str = Query(default="Cybersecurity", min_length=2, max_length=120),
    limit: int = Query(default=8, ge=1, le=15),
    source: Literal["arxiv", "openalex", "all"] = Query(default="arxiv"),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return recent real preprints/works matching the researcher's chosen subject.

    Supports official arXiv Atom API and free OpenAlex API. Fails gracefully with
    an empty list and honest message when upstream services are unreachable.
    """
    _ = user  # auth required; tenant-safe read-only external lookup
    cleaned = topic.strip()
    items: list[dict[str, Any]] = []
    errors: list[str] = []

    if source in ("arxiv", "all"):
        per_src = limit if source == "arxiv" else max(1, (limit + 1) // 2)
        try:
            items.extend(fetch_arxiv_feed(cleaned, limit=per_src))
        except ReferenceImportError as exc:
            errors.append(str(exc))

    if source in ("openalex", "all"):
        per_src = limit if source == "openalex" else max(1, limit // 2)
        try:
            items.extend(fetch_openalex_feed(cleaned, limit=per_src))
        except ReferenceImportError as exc:
            errors.append(str(exc))

    items = items[:limit]
    if items:
        return {
            "topic": cleaned,
            "items": items,
            "count": len(items),
            "source": source,
            "status": "ok",
            "message": "; ".join(errors) if errors else "",
        }
    return {
        "topic": cleaned,
        "items": [],
        "count": 0,
        "source": source,
        "status": "unavailable" if errors else "ok",
        "message": "; ".join(errors) if errors else f"No recent works found for '{cleaned}'.",
    }


# ---------------------------------------------------------------------------
# Differentiators: Claim->Evidence Audit, Reproducibility Bundle, Gap Detector
# ---------------------------------------------------------------------------

_CLAIM_SIGNAL_RE = re.compile(
    r"(\b\d+(?:\.\d+)?\s?%|\b(?:outperforms?|reduces?|improves?|increases?|decreases?|proves?|demonstrates?|shows?\s+that|achieves?|significantly|superior)\b)",
    re.IGNORECASE,
)
_CITE_KEY_RE = re.compile(r"\\cite\{([^}]+)\}")
_BRACKET_CITE_RE = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]")


def _run_claim_audit(paper: ResearchPaper, sources: list[ResearchSource]) -> dict[str, Any]:
    known_keys = {_bibtex_key(s) for s in sources}
    items: list[dict[str, Any]] = []
    missing_cite_keys: set[str] = set()
    cited_count = 0
    uncited_count = 0

    for section_name, text in (
        ("abstract", paper.abstract),
        ("introduction", paper.introduction),
        ("related_work", paper.related_work),
        ("results", paper.results),
        ("discussion", paper.discussion),
        ("conclusion", paper.conclusion),
    ):
        if not text:
            continue
        for match in _CITE_KEY_RE.finditer(text):
            for raw_key in match.group(1).split(","):
                k = raw_key.strip()
                if k and k not in known_keys:
                    missing_cite_keys.add(k)
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        for sent in sentences:
            if not _CLAIM_SIGNAL_RE.search(sent):
                continue
            has_cite = bool(_CITE_KEY_RE.search(sent) or _BRACKET_CITE_RE.search(sent))
            if has_cite:
                cited_count += 1
            else:
                uncited_count += 1
            items.append(
                {
                    "section": section_name,
                    "sentence": sent[:280],
                    "status": "cited" if has_cite else "needs_citation",
                }
            )

    total = cited_count + uncited_count
    proof_score = round((cited_count / total) * 100) if total else 100
    return {
        "paper_id": paper.id,
        "title": paper.title,
        "total_claims": total,
        "cited_claims": cited_count,
        "uncited_claims": uncited_count,
        "proof_score": proof_score,
        "missing_citation_keys": sorted(missing_cite_keys),
        "items": items[:50],
    }


@router.get("/papers/{paper_id}/claim-audit")
def claim_evidence_audit(
    paper_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Check paper sentences containing empirical/causal claims for attached citations."""
    paper = session.scalar(
        select(ResearchPaper).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id)
    )
    if paper is None:
        raise ResourceNotFound("Research paper")
    sources = (
        session.scalars(
            select(ResearchSource).where(
                ResearchSource.tenant_id == user.tenant_id,
                ResearchSource.project_id == paper.project_id,
            )
        ).all()
        if paper.project_id
        else []
    )
    return _run_claim_audit(paper, sources)


@router.get("/papers/{paper_id}/reproducibility-bundle")
def reproducibility_bundle(
    paper_id: str,
    style: Literal["plain", "ieee", "acm", "apa"] = Query("plain"),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    """Download a reviewer-ready ZIP with LaTeX, BibTeX, experiments, checksums, and claim audit."""
    paper = session.scalar(
        select(ResearchPaper).where(ResearchPaper.id == paper_id, ResearchPaper.tenant_id == user.tenant_id)
    )
    if paper is None:
        raise ResourceNotFound("Research paper")
    sources = (
        session.scalars(
            select(ResearchSource).where(
                ResearchSource.tenant_id == user.tenant_id,
                ResearchSource.project_id == paper.project_id,
            )
        ).all()
        if paper.project_id
        else []
    )
    experiments = (
        session.scalars(
            select(ResearchExperiment).where(
                ResearchExperiment.tenant_id == user.tenant_id,
                ResearchExperiment.project_id == paper.project_id,
            )
        ).all()
        if paper.project_id
        else []
    )
    datasets = (
        session.scalars(
            select(ResearchDataset).where(
                ResearchDataset.tenant_id == user.tenant_id,
                ResearchDataset.project_id == paper.project_id,
            )
        ).all()
        if paper.project_id
        else []
    )

    audit = _run_claim_audit(paper, sources)
    exp_data = [_experiment_payload(e) for e in experiments]
    ds_data = [
        {
            "id": d.id,
            "name": d.name,
            "version": d.version,
            "sha256_checksum": d.sha256_checksum,
            "classification": d.classification,
        }
        for d in datasets
    ]
    doc_class_map = {
        "plain": r"\documentclass[11pt]{article}",
        "ieee": r"\documentclass[conference]{IEEEtran}",
        "acm": r"\documentclass[sigconf]{acmart}",
        "apa": r"\documentclass[man]{apa7}",
    }
    tex_lines = [
        doc_class_map[style],
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage{hyperref}",
        f"\\title{{{_latex_escape(paper.title)}}}",
        f"\\author{{{_latex_escape(paper.authors or 'Anonymous')}}}",
        r"\begin{document}",
        r"\maketitle",
    ]
    if paper.abstract:
        tex_lines += [r"\begin{abstract}", _latex_escape(paper.abstract), r"\end{abstract}"]
    for heading, text in (
        ("Introduction", paper.introduction),
        ("Related Work", paper.related_work),
        ("Methodology", paper.methodology),
        ("Results", paper.results),
        ("Discussion", paper.discussion),
        ("Limitations", paper.limitations),
        ("Conclusion", paper.conclusion),
    ):
        if text:
            tex_lines += [f"\\section{{{heading}}}", _latex_escape(text)]
    tex_lines.append(r"\end{document}")

    receipt = (
        f"# Rakshika Reproducibility Receipt\n\n"
        f"- **Paper:** {paper.title}\n"
        f"- **Version:** {paper.version}\n"
        f"- **Template Style:** {style}\n"
        f"- **Generated (UTC):** {utc_now().isoformat()}\n"
        f"- **Sources Included:** {len(sources)}\n"
        f"- **Experiments Included:** {len(experiments)}\n"
        f"- **Datasets Checksummed:** {len(datasets)}\n"
        f"- **Claim Proof Score:** {audit['proof_score']}% ({audit['cited_claims']}/{audit['total_claims']} cited claims)\n\n"
        "> Generated from tenant-isolated Rakshika workspace records. Independent human peer review is still required.\n"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("main.tex", "\n\n".join(tex_lines) + "\n")
        zf.writestr("experiments.json", json.dumps(exp_data, indent=2))
        zf.writestr("datasets_checksums.json", json.dumps(ds_data, indent=2))
        zf.writestr("claim_audit.json", json.dumps(audit, indent=2))
        zf.writestr("RECEIPT.md", receipt)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="rakshika-repro-{paper.id}.zip"'},
    )


@router.get("/gap-analysis")
def gap_analysis(
    project_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Identify real metadata, evidence, and topic coverage gaps across saved literature."""
    q = select(ResearchSource).where(ResearchSource.tenant_id == user.tenant_id)
    if project_id:
        q = q.where(ResearchSource.project_id == project_id)
    sources = session.scalars(q.limit(200)).all()
    total = len(sources)
    if not total:
        return {
            "total_sources": 0,
            "missing_doi": 0,
            "missing_abstract": 0,
            "missing_year": 0,
            "missing_venue": 0,
            "top_topics": [],
            "gaps": ["No saved literature sources yet. Save papers from Home or import DOIs/arXiv IDs."],
        }

    missing_doi = sum(1 for s in sources if not (s.doi or "").strip())
    missing_abstract = sum(1 for s in sources if not (s.abstract_notes or "").strip())
    missing_year = sum(1 for s in sources if not s.year)
    missing_venue = sum(1 for s in sources if not (s.venue or "").strip())
    topic_counts = Counter((s.topic or "").strip() for s in sources if (s.topic or "").strip())
    top_topics = [{"topic": k, "count": v} for k, v in topic_counts.most_common(10)]

    gaps: list[str] = []
    if missing_doi:
        gaps.append(f"{missing_doi}/{total} source(s) lack a verified DOI.")
    if missing_abstract:
        gaps.append(f"{missing_abstract}/{total} source(s) lack abstract or summary notes.")
    if missing_venue:
        gaps.append(f"{missing_venue}/{total} source(s) have no recorded venue/journal.")
    if total < 5:
        gaps.append("Fewer than 5 saved sources — add more baselines for a balanced literature review.")
    years = [s.year for s in sources if s.year]
    if years and max(years) < utc_now().year - 1:
        gaps.append(f"Newest source is from {max(years)} — consider checking recent arXiv/OpenAlex papers.")

    return {
        "total_sources": total,
        "missing_doi": missing_doi,
        "missing_abstract": missing_abstract,
        "missing_year": missing_year,
        "missing_venue": missing_venue,
        "top_topics": top_topics,
        "gaps": gaps,
    }
