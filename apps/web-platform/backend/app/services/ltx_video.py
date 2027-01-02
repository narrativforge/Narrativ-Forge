"""
LTX-Video AI Video Generation Service
Uses Lightricks LTX-Video-Distilled ZeroGPU Space (Free)
Space: https://huggingface.co/spaces/Lightricks/ltx-video-distilled

Pipeline:
  1. POST /gradio_api/queue/join  → event_id
  2. GET  /gradio_api/queue/data  → SSE stream → process_completed
  3. Extract video URL from output data
  4. Download MP4 and upload to Supabase Storage (or return direct URL)

fn_index mapping (Lightricks/ltx-video-distilled):
  0: /handle_image_upload_for_dims
  1: /handle_video_upload_for_dims
  2: /update_task_image
  3: /update_task_text
  4: /text_to_video   <-- PRIMARY
  5: /image_to_video
  6: /video_to_video
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SPACE_BASE = "https://lightricks-ltx-video-distilled.hf.space"
FN_TEXT_TO_VIDEO = 4  # /text_to_video
DEFAULT_NEGATIVE = "worst quality, inconsistent motion, blurry, jittery, distorted, watermark"
STREAM_TIMEOUT = 200.0  # seconds to wait for video generation


class LTXVideoError(Exception):
    """Raised when LTX-Video generation fails."""


class LTXVideoResult:
    def __init__(
        self,
        video_url: str,
        seed: int,
        duration_seconds: float,
        width: int,
        height: int,
    ):
        self.video_url = video_url
        self.seed = seed
        self.duration_seconds = duration_seconds
        self.width = width
        self.height = height


class LTXVideoService:
    """
    Wraps the Lightricks LTX-Video-Distilled Gradio Space API.
    Uses ZeroGPU (free) — no API key billing required.
    HuggingFace token is optional but reduces rate limiting.
    """

    def __init__(
        self,
        hf_token: Optional[str] = None,
        space_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ):
        self.hf_token = hf_token
        self.space_url = (space_url or SPACE_BASE).rstrip("/")
        self.timeout_seconds = float(timeout_seconds or STREAM_TIMEOUT)
        self._base_headers = {}
        if hf_token:
            self._base_headers["Authorization"] = f"Bearer {hf_token}"
            self._base_headers["HF-Token"] = hf_token

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    async def generate_text_to_video(
        self,
        prompt: str,
        negative_prompt: str = DEFAULT_NEGATIVE,
        height: int = 512,
        width: int = 704,
        duration_seconds: float = 3.0,
        seed: int = 42,
        randomize_seed: bool = True,
        guidance_scale: float = 1.0,
        improve_texture: bool = True,
    ) -> LTXVideoResult:
        """
        Generate a video from a text prompt using LTX-Video-Distilled.

        Args:
            prompt: Cinematic scene description.
            negative_prompt: What to avoid in the video.
            height: Output height in pixels (default 512).
            width: Output width in pixels (default 704).
            duration_seconds: Video length 1–8s (default 3s).
            seed: RNG seed (ignored if randomize_seed=True).
            randomize_seed: Randomize seed each call.
            guidance_scale: CFG scale (distilled model uses ~1.0).
            improve_texture: Enable multi-scale texture improvement.

        Returns:
            LTXVideoResult with video_url pointing to the Gradio Space file.
        """
        session_hash = f"narrativ_{uuid.uuid4().hex[:12]}"
        safe_prompt = prompt.replace("\r", " ").replace("\n", " ")[:60]
        logger.info("[LTX] Queuing text_to_video | prompt=%s... | session=%s", safe_prompt, session_hash)

        event_id = await self._queue_job(
            session_hash=session_hash,
            data=[
                prompt,
                negative_prompt,
                None,              # image_n (unused for text2video)
                None,              # video_n (unused for text2video)
                float(height),
                float(width),
                "text-to-video",   # task
                float(duration_seconds),
                9,                 # Frames to use from input (unused for t2v)
                seed,
                randomize_seed,
                guidance_scale,
                improve_texture,
            ],
            fn_index=FN_TEXT_TO_VIDEO,
        )
        logger.info("[LTX] Job queued | event_id=%s", event_id)

        result_data = await self._poll_result(session_hash)
        logger.info("[LTX] Job completed | session=%s", session_hash)

        return self._parse_result(result_data, duration_seconds=duration_seconds, width=width, height=height)

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    async def _queue_job(self, session_hash: str, data: list, fn_index: int) -> str:
        """Submit a job to the Gradio queue. Returns event_id."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(
                f"{self.space_url}/gradio_api/queue/join",
                headers={**self._base_headers, "Content-Type": "application/json"},
                json={
                    "data": data,
                    "fn_index": fn_index,
                    "session_hash": session_hash,
                },
            )
            if r.status_code != 200:
                raise LTXVideoError(f"Queue join failed: HTTP {r.status_code} — {r.text[:300]}")
            body = r.json()
            event_id = body.get("event_id")
            if not event_id:
                raise LTXVideoError(f"No event_id in queue response: {body}")
            return event_id

    async def _poll_result(self, session_hash: str) -> dict:
        """
        Poll the SSE stream until process_completed or error.
        Returns the raw output dict from process_completed message.
        """
        url = f"{self.space_url}/gradio_api/queue/data"
        headers = {**self._base_headers, "Accept": "text/event-stream"}
        params = {"session_hash": session_hash}
        start = time.monotonic()

        async with httpx.AsyncClient(timeout=self.timeout_seconds + 10) as client:
            async with client.stream("GET", url, headers=headers, params=params, timeout=self.timeout_seconds) as stream:
                async for line in stream.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    elapsed = time.monotonic() - start
                    if elapsed > self.timeout_seconds:
                        raise LTXVideoError(f"Generation timed out after {elapsed:.0f}s")

                    try:
                        import json
                        data = json.loads(line[5:].strip())
                    except Exception:
                        continue

                    msg_type = data.get("msg", "")

                    if msg_type == "process_completed":
                        if not data.get("success", True):
                            raise LTXVideoError(f"Process failed: {data}")
                        return data

                    elif msg_type == "error":
                        raise LTXVideoError(f"Space error: {data}")

                    elif msg_type in ("estimation", "queue_full"):
                        rank = data.get("rank", "?")
                        eta = data.get("eta", 0)
                        logger.debug("[LTX] Queue rank=%s ETA=%.0fs", rank, eta)

                    elif msg_type == "process_starts":
                        logger.info("[LTX] Generation started")

        raise LTXVideoError("SSE stream ended without process_completed")

    def _parse_result(self, result_data: dict, duration_seconds: float, width: int, height: int) -> LTXVideoResult:
        """Extract video URL and seed from process_completed output."""
        out_items = result_data.get("output", {}).get("data", [])
        video_url: Optional[str] = None
        actual_seed: int = 42

        for item in out_items:
            if isinstance(item, dict) and "video" in item:
                v = item["video"]
                if isinstance(v, dict):
                    url = v.get("url") or v.get("path", "")
                    if url:
                        # Make absolute
                        video_url = url if url.startswith("http") else f"{self.space_url}{url}"
                elif isinstance(v, str):
                    video_url = v if v.startswith("http") else f"{self.space_url}{v}"
            elif isinstance(item, int) and not isinstance(item, bool):
                actual_seed = item

        if not video_url:
            raise LTXVideoError(f"No video URL found in output: {out_items}")

        return LTXVideoResult(
            video_url=video_url,
            seed=actual_seed,
            duration_seconds=duration_seconds,
            width=width,
            height=height,
        )
