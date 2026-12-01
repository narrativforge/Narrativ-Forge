from __future__ import annotations

import html
import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

_LOCK = threading.Lock()
_TODAY_DATE = datetime.now(timezone.utc).date().isoformat()
_CALLS_TODAY: Dict[str, int] = {}
_TOTAL_CALLS: Dict[str, int] = {}
_ERRORS_TODAY: Dict[str, int] = {}
_EXHAUSTED_PROVIDERS: set[str] = set()
_LAST_USED: Dict[str, str] = {}


def _check_and_reset_day():
    global _TODAY_DATE
    current_day = datetime.now(timezone.utc).date().isoformat()
    if current_day != _TODAY_DATE:
        _TODAY_DATE = current_day
        _CALLS_TODAY.clear()
        _ERRORS_TODAY.clear()
        _EXHAUSTED_PROVIDERS.clear()


def record_ai_usage(provider: str, task: str = "chat", success: bool = True, error: Optional[str] = None):
    p = provider.lower()
    now_str = datetime.now(timezone.utc).isoformat()
    exhausted_newly = False
    with _LOCK:
        _check_and_reset_day()
        _TOTAL_CALLS[p] = _TOTAL_CALLS.get(p, 0) + 1
        _CALLS_TODAY[p] = _CALLS_TODAY.get(p, 0) + 1
        _LAST_USED[p] = now_str
        if not success:
            _ERRORS_TODAY[p] = _ERRORS_TODAY.get(p, 0) + 1
            if error and ("429" in error or "quota" in error.lower() or "rate" in error.lower()):
                if p not in _EXHAUSTED_PROVIDERS:
                    exhausted_newly = True
                _EXHAUSTED_PROVIDERS.add(p)

    if exhausted_newly:
        _dispatch_quota_alert("Narrativ-Forge", p, "HTTP 429 / quota or rate limit")


def mark_provider_exhausted(provider: str):
    p = provider.lower()
    exhausted_newly = False
    with _LOCK:
        if p not in _EXHAUSTED_PROVIDERS:
            exhausted_newly = True
        _EXHAUSTED_PROVIDERS.add(p)
    if exhausted_newly:
        _dispatch_quota_alert("Narrativ-Forge", p, "Provider marked exhausted")


def _dispatch_quota_alert(project: str, provider: str, reason: str):
    import asyncio
    import threading

    def _send():
        try:
            import httpx
            token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
            chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
            topic_id = os.getenv("TELEGRAM_TOPIC_ID", "").strip()
            if not token or not chat_id:
                return
            msg = (
                f"<b>[AI Quota Exhaustion Alert]</b>\n\n"
                f"• <b>Project:</b> {html.escape(project)}\n"
                f"• <b>Provider:</b> <code>{html.escape(provider.upper())}</code>\n"
                f"• <b>Reason:</b> {html.escape(reason)}\n"
                f"• <b>Status:</b> Auto-switched to next candidate in Fallback Chain."
            )
            payload = {
                "chat_id": chat_id,
                "text": msg,
                "parse_mode": "HTML",
            }
            if topic_id:
                payload["message_thread_id"] = int(topic_id)
            with httpx.Client(timeout=10.0) as client:
                client.post(f"https://api.telegram.org/bot{token}/sendMessage", json=payload)
        except Exception:
            pass

    threading.Thread(target=_send, daemon=True).start()


