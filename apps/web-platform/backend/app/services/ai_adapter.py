from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from ..core.config import settings
from .provider_fallback import is_retryable_provider_error
from .provider_registry import ProviderRegistry, ProviderSpec

logger = logging.getLogger(__name__)


@dataclass
class ContentPlan:
    hook: str
    script: str
    scenes: list[dict]


class AIAdapter(Protocol):
    def create_content_plan(self, *, idea: str, category: str | None = None) -> ContentPlan:
        ...


class MockAIAdapter:
    """Deterministic adapter for local development, CI and safe fallback."""
    def create_content_plan(self, *, idea: str, category: str | None = None) -> ContentPlan:
        hook = idea.strip()[:120]
        script = f"{idea.strip()}\n\nအဓိကအချက်တွေကို အတိုချုံးရှင်းပြပြီး လူကြည့်သူအတွက် အသုံးဝင်တဲ့အဆုံးသတ်တစ်ခု ပေးမယ်။"
        return ContentPlan(hook=hook, script=script, scenes=[
            {"scene_number": 1, "purpose": "hook", "description": hook, "dialogue": hook, "duration_seconds": 5},
            {"scene_number": 2, "purpose": "body", "description": "Main explanation", "dialogue": script, "duration_seconds": 20},
        ])


@dataclass(frozen=True)
class ChatProvider:
    name: str
    api_key: str
    base_url: str
    model: str
    priority: int


def _extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        # Handle reasoning/preamble wrappers around a JSON object
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            raise
        value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("AI response must be a JSON object")
    return value


def _normalize_plan(value: dict[str, Any], idea: str) -> ContentPlan:
    hook = str(value.get("hook") or idea.strip()[:120]).strip()[:120]
    script = str(value.get("script") or "").strip()
    if not script:
        raise ValueError("AI provider returned an empty script")
    scenes: list[dict] = []
    raw_scenes = value.get("scenes")
    if isinstance(raw_scenes, list):
        for index, item in enumerate(raw_scenes, start=1):
            if not isinstance(item, dict):
                continue
            scenes.append({
                "scene_number": int(item.get("scene_number") or index),
                "purpose": str(item.get("purpose") or ("hook" if index == 1 else "body")),
                "description": str(item.get("description") or item.get("dialogue") or ""),
                "dialogue": str(item.get("dialogue") or item.get("description") or ""),
                "duration_seconds": int(item.get("duration_seconds") or 10),
            })
    if not scenes:
        scenes = [{"scene_number": 1, "purpose": "body", "description": script[:500], "dialogue": script, "duration_seconds": 30}]
    return ContentPlan(hook=hook, script=script, scenes=scenes)


FREE_OPENROUTER_CHAT_MODELS = frozenset({
    "baidu/ernie-5.5-flash-preview:free",
    "google/gemma-4-26b-a4b-it:free",
    "google/gemma-4-31b-it:free",
    "liquid/lfm-3-1.7b:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-lightning:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "particle-ai/particle-1:free",
    "recursive/flint-v1.1:free",
    "scaledown/toolcall:free",
    # dots-studio/dots-3-note-preview:free was sunset on 2026-09-30 and is excluded.
})


def _is_free_openrouter_model(model: str) -> bool:
    """Fail closed to vetted chat-capable IDs from the owner's list."""
    normalized = model.strip()
    return normalized in FREE_OPENROUTER_CHAT_MODELS


def _is_safe_openrouter_base_url(base_url: str) -> bool:
    """Prevent sending the OpenRouter credential to an arbitrary compatible endpoint."""
    parsed = urlparse(base_url.strip())
    return (
        parsed.scheme == "https"
        and parsed.hostname == "openrouter.ai"
        and parsed.port in (None, 443)
        and parsed.path.rstrip("/") == "/api/v1"
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
    )


def _provider_family(name: str) -> str:
    if name.startswith("openrouter-"):
        return "openrouter"
    return name.split("-", 1)[0].lower()


def _is_safe_compatible_base_url(provider_name: str, base_url: str) -> bool:
    """Never send a provider key to a non-canonical HTTPS endpoint."""
    family = _provider_family(provider_name)
    expected = {
        "groq": ("api.groq.com", "/openai/v1"),
        "gemini": ("generativelanguage.googleapis.com", "/v1beta/openai"),
        "mistral": ("api.mistral.ai", "/v1"),
        "cohere": ("api.cohere.ai", "/compatibility/v1"),
        "nvidia": ("integrate.api.nvidia.com", "/v1"),
        "pollinations": ("gen.pollinations.ai", "/v1"),
    }
    if family == "openrouter":
        return _is_safe_openrouter_base_url(base_url)
    if family not in expected:
        # Unknown adapter names must fail closed to avoid sending credentials
        # to an endpoint that has not been explicitly approved.
        return False
    parsed = urlparse(base_url.strip())
    host, path = expected[family]
    return (
        parsed.scheme == "https"
        and parsed.hostname == host
        and parsed.port in (None, 443)
        and parsed.path.rstrip("/") == path
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
    )


