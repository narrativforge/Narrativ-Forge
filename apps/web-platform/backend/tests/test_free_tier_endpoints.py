from __future__ import annotations

from types import SimpleNamespace
import pytest

from app.api.dependencies import get_current_membership, get_current_user
from app.db import get_db
from app.main import app
from app.models import Organization, QualityControlReport, TimelineProject
from tests.client_utils import create_test_client


pytestmark = pytest.mark.unit
client = create_test_client(app)


def _override_auth(db_session, org_id: str):
    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_membership] = lambda: SimpleNamespace(organization_id=org_id)
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "u-free-test",
        "role": "owner",
        "organization_id": org_id,
    }
    return original


def _restore_overrides(original: dict):
    app.dependency_overrides.clear()
    app.dependency_overrides.update(original)


def test_ideas_brainstorm_and_delete(db_session, monkeypatch):
    from app.api.routes import ideas as ideas_route

    org = Organization(id="org-idea-1", name="Idea Org", slug="idea-org-test")
    db_session.add(org)
    db_session.commit()

    def fake_structured_json(**kwargs):
        return (
            {
                "ideas": [
                    {
                        "title": "Midnight Yangon Signal",
                        "concept": "A late-night radio operator hears tomorrow's breaking news.",
                        "category": "mystery",
                        "hook": "မနက်ဖြန်ဖြစ်မယ့်သတင်းကို ဒီည ကြိုကြားနေရရင် ဘာလုပ်မလဲ?",
                    },
                    {
                        "title": "Last Ferry on Irrawaddy",
                        "concept": "A river ferry carries passengers who never boarded.",
                        "category": "thriller",
                        "hook": "သင်္ဘောပေါ်တက်တဲ့သူတိုင်း ဘယ်ရောက်သွားတာလဲ?",
                    },
                ]
            },
            "groq:qwen/qwen3.8-27b",
        )

    monkeypatch.setattr(ideas_route, "generate_structured_json", fake_structured_json)
    original = _override_auth(db_session, org.id)
    try:
        unauth = client.post("/api/v1/ideas/brainstorm", json={"topic": "Mystery", "category": "mystery"})
        assert unauth.status_code == 200  # With current overrides active; checked below after restore

        res = client.post(
            "/api/v1/ideas/brainstorm",
            json={"topic": "Yangon Sci-Fi", "category": "mystery"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["provider"] == "groq:qwen/qwen3.8-27b"
        assert len(data["ideas"]) == 2
        assert data["ideas"][0]["title"] == "Midnight Yangon Signal"

        created = client.post(
            "/api/v1/ideas",
            json={
                "title": "Test Idea",
                "concept": "A complete short film concept for automated delete testing.",
                "category": "drama",
                "hook": "Test hook line",
            },
        )
        assert created.status_code == 201, created.text
        idea_id = created.json()["id"]

        deleted = client.delete(f"/api/v1/ideas/{idea_id}")
        assert deleted.status_code == 204

        deleted_again = client.delete(f"/api/v1/ideas/{idea_id}")
        assert deleted_again.status_code == 404
    finally:
        _restore_overrides(original)

    assert client.post("/api/v1/ideas/brainstorm", json={"topic": "Unauth"}).status_code == 401


def test_storyboard_motion_endpoint(monkeypatch):
    from app.api.routes import video_gen as vg_route

    monkeypatch.setattr(
        vg_route,
        "generate_structured_json",
        lambda **kwargs: (
            {
                "frames": [
                    {"caption": "Act 1", "visual_prompt": "Bagan dawn aerial", "motion_effect": "zoom_in"},
                    {"caption": "Act 2", "visual_prompt": "Lantern runner", "motion_effect": "pan_right"},
                    {"caption": "Act 3", "visual_prompt": "Temple summit", "motion_effect": "zoom_out"},
                ]
            },
            "pollinations:openai",
        ),
    )

    assert client.post("/api/v1/video-gen/storyboard-motion", json={"prompt": "Bagan sunset"}).status_code == 401

    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_current_membership] = lambda: SimpleNamespace(organization_id="org-motion")
    app.dependency_overrides[get_current_user] = lambda: {"id": "u-m", "role": "editor", "organization_id": "org-motion"}
    try:
        res = client.post(
            "/api/v1/video-gen/storyboard-motion",
            json={"prompt": "Ancient Bagan sunrise", "aspect_ratio": "9:16", "duration_seconds": 6.0},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["provider"] == "pollinations-flux-motion"
        assert body["ai_director"] == "pollinations:openai"
        assert len(body["frames"]) == 3
        assert all("image.pollinations.ai/prompt/" in f["image_url"] for f in body["frames"])
    finally:
        _restore_overrides(original)


def test_creative_studio_qc_evaluate_fk_guard(db_session):
    assert client.post("/api/v1/creative-studio/qc/evaluate", json={"tracks": {}}).status_code == 401

    org = Organization(id="org-qc-1", name="QC Org", slug="qc-org-test")
    db_session.add(org)
    db_session.commit()

    timeline = TimelineProject(
        organization_id=org.id,
        title="QC Checked Timeline",
        target_aspect_ratio="9:16",
        duration_seconds=10.0,
        tracks_json="{}",
    )
    db_session.add(timeline)
    db_session.commit()
    db_session.refresh(timeline)

    tracks = {
        "video_track": [{"clip_id": "c1", "start_time": 0.0, "end_time": 5.0}],
        "voice_track": [{"start_time": 0.2, "end_time": 4.8}],
        "subtitle_track": [{"start_time": 0.2, "end_time": 4.8}],
    }

    original = _override_auth(db_session, org.id)
    try:
        # Unknown timeline_id must evaluate cleanly without throwing FK IntegrityError
        orphan_res = client.post(
            "/api/v1/creative-studio/qc/evaluate",
            json={"timeline_id": "nonexistent-id", "tracks": tracks},
        )
        assert orphan_res.status_code == 200, orphan_res.text
        assert orphan_res.json()["passed"] is True
        assert db_session.query(QualityControlReport).count() == 0

        # Saved timeline_id persists QualityControlReport cleanly
        saved_res = client.post(
            "/api/v1/creative-studio/qc/evaluate",
            json={"timeline_id": timeline.id, "tracks": tracks},
        )
        assert saved_res.status_code == 200, saved_res.text
        assert db_session.query(QualityControlReport).filter_by(timeline_id=timeline.id).count() == 1
    finally:
        _restore_overrides(original)
