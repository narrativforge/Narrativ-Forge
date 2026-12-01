"""Video generation API routes for Narrativ Forge.

Endpoints:
  GET  /video-gen/status              — check which video providers are configured & enabled
  POST /video-gen/ltx/generate        — generate video via LTX-Video ZeroGPU (FREE)
  POST /video-gen/kling/generate      — submit a Kling AI text/image-to-video job
  GET  /video-gen/kling/{task_id}     — poll status of an existing Kling job
  POST /video-gen/attach-to-episode   — download a generated clip & attach it to an Episode
  POST /video-gen/generate-for-scene  — generate a clip from a Scene and optionally attach it
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import re
import socket
import tempfile
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ...core.config import settings
from ...db import get_db
from ...models import Asset, Episode, Scene, UploadSession
from ...services.kling_video import (
    KlingAspectRatio,
    KlingDuration,
    KlingError,
    KlingMode,
    KlingVideoRequest,
    KlingVideoResult,
    KlingVideoService,
)
from ...services.ai_adapter import generate_structured_json
from ...services.ltx_video import LTXVideoError, LTXVideoService
from ...services.storyboard_generator import StoryboardGeneratorService
from ...services.storage import (
    StorageError,
    build_object_key,
    get_storage,
    storage_provider_for_asset,
)
from ..dependencies import get_current_membership, require_roles

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/video-gen",
    tags=["video-generation"],
    dependencies=[Depends(get_current_membership)],
)

ALLOWED_VIDEO_HOSTS = (
    ".hf.space",
    "hf.space",
    ".huggingface.co",
    "huggingface.co",
    ".klingai.com",
    "klingai.com",
    "res.cloudinary.com",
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


class AttachVideoRequest(BaseModel):
    episode_id: str = Field(min_length=1)
    scene_id: Optional[str] = None
    video_url: str = Field(min_length=1, max_length=2000)
    title: str = Field(default="ai_generated_clip", min_length=1, max_length=150)
    duration_seconds: Optional[int] = Field(default=None, ge=1, le=3600)
    width: Optional[int] = Field(default=None, ge=64, le=4096)
    height: Optional[int] = Field(default=None, ge=64, le=4096)


class AttachVideoResponse(BaseModel):
    asset_id: str
    episode_id: str
    scene_id: Optional[str] = None
    version: int
    storage_provider: str
    file_size_bytes: int
    original_filename: str


class GenerateForSceneRequest(BaseModel):
    episode_id: str = Field(min_length=1)
    scene_id: str = Field(min_length=1)
    provider: Literal["auto", "ltx", "kling"] = "auto"
    aspect_ratio: KlingAspectRatio = KlingAspectRatio.RATIO_9_16
    duration_seconds: float = Field(default=4.0, ge=1.0, le=10.0)
    attach_as_asset: bool = True
    prompt_override: Optional[str] = Field(default=None, max_length=2000)


class GenerateForSceneResponse(BaseModel):
    provider: str
    prompt: str
    video_url: str
    duration_seconds: float
    asset: Optional[AttachVideoResponse] = None


# ---------------------------------------------------------------------------
# Helpers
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


def _get_ltx_service() -> LTXVideoService:
    if not settings.ltx_video_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ltx_disabled", "message": "LTX-Video is disabled. Set LTX_VIDEO_ENABLED=true"},
        )
    return LTXVideoService(
        hf_token=settings.huggingface_api_key or None,
        space_url=settings.ltx_video_space_url,
        timeout_seconds=settings.ltx_video_timeout_seconds,
    )


def _is_allowed_video_url(raw_url: str) -> str:
    """Validate that a generated video URL uses HTTPS on an allowlisted AI media host."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise HTTPException(status_code=422, detail="video_url must be a valid HTTPS URL")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=422, detail="video_url must not contain credentials")

    host = parsed.hostname.lower().rstrip(".")
    configured_hosts = {
        (urlparse(settings.ltx_video_space_url).hostname or "").lower().rstrip("."),
        (urlparse(settings.kling_base_url).hostname or "").lower().rstrip("."),
    } - {""}

    host_allowed = host in configured_hosts or any(
        host == suffix.lstrip(".") or (suffix.startswith(".") and host.endswith(suffix))
        for suffix in ALLOWED_VIDEO_HOSTS
    )
    if not host_allowed:
        raise HTTPException(
            status_code=422,
            detail=f"Host '{host}' is not an allowlisted AI video host",
        )

    # Reject literals / resolved private IPs to guard against DNS rebinding.
    try:
        ip_obj = ipaddress.ip_address(host)
        if not ip_obj.is_global:
            raise HTTPException(status_code=422, detail="Non-public IP hosts are not allowed")
    except ValueError:
        try:
            for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
                resolved_ip = ipaddress.ip_address(info[4][0])
                if not resolved_ip.is_global:
                    raise HTTPException(status_code=422, detail="Video host resolved to a non-public IP")
        except HTTPException:
            raise
        except socket.gaierror as exc:
            raise HTTPException(status_code=502, detail=f"Could not resolve video host: {host}") from exc

    return raw_url.strip()


