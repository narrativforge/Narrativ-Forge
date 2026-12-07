import pytest

from app.services.ai_adapter import ContentPlan, MockAIAdapter, OpenAICompatibleAdapter, RoutedAIAdapter, ChatProvider, _configured_chat_providers


pytestmark = pytest.mark.unit


def test_mock_adapter_is_deterministic():
    plan = MockAIAdapter().create_content_plan(idea="မြန်မာအကြောင်းအရာ")
    assert isinstance(plan, ContentPlan)
    assert plan.hook
    assert plan.script
    assert plan.scenes


def test_router_uses_fallback_when_no_provider_is_configured():
    plan = RoutedAIAdapter([]).create_content_plan(idea="test")
    assert plan.script


def test_router_orders_providers_by_priority(monkeypatch):
    calls = []

    class FakeAdapter:
        def __init__(self, provider):
            self.provider = provider

        def create_content_plan(self, **kwargs):
            calls.append(self.provider.name)
            if self.provider.name == "groq":
                raise RuntimeError("temporary timeout")
            return ContentPlan("hook", "script", [])

    monkeypatch.setattr("app.services.ai_adapter.OpenAICompatibleAdapter", FakeAdapter)
    providers = [
        ChatProvider("openai", "key", "https://example.test/v1", "model", 20),
        ChatProvider("groq", "key", "https://example.test/v1", "model", 10),
    ]
    plan = RoutedAIAdapter(providers).create_content_plan(idea="test")
    assert plan.script == "script"
    assert calls == ["groq", "openai"]


