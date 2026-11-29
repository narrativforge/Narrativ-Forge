from __future__ import annotations

from types import SimpleNamespace
import pytest

from app.main import app
from app.api.dependencies import get_current_membership, get_current_user
from app.services.ltx_video import LTXVideoResult
from app.services.kling_video import KlingVideoResult
from app.services.video_composer import VideoComposerService
from tests.client_utils import create_test_client


pytestmark = pytest.mark.unit
client = create_test_client(app)


def test_video_gen_no_duplicate_routes():
    paths = [
        (route.path, tuple(sorted(route.methods or ())))
        for route in app.routes
        if getattr(route, "path", "").startswith("/api/v1/video-gen")
    ]
    assert len(paths) == len(set(paths)), f"Duplicate video-gen routes detected: {paths}"


def test_video_gen_requires_authentication():
    assert client.get("/api/v1/video-gen/status").status_code == 401
    assert client.post("/api/v1/video-gen/ltx/generate", json={"prompt": "Bagan sunset"}).status_code == 401
    assert client.post("/api/v1/video-gen/kling/generate", json={"prompt": "Bagan sunset"}).status_code == 401


def test_video_gen_status_schema_hides_secrets(monkeypatch):
    from app.api.routes import video_gen as vg_route

    monkeypatch.setattr(vg_route.settings, "kling_enabled", False)
    monkeypatch.setattr(vg_route.settings, "kling_api_key", "secret-key")
    monkeypatch.setattr(vg_route.settings, "kling_api_secret", "")
    monkeypatch.setattr(vg_route.settings, "ltx_video_enabled", True)

    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_current_membership] = lambda: SimpleNamespace(organization_id="org-1")
    try:
        res = client.get("/api/v1/video-gen/status")
        assert res.status_code == 200
        data = res.json()
        assert set(data.keys()) == {
            "kling_enabled",
            "kling_configured",
            "aionlabs_enabled",
            "aionlabs_configured",
            "z_ai_enabled",
            "ltx_video_enabled",
        }
        assert data["kling_enabled"] is False
        assert data["kling_configured"] is False
        assert data["ltx_video_enabled"] is True
        assert "secret-key" not in res.text
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original)


def test_ltx_and_kling_endpoints_with_mocked_services(monkeypatch):
    from app.api.routes import video_gen as vg_route

    async def fake_ltx_generate(self, **kwargs):
        return LTXVideoResult(
            video_url="https://lightricks-ltx-video-distilled.hf.space/file=/tmp/clip.mp4",
            seed=12345,
            duration_seconds=4.0,
            width=512,
            height=704,
        )

    async def fake_kling_generate(self, req):
        return KlingVideoResult(
            task_id="kling-task-1",
            status="succeed",
            video_url="https://cdn.klingai.com/video/sample.mp4",
            duration_seconds=5.0,
        )

    monkeypatch.setattr(vg_route.settings, "ltx_video_enabled", True)
    monkeypatch.setattr(vg_route.settings, "kling_enabled", True)
    monkeypatch.setattr(vg_route.settings, "kling_api_key", "k-key")
    monkeypatch.setattr(vg_route.settings, "kling_api_secret", "k-secret")
    monkeypatch.setattr(vg_route.LTXVideoService, "generate_text_to_video", fake_ltx_generate)
    monkeypatch.setattr(vg_route.KlingVideoService, "generate", fake_kling_generate)

    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_current_membership] = lambda: SimpleNamespace(organization_id="org-1")
    app.dependency_overrides[get_current_user] = lambda: {"id": "u-1", "role": "editor", "organization_id": "org-1"}
    try:
        ltx_res = client.post("/api/v1/video-gen/ltx/generate", json={"prompt": "Golden hour pagoda"})
        assert ltx_res.status_code == 200
        assert ltx_res.json()["seed"] == 12345
        assert ltx_res.json()["video_url"].startswith("https://")

        kling_res = client.post("/api/v1/video-gen/kling/generate", json={"prompt": "Golden hour pagoda"})
        assert kling_res.status_code == 202
        assert kling_res.json()["status"] == "succeed"
        assert kling_res.json()["task_id"] == "kling-task-1"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original)