def _safe_clip_filename(title: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", title.strip()).strip("._") or "ai_clip"
    return f"{cleaned[:120]}.mp4"


async def _download_and_attach_video(
    *,
    db: Session,
    episode: Episode,
    scene_id: Optional[str],
    video_url: str,
    title: str,
    duration_seconds: Optional[int],
    width: Optional[int],
    height: Optional[int],
) -> AttachVideoResponse:
    safe_url = _is_allowed_video_url(video_url)
    filename = _safe_clip_filename(title)

    temp_path: Optional[Path] = None
    digest = hashlib.sha256()
    size = 0
    try:
        with tempfile.NamedTemporaryFile(prefix="nf-ai-video-", suffix=".mp4", delete=False) as tmp:
            temp_path = Path(tmp.name)
            async with httpx.AsyncClient(timeout=120.0, follow_redirects=False) as client:
                current_url = safe_url
                # Follow at most 3 HTTPS redirects to allowlisted hosts only.
                for _ in range(4):
                    async with client.stream("GET", current_url) as resp:
                        if resp.is_redirect and resp.headers.get("location"):
                            current_url = _is_allowed_video_url(resp.headers["location"])
                            continue
                        resp.raise_for_status()
                        async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                            size += len(chunk)
                            if size > settings.max_upload_size_bytes:
                                raise HTTPException(status_code=413, detail="Generated video exceeds upload size limit")
                            digest.update(chunk)
                            tmp.write(chunk)
                        break
                else:
                    raise HTTPException(status_code=502, detail="Too many redirects while downloading generated video")

        if size == 0:
            raise HTTPException(status_code=502, detail="Downloaded video file was empty")

        asset_version = db.query(func.max(Asset.version)).filter(Asset.episode_id == episode.id).scalar() or 0
        reserved_version = db.query(func.max(UploadSession.reserved_version)).filter(
            UploadSession.episode_id == episode.id,
        ).scalar() or 0
        version = max(asset_version, reserved_version) + 1

        provider_name = storage_provider_for_asset("video", size, "video/mp4")
        object_key = build_object_key(episode.id, version, f"{uuid4().hex}_{filename}", "video")
        stored = get_storage(provider_name).upload_file(temp_path, object_key, "video/mp4")

        asset = Asset(
            id=str(uuid4()),
            episode_id=episode.id,
            scene_id=scene_id,
            asset_type="video",
            original_filename=filename,
            storage_provider=stored.provider,
            local_path=stored.local_path,
            object_key=stored.object_key,
            checksum_sha256=stored.checksum_sha256 or digest.hexdigest(),
            mime_type="video/mp4",
            file_size_bytes=stored.size_bytes,
            width=width,
            height=height,
            duration_seconds=duration_seconds,
            version=version,
            copyright_status="generated",
            status="uploaded",
            is_final=False,
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return AttachVideoResponse(
            asset_id=asset.id,
            episode_id=episode.id,
            scene_id=asset.scene_id,
            version=asset.version,
            storage_provider=asset.storage_provider,
            file_size_bytes=asset.file_size_bytes,
            original_filename=asset.original_filename,
        )
    except HTTPException:
        raise
    except (httpx.HTTPError, StorageError) as exc:
        raise HTTPException(status_code=502, detail=f"Failed to store generated video: {exc}") from exc
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)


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
async def kling_generate(
    body: KlingGenerateRequest,
    _=Depends(require_roles("owner", "editor")),
) -> KlingJobResponse:
    """Submit a Kling AI video generation job and wait for the result."""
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


@router.get(
    "/kling/{task_id}",
    response_model=KlingJobResponse,
    summary="Poll the status of a Kling AI job",
)
async def kling_poll(task_id: str) -> KlingJobResponse:
    """Check the current status of a previously submitted Kling job."""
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


@router.post(
    "/ltx/generate",
    response_model=LTXVideoResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate a video clip with LTX-Video (Free ZeroGPU)",
)
async def ltx_generate(
    body: LTXGenerateRequest,
    _=Depends(require_roles("owner", "editor")),
) -> LTXVideoResponse:
    """Generate a short video clip using Lightricks LTX-Video-Distilled on ZeroGPU."""
    svc = _get_ltx_service()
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


class StoryboardMotionRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    duration_seconds: float = Field(default=6.0, ge=3.0, le=30.0)


@router.post(
    "/storyboard-motion",
    summary="Generate free-tier AI keyframes + Ken Burns motion reel (always available fallback)",
)
def generate_storyboard_motion(
    body: StoryboardMotionRequest,
    _=Depends(require_roles("owner", "editor")),
):
    """Build 3 AI-choreographed keyframe images via Pollinations FLUX for browser WebM/Canvas rendering."""
    beat_defaults = [
        ("Opening Establishing Shot", f"{body.prompt}, wide establishing cinematic shot", "zoom_in"),
        ("Mid-Scene Action Progression", f"{body.prompt}, dynamic medium close-up motion", "pan_right"),
        ("Dramatic Climax Reveal", f"{body.prompt}, dramatic hero close-up lighting", "zoom_out"),
    ]
    parsed, ai_provider = generate_structured_json(
        system_prompt=(
            "Split a short video prompt into 3 cinematic camera keyframes. Respond ONLY with valid JSON: "
            "{\"frames\":[{\"caption\":\"...\",\"visual_prompt\":\"concise English visual prompt\","
            "\"motion_effect\":\"zoom_in|zoom_out|pan_left|pan_right\"}]}"
        ),
        user_prompt=f"Prompt: {body.prompt}\nAspect Ratio: {body.aspect_ratio}\nTotal Seconds: {body.duration_seconds}",
        task="storyboard_motion",
        temperature=0.65,
        max_tokens=800,
    )
    ai_frames = parsed.get("frames") if isinstance(parsed, dict) and isinstance(parsed.get("frames"), list) else []
    per_sec = round(body.duration_seconds / 3.0, 1)
    frames = []
    for idx, (def_cap, def_vis, def_fx) in enumerate(beat_defaults):
        f_ai = ai_frames[idx] if idx < len(ai_frames) and isinstance(ai_frames[idx], dict) else {}
        vis_prompt = str(f_ai.get("visual_prompt") or def_vis).strip()
        frames.append({
            "scene_number": idx + 1,
            "caption": str(f_ai.get("caption") or def_cap).strip()[:120],
            "visual_prompt": vis_prompt,
            "motion_effect": str(f_ai.get("motion_effect") or def_fx),
            "duration_seconds": per_sec,
            "image_url": StoryboardGeneratorService.build_storyboard_url(
                prompt=vis_prompt,
                aspect_ratio=body.aspect_ratio,
                model="flux",
                seed=42 + idx * 101,
                enhance=True,
            ),
        })
    return {
        "provider": "pollinations-flux-motion",
        "ai_director": ai_provider or "deterministic",
        "aspect_ratio": body.aspect_ratio,
        "duration_seconds": body.duration_seconds,
        "frames": frames,
    }


@router.post(
    "/attach-to-episode",
    response_model=AttachVideoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save an AI-generated video clip into an Episode's durable asset library",
)
async def attach_video_to_episode(
    body: AttachVideoRequest,
    membership=Depends(get_current_membership),
    _=Depends(require_roles("owner", "editor")),
    db: Session = Depends(get_db),
) -> AttachVideoResponse:
    episode = db.query(Episode).filter(
        Episode.id == body.episode_id,
        Episode.organization_id == membership.organization_id,
    ).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    if body.scene_id:
        scene = db.query(Scene).filter(
            Scene.id == body.scene_id,
            Scene.episode_id == episode.id,
        ).first()
        if not scene:
            raise HTTPException(status_code=422, detail="Scene does not belong to this episode")

    return await _download_and_attach_video(
        db=db,
        episode=episode,
        scene_id=body.scene_id,
        video_url=body.video_url,
        title=body.title,
        duration_seconds=body.duration_seconds,
        width=body.width,
        height=body.height,
    )


@router.post(
    "/generate-for-scene",
    response_model=GenerateForSceneResponse,
    summary="Generate an AI video clip directly from an Episode Scene",
)
async def generate_for_scene(
    body: GenerateForSceneRequest,
    membership=Depends(get_current_membership),
    _=Depends(require_roles("owner", "editor")),
    db: Session = Depends(get_db),
) -> GenerateForSceneResponse:
    episode = db.query(Episode).filter(
        Episode.id == body.episode_id,
        Episode.organization_id == membership.organization_id,
    ).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    scene = db.query(Scene).filter(
        Scene.id == body.scene_id,
        Scene.episode_id == episode.id,
    ).first()
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")

    prompt = (body.prompt_override or "").strip() or (
        f"Cinematic {scene.purpose} scene: {scene.description or scene.dialogue or episode.title}"
    ).strip()

    use_kling = body.provider == "kling" or (
        body.provider == "auto"
        and settings.kling_enabled
        and bool(settings.kling_api_key and settings.kling_api_secret)
    )

    if use_kling:
        svc = _get_kling_service()
        kling_dur = KlingDuration.TEN if body.duration_seconds >= 8 else KlingDuration.FIVE
        try:
            res = await svc.generate(
                KlingVideoRequest(
                    prompt=prompt,
                    aspect_ratio=body.aspect_ratio,
                    duration=kling_dur,
                )
            )
        except KlingError as exc:
            raise HTTPException(status_code=502, detail={"code": "kling_error", "message": str(exc)}) from exc
        if not res.video_url:
            raise HTTPException(status_code=502, detail="Kling returned no video URL")
        video_url = res.video_url
        actual_duration = float(int(kling_dur.value))
        width, height = (720, 1280) if body.aspect_ratio == KlingAspectRatio.RATIO_9_16 else (1280, 720)
        provider_used = "kling"
    else:
        svc = _get_ltx_service()
        if body.aspect_ratio == KlingAspectRatio.RATIO_9_16:
            width, height = 512, 704
        elif body.aspect_ratio == KlingAspectRatio.RATIO_1_1:
            width, height = 576, 576
        else:
            width, height = 704, 512
        ltx_duration = min(max(body.duration_seconds, 1.0), 8.0)
        try:
            res = await svc.generate_text_to_video(
                prompt=prompt,
                width=width,
                height=height,
                duration_seconds=ltx_duration,
            )
        except LTXVideoError as exc:
            raise HTTPException(status_code=502, detail={"code": "ltx_error", "message": str(exc)}) from exc
        video_url = res.video_url
        actual_duration = res.duration_seconds
        provider_used = "ltx-video-distilled"

    attached: Optional[AttachVideoResponse] = None
    if body.attach_as_asset:
        attached = await _download_and_attach_video(
            db=db,
            episode=episode,
            scene_id=scene.id,
            video_url=video_url,
            title=f"{episode.public_id}_scene_{scene.scene_number}",
            duration_seconds=max(1, round(actual_duration)),
            width=width,
            height=height,
        )

    return GenerateForSceneResponse(
        provider=provider_used,
        prompt=prompt,
        video_url=video_url,
        duration_seconds=actual_duration,
        asset=attached,
    )