def test_openai_compatible_adapter_normalizes_json(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": '{"hook":"Hook","script":"Script","scenes":[{"scene_number":1,"purpose":"hook","description":"D","dialogue":"D","duration_seconds":5}]}'}}]}

    def fake_post(url, **kwargs):
        assert url == "https://api.groq.com/openai/v1/chat/completions"
        assert kwargs["json"]["model"] == "model"
        assert "response_format" not in kwargs["json"]
        return FakeResponse()

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider("groq", "key", "https://api.groq.com/openai/v1", "model", 1)
    plan = OpenAICompatibleAdapter(provider).create_content_plan(idea="test")
    assert plan.hook == "Hook"
    assert plan.script == "Script"
    assert plan.scenes[0]["duration_seconds"] == 5


def test_openrouter_free_only_policy_blocks_paid_model_before_network(monkeypatch):
    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("network must not be called for a paid model")

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider("openrouter-1", "key", "https://openrouter.ai/api/v1", "openai/gpt-4o", 1)
    with pytest.raises(ValueError, match="free-only policy"):
        OpenAICompatibleAdapter(provider).create_content_plan(idea="test")
    assert called is False


def test_openrouter_configuration_filters_nonfree_models(monkeypatch):
    from app.services import ai_adapter

    monkeypatch.setattr(ai_adapter.settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(ai_adapter.settings, "openrouter_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(
        ai_adapter.settings,
        "openrouter_models",
        "google/gemma-4-31b-it:free,openai/gpt-4o,openrouter/free,poolside/laguna-s-2.1:free",
    )
    providers = _configured_chat_providers()
    assert [provider.model for provider in providers] == [
        "google/gemma-4-31b-it:free",
    ]
    assert all(provider.name.startswith("openrouter-") for provider in providers)


def test_no_openrouter_key_means_mock_fallback_only(monkeypatch):
    from app.services import ai_adapter

    monkeypatch.setattr(ai_adapter.settings, "openrouter_api_key", "")
    assert _configured_chat_providers() == []


def test_router_tries_next_free_model_when_endpoint_is_unavailable(monkeypatch):
    calls = []

    class ModelUnavailableError(RuntimeError):
        status_code = 404

    class FakeAdapter:
        def __init__(self, provider):
            self.provider = provider

        def create_content_plan(self, **kwargs):
            calls.append(self.provider.name)
            if self.provider.name == "openrouter-1":
                raise ModelUnavailableError("model not found")
            return ContentPlan("hook", "script", [])

    monkeypatch.setattr("app.services.ai_adapter.OpenAICompatibleAdapter", FakeAdapter)
    providers = [
        ChatProvider("openrouter-1", "key", "https://example.test/v1", "retired:free", 1),
        ChatProvider("openrouter-2", "key", "https://example.test/v1", "active:free", 2),
    ]
    plan = RoutedAIAdapter(providers).create_content_plan(idea="test")
    assert plan.script == "script"
    assert calls == ["openrouter-1", "openrouter-2"]


def test_openrouter_free_suffix_alone_is_not_enough(monkeypatch):
    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("network must not be called for an unapproved model ID")

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider("openrouter-1", "key", "https://openrouter.ai/api/v1", "unknown/unapproved:free", 1)
    with pytest.raises(ValueError, match="free-only policy"):
        OpenAICompatibleAdapter(provider).create_content_plan(idea="test")
    assert called is False


def test_openrouter_agentic_harness_only_models_are_not_allowed_for_chat_completions(monkeypatch):
    from app.services import ai_adapter

    monkeypatch.setattr(ai_adapter.settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(ai_adapter.settings, "openrouter_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(
        ai_adapter.settings,
        "openrouter_models",
        "thinkingmachines/inkling-small:free,thinkingmachines/inkling:free,google/gemma-4-31b-it:free",
    )
    providers = _configured_chat_providers()
    assert [provider.model for provider in providers] == ["google/gemma-4-31b-it:free"]

@pytest.mark.parametrize(
    "base_url",
    [
        "http://openrouter.ai/api/v1",
        "https://example.test/api/v1",
        "https://openrouter.ai.evil.test/api/v1",
        "https://user:password@openrouter.ai/api/v1",
        "https://openrouter.ai/other-path",
    ],
)
def test_openrouter_free_only_policy_blocks_unsafe_base_url_before_network(monkeypatch, base_url):
    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("network must not be called for an unsafe OpenRouter endpoint")

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider(
        "openrouter-1",
        "test-key",
        base_url,
        "google/gemma-4-31b-it:free",
        1,
    )
    with pytest.raises(ValueError, match="requires HTTPS"):
        OpenAICompatibleAdapter(provider).create_content_plan(idea="test")
    assert called is False


def test_openrouter_free_router_and_privacy_risky_model_are_not_configured(monkeypatch):
    from app.services import ai_adapter

    monkeypatch.setattr(ai_adapter.settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(ai_adapter.settings, "openrouter_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(ai_adapter.settings, "openrouter_models", "openrouter/free,poolside/laguna-s-2.1:free,google/gemma-4-31b-it:free")
    assert [p.model for p in _configured_chat_providers()] == ["google/gemma-4-31b-it:free"]


def test_router_falls_back_when_first_model_returns_invalid_output(monkeypatch):
    calls = []

    class FakeAdapter:
        def __init__(self, provider):
            self.provider = provider

        def create_content_plan(self, **kwargs):
            calls.append(self.provider.name)
            if self.provider.name == "openrouter-1":
                raise ValueError("AI provider returned an empty script")
            return ContentPlan("hook", "valid script", [])

    monkeypatch.setattr("app.services.ai_adapter.OpenAICompatibleAdapter", FakeAdapter)
    providers = [
        ChatProvider("openrouter-1", "key", "https://example.test/v1", "first:free", 1),
        ChatProvider("openrouter-2", "key", "https://example.test/v1", "second:free", 2),
    ]
    plan = RoutedAIAdapter(providers).create_content_plan(idea="synthetic test")
    assert plan.script == "valid script"
    assert calls == ["openrouter-1", "openrouter-2"]


def test_free_tier_provider_requires_key_and_explicit_enable_flag(monkeypatch):
    from app.services import ai_adapter

    monkeypatch.setattr(ai_adapter.settings, "openrouter_api_key", "")
    monkeypatch.setattr(ai_adapter.settings, "groq_api_key", "groq-test-key")
    monkeypatch.setattr(ai_adapter.settings, "groq_free_tier_enabled", False)
    monkeypatch.setattr(ai_adapter.settings, "gemini_api_key", "gemini-test-key")
    monkeypatch.setattr(ai_adapter.settings, "gemini_free_tier_enabled", True)
    monkeypatch.setattr(ai_adapter.settings, "mistral_api_key", "")
    monkeypatch.setattr(ai_adapter.settings, "mistral_free_tier_enabled", True)

    providers = ai_adapter._configured_chat_providers()
    assert [provider.name for provider in providers] == ["gemini"]


def test_provider_chain_skips_remaining_openrouter_models_on_429(monkeypatch):
    calls = []

    class ProviderError(RuntimeError):
        status_code = 429

    class FakeAdapter:
        def __init__(self, provider):
            self.provider = provider

        def create_content_plan(self, **kwargs):
            calls.append(self.provider.name)
            if self.provider.name == "openrouter-1":
                raise ProviderError("rate limited")
            if self.provider.name == "openrouter-2":
                raise AssertionError("remaining models on a quota-exhausted key should be skipped")
            return ContentPlan("hook", "groq result", [])

    monkeypatch.setattr("app.services.ai_adapter.OpenAICompatibleAdapter", FakeAdapter)
    providers = [
        ChatProvider("openrouter-1", "key", "https://openrouter.ai/api/v1", "first:free", 1),
        ChatProvider("openrouter-2", "key", "https://openrouter.ai/api/v1", "second:free", 2),
        ChatProvider("groq", "groq-key", "https://api.groq.com/openai/v1", "model", 3),
    ]
    result = RoutedAIAdapter(providers).create_content_plan(idea="test")
    assert result.script == "groq result"
    assert calls == ["openrouter-1", "groq"]


def test_provider_chain_skips_invalid_openrouter_key_and_uses_groq(monkeypatch):
    calls = []

    class ProviderError(RuntimeError):
        status_code = 401

    class FakeAdapter:
        def __init__(self, provider):
            self.provider = provider

        def create_content_plan(self, **kwargs):
            calls.append(self.provider.name)
            if self.provider.name.startswith("openrouter-"):
                raise ProviderError("unauthorized")
            return ContentPlan("hook", "fallback provider result", [])

    monkeypatch.setattr("app.services.ai_adapter.OpenAICompatibleAdapter", FakeAdapter)
    providers = [
        ChatProvider("openrouter-1", "bad-key", "https://openrouter.ai/api/v1", "first:free", 1),
        ChatProvider("openrouter-2", "bad-key", "https://openrouter.ai/api/v1", "second:free", 2),
        ChatProvider("groq", "valid-key", "https://api.groq.com/openai/v1", "model", 3),
    ]
    result = RoutedAIAdapter(providers).create_content_plan(idea="test")
    assert result.script == "fallback provider result"
    assert calls == ["openrouter-1", "groq"]


def test_known_provider_rejects_noncanonical_endpoint_before_network(monkeypatch):
    from app.services.ai_adapter import OpenAICompatibleAdapter

    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("must not send credentials to an untrusted host")

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider("groq", "secret", "https://example.test/openai/v1", "model", 1)
    with pytest.raises(ValueError, match="canonical HTTPS"):
        OpenAICompatibleAdapter(provider).create_content_plan(idea="test")
    assert called is False


def test_cloudflare_workers_ai_adapter_parses_native_response(monkeypatch):
    from app.services.ai_adapter import CloudflareWorkersAIAdapter

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "success": True,
                "result": {
                    "response": '{"hook":"Hook","script":"Cloudflare script","scenes":[{"scene_number":1,"purpose":"hook","description":"D","dialogue":"D","duration_seconds":5}]}'
                },
            }

    def fake_post(url, **kwargs):
        assert url == "https://api.cloudflare.com/client/v4/accounts/" + "a" * 32 + "/ai/run/@cf/meta/llama-3.1-8b-instruct"
        assert kwargs["headers"]["Authorization"] == "Bearer cloudflare-test-token"
        assert kwargs["json"]["messages"][1]["content"].endswith("\nCategory: general")
        return FakeResponse()

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider(
        "cloudflare-ai",
        "cloudflare-test-token",
        "https://api.cloudflare.com/client/v4/accounts/" + "a" * 32 + "/ai/run",
        "@cf/meta/llama-3.1-8b-instruct",
        1,
    )
    result = CloudflareWorkersAIAdapter(provider).create_content_plan(idea="test")
    assert result.script == "Cloudflare script"


def test_cloudflare_workers_ai_requires_canonical_account_endpoint(monkeypatch):
    from app.services.ai_adapter import CloudflareWorkersAIAdapter

    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("must not send token to an untrusted host")

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider(
        "cloudflare-ai",
        "token",
        "https://example.test/client/v4/accounts/" + "a" * 32 + "/ai/run",
        "@cf/meta/llama-3.1-8b-instruct",
        1,
    )
    with pytest.raises(ValueError, match="canonical HTTPS"):
        CloudflareWorkersAIAdapter(provider).create_content_plan(idea="test")
    assert called is False


def test_cloudflare_workers_ai_provider_is_opt_in_and_ordered_after_groq(monkeypatch):
    from app.services import ai_adapter

    monkeypatch.setattr(ai_adapter.settings, "openrouter_api_key", "")
    monkeypatch.setattr(ai_adapter.settings, "groq_api_key", "groq-test-key")
    monkeypatch.setattr(ai_adapter.settings, "groq_free_tier_enabled", True)
    monkeypatch.setattr(ai_adapter.settings, "cloudflare_account_id", "a" * 32)
    monkeypatch.setattr(ai_adapter.settings, "cloudflare_api_token", "cf-test-token")
    monkeypatch.setattr(ai_adapter.settings, "cloudflare_ai_free_tier_enabled", True)
    monkeypatch.setattr(ai_adapter.settings, "gemini_api_key", "gemini-test-key")
    monkeypatch.setattr(ai_adapter.settings, "gemini_free_tier_enabled", True)

    providers = ai_adapter._configured_chat_providers()
    assert [provider.name for provider in providers] == ["groq", "cloudflare-ai", "gemini"]


@pytest.mark.unit
def test_unknown_provider_name_fails_closed_before_sending_credentials(monkeypatch):
    from app.services.ai_adapter import OpenAICompatibleAdapter

    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("unknown provider must not receive credentials")

    monkeypatch.setattr("app.services.ai_adapter.httpx.post", fake_post)
    provider = ChatProvider("custom-provider", "test-key", "https://example.test/v1", "model", 1)
    with pytest.raises(ValueError, match="canonical HTTPS"):
        OpenAICompatibleAdapter(provider).create_content_plan(idea="test")
    assert called is False
