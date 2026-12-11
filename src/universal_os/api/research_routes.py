"""Authenticated public-source research for Rakshika."""
import os
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user, require_permission
from universal_os.db import get_session
from universal_os.models import ResearchDraft, User
from universal_os.tapline import TaplineError, search

router = APIRouter(prefix="/research", tags=["research"])


class SearchRequest(BaseModel):
    engine: Literal["brave", "bing"]
    query: str = Field(min_length=1, max_length=400)


class SourceResult(BaseModel):
    title: str
    url: str


@router.post(
    "/search",
    response_model=list[SourceResult],
    dependencies=[Depends(require_permission("projects:manage"))],
)
def search_sources(request: SearchRequest) -> list[SourceResult]:
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Enter a search query.")
    api_key = os.getenv("TAPLINE_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503, detail="Tapline is not configured for this deployment.")
    try:
        response = search(request.engine, query, api_key)
    except TaplineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    results = response.get("results")
    if not isinstance(results, list):
        raise HTTPException(status_code=502, detail="Tapline returned an unexpected search response.")

    sources = []
    seen = set()
    for item in results[:50]:
        if not isinstance(item, dict):
            continue
        title, url = item.get("title"), item.get("url")
        if not isinstance(title, str) or not isinstance(url, str):
            continue
        title, url = title.strip(), url.strip()
        if not title or not url or len(url) > 2048:
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                continue
            if parsed.username or parsed.password:
                continue
        except ValueError:
            continue
        if url in seen:
            continue
        seen.add(url)
        sources.append(SourceResult(title=title[:200], url=url))
    return sources


class DraftSource(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1, max_length=2048)


class DraftEvidence(BaseModel):
    source: int = Field(ge=0)
    note: str = Field(min_length=1, max_length=5000)


class DraftFinding(BaseModel):
    evidence: int = Field(ge=0)
    note: str = Field(min_length=1, max_length=5000)


class DraftDocument(BaseModel):
    question: str = Field(max_length=5000)
    sources: list[DraftSource] = Field(max_length=200)
    evidence: list[DraftEvidence] = Field(max_length=200)
    findings: list[DraftFinding] = Field(max_length=200)

    @model_validator(mode="after")
    def check_references(self):
        if any(row.source >= len(self.sources) for row in self.evidence):
            raise ValueError("Evidence must refer to a source in the draft.")
        if any(row.evidence >= len(self.evidence) for row in self.findings):
            raise ValueError("Findings must refer to evidence in the draft.")
        return self


class DraftWrite(BaseModel):
    revision: int = Field(ge=0)
    document: DraftDocument


@router.get("/draft")
def get_draft(
    user: User = Depends(get_current_user), session: Session = Depends(get_session),
):
    draft = session.get(ResearchDraft, user.id)
    return {"revision": draft.revision, "document": draft.document} if draft else {
        "revision": 0, "document": None,
    }


@router.put("/draft")
def save_draft(
    payload: DraftWrite,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    document = payload.document.model_dump()
    revision = payload.revision + 1
    if payload.revision == 0:
        session.add(ResearchDraft(user_id=user.id, revision=revision, document=document))
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise HTTPException(409, "A saved draft already exists. Load it before saving.") from exc
    else:
        result = session.execute(
            update(ResearchDraft)
            .where(ResearchDraft.user_id == user.id, ResearchDraft.revision == payload.revision)
            .values(revision=revision, document=document)
        )
        if result.rowcount != 1:
            raise HTTPException(409, "The saved draft changed. Load the latest version before saving.")
        session.commit()
    return {"revision": revision}