def test_attach_video_blocks_ssrf_urls(monkeypatch):
    import socket as std_socket
    from app.api.routes.video_gen import _is_allowed_video_url
    from fastapi import HTTPException

    monkeypatch.setattr(
        std_socket,
        "getaddrinfo",
        lambda host, port, **kwargs: [(std_socket.AF_INET, std_socket.SOCK_STREAM, 6, "", ("54.230.10.10", 443))],
    )

    assert _is_allowed_video_url("https://lightricks-ltx-video-distilled.hf.space/gradio_api/file=out.mp4").startswith("https://")

    for bad_url in [
        "http://lightricks-ltx-video-distilled.hf.space/out.mp4",
        "https://127.0.0.1/secret.mp4",
        "https://169.254.169.254/latest/meta-data/",
        "https://evil.example.com/clip.mp4",
    ]:
        with pytest.raises(HTTPException) as exc:
            _is_allowed_video_url(bad_url)
        assert exc.value.status_code == 422


def test_video_composer_build_ffmpeg_command_uses_clips():
    timeline = VideoComposerService.build_timeline(
        title="Episode 01",
        video_clips=[
            {"source_url": "/sample_videos/clip1.mp4", "duration_seconds": 5.0, "speed_factor": 1.0},
            {"source_url": "/sample_videos/clip2.mp4", "duration_seconds": 4.0, "speed_factor": 1.25},
        ],
        bgm_track_url="https://example.test/bgm.mp3",
        bgm_volume_percent=25.0,
        target_aspect_ratio="9:16",
    )
    cmd = VideoComposerService.build_ffmpeg_command(timeline)
    assert "color=c=black" not in cmd
    assert "/sample_videos/clip1.mp4" in cmd
    assert "/sample_videos/clip2.mp4" in cmd
    assert "concat=n=2:v=1:a=0[vout]" in cmd
    assert "scale=1080:1920" in cmd
    assert "setpts=" in cmd
    assert "bgm.mp3" in cmd


def test_generate_for_scene_and_attach_episode_asset(db_session, monkeypatch, tmp_path):
    from contextlib import asynccontextmanager
    from app.api.routes import video_gen as vg_route
    from app.db import get_db
    from app.models import Asset, Episode, Organization, Scene, Series
    from app.services.storage import LocalStorageProvider

    org = Organization(id="org-vg", name="VG Org", slug="vg-org")
    series = Series(id="ser-vg", organization_id=org.id, title="VG Series")
    ep = Episode(
        id="11111111-1111-1111-1111-111111111111",
        organization_id=org.id,
        public_id="nar_test_0001",
        series_id=series.id,
        episode_number=1,
        title="Test Episode",
    )
    scene = Scene(
        id="scene-vg-1",
        episode_id=ep.id,
        scene_number=1,
        purpose="hook",
        description="Golden sunset over ancient pagoda",
        duration_seconds=4,
    )
    db_session.add_all([org, series, ep, scene])
    db_session.commit()

    async def fake_ltx_generate(self, **kwargs):
        return LTXVideoResult(
            video_url="https://lightricks-ltx-video-distilled.hf.space/gradio_api/file=/tmp/scene1.mp4",
            seed=99,
            duration_seconds=4.0,
            width=512,
            height=704,
        )

    class FakeStreamResponse:
        is_redirect = False
        headers = {}

        def raise_for_status(self):
            return None

        async def aiter_bytes(self, chunk_size=1024):
            yield b"fake-mp4-video-bytes"

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        @asynccontextmanager
        async def stream(self, method, url):
            yield FakeStreamResponse()

    monkeypatch.setattr(vg_route.settings, "ltx_video_enabled", True)
    monkeypatch.setattr(vg_route.settings, "kling_enabled", False)
    monkeypatch.setattr(vg_route, "_is_allowed_video_url", lambda u: u)
    monkeypatch.setattr(vg_route.LTXVideoService, "generate_text_to_video", fake_ltx_generate)
    monkeypatch.setattr(vg_route.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(vg_route, "storage_provider_for_asset", lambda *args, **kwargs: "local")
    monkeypatch.setattr(vg_route, "get_storage", lambda *args, **kwargs: LocalStorageProvider(root=str(tmp_path)))

    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_membership] = lambda: SimpleNamespace(organization_id=org.id)
    app.dependency_overrides[get_current_user] = lambda: {"id": "u-vg", "role": "editor", "organization_id": org.id}
    try:
        res = client.post(
            "/api/v1/video-gen/generate-for-scene",
            json={
                "episode_id": ep.id,
                "scene_id": scene.id,
                "provider": "auto",
                "attach_as_asset": True,
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["provider"] == "ltx-video-distilled"
        assert body["asset"] is not None
        assert body["asset"]["episode_id"] == ep.id
        assert body["asset"]["scene_id"] == scene.id
        assert body["asset"]["version"] == 1

        saved_asset = db_session.query(Asset).filter(Asset.id == body["asset"]["asset_id"]).first()
        assert saved_asset is not None
        assert saved_asset.asset_type == "video"
        assert saved_asset.copyright_status == "generated"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original)
