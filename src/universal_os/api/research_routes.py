"""Authenticated public-source research for Rakshika."""
import os
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from universal_os.api.dependencies import require_permission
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
