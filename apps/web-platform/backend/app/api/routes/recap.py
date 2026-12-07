from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...db import get_db
from ...services.recap_engine import (
    RECAP_TEMPLATES,
    generate_burmese_recap_script,
    simulate_auto_video_edit,
)
from ..dependencies import get_current_membership
from .brain_soul import build_brain_soul_prompt_prefix

logger = logging.getLogger("narrativ.api.recap")

router = APIRouter(
    prefix="/recap",
    tags=["Movie Recap & Auto Editing"],
    dependencies=[Depends(get_current_membership)],
)


class GenerateScriptRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200, json_schema_extra={"example": "Parasite (2019)"})
    synopsis: Optional[str] = Field(default="", max_length=5000, json_schema_extra={"example": "A poor family schemes to become employed by a wealthy family."})
    template_id: str = Field(default="thriller_suspense", json_schema_extra={"example": "thriller_suspense"})
    duration_seconds: int = Field(default=90, ge=30, le=600, json_schema_extra={"example": 90})


class AutoEditRequest(BaseModel):
    recap_script: Dict[str, Any]
    aspect_ratio: str = Field(default="9:16", json_schema_extra={"example": "9:16"})
    subtitle_style: str = Field(default="tiktok_yellow", json_schema_extra={"example": "tiktok_yellow"})


@router.get("/templates")
async def get_recap_templates() -> Dict[str, Any]:
    """Retrieve pre-configured Burmese movie recap style templates."""
    return {"templates": RECAP_TEMPLATES}


@router.post("/generate-script")
async def api_generate_script(
    payload: GenerateScriptRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Generate scene-by-scene Burmese movie recap narration script with timestamps.
    """
    try:
        result = generate_burmese_recap_script(
            title=payload.title,
            synopsis=payload.synopsis or "",
            template_id=payload.template_id,
            duration_seconds=payload.duration_seconds,
            soul_prefix=build_brain_soul_prompt_prefix(db, max_chars=1200),
        )
        return result
    except Exception as exc:
        logger.error("Failed to generate recap script: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/auto-edit")
async def api_auto_edit(payload: AutoEditRequest) -> Dict[str, Any]:
    """
    Auto-cut scenes, synthesize voiceover, burn Burmese subtitles, and render output video.
    """
    try:
        render_result = simulate_auto_video_edit(
            recap_data=payload.recap_script,
            aspect_ratio=payload.aspect_ratio,
            subtitle_style=payload.subtitle_style,
        )
        return render_result
    except Exception as exc:
        logger.error("Failed to execute auto-edit pipeline: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))