def get_ai_usage_summary(project_name: str = "Narrativ-Forge") -> Dict[str, Any]:
    from ..core.config import settings

    with _LOCK:
        _check_and_reset_day()

        provider_specs = {
            "groq": {
                "configured": bool(settings.groq_api_key and settings.groq_free_tier_enabled),
                "has_key": bool(settings.groq_api_key),
                "env_var": "GROQ_API_KEY",
                "model": settings.groq_model,
                "purpose": "Primary ultra-fast Burmese script & JSON generator (Free Tier)",
            },
            "cloudflare": {
                "configured": bool(
                    settings.cloudflare_account_id
                    and (settings.cloudflare_ai_api_token or settings.cloudflare_api_token)
                    and settings.cloudflare_ai_free_tier_enabled
                ),
                "has_key": bool(settings.cloudflare_account_id and (settings.cloudflare_ai_api_token or settings.cloudflare_api_token)),
                "env_var": "CLOUDFLARE_AI_API_TOKEN",
                "model": settings.cloudflare_ai_model,
                "purpose": "Workers AI fallback & Whisper speech transcription (10k neurons/day free)",
            },
            "pollinations": {
                "configured": bool(
                    settings.pollinations_api_key
                    and settings.pollinations_enabled
                    and settings.pollinations_chat_free_tier_enabled
                ),
                "has_key": bool(settings.pollinations_api_key),
                "env_var": "POLLINATIONS_API_KEY",
                "model": f"{settings.pollinations_chat_model} + FLUX",
                "purpose": "Free Burmese narrative chat & FLUX storyboard/manga panels",
            },
            "openrouter": {
                "configured": bool(settings.openrouter_api_key),
                "has_key": bool(settings.openrouter_api_key),
                "env_var": "OPENROUTER_API_KEY",
                "model": settings.openrouter_models,
                "purpose": "Free-only (:free allowlist) LLM failover chain",
            },
            "cohere": {
                "configured": bool(settings.cohere_api_key and settings.cohere_free_tier_enabled),
                "has_key": bool(settings.cohere_api_key),
                "env_var": "COHERE_API_KEY",
                "model": settings.cohere_model,
                "purpose": "Cohere free trial language model fallback",
            },
            "gemini": {
                "configured": bool(settings.gemini_api_key and settings.gemini_free_tier_enabled),
                "has_key": bool(settings.gemini_api_key),
                "env_var": "GEMINI_API_KEY",
                "model": settings.gemini_model,
                "purpose": "Google Gemini (requires free-tier project quota)",
            },
            "mistral": {
                "configured": bool(settings.mistral_api_key and settings.mistral_free_tier_enabled),
                "has_key": bool(settings.mistral_api_key),
                "env_var": "MISTRAL_API_KEY",
                "model": settings.mistral_model,
                "purpose": "Mistral optional opt-in provider",
            },
            "voyage": {
                "configured": bool(os.getenv("VOYAGE_API_KEY", "").strip()),
                "has_key": bool(os.getenv("VOYAGE_API_KEY", "").strip()),
                "env_var": "VOYAGE_API_KEY",
                "model": "voyage-3-lite",
                "purpose": "Semantic RAG embeddings",
            },
        }

        provider_stats = {}
        for prov, spec in provider_specs.items():
            if not spec["has_key"]:
                status = "unconfigured"
            elif not spec["configured"]:
                status = "disabled (opt-in off)"
            elif prov in _EXHAUSTED_PROVIDERS:
                status = "exhausted (quota/429)"
            else:
                status = "active"

            provider_stats[prov] = {
                "configured": spec["configured"],
                "has_key": spec["has_key"],
                "env_var": spec["env_var"],
                "model": spec["model"],
                "purpose": spec["purpose"],
                "status": status,
                "calls_today": _CALLS_TODAY.get(prov, 0),
                "total_calls": _TOTAL_CALLS.get(prov, 0),
                "errors_today": _ERRORS_TODAY.get(prov, 0),
                "last_used": _LAST_USED.get(prov, None),
            }

        return {
            "project": project_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "date": _TODAY_DATE,
            "total_calls_today": sum(_CALLS_TODAY.values()),
            "total_errors_today": sum(_ERRORS_TODAY.values()),
            "exhausted_providers": sorted(_EXHAUSTED_PROVIDERS),
            "active_chains": {
                "chat_priority": ["groq", "cloudflare", "pollinations", "openrouter", "cohere", "gemini", "mistral"],
                "image_priority": ["pollinations-flux"],
                "voice_priority": ["edge-tts"],
                "rag_priority": ["voyage", "cohere"],
            },
            "providers": provider_stats,
        }
