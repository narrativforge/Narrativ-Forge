from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import Episode, Idea, Script, Series
from ..dependencies import get_current_membership

router = APIRouter(prefix="/search", tags=["search"])


@router.get("")
def global_search(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    membership=Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    term = q.strip()
    if not term:
        return {"query": q, "limit": limit, "offset": offset, "total": 0, "results": []}

    pattern = f"%{term}%"
    results = []

    candidate_limit = offset + limit

    idea_query = db.query(Idea).filter(Idea.organization_id == membership.organization_id,
        or_(Idea.title.ilike(pattern), Idea.concept.ilike(pattern), Idea.hook.ilike(pattern))
    )
    for item in idea_query.order_by(Idea.created_at.desc()).limit(candidate_limit).all():
        results.append({
            "type": "idea",
            "id": item.id,
            "title": item.title,
            "status": item.status,
            "snippet": item.concept or item.hook or "",
            "created_at": item.created_at,
        })

    series_query = db.query(Series).filter(Series.organization_id == membership.organization_id,
        or_(Series.title.ilike(pattern), Series.description.ilike(pattern))
    )
    for item in series_query.order_by(Series.updated_at.desc()).limit(candidate_limit).all():
        results.append({
            "type": "series",
            "id": item.id,
            "title": item.title,
            "status": item.status,
            "snippet": item.description or "",
            "created_at": item.created_at,
        })

    episode_query = db.query(Episode).filter(Episode.organization_id == membership.organization_id,
        or_(Episode.title.ilike(pattern), Episode.synopsis.ilike(pattern), Episode.category.ilike(pattern))
    )
    for item in episode_query.order_by(Episode.updated_at.desc()).limit(candidate_limit).all():
        results.append({
            "type": "episode",
            "id": item.id,
            "title": item.title,
            "status": item.status,
            "snippet": item.synopsis or "",
            "created_at": item.created_at,
        })

    script_query = db.query(Script).join(Episode, Script.episode_id == Episode.id).filter(Episode.organization_id == membership.organization_id,
        or_(Script.title.ilike(pattern), Script.content.ilike(pattern))
    )
    for item in script_query.order_by(Script.updated_at.desc()).limit(candidate_limit).all():
        results.append({
            "type": "script",
            "id": item.id,
            "episode_id": item.episode_id,
            "title": item.title or "Untitled",
            "status": item.status,
            "version": item.version,
            "snippet": (item.content or "")[:240],
            "created_at": item.created_at,
        })

    normalized = term.casefold()
    def relevance(item):
        title = str(item.get("title") or "").casefold()
        snippet = str(item.get("snippet") or "").casefold()
        exact = 0 if normalized == title else 1
        prefix = 0 if title.startswith(normalized) else 1
        contains_title = 0 if normalized in title else 1
        contains_body = 0 if normalized in snippet else 1
        created = item["created_at"].timestamp() if item.get("created_at") else 0
        return (exact, prefix, contains_title, contains_body, -created)

    results.sort(key=relevance)
    total = idea_query.count() + series_query.count() + episode_query.count() + script_query.count()
    page = results[offset:offset + limit]
    return {
        "query": term,
        "limit": limit,
        "offset": offset,
        "total": total,
        "results": page,
    }


@router.get("/rag-config")
def get_rag_config():
    from ...services.rag_embeddings import get_rag_vector_schema
    return get_rag_vector_schema()


@router.get("/semantic")
def semantic_search(
    q: str = Query(min_length=1, max_length=200),
    membership=Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    """Hybrid Unicode trigram + lexical relevance search across Ideas, Series, Episodes & Scripts."""
    from ...services.rag_embeddings import VOYAGE_VECTOR_DIMENSION

    term = q.strip()
    norm_q = term.casefold()
    tokens = [tok for tok in norm_q.split() if tok][:8]

    def _trigrams(text: str) -> set[str]:
        s = f" {text.casefold()} "
        if len(s) < 3:
            return {s} if s.strip() else set()
        return {s[i : i + 3] for i in range(len(s) - 2)}

    q_trigrams = _trigrams(norm_q)

    def _score_text(title: str, body: str) -> float:
        combined = f"{title} {body}".casefold()
        if not combined.strip():
            return 0.0
        exact_boost = 0.55 if norm_q and norm_q in combined else 0.0
        title_boost = 0.2 if norm_q and norm_q in title.casefold() else 0.0
        token_hits = sum(1 for tok in tokens if tok in combined)
        token_score = (0.25 * (token_hits / len(tokens))) if tokens else 0.0
        c_tri = _trigrams(combined[:600])
        union_len = len(q_trigrams | c_tri) or 1
        trigram_jaccard = len(q_trigrams & c_tri) / union_len
        return round(min(1.0, exact_boost + title_boost + token_score + 0.4 * trigram_jaccard), 4)

    org_id = membership.organization_id
    scored: list[dict] = []

    for idea in db.query(Idea).filter(Idea.organization_id == org_id).order_by(Idea.created_at.desc()).limit(25).all():
        body = f"{idea.concept or ''} {idea.hook or ''}".strip()
        scored.append({
            "type": "idea",
            "id": idea.id,
            "title": idea.title,
            "snippet": body[:220],
            "similarity": _score_text(idea.title or "", body),
        })

    for series in db.query(Series).filter(Series.organization_id == org_id).order_by(Series.updated_at.desc()).limit(20).all():
        body = series.description or ""
        scored.append({
            "type": "series",
            "id": series.id,
            "title": series.title,
            "snippet": body[:220],
            "similarity": _score_text(series.title or "", body),
        })

    for ep in db.query(Episode).filter(Episode.organization_id == org_id).order_by(Episode.updated_at.desc()).limit(20).all():
        body = f"{ep.synopsis or ''} {ep.category or ''}".strip()
        scored.append({
            "type": "episode",
            "id": ep.id,
            "title": ep.title,
            "snippet": body[:220],
            "similarity": _score_text(ep.title or "", body),
        })

    for sc in (
        db.query(Script)
        .join(Episode, Script.episode_id == Episode.id)
        .filter(Episode.organization_id == org_id)
        .order_by(Script.updated_at.desc())
        .limit(20)
        .all()
    ):
        body = sc.content or ""
        scored.append({
            "type": "script",
            "id": sc.id,
            "episode_id": sc.episode_id,
            "title": sc.title or "Untitled",
            "snippet": body[:220],
            "similarity": _score_text(sc.title or "", body),
        })

    scored.sort(key=lambda x: x["similarity"], reverse=True)
    return {
        "query": q,
        "vector_dimension": VOYAGE_VECTOR_DIMENSION,
        "mode": "hybrid_trigram_lexical",
        "results": scored[:10],
    }

