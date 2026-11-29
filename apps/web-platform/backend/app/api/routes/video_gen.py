"""Video generation API routes for Narrativ Forge.

Endpoints:
  POST /video-gen/ltx/generate      — generate video via LTX-Video ZeroGPU (FREE)
  POST /video-gen/kling/generate    — submit a Kling AI text-to-video job
  GET  /video-gen/kling/{task_id}   — poll status of an existing Kling job
  GET  /video-gen/status            — check which video providers are configured & enabled
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ...core.config import settings
from ...services.kling_video import (
    KlingAspectRatio,
    KlingDuration,
    KlingError,
    KlingMode,
    KlingVideoRequest,
    KlingVideoResult,
    KlingVideoService,
)
from ...services.ltx_video import LTXVideoError, LTXVideoService
from ..dependencies import get_current_membership

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/video-gen",
    tags=["video-generation"],
    dependencies=[Depends(get_current_membership)],
)


# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------

class KlingGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2500, description="Scene description prompt")
    negative_prompt: str = Field(default="", max_length=500)
    model_name: str = Field(default="kling-v2-master")
    aspect_ratio: KlingAspectRatio = Field(default=KlingAspectRatio.RATIO_16_9)
    duration: KlingDuration = Field(default=KlingDuration.FIVE)
    mode: KlingMode = Field(default=KlingMode.STD)
    cfg_scale: float = Field(default=0.5, ge=0.0, le=1.0)
    image_url: Optional[str] = Field(default=None, description="For image-to-video: source image URL")


class VideoGenStatusResponse(BaseModel):
    kling_enabled: bool
    kling_configured: bool   # key + secret present
    aionlabs_enabled: bool
    aionlabs_configured: bool
    z_ai_enabled: bool
    ltx_video_enabled: bool  # always True (free ZeroGPU)


class KlingJobResponse(BaseModel):
    task_id: str
    status: str
    video_url: Optional[str] = None
    cover_url: Optional[str] = None
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _get_kling_service() -> KlingVideoService:
    if not settings.kling_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "kling_disabled",
                "message": "Kling AI is not enabled. Set KLING_ENABLED=true and provide KLING_API_KEY + KLING_API_SECRET in .env",
            },
        )
    try:
        return KlingVideoService(settings)
    except KlingError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "kling_misconfigured", "message": str(exc)},
        ) from exc


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/status", response_model=VideoGenStatusResponse, summary="Check video provider status")
def video_provider_status() -> VideoGenStatusResponse:
    """Return which video generation providers are configured and enabled.
    Safe to call without side effects — no API keys are exposed in the response.
    """
    return VideoGenStatusResponse(
        kling_enabled=settings.kling_enabled,
        kling_configured=bool(settings.kling_api_key and settings.kling_api_secret),
        aionlabs_enabled=settings.aionlabs_enabled,
        aionlabs_configured=bool(settings.aionlabs_api_key),
        z_ai_enabled=settings.z_ai_enabled,
        ltx_video_enabled=settings.ltx_video_enabled,
    )


@router.post(
    "/kling/generate",
    response_model=KlingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Generate a video clip with Kling AI",
)
async def kling_generate(body: KlingGenerateRequest) -> KlingJobResponse:
    """Submit a Kling AI video generation job and wait for the result.

    - **prompt**: Cinematic scene description (English works best; Myanmar is transliterated internally)
    - **duration**: "5" or "10" seconds
    - **mode**: "std" (faster) or "pro" (higher quality)
    - **image_url**: optional — provide to use image-to-video mode

    The endpoint is synchronous-looking but Kling jobs take 1–4 minutes;
    the server polls internally and returns once the job is complete or failed.
    For long-running pipelines use the async polling endpoint instead.
    """
    svc = _get_kling_service()
    req = KlingVideoRequest(
        prompt=body.prompt,
        negative_prompt=body.negative_prompt,
        model_name=body.model_name,
        aspect_ratio=body.aspect_ratio,
        duration=body.duration,
        mode=body.mode,
        cfg_scale=body.cfg_scale,
        image_url=body.image_url,
    )
    try:
        result: KlingVideoResult = await svc.generate(req)
    except KlingError as exc:
        logger.error("Kling generation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "kling_error", "message": str(exc)},
        ) from exc

    return KlingJobResponse(
        task_id=result.task_id,
        status=result.status,
        video_url=result.video_url,
        cover_url=result.cover_url,
        error_message=result.error_message,
        duration_seconds=result.duration_seconds,
    )


# ---------------------------------------------------------------------------
# LTX-Video (Free ZeroGPU) endpoints
# ---------------------------------------------------------------------------

class LTXGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000, description="Cinematic scene description")
    negative_prompt: str = Field(
        default="worst quality, inconsistent motion, blurry, jittery, distorted, watermark",
        max_length=500,
    )
    duration_seconds: float = Field(default=3.0, ge=1.0, le=8.0, description="Video length in seconds (1-8)")
    height: int = Field(default=512, ge=256, le=720, description="Output height (256-720)")
    width: int = Field(default=704, ge=256, le=1280, description="Output width (256-1280)")
    seed: int = Field(default=42, ge=0, le=2147483647)
    randomize_seed: bool = Field(default=True)
    guidance_scale: float = Field(default=1.0, ge=0.5, le=5.0)
    improve_texture: bool = Field(default=True)


class LTXVideoResponse(BaseModel):
    video_url: str
    seed: int
    duration_seconds: float
    width: int
    height: int
    provider: str = "ltx-video-distilled"


@router.post(
    "/ltx/generate",
    response_model=LTXVideoResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate a video clip with LTX-Video (Free ZeroGPU)",
)
async def ltx_generate(body: LTXGenerateRequest) -> LTXVideoResponse:
    """
    Generate a short video clip using Lightricks LTX-Video-Distilled on ZeroGPU.

    **FREE** — uses Hugging Face ZeroGPU (no billing required).
    Generation takes 5–60 seconds depending on queue depth and duration.

    - **prompt**: Cinematic scene description in English
    - **duration_seconds**: 1–8 seconds (keep ≤5s for best quality)
    - **height / width**: Output resolution (default 512×704)
    - Returns a **video_url** pointing to the generated MP4 on the HF Space

    > Note: The returned URL is a temporary HF Gradio file URL valid for ~24 hours.
    > Store the video in Supabase Storage if you need permanent access.
    """
    if not settings.ltx_video_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ltx_disabled", "message": "LTX-Video is disabled. Set LTX_VIDEO_ENABLED=true"},
        )

    svc = LTXVideoService(hf_token=settings.huggingface_api_key or None)
    try:
        result = await svc.generate_text_to_video(
            prompt=body.prompt,
            negative_prompt=body.negative_prompt,
            height=body.height,
            width=body.width,
            duration_seconds=body.duration_seconds,
            seed=body.seed,
            randomize_seed=body.randomize_seed,
            guidance_scale=body.guidance_scale,
            improve_texture=body.improve_texture,
        )
    except LTXVideoError as exc:
        logger.error("LTX-Video generation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "ltx_error", "message": str(exc)},
        ) from exc

    return LTXVideoResponse(
        video_url=result.video_url,
        seed=result.seed,
        duration_seconds=result.duration_seconds,
        width=result.width,
        height=result.height,
    )


@router.get(
    "/kling/{task_id}",
    response_model=KlingJobResponse,
    summary="Poll the status of a Kling AI job",
)
async def kling_poll(task_id: str) -> KlingJobResponse:
    """Check the current status of a previously submitted Kling job.

    Use this for async polling patterns: submit with /kling/generate in a background
    task and poll here from the frontend until status is 'succeed' or 'failed'.
    """
    svc = _get_kling_service()
    try:
        result: KlingVideoResult = await svc.get_status(task_id)
    except KlingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "kling_error", "message": str(exc)},
        ) from exc

    return KlingJobResponse(
        task_id=result.task_id,
        status=result.status,
        video_url=result.video_url,
        cover_url=result.cover_url,
        error_message=result.error_message,
        duration_seconds=result.duration_seconds,
    )


# ---------------------------------------------------------------------------
# LTX-Video (Free ZeroGPU) endpoints
# ---------------------------------------------------------------------------

class LTXGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000, description="Cinematic scene description")
    negative_prompt: str = Field(
        default="worst quality, inconsistent motion, blurry, jittery, distorted, watermark",
        max_length=500,
    )
    duration_seconds: float = Field(default=3.0, ge=1.0, le=8.0, description="Video length in seconds (1-8)")
    height: int = Field(default=512, ge=256, le=720, description="Output height (256-720)")
    width: int = Field(default=704, ge=256, le=1280, description="Output width (256-1280)")
    seed: int = Field(default=42, ge=0, le=2147483647)
    randomize_seed: bool = Field(default=True)
    guidance_scale: float = Field(default=1.0, ge=0.5, le=5.0)
    improve_texture: bool = Field(default=True)


class LTXVideoResponse(BaseModel):
    video_url: str
    seed: int
    duration_seconds: float
    width: int
    height: int
    provider: str = "ltx-video-distilled"


@router.post(
    "/ltx/generate",
    response_model=LTXVideoResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate a video clip with LTX-Video (Free ZeroGPU)",
)
async def ltx_generate(body: LTXGenerateRequest) -> LTXVideoResponse:
    """
    Generate a short video clip using Lightricks LTX-Video-Distilled on ZeroGPU.

    **FREE** — uses Hugging Face ZeroGPU (no billing required).
    Generation takes 5–60 seconds depending on queue depth and duration.

    - **prompt**: Cinematic scene description in English
    - **duration_seconds**: 1–8 seconds (keep ≤5s for best quality)
    - **height / width**: Output resolution (default 512×704)
    - Returns a **video_url** pointing to the generated MP4 on the HF Space

    > Note: The returned URL is a temporary HF Gradio file URL valid for ~24 hours.
    > Store the video in Supabase Storage if you need permanent access.
    """
    if not settings.ltx_video_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ltx_disabled", "message": "LTX-Video is disabled. Set LTX_VIDEO_ENABLED=true"},
        )

    svc = LTXVideoService(hf_token=settings.huggingface_api_key or None)
    try:
        result = await svc.generate_text_to_video(
            prompt=body.prompt,
            negative_prompt=body.negative_prompt,
            height=body.height,
            width=body.width,
            duration_seconds=body.duration_seconds,
            seed=body.seed,
            randomize_seed=body.randomize_seed,
            guidance_scale=body.guidance_scale,
            improve_texture=body.improve_texture,
        )
    except LTXVideoError as exc:
        logger.error("LTX-Video generation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "ltx_error", "message": str(exc)},
        ) from exc

    return LTXVideoResponse(
        video_url=result.video_url,
        seed=result.seed,
        duration_seconds=result.duration_seconds,
        width=result.width,
        height=result.height,
    )
