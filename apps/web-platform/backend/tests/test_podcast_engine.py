import pytest

from app.services import ai_adapter, podcast_engine

pytestmark = pytest.mark.unit


def test_podcast_engine_uses_structured_ai_with_brain_soul(monkeypatch):
    captured = {}

    def fake_structured_json(*, system_prompt, user_prompt, task="chat", temperature=0.5, max_tokens=1600):
        captured["system_prompt"] = system_prompt
        captured["user_prompt"] = user_prompt
        captured["task"] = task
        return (
            {
                "estimated_duration_seconds": 90,
                "dialogues": [
                    {"speaker": "Ko Thura", "burmese_text": "မင်္ဂလာပါ ခင်ဗျာ။", "cue": "Warm intro"},
                    {"speaker": "Ma May", "burmese_text": "ဟုတ်ကဲ့ ဒီနေ့ အကြောင်းအရာကတော့...", "cue": "Cheerful"},
                    {"speaker": "Ko Thura", "burmese_text": "အဆုံးသတ်လေးက အရမ်းထူးခြားတယ်။", "cue": "Reflective"},
                ],
            },
            "gemini-1",
        )

    monkeypatch.setattr(ai_adapter, "generate_structured_json", fake_structured_json)
    res = podcast_engine.generate_burmese_duo_podcast(
        topic="Yangon Sci-Fi",
        synopsis="Time loop in downtown Yangon.",
        template_key="cinema_deep_dive",
        brain_soul_prefix="[Brain Soul] Always open with warm Myanmar humor.\n\n",
    )
    assert res["status"] == "success"
    assert res["ai_provider"] == "gemini-1"
    assert res["total_dialogue_turns"] == 3
    assert res["dialogues"][0]["voice_id"] == "my-MM-ThihaNeural"
    assert res["dialogues"][1]["voice_id"] == "my-MM-NilarNeural"
    assert captured["task"] == "podcast_duo"
    assert "Always open with warm Myanmar humor" in captured["system_prompt"]


def test_podcast_engine_falls_back_cleanly_without_providers(monkeypatch):
    monkeypatch.setattr(ai_adapter, "generate_structured_json", lambda **kwargs: (None, None))
    res = podcast_engine.generate_burmese_duo_podcast(
        topic="Tech Trends",
        synopsis="Local edge models in 2026.",
        template_key="tech_frontier",
    )
    assert res["status"] == "success"
    assert res["ai_provider"] == "template_fallback"
    assert res["total_dialogue_turns"] == 5
    assert "Tech Trends" in res["dialogues"][1]["burmese_text"]
