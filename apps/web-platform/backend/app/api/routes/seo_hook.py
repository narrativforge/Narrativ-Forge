"""
SEO Hook Generator — Narrativ Forge brain feature.

Generates 5 viral hook/title variants from a story plot using LLM.
Falls back to extractive templates if LLM is unavailable.

Endpoints:
  POST /brain/seo/generate-hooks  — generate 5 hook variants
  GET  /brain/seo/hook-styles     — list available styles
"""
from __future__ import annotations

import json as _json
import logging

import httpx
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ...db import get_db
from ...core.config import settings
from ...services.ai_adapter import generate_structured_json
from ..dependencies import get_current_user
from .brain_soul import build_brain_soul_prompt_prefix

log = logging.getLogger("narrativ.seo_hook")
router = APIRouter(prefix="/brain/seo", tags=["seo-hook"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class HookVariant(BaseModel):
    style: str         # curiosity | suspense | trending | question | bold
    hook_text: str
    score: float       # 0.0–1.0 estimated engagement score
    reasoning: str


class HookRequest(BaseModel):
    story_title: str
    plot_summary: str
    genre: str = "general"
    target_audience: str = "general readers"


class HookResponse(BaseModel):
    story_title: str
    hooks: list[HookVariant]
    best_hook: str
    seo_keywords: list[str]


# ---------------------------------------------------------------------------
# Internal LLM helper — uses shared free-tier failover chain
# ---------------------------------------------------------------------------

def _call_free_llm_hooks(system: str, user: str) -> dict | None:
    """Query the shared multi-provider free LLM chain (Groq -> CF AI -> Pollinations -> OpenRouter -> Cohere)."""
    parsed, _provider = generate_structured_json(
        system_prompt=system,
        user_prompt=user,
        task="seo_hooks",
        temperature=0.7,
        max_tokens=900,
    )
    return parsed


# ---------------------------------------------------------------------------
# Fallback template hooks
# ---------------------------------------------------------------------------

def _fallback_hooks(title: str, genre: str, audience: str) -> tuple[list[dict], str, list[str]]:
    hooks = [
        {"style": "curiosity",  "hook_text": f"What really happens in {title}?",               "score": 0.60, "reasoning": "Curiosity gap drives clicks"},
        {"style": "suspense",   "hook_text": f"The untold truth behind {title}",                "score": 0.55, "reasoning": "Mystery builds anticipation"},
        {"style": "bold",       "hook_text": f"{title} — a story that changes everything",      "score": 0.50, "reasoning": "Bold claim demands attention"},
        {"style": "question",   "hook_text": f"Could {title} happen to you?",                   "score": 0.50, "reasoning": "Personal identification"},
        {"style": "trending",   "hook_text": f"Why everyone is talking about {title} right now", "score": 0.45, "reasoning": "Social proof signal"},
    ]
    best = hooks[0]["hook_text"]
    keywords = [genre.lower(), title.lower(), audience.lower()]
    return hooks, best, keywords


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/generate-hooks", response_model=HookResponse, status_code=status.HTTP_200_OK)
def generate_seo_hooks(
    payload: HookRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Generate 5 SEO hook variants for a story.

    Uses LLM (OpenRouter free tier) with an extractive fallback.
    No extra API key needed — reuses OPENROUTER_API_KEY.
    """
    soul_prefix = build_brain_soul_prompt_prefix(db, max_chars=1200)
    system_prompt = (
        f"{soul_prefix}"
        "You are an expert content strategist specialising in story hooks and SEO. "
        "Generate exactly 5 hook variants for the given story. "
        "Each hook must be under 20 words and maximise engagement. "
        "Styles must be: curiosity, suspense, trending, question, bold. "
        'Respond ONLY in JSON: {"hooks":[{"style":"curiosity","hook_text":"...","score":0.85,'
        '"reasoning":"..."},...], "best_hook":"...", "seo_keywords":["...","...","..."]}'
    )
    user_prompt = (
        f"Story Title: {payload.story_title}\n"
        f"Genre: {payload.genre}\n"
        f"Target Audience: {payload.target_audience}\n"
        f"Plot Summary: {payload.plot_summary[:1500]}"
    )

    parsed = _call_free_llm_hooks(system_prompt, user_prompt)

    hooks_data: list[dict] = []
    best_hook = ""
    seo_keywords: list[str] = []

    if isinstance(parsed, dict):
        raw_hooks = parsed.get("hooks") or []
        for idx, item in enumerate(raw_hooks):
            if not isinstance(item, dict) or not item.get("hook_text"):
                continue
            raw_score = item.get("score", 0.75)
            try:
                score = max(0.0, min(1.0, float(raw_score)))
            except (TypeError, ValueError):
                score = 0.75
            hooks_data.append({
                "style": str(item.get("style") or ("curiosity", "suspense", "trending", "question", "bold")[idx % 5]),
                "hook_text": str(item.get("hook_text")).strip()[:200],
                "score": score,
                "reasoning": str(item.get("reasoning") or "AI engagement analysis").strip()[:300],
            })
        best_hook = str(parsed.get("best_hook") or "")
        raw_kw = parsed.get("seo_keywords") or []
        seo_keywords = [str(k).strip() for k in raw_kw if str(k).strip()][:10]

    if not hooks_data:
        hooks_data, best_hook, seo_keywords = _fallback_hooks(
            payload.story_title, payload.genre, payload.target_audience
        )

    return HookResponse(
        story_title=payload.story_title,
        hooks=[HookVariant(**h) for h in hooks_data],
        best_hook=best_hook or (hooks_data[0]["hook_text"] if hooks_data else ""),
        seo_keywords=seo_keywords,
    )


@router.get("/hook-styles")
def list_hook_styles():
    """List available hook styles with descriptions."""
    return {
        "styles": [
            {"name": "curiosity",  "description": "Creates a knowledge gap the reader wants to fill"},
            {"name": "suspense",   "description": "Builds tension and mystery around the story"},
            {"name": "trending",   "description": "Uses social proof and trend signals"},
            {"name": "question",   "description": "Direct question that makes reader self-identify"},
            {"name": "bold",       "description": "Confident direct statement that commands attention"},
        ]
    }
