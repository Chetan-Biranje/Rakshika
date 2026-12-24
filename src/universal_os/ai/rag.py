"""Local-first, tenant-isolated embedding and RAG source-grounded research search.

Privacy & Integrity Guarantees:
- Never sends private research data to external embedding/LLM providers.
- Computes deterministic L2-normalized hashed feature vectors locally with zero network I/O.
- Strictly filters every candidate document by authenticated tenant_id (and optional project_id).
- Redacts secret patterns from returned snippets via `redact_string`.
- Returns explicit provenance metadata so callers can cite real stored records without fabrication.
"""
from __future__ import annotations

from hashlib import blake2b
import math
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.core.audit import redact_string
from universal_os.models import ResearchNote, ResearchPaper, ResearchSource

_EMBED_DIM = 256
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "your", "into", "about", "our",
    "their", "which", "will", "can", "also", "more", "than", "then", "such",
})


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS]


def embed_text(text: str, *, dim: int = _EMBED_DIM) -> list[float]:
    """Compute a deterministic, L2-normalized local feature vector (zero external calls)."""
    vec = [0.0] * dim
    tokens = _tokenize(text)
    if not tokens:
        return vec
    # Include unigrams and bigrams for better phrase matching on research terms.
    features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    for feat in features:
        digest = blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "big")
        idx = h % dim
        sign = 1.0 if ((h >> 32) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0.0:
        vec = [v / norm for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length L2-normalized vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True))


def _snippet(text: str, query_tokens: set[str], max_chars: int = 320) -> str:
    cleaned = redact_string(" ".join(text.split()))
    if len(cleaned) <= max_chars:
        return cleaned
    lowered = cleaned.lower()
    best_pos = 0
    for tok in query_tokens:
        pos = lowered.find(tok)
        if pos >= 0:
            best_pos = max(0, pos - 60)
            break
    slice_text = cleaned[best_pos : best_pos + max_chars]
    return ("..." if best_pos > 0 else "") + slice_text + ("..." if best_pos + max_chars < len(cleaned) else "")


def search_research_rag(
    session: Session,
    *,
    tenant_id: str,
    query: str,
    project_id: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Retrieve tenant-isolated, source-grounded research passages ranked by cosine similarity."""
    cleaned_query = " ".join(query.replace("\x00", "").split()).strip()
    if not cleaned_query:
        return {"query": "", "results": [], "count": 0, "grounding_mode": "local_hashed_embeddings"}
    query_vec = embed_text(cleaned_query)
    query_tokens = set(_tokenize(cleaned_query))
    candidates: list[dict[str, Any]] = []

    src_stmt = select(ResearchSource).where(ResearchSource.tenant_id == tenant_id)
    note_stmt = select(ResearchNote).where(ResearchNote.tenant_id == tenant_id)
    paper_stmt = select(ResearchPaper).where(ResearchPaper.tenant_id == tenant_id)
    if project_id:
        src_stmt = src_stmt.where(ResearchSource.project_id == project_id)
        note_stmt = note_stmt.where(ResearchNote.project_id == project_id)
        paper_stmt = paper_stmt.where(ResearchPaper.project_id == project_id)

    for src in session.scalars(src_stmt).all():
        corpus = f"{src.title} {src.authors} {src.topic} {src.venue} {src.abstract_notes}"
        score = cosine_similarity(query_vec, embed_text(corpus))
        if score > 0.0:
            candidates.append({
                "resource_type": "research_source",
                "resource_id": src.id,
                "project_id": src.project_id,
                "title": redact_string(src.title),
                "evidence_status": "source_derived",
                "provenance": src.provenance,
                "citation_hint": f"{src.authors or 'Unknown'} ({src.year or 'n.d.'}) {src.doi}".strip(),
                "score": round(score, 4),
                "snippet": _snippet(src.abstract_notes or src.title, query_tokens),
            })

    for note in session.scalars(note_stmt).all():
        corpus = f"{note.title} {note.category} {' '.join(note.tags or [])} {note.body}"
        score = cosine_similarity(query_vec, embed_text(corpus))
        if score > 0.0:
            candidates.append({
                "resource_type": "research_note",
                "resource_id": note.id,
                "project_id": note.project_id,
                "title": redact_string(note.title),
                "evidence_status": note.evidence_status,
                "provenance": f"note:v{note.version}",
                "citation_hint": f"Note ({note.category}, {note.evidence_status})",
                "score": round(score, 4),
                "snippet": _snippet(note.body or note.title, query_tokens),
            })

    for paper in session.scalars(paper_stmt).all():
        corpus = " ".join([
            paper.title, paper.abstract, paper.introduction, paper.related_work,
            paper.methodology, paper.results, paper.discussion, paper.limitations, paper.conclusion,
        ])
        score = cosine_similarity(query_vec, embed_text(corpus))
        if score > 0.0:
            candidates.append({
                "resource_type": "research_paper",
                "resource_id": paper.id,
                "project_id": paper.project_id,
                "title": redact_string(paper.title),
                "evidence_status": "hypothesis" if paper.status == "draft" else "source_derived",
                "provenance": f"paper:v{paper.version}:{paper.status}",
                "citation_hint": f"{paper.authors or 'Manuscript'} ({paper.status})",
                "score": round(score, 4),
                "snippet": _snippet(paper.abstract or paper.introduction or paper.title, query_tokens),
            })

    candidates.sort(key=lambda item: (-item["score"], item["resource_type"], item["resource_id"]))
    top = candidates[: max(1, min(limit, 50))]
    return {
        "query": redact_string(cleaned_query),
        "results": top,
        "count": len(top),
        "grounding_mode": "local_hashed_embeddings",
        "external_calls": False,
    }
