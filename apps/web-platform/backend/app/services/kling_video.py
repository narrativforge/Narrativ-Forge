"""Kling AI video generation service for Narrativ Forge.

Wraps the Kling AI REST API (api.klingai.com) to:
  - Submit text-to-video or image-to-video generation jobs
  - Poll until complete or failed
  - Return a signed video URL ready for downstream use

Usage:
    from app.services.kling_video import KlingVideoService, KlingVideoRequest
    svc = KlingVideoService(settings)
    result = await svc.generate(KlingVideoRequest(prompt="..."))
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import httpx

from ..core.config import Settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

class KlingAspectRatio(str, Enum):
    RATIO_16_9 = "16:9"
    RATIO_9_16 = "9:16"
    RATIO_1_1 = "1:1"


class KlingDuration(str, Enum):
    FIVE = "5"
    TEN = "10"


class KlingMode(str, Enum):
    STD = "std"
    PRO = "pro"


@dataclass
class KlingVideoRequest:
    prompt: str
    negative_prompt: str = ""
    model_name: str = "kling-v2-master"
    aspect_ratio: KlingAspectRatio = KlingAspectRatio.RATIO_16_9
    duration: KlingDuration = KlingDuration.FIVE
    mode: KlingMode = KlingMode.STD
    cfg_scale: float = 0.5
    # For image-to-video: pass a public image URL
    image_url: Optional[str] = None
    # Caller-supplied idempotency key (auto-generated if empty)
    request_id: str = field(default_factory=lambda: _new_request_id())


@dataclass
class KlingVideoResult:
    task_id: str
    status: str          # "submitted" | "processing" | "succeed" | "failed"
    video_url: Optional[str] = None
    cover_url: Optional[str] = None
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None


class KlingError(Exception):
    """Raised when the Kling API returns an error or the job fails."""


# ---------------------------------------------------------------------------
# JWT-style HMAC token builder (Kling uses this for auth)
# ---------------------------------------------------------------------------

def _new_request_id() -> str:
    import uuid
    return str(uuid.uuid4())


def _build_auth_token(api_key: str, api_secret: str) -> str:
    """Build the Authorization header value Kling expects.

    Kling uses a custom JWT-like scheme:
        header.payload.signature
    where header+payload are base64url JSON and signature is HMAC-SHA256.
    """
    import base64, json

    now = int(time.time())
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(json.dumps({
        "iss": api_key,
        "exp": now + 1800,   # 30 min validity
        "nbf": now - 5,
    }).encode()).rstrip(b"=").decode()

    signing_input = f"{header}.{payload}".encode()
    signature = base64.urlsafe_b64encode(
        hmac.new(api_secret.encode(), signing_input, hashlib.sha256).digest()
    ).rstrip(b"=").decode()

    return f"{header}.{payload}.{signature}"


# ---------------------------------------------------------------------------
# Service class
# ---------------------------------------------------------------------------

class KlingVideoService:
    """Async Kling AI video generation client."""

    def __init__(self, settings: Settings) -> None:
        if not settings.kling_api_key or not settings.kling_api_secret:
            raise KlingError(
                "KLING_API_KEY and KLING_API_SECRET must be set in .env "
                "and kling_enabled=True in config before calling KlingVideoService."
            )
        self._api_key = settings.kling_api_key
        self._api_secret = settings.kling_api_secret
        self._base_url = settings.kling_base_url.rstrip("/")
        self._poll_interval = settings.video_poll_interval_seconds
        self._poll_max = settings.video_poll_max_attempts

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(self, req: KlingVideoRequest) -> KlingVideoResult:
        """Submit a generation job and poll until done. Returns the result."""
        task_id = await self._submit(req)
        logger.info("Kling job submitted: task_id=%s prompt=%r", task_id, req.prompt[:60])
        return await self._poll(task_id)

    async def get_status(self, task_id: str) -> KlingVideoResult:
        """Check the status of an existing task."""
        return await self._fetch_task(task_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        token = _build_auth_token(self._api_key, self._api_secret)
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    async def _submit(self, req: KlingVideoRequest) -> str:
        """POST /v1/videos/text2video or /v1/videos/image2video."""
        endpoint = "/v1/videos/image2video" if req.image_url else "/v1/videos/text2video"
        body: dict = {
            "model_name": req.model_name,
            "prompt": req.prompt,
            "negative_prompt": req.negative_prompt,
            "cfg_scale": req.cfg_scale,
            "mode": req.mode.value,
            "duration": req.duration.value,
            "aspect_ratio": req.aspect_ratio.value,
        }
        if req.image_url:
            body["image_url"] = req.image_url

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self._base_url}{endpoint}",
                headers=self._headers(),
                json=body,
            )
            _raise_for_kling_error(resp, "submit")
            data = resp.json()

        task_id = data.get("data", {}).get("task_id") or data.get("task_id")
        if not task_id:
            raise KlingError(f"Kling submit response missing task_id: {data}")
        return task_id

    async def _poll(self, task_id: str) -> KlingVideoResult:
        """Poll GET /v1/videos/text2video/{task_id} until terminal state."""
        for attempt in range(self._poll_max):
            result = await self._fetch_task(task_id)
            if result.status in ("succeed", "failed"):
                if result.status == "failed":
                    raise KlingError(f"Kling job failed (task_id={task_id}): {result.error_message}")
                return result
            logger.debug(
                "Kling poll %d/%d task_id=%s status=%s",
                attempt + 1, self._poll_max, task_id, result.status,
            )
            await _async_sleep(self._poll_interval)

        raise KlingError(
            f"Kling job timed out after {self._poll_max} polls "
            f"({self._poll_max * self._poll_interval:.0f}s): task_id={task_id}"
        )

    async def _fetch_task(self, task_id: str) -> KlingVideoResult:
        import re
        from urllib.parse import quote

        clean_task_id = (task_id or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", clean_task_id):
            raise KlingError("Invalid Kling task_id format")
        safe_task_id = quote(clean_task_id, safe="")
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                f"{self._base_url}/v1/videos/text2video/{safe_task_id}",
                headers=self._headers(),
            )
            _raise_for_kling_error(resp, "poll")
            data = resp.json().get("data", {})

        status = data.get("task_status", "unknown")
        works = data.get("task_result", {}).get("videos") or []
        video_url = works[0].get("url") if works else None
        cover_url = works[0].get("cover_image_url") if works else None
        duration_s = float(works[0]["duration"]) if works and "duration" in works[0] else None

        return KlingVideoResult(
            task_id=task_id,
            status=status,
            video_url=video_url,
            cover_url=cover_url,
            error_message=data.get("task_status_msg"),
            duration_seconds=duration_s,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _raise_for_kling_error(resp: httpx.Response, phase: str) -> None:
    if resp.status_code == 401:
        raise KlingError(f"Kling {phase}: 401 Unauthorized — check KLING_API_KEY / KLING_API_SECRET")
    if resp.status_code == 429:
        raise KlingError(f"Kling {phase}: 429 Rate limited — slow down or upgrade plan")
    if resp.status_code >= 400:
        raise KlingError(f"Kling {phase}: HTTP {resp.status_code} — {resp.text[:300]}")


async def _async_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)
