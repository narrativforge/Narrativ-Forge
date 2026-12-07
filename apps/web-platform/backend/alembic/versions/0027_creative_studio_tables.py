"""Create Creative Studio tables (Module 1-8).

Revision ID: 0027_creative_studio_tables
Revises: 0026_character_lora_dna
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision: str = "0027_creative_studio_tables"
down_revision: Union[str, Sequence[str], None] = "0026_character_lora_dna"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "reference_videos",
    "raw_footages",
    "creative_concepts",
    "music_score_assets",
    "sound_design_assets",
    "timeline_projects",
    "quality_control_reports",
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    if not inspector.has_table("reference_videos"):
        op.create_table(
            "reference_videos",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("file_url", sa.String(length=1024), nullable=False),
            sa.Column("thumbnail_url", sa.String(length=1024), nullable=True),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("shot_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("pacing_cuts_per_minute", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("style_tags", sa.Text(), nullable=True),
            sa.Column("camera_movement_analysis", sa.Text(), nullable=True),
            sa.Column("color_palette", sa.Text(), nullable=True),
            sa.Column("lighting_analysis", sa.Text(), nullable=True),
            sa.Column("music_rhythm_analysis", sa.Text(), nullable=True),
            sa.Column("storytelling_structure", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_reference_videos_organization_id", "reference_videos", ["organization_id"])
        op.create_index("ix_reference_videos_user_id", "reference_videos", ["user_id"])

    if not inspector.has_table("raw_footages"):
        op.create_table(
            "raw_footages",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("filename", sa.String(length=255), nullable=False),
            sa.Column("file_url", sa.String(length=1024), nullable=False),
            sa.Column("thumbnail_url", sa.String(length=1024), nullable=True),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("resolution", sa.String(length=50), nullable=False, server_default="1080x1920"),
            sa.Column("fps", sa.Float(), nullable=False, server_default="30.0"),
            sa.Column("quality_score", sa.Float(), nullable=False, server_default="85.0"),
            sa.Column("stability_score", sa.Float(), nullable=False, server_default="80.0"),
            sa.Column("blur_detected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("camera_movement", sa.String(length=50), nullable=False, server_default="static"),
            sa.Column("tags", sa.Text(), nullable=True),
            sa.Column("is_b_roll", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("selected_highlight", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("scenes_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_raw_footages_organization_id", "raw_footages", ["organization_id"])
        op.create_index("ix_raw_footages_user_id", "raw_footages", ["user_id"])

    if not inspector.has_table("creative_concepts"):
        op.create_table(
            "creative_concepts",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
            sa.Column("episode_id", sa.String(length=36), nullable=True),
            sa.Column("concept_type", sa.String(length=50), nullable=False, server_default="epic_cinematic"),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("logline", sa.Text(), nullable=False),
            sa.Column("target_duration_seconds", sa.Integer(), nullable=False, server_default="180"),
            sa.Column("pacing_profile", sa.String(length=100), nullable=False, server_default="Dynamic Action (2.5s - 3.8s / cut)"),
            sa.Column("recommended_bgm_genre", sa.String(length=100), nullable=False, server_default="Epic Orchestral"),
            sa.Column("emotional_arc", sa.Text(), nullable=True),
            sa.Column("shot_decisions", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_creative_concepts_organization_id", "creative_concepts", ["organization_id"])
        op.create_index("ix_creative_concepts_episode_id", "creative_concepts", ["episode_id"])

    if not inspector.has_table("music_score_assets"):
        op.create_table(
            "music_score_assets",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("genre", sa.String(length=50), nullable=False, server_default="epic_orchestral"),
            sa.Column("mood", sa.String(length=100), nullable=False, server_default="Heroic, Tense"),
            sa.Column("bpm", sa.Integer(), nullable=False, server_default="120"),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="180.0"),
            sa.Column("file_url", sa.String(length=1024), nullable=False),
            sa.Column("beat_grid_json", sa.Text(), nullable=True),
            sa.Column("beat_drops_json", sa.Text(), nullable=True),
            sa.Column("license_type", sa.String(length=50), nullable=False, server_default="royalty_free"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("sound_design_assets"):
        op.create_table(
            "sound_design_assets",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("category", sa.String(length=50), nullable=False, server_default="cinematic_impact"),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="2.5"),
            sa.Column("file_url", sa.String(length=1024), nullable=False),
            sa.Column("ducking_db", sa.Float(), nullable=False, server_default="-14.0"),
            sa.Column("tags", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("timeline_projects"):
        op.create_table(
            "timeline_projects",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
            sa.Column("episode_id", sa.String(length=36), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("target_aspect_ratio", sa.String(length=10), nullable=False, server_default="9:16"),
            sa.Column("tracks_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("render_status", sa.String(length=30), nullable=False, server_default="draft"),
            sa.Column("final_video_url", sa.String(length=1024), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_timeline_projects_organization_id", "timeline_projects", ["organization_id"])
        op.create_index("ix_timeline_projects_episode_id", "timeline_projects", ["episode_id"])

    if not inspector.has_table("quality_control_reports"):
        op.create_table(
            "quality_control_reports",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("timeline_id", sa.String(length=36), sa.ForeignKey("timeline_projects.id", ondelete="CASCADE"), nullable=False),
            sa.Column("overall_score", sa.Integer(), nullable=False, server_default="95"),
            sa.Column("black_frames_detected", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("frozen_frames_detected", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("audio_clipping_events", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("av_sync_offset_ms", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("subtitle_sync_status", sa.String(length=30), nullable=False, server_default="perfect"),
            sa.Column("passed", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("issues_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_quality_control_reports_timeline_id", "quality_control_reports", ["timeline_id"])

    if bind.dialect.name == "postgresql":
        for tbl in TABLES:
            op.execute(
                sa.text(
                    f"""
                    DO $$
                    BEGIN
                        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                            EXECUTE 'REVOKE ALL ON TABLE public."{tbl}" FROM anon';
                        END IF;
                        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                            EXECUTE 'REVOKE ALL ON TABLE public."{tbl}" FROM authenticated';
                        END IF;
                    END
                    $$;
                    """
                )
            )
            op.execute(sa.text(f'ALTER TABLE public."{tbl}" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    for tbl in reversed(TABLES):
        if inspector.has_table(tbl):
            op.drop_table(tbl)
