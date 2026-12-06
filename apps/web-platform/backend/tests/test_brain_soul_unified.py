from __future__ import annotations

from unittest.mock import patch

from app.api.routes.brain_soul import build_brain_soul_prompt_prefix
from app.api.dependencies import get_current_membership, get_current_user, require_roles
from app.db import get_db
from app.main import app
from app.models.brain_soul import BrainSoulContext, BrainSoulSynthesis
from app.models import Organization, OrganizationMembership, User
from client_utils import create_test_client


def test_teach_and_soul_prefix_injects_into_ideas_and_hooks(db_session):
    user = User(email="brain-owner@narrativ.local", role="owner", password_hash="x")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    org = Organization(name="Brain Org", slug="brain-org")
    db_session.add(org)
    db_session.commit()
    db_session.refresh(org)

    membership = OrganizationMembership(user_id=user.id, organization_id=org.id, role="owner")
    db_session.add(membership)
    db_session.commit()

    from datetime import datetime, timezone

    db_session.add(
        BrainSoulSynthesis(
            period_label="2026-W49",
            period_start=datetime.now(timezone.utc),
            period_end=datetime.now(timezone.utc),
            topic="story",
            synthesis_text="Recent viral horror mystery beats performed strongly.",
            source_item_ids="[]",
            item_count=2,
            provider="test",
        )
    )
    db_session.commit()

    orig = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": user.id, "email": user.email, "role": "owner", "organization_id": org.id}
    app.dependency_overrides[get_current_membership] = lambda: membership
    app.dependency_overrides[require_roles("owner", "editor")] = lambda: {"role": "owner"}

    captured_prompts: list[str] = []

    def _fake_structured(system_prompt: str, user_prompt: str, **kwargs):
        captured_prompts.append(system_prompt)
        if kwargs.get("task") == "idea_brainstorm":
            return ({"ideas": [{"title": "Ghost Clock", "concept": "Clock stops at 3am", "category": "mystery", "hook": "Never wind it."}]}, "fake")
        return (
            {
                "hooks": [
                    {"style": "curiosity", "hook_text": "Why did the clock stop?", "score": 0.9, "reasoning": "Curiosity"}
                ],
                "best_hook": "Why did the clock stop?",
                "seo_keywords": ["mystery"],
            },
            "fake",
        )

    try:
        client = create_test_client(app)
        teach_resp = client.post("/api/v1/brain/soul/teach", json={"text": "/teach visual_style = Neon Yangon Noir"})
        assert teach_resp.status_code == 201
        assert teach_resp.json()["saved_as"] == "rule"

        prefix = build_brain_soul_prompt_prefix(db_session, max_chars=1200)
        assert len(prefix) <= 1205
        assert "Neon Yangon Noir" in prefix
        assert "Latest Brain Synthesis" in prefix

        with (
            patch("app.api.routes.ideas.generate_structured_json", side_effect=_fake_structured),
            patch("app.api.routes.seo_hook.generate_structured_json", side_effect=_fake_structured),
        ):
            r_idea = client.post("/api/v1/ideas/brainstorm", json={"topic": "Yangon clock", "category": "mystery"})
            r_hook = client.post(
                "/api/v1/brain/seo/generate-hooks",
                json={"story_title": "Clock", "plot_summary": "A haunting clock", "genre": "mystery"},
            )
            assert r_idea.status_code == 200
            assert r_hook.status_code == 200

        assert len(captured_prompts) == 2
        assert all("Neon Yangon Noir" in p for p in captured_prompts)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(orig)
