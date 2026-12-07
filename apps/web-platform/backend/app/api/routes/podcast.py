from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional
from app.services.podcast_engine import generate_burmese_duo_podcast, PODCAST_TEMPLATES
from app.api.dependencies import get_current_user
from app.api.routes.brain_soul import build_brain_soul_prompt_prefix
from app.db import get_db

router = APIRouter(prefix="/podcast", tags=["podcast"])

class GeneratePodcastRequest(BaseModel):
    topic: str
    synopsis: str
    template_key: Optional[str] = "cinema_deep_dive"

@router.get("/templates")
async def get_podcast_templates(user=Depends(get_current_user)):
    return {
        "status": "success",
        "templates": [
            {"key": k, "title": v["title"], "bgm": v["bgm_preset"]}
            for k, v in PODCAST_TEMPLATES.items()
        ]
    }

@router.post("/generate-duo")
async def generate_duo_episode(
    req: GeneratePodcastRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    soul_prefix = build_brain_soul_prompt_prefix(db, max_chars=1200)
    result = generate_burmese_duo_podcast(
        topic=req.topic,
        synopsis=req.synopsis,
        template_key=req.template_key or "cinema_deep_dive",
        brain_soul_prefix=soul_prefix,
    )
    return result
