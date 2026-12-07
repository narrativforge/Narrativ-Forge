import pytest

from app.core.config import Settings
from app.db import create_database_engine
from app.services import ai_adapter, creative_studio, manga_engine, recap_engine


pytestmark = pytest.mark.unit


def test_create_database_engine_configures_postgres_pool():
    engine = create_database_engine("postgresql://user@localhost/narrativ_test")
    try:
        assert engine.pool.size() == 5
    finally:
        engine.dispose()


def test_brain_soul_prefix_flows_through_creative_engines(monkeypatch):
    seen_prompts = []

    def fake_structured_json(*, system_prompt, user_prompt, task="chat", temperature=0.5, max_tokens=1600):
        seen_prompts.append((task, system_prompt))
        if task == "movie_recap":
            return (
                {
                    "scenes": [
                        {"scene_number": 1, "visual_description": "v1", "burmese_narration": "n1", "pacing": "fast", "action_required": "cut"},
                        {"scene_number": 2, "visual_description": "v2", "burmese_narration": "n2", "pacing": "medium", "action_required": "cut"},
                        {"scene_number": 3, "visual_description": "v3", "burmese_narration": "n3", "pacing": "normal", "action_required": "cut"},
                    ]
                },
                "gemini-1",
            )
        if task == "manga_storyboard":
            return (
                {
                    "panels": [
                        {"title": "p1", "visual_prompt": "city roof", "dialogue": "Watch out!", "speaker": "Hero"}
                    ]
                },
                "gemini-1",
            )
        return ({"style_tags": ["Noir"], "detected_bpm": 110}, "gemini-1")

    monkeypatch.setattr(ai_adapter, "generate_structured_json", fake_structured_json)
    monkeypatch.setattr(recap_engine, "generate_structured_json", fake_structured_json)
    monkeypatch.setattr(manga_engine, "generate_structured_json", fake_structured_json)
    monkeypatch.setattr(creative_studio, "generate_structured_json", fake_structured_json)

    soul = "[Brain Soul] Keep Burmese dialogue warm and clear.\n\n"
    recap_engine.generate_burmese_recap_script("Test Film", "Plot", soul_prefix=soul)
    manga_engine.MangaEngine.generate_manga_page("Hero Dawn", "Story beats", soul_prefix=soul)
    creative_studio.CreativeStudioService.analyze_reference("Ref 1", "https://example.test/v.mp4", soul_prefix=soul)

    assert len(seen_prompts) == 3
    for _task, sys_prompt in seen_prompts:
        assert "Keep Burmese dialogue warm and clear" in sys_prompt
