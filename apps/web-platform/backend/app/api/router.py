from fastapi import APIRouter

from .routes import (
    search, auto_mode, assets, auth, brain_soul, episodes, health, ideas, jobs,
    scenes, scripts, series, subtitles, review, export, google_drive,
    production_intelligence, production_pipeline, audit, uploads, phase4, hooks,
    cloud_processing, telegram, seo_hook, recap, podcast, characters, manga, video_composer,
    creative_studio, video_gen
)

api_router = APIRouter()
api_router.include_router(creative_studio.router)
api_router.include_router(characters.router)
api_router.include_router(manga.router)
api_router.include_router(video_composer.router)
api_router.include_router(telegram.router)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(brain_soul.router)
api_router.include_router(ideas.router)
api_router.include_router(series.router)
api_router.include_router(episodes.router)
api_router.include_router(scripts.router)
api_router.include_router(scripts.script_router)
api_router.include_router(scenes.router)
api_router.include_router(scenes.scene_router)
api_router.include_router(assets.router)
api_router.include_router(assets.asset_router)
api_router.include_router(uploads.router)
api_router.include_router(jobs.router)
api_router.include_router(subtitles.router)
api_router.include_router(subtitles.subtitle_router)
api_router.include_router(review.router)
api_router.include_router(export.router)
api_router.include_router(google_drive.router)
api_router.include_router(production_intelligence.router)
api_router.include_router(production_pipeline.router)
api_router.include_router(audit.router)
api_router.include_router(hooks.router)
api_router.include_router(cloud_processing.router)

api_router.include_router(search.router)
api_router.include_router(auto_mode.router)
api_router.include_router(phase4.router)
api_router.include_router(seo_hook.router)
api_router.include_router(recap.router)

api_router.include_router(podcast.router)
api_router.include_router(video_gen.router)