def _http_status(exc: BaseException) -> int | None:
    response = getattr(exc, "response", None)
    raw = getattr(exc, "status_code", None) or getattr(exc, "status", None) or getattr(response, "status_code", None)
    try:
        return int(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


class OpenAICompatibleAdapter:
    """Adapter for OpenAI-compatible chat-completions APIs.

    OpenRouter calls are guarded at the last possible point so a bad environment
    value cannot silently route traffic to a paid model.
    """
    def __init__(self, provider: ChatProvider) -> None:
        self.provider = provider

    def _validate_endpoint(self) -> None:
        if self.provider.name.startswith("openrouter"):
            if not _is_free_openrouter_model(self.provider.model):
                raise ValueError("OpenRouter free-only policy blocked a non-free model")
            if not _is_safe_openrouter_base_url(self.provider.base_url):
                raise ValueError("OpenRouter free-only policy requires HTTPS https://openrouter.ai/api/v1")
        elif not _is_safe_compatible_base_url(self.provider.name, self.provider.base_url):
            raise ValueError("Provider endpoint is not the canonical HTTPS API host")

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.5,
        max_tokens: int | None = 1600,
    ) -> dict[str, Any]:
        """Run a validated OpenAI-compatible chat request and extract a JSON object."""
        self._validate_endpoint()
        body: dict[str, Any] = {
            "model": self.provider.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        response = httpx.post(
            self.provider.base_url.rstrip("/") + "/chat/completions",
            headers={
                "Authorization": f"Bearer {self.provider.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "NarrativForge/1.0",
            },
            json=body,
            timeout=settings.ai_provider_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        choices = payload.get("choices") or []
        content = ((choices[0] if choices else {}).get("message") or {}).get("content")
        if not isinstance(content, str):
            raise ValueError(f"{self.provider.name} returned no text content")
        return _extract_json(content)

    def create_content_plan(self, *, idea: str, category: str | None = None) -> ContentPlan:
        prompt = ("Create a Burmese short-form video content plan. Return ONLY valid JSON with keys "
                  "hook, script, scenes. scenes must contain scene_number, purpose, description, dialogue, "
                  "duration_seconds. Target about 180 seconds. Idea: " + idea.strip() +
                  "\nCategory: " + (category or "general"))
        extracted = self.complete_json(
            system_prompt="You are a Burmese short-form video production planner. Output JSON only.",
            user_prompt=prompt,
            temperature=0.4,
            max_tokens=None,
        )
        return _normalize_plan(extracted, idea)


class CloudflareWorkersAIAdapter:
    """Native Workers AI chat adapter; separate from the project's Whisper Worker."""
    def __init__(self, provider: ChatProvider) -> None:
        self.provider = provider

    def complete_json(self, *, system_prompt: str, user_prompt: str, temperature: float = 0.5, max_tokens: int = 1400) -> dict[str, Any]:
        """Run a validated Cloudflare Workers AI inference call and parse JSON."""
        parsed = urlparse(self.provider.base_url.strip())
        account_path = parsed.path.rstrip("/")
        if (
            parsed.scheme != "https"
            or parsed.hostname != "api.cloudflare.com"
            or parsed.port not in (None, 443)
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
            or not re.fullmatch(r"/client/v4/accounts/[a-fA-F0-9]{32}/ai/run", account_path)
            or not re.fullmatch(r"@cf/[A-Za-z0-9._/-]+", self.provider.model)
        ):
            raise ValueError("Cloudflare Workers AI requires a canonical HTTPS account endpoint and @cf model")

        response = httpx.post(
            self.provider.base_url.rstrip("/") + "/" + self.provider.model,
            headers={
                "Authorization": f"Bearer {self.provider.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "NarrativForge/1.0",
            },
            json={"messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ], "max_tokens": max_tokens},
            timeout=settings.ai_provider_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Cloudflare Workers AI returned a non-object response")
        if payload.get("success") is False:
            raise ValueError("Cloudflare Workers AI reported an unsuccessful inference")
        result = payload.get("result")
        content = result.get("response") if isinstance(result, dict) else None
        if not isinstance(content, str):
            raise ValueError("Cloudflare Workers AI returned no text content")
        return _extract_json(content)

    def create_content_plan(self, *, idea: str, category: str | None = None) -> ContentPlan:
        prompt = (
            "Create a Burmese short-form video content plan. Return ONLY valid JSON with keys "
            "hook, script, scenes. scenes must contain scene_number, purpose, description, dialogue, "
            "duration_seconds. Target about 180 seconds. Idea: " + idea.strip()
            + "\nCategory: " + (category or "general")
        )
        extracted = self.complete_json(
            system_prompt="You are a Burmese short-form video production planner. Output JSON only.",
            user_prompt=prompt,
            max_tokens=1400,
        )
        return _normalize_plan(extracted, idea)


class RoutedAIAdapter:
    """Choose a configured provider by capability/priority and fail over safely."""
    def __init__(self, providers: list[ChatProvider], fallback: AIAdapter | None = None) -> None:
        self.providers = providers
        self.fallback = fallback or MockAIAdapter()

    def create_content_plan(self, *, idea: str, category: str | None = None) -> ContentPlan:
        registry = ProviderRegistry()
        for provider in self.providers:
            adapter = (
                CloudflareWorkersAIAdapter(provider)
                if provider.name == "cloudflare-ai"
                else OpenAICompatibleAdapter(provider)
            )
            registry.register(ProviderSpec(
                name=provider.name,
                capability="script",
                operation=adapter.create_content_plan,
                priority=provider.priority,
            ))
        candidates = registry.candidates("script")
        if not candidates:
            return self.fallback.create_content_plan(idea=idea, category=category)

        attempts: list[str] = []
        index = 0
        while index < len(candidates):
            spec = candidates[index]
            try:
                value = spec.operation(idea=idea, category=category)
                attempts.append(spec.name + ":ok")
                try:
                    from .ai_usage_tracker import record_ai_usage
                    record_ai_usage(_provider_family(spec.name), task="script", success=True)
                except Exception:
                    logger.debug("Suppressed non-critical exception", exc_info=True)
                logger.info("AI content plan generated", extra={"provider": spec.name, "attempts": attempts})
                return value
            except Exception as exc:
                status = _http_status(exc)
                attempts.append(f"{spec.name}:failed:{status or type(exc).__name__}")
                family = _provider_family(spec.name)
                try:
                    from .ai_usage_tracker import record_ai_usage
                    record_ai_usage(family, task="script", success=False, error=str(status or exc))
                except Exception:
                    logger.debug("Suppressed non-critical exception", exc_info=True)

                # Authentication failures and 429s usually apply to the whole key/account.
                # Skip other models on that provider before trying the next provider.
                if status in {401, 403, 429}:
                    logger.warning(
                        "AI provider family unavailable; moving to next provider",
                        extra={"provider_family": family, "http_status": status},
                    )
                    index += 1
                    while index < len(candidates) and _provider_family(candidates[index].name) == family:
                        index += 1
                    continue

                retryable_statuses = {400, 404, 408, 409, 422, 425, 500, 502, 503, 504}
                if isinstance(exc, ValueError) or status in retryable_statuses or is_retryable_provider_error(exc):
                    logger.warning(
                        "AI model attempt failed; trying next configured candidate",
                        extra={"provider": spec.name, "http_status": status, "error_type": type(exc).__name__},
                    )
                    index += 1
                    continue

                logger.error(
                    "AI provider failed with a non-retryable error",
                    extra={"provider": spec.name, "error_type": type(exc).__name__},
                )
                break

        logger.error("All configured AI providers failed; using deterministic fallback", extra={"attempts": attempts})
        return self.fallback.create_content_plan(idea=idea, category=category)


def _configured_chat_providers() -> list[ChatProvider]:
    """Build the opt-in provider chain: Groq, Cloudflare AI, Gemini, then fallbacks.

    Providers with a free-tier toggle are never used unless both their API
    credentials and the explicit enable flag are configured.
    """
    providers: list[ChatProvider] = []
    priority = 1

    # 1. Groq: fast, free-tier use must be explicitly enabled.
    if settings.groq_api_key and settings.groq_free_tier_enabled:
        providers.append(ChatProvider(
            name="groq",
            api_key=settings.groq_api_key,
            base_url=settings.groq_base_url,
            model=settings.groq_model,
            priority=priority,
        ))
        priority += 1

    # 2. Cloudflare Workers AI: separately opted in; never reuse the Whisper secret.
    cf_token = settings.cloudflare_ai_api_token or settings.cloudflare_api_token
    if (
        settings.cloudflare_account_id
        and cf_token
        and settings.cloudflare_ai_free_tier_enabled
    ):
        providers.append(ChatProvider(
            name="cloudflare-ai",
            api_key=cf_token,
            base_url=f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}/ai/run",
            model=settings.cloudflare_ai_model,
            priority=priority,
        ))
        priority += 1

    # 3. Gemini: preferred for Burmese nuance when explicitly enabled.
    if settings.gemini_api_key and settings.gemini_free_tier_enabled:
        providers.append(ChatProvider(
            name="gemini",
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            model=settings.gemini_model,
            priority=priority,
        ))
        priority += 1

    # 3b. Pollinations: free OpenAI-compatible inference when opted in.
    if (
        settings.pollinations_api_key
        and settings.pollinations_enabled
        and settings.pollinations_chat_free_tier_enabled
    ):
        providers.append(ChatProvider(
            name="pollinations",
            api_key=settings.pollinations_api_key,
            base_url="https://gen.pollinations.ai/v1",
            model=settings.pollinations_chat_model,
            priority=priority,
        ))
        priority += 1

    # 4. OpenRouter is constrained to explicitly allowlisted free model IDs.
    if settings.openrouter_api_key:
        models = [item.strip() for item in settings.openrouter_models.split(",") if item.strip()]
        for model in models:
            if not _is_free_openrouter_model(model):
                logger.warning(
                    "Skipping non-allowlisted OpenRouter model due to free-only policy",
                    extra={"model": model},
                )
                continue
            providers.append(ChatProvider(
                name=f"openrouter-{priority}",
                api_key=settings.openrouter_api_key,
                base_url=settings.openrouter_base_url,
                model=model,
                priority=priority,
            ))
            priority += 1

    # 5. Mistral, Cohere and NVIDIA are also explicit opt-in providers.
    if settings.mistral_api_key and settings.mistral_free_tier_enabled:
        providers.append(ChatProvider(
            name="mistral",
            api_key=settings.mistral_api_key,
            base_url=settings.mistral_base_url,
            model=settings.mistral_model,
            priority=priority,
        ))
        priority += 1

    if settings.cohere_api_key and settings.cohere_free_tier_enabled:
        providers.append(ChatProvider(
            name="cohere",
            api_key=settings.cohere_api_key,
            base_url=settings.cohere_base_url,
            model=settings.cohere_model,
            priority=priority,
        ))
        priority += 1

    if settings.nvidia_api_key and settings.nvidia_free_tier_enabled:
        providers.append(ChatProvider(
            name="nvidia",
            api_key=settings.nvidia_api_key,
            base_url=settings.nvidia_base_url,
            model=settings.nvidia_model,
            priority=priority,
        ))

    return providers


def get_ai_adapter() -> AIAdapter:
    providers = _configured_chat_providers()
    return RoutedAIAdapter(providers) if providers else MockAIAdapter()


def generate_structured_json(
    *,
    system_prompt: str,
    user_prompt: str,
    task: str = "chat",
    temperature: float = 0.5,
    max_tokens: int = 1600,
) -> tuple[dict[str, Any], str] | tuple[None, None]:
    """Execute a structured JSON LLM prompt across the free-tier failover chain.

    Returns ``(parsed_dict, provider_name)`` on success or ``(None, None)`` when
    no live providers succeed, so callers can fall back deterministically.
    """
    providers = _configured_chat_providers()
    if not providers:
        return None, None

    ordered = sorted(providers, key=lambda p: (p.priority, p.name))
    attempts: list[str] = []
    index = 0
    while index < len(ordered):
        provider = ordered[index]
        adapter = (
            CloudflareWorkersAIAdapter(provider)
            if provider.name == "cloudflare-ai"
            else OpenAICompatibleAdapter(provider)
        )
        try:
            result = adapter.complete_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            try:
                from .ai_usage_tracker import record_ai_usage
                record_ai_usage(_provider_family(provider.name), task=task, success=True)
            except Exception:
                logger.debug("Suppressed non-critical exception", exc_info=True)
            return result, provider.name
        except Exception as exc:
            status = _http_status(exc)
            family = _provider_family(provider.name)
            attempts.append(f"{provider.name}:{status or type(exc).__name__}")
            try:
                from .ai_usage_tracker import record_ai_usage
                record_ai_usage(family, task=task, success=False, error=str(status or exc))
            except Exception:
                logger.debug("Suppressed non-critical exception", exc_info=True)
            if status in {401, 403, 429}:
                index += 1
                while index < len(ordered) and _provider_family(ordered[index].name) == family:
                    index += 1
                continue
            index += 1

    logger.warning("Structured JSON generation exhausted free providers", extra={"task": task, "attempts": attempts})
    return None, None
