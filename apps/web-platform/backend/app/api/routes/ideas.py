from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import Idea
from ...services.ai_adapter import generate_structured_json
from ..dependencies import get_current_membership, get_current_user, require_roles
from .brain_soul import build_brain_soul_prompt_prefix

router = APIRouter(prefix="/ideas", tags=["ideas"])


def validate_idea_gate(concept: str | None, category: str | None, status: str | None) -> None:
    if status == "planned" and (not concept or not concept.strip() or not category or not category.strip()):
        raise HTTPException(status_code=422, detail="Idea quality gate requires concept and category before planned")


class IdeaCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    concept: str | None = None
    category: str | None = Field(default=None, max_length=100)
    hook: str | None = None
    content_warning: str | None = Field(default=None, max_length=255)


class IdeaUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    concept: str | None = None
    category: str | None = Field(default=None, max_length=100)
    hook: str | None = None
    content_warning: str | None = Field(default=None, max_length=255)
    status: str | None = Field(default=None, max_length=40)


@router.get("")
def list_ideas(membership=Depends(get_current_membership), db: Session = Depends(get_db)):
    return db.query(Idea).filter(Idea.organization_id == membership.organization_id).order_by(Idea.created_at.desc()).all()


@router.post("", status_code=201)
def create_idea(payload: IdeaCreate, membership=Depends(get_current_membership), _: dict = Depends(require_roles("owner", "editor")), db: Session = Depends(get_db)):
    values = payload.model_dump()
    item = Idea(organization_id=membership.organization_id, **values)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{idea_id}")
def update_idea(idea_id: str, payload: IdeaUpdate, membership=Depends(get_current_membership), _: dict = Depends(require_roles("owner", "editor")), db: Session = Depends(get_db)):
    item = db.query(Idea).filter(Idea.id == idea_id, Idea.organization_id == membership.organization_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Idea not found")
    values = payload.model_dump(exclude_unset=True)
    next_status = values.get("status", item.status)
    validate_idea_gate(values.get("concept", item.concept), values.get("category", item.category), next_status)
    for key, value in values.items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{idea_id}", status_code=204)
def delete_idea(idea_id: str, membership=Depends(get_current_membership), _: dict = Depends(require_roles("owner", "editor")), db: Session = Depends(get_db)):
    item = db.query(Idea).filter(Idea.id == idea_id, Idea.organization_id == membership.organization_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Idea not found")
    db.delete(item)
    db.commit()
    return None


class IdeaBrainstormRequest(BaseModel):
    topic: str = Field(default="Myanmar Mystery & Sci-Fi Shorts", min_length=1, max_length=200)
    category: str = Field(default="mystery", max_length=100)


@router.post("/brainstorm")
def brainstorm_ideas(
    payload: IdeaBrainstormRequest,
    membership=Depends(get_current_membership),
    _: dict = Depends(require_roles("owner", "editor")),
    db: Session = Depends(get_db),
):
    """Brainstorm 3 Burmese/English short-form video story seeds via free AI chain."""
    soul_prefix = build_brain_soul_prompt_prefix(db, max_chars=1200)
    parsed, provider = generate_structured_json(
        system_prompt=(
            f"{soul_prefix}"
            "You are a viral Burmese short-form content director. Generate 3 distinct video story ideas. "
            "Respond ONLY with valid JSON: {\"ideas\":[{\"title\":\"...\",\"concept\":\"...\",\"category\":\"...\",\"hook\":\"...\"}]}"
        ),
        user_prompt=f"Topic: {payload.topic}\nCategory: {payload.category}",
        task="idea_brainstorm",
        temperature=0.75,
        max_tokens=900,
    )
    ideas_list = parsed.get("ideas") if isinstance(parsed, dict) and isinstance(parsed.get("ideas"), list) else []
    cleaned = [
        {
            "title": str(item.get("title") or "").strip()[:200],
            "concept": str(item.get("concept") or "").strip()[:1000],
            "category": str(item.get("category") or payload.category).strip()[:80],
            "hook": str(item.get("hook") or "").strip()[:300],
        }
        for item in ideas_list
        if isinstance(item, dict) and item.get("title")
    ][:3]
    if not cleaned:
        t = payload.topic.strip()
        cleaned = [
            {
                "title": f"{t}: The Untold Secret",
                "concept": f"Explore a surprising 60-second angle on {t} with a dramatic plot twist.",
                "category": payload.category,
                "hook": f"လူအများ မသိသေးတဲ့ {t} ရဲ့ နောက်ကွယ်က လျှို့ဝှက်ချက်…",
            }
        ]
    return {"ideas": cleaned, "provider": provider or "template-fallback"}
