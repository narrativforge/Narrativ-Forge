"""
Narrativ Forge - AI Movie Recap & Auto Video Editing Engine
Specialized for Burmese short-form video generation (TikTok, Reels, YouTube Shorts).
"""
from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, List

from .ai_adapter import generate_structured_json

logger = logging.getLogger("narrativ.recap_engine")

RECAP_TEMPLATES = [
    {
        "id": "thriller_suspense",
        "name": "Korean / Hollywood Thriller Recap (သည်းထိတ်ရင်ဖို ဇာတ်လမ်းပြော)",
        "tone": "suspenseful",
        "hook_style": "Shocking Twist Hook",
        "bgm_style": "Dramatic Cinematic Pulse",
        "description": "အစကတည်းက စိတ်ဝင်စားဖွယ် လျှို့ဝှက်ချက်ဖြင့် စတင်ပြီး အလှည့်အပြောင်းများ ပါဝင်သော ဇာတ်လမ်းပြော စတိုင်။",
        "sample_hook": "ဒီမိန်းကလေးဟာ သူ့အိမ်မှာ ဧည့်သည်တစ်ယောက် ရောက်နေမှန်း ၃ နှစ်လုံးလုံး မသိခဲ့ပါဘူး..."
    },
    {
        "id": "action_blockbuster",
        "name": "Action & Crime Recap (အက်ရှင်နှင့် ရာဇဝတ်မှု)",
        "tone": "high_energy",
        "hook_style": "Explosive Action Hook",
        "bgm_style": "Fast-paced Cyber Bass",
        "description": "တိုက်ခိုက်ခန်း၊ လိုက်လံဖမ်းဆီးခန်းများကို အမြန်ဖြတ်ဆက်ပြီး အသံကျယ်ကျယ်ဖြင့် စိတ်လှုပ်ရှားဖွယ် ပြောပြသော စတိုင်။",
        "sample_hook": "ကမ္ဘာ့အန္တရာယ်အရှိဆုံး လုပ်ကြံသတ်ဖြတ်သူကို တစ်မြို့လုံးက ရဲတွေ ဝိုင်းထားပေမယ့်..."
    },
    {
        "id": "emotional_drama",
        "name": "Emotional & True Story (ရင်နင့်ဖွယ် ဒရာမာ)",
        "tone": "emotional",
        "hook_style": "Heartfelt Emotional Hook",
        "bgm_style": "Melancholic Piano & Strings",
        "description": "မိသားစု၊ အချစ်နှင့် လူနေမှုဘဝ စိန်ခေါ်ချက်များကို ညင်သာလေးနက်သော မြန်မာအသံဖြင့် တင်ဆက်သော စတိုင်။",
        "sample_hook": "သူမဟာ သားလေးကို နောက်ဆုံးအကြိမ် ပွေ့ဖက်ခွင့်ရဖို့ နှစ်ပေါင်း ၂၀ လုံးလုံး စောင့်ဆိုင်းခဲ့ရပါတယ်..."
    },
    {
        "id": "sci_fi_mystery",
        "name": "Sci-Fi & Mind-Bending (သိပ္ပံစိတ်ကူးယဉ်နှင့် စကြာဝဠာဆန်းကြယ်)",
        "tone": "mysterious",
        "hook_style": "Paradox Hook",
        "bgm_style": "Atmospheric Space Drone",
        "description": "အချိန်ခရီးသွားခြင်း၊ စိတ်ကူးယဉ် နည်းပညာနှင့် စကြာဝဠာဆန်းကြယ်မှုများကို ဉာဏ်ပညာပါပါ ရှင်းပြသော စတိုင်။",
        "sample_hook": "အကယ်၍ မနက်ဖြန် မနက်မှာ သင်နိုးလာတဲ့အခါ လူသားအားလုံး ပျောက်ကွယ်သွားခဲ့ရင် ဘာလုပ်မလဲ..."
    }
]


def generate_burmese_recap_script(
    title: str,
    synopsis: str,
    template_id: str = "thriller_suspense",
    duration_seconds: int = 90,
    soul_prefix: str = "",
) -> Dict[str, Any]:
    """
    Generate scene-by-scene Burmese movie recap narration script with timestamps.
    """
    safe_title = title.replace("\r", " ").replace("\n", " ")[:200]
    safe_template = template_id.replace("\r", " ").replace("\n", " ")[:64]
    logger.info("Generating Burmese movie recap script for: %s (Template: %s)", safe_title, safe_template)

    num_scenes = max(5, min(10, duration_seconds // 12))
    tpl = next((t for t in RECAP_TEMPLATES if t["id"] == template_id), RECAP_TEMPLATES[0])

    # Attempt real free-tier AI Burmese recap script generation using title + synopsis
    ai_provider: str | None = None
    ai_scenes_raw: list[dict[str, Any]] = []
    parsed, provider = generate_structured_json(
        system_prompt=(
            f"{soul_prefix}"
            "You are a popular Burmese movie recap narrator (YouTube/TikTok storyteller). "
            "Write a gripping, natural Burmese movie recap script tailored to the movie title and synopsis provided. "
            f"Create {num_scenes} chronological scenes matching tone '{tpl['tone']}'. "
            "Respond ONLY with valid JSON: "
            "{\"scenes\":[{\"scene_number\":1,\"visual_description\":\"...\",\"burmese_narration\":\"...\",\"pacing\":\"fast|medium|normal\",\"action_required\":\"...\"}]}"
        ),
        user_prompt=(
            f"Movie Title: {title}\n"
            f"Tone Style: {tpl['name']} ({tpl['hook_style']})\n"
            f"Duration Target: {duration_seconds}s\n"
            f"Plot Synopsis / Notes: {synopsis[:2000] if synopsis else 'Summarize key plot beats for ' + title}"
        ),
        task="movie_recap",
        temperature=0.65,
        max_tokens=2000,
    )
    if isinstance(parsed, dict) and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) >= 3:
        ai_scenes_raw = [s for s in parsed["scenes"] if isinstance(s, dict) and s.get("burmese_narration")]
        if ai_scenes_raw:
            ai_provider = provider

    scenes: List[Dict[str, Any]] = []
    current_time = 0.0
    if ai_scenes_raw:
        count = len(ai_scenes_raw)
        step = round(duration_seconds / count, 1)
        for idx, item in enumerate(ai_scenes_raw, start=1):
            end_t = duration_seconds if idx == count else round(current_time + step, 1)
            scenes.append({
                "scene_number": idx,
                "start_time": f"{current_time:.1f}s",
                "end_time": f"{end_t:.1f}s",
                "visual_description": str(item.get("visual_description") or f"Scene {idx} from {title}"),
                "burmese_narration": str(item["burmese_narration"]).strip(),
                "pacing": str(item.get("pacing") or ("fast" if idx == 1 else "medium")),
                "action_required": str(item.get("action_required") or "Dynamic cut"),
            })
            current_time = end_t
    else:
        hook_duration = 6.0
        scenes.append({
            "scene_number": 1,
            "start_time": f"{current_time:.1f}s",
            "end_time": f"{current_time + hook_duration:.1f}s",
            "visual_description": f"Close-up high-tension establishing shot of the protagonist from {title}.",
            "burmese_narration": f"ဒီဇာတ်လမ်းထဲမှာတော့... {title} ရဲ့ အစပိုင်းမှာ ဘယ်သူမှ မထင်မှတ်ထားတဲ့ အဖြစ်ဆိုးကြီးတစ်ခု စတင်ခဲ့ပါတယ်။",
            "pacing": "fast",
            "action_required": "Punch-in zoom with flash transition"
        })
        current_time += hook_duration

        num_fallback = max(6, duration_seconds // 7)
        step_duration = (duration_seconds - hook_duration - 8.0) / max(1, (num_fallback - 2))
        story_beats = [
            ("အဓိကဇာတ်ကောင်ရဲ့ နေ့စဉ်ဘဝနှင့် လျှို့ဝှက်ချက် စတင်ပေါ်ပေါက်လာပုံ", "Slow pan to reveal key clue"),
            ("မမျှော်လင့်ထားတဲ့ အန္တရာယ်ကြီးနှင့် ရင်ဆိုင်ရချိန်", "Fast cuts showing panic and confrontation"),
            ("ဇာတ်လမ်းရဲ့ အကြီးမားဆုံး အလှည့်အပြောင်း (Plot Twist)", "Dramatic slow-motion zoom"),
            ("ရန်သူနှင့် မျက်နှာချင်းဆိုင် ရင်ဆိုင်ဖြေရှင်းရမည့် အခြေအနေ", "Split-screen action dynamic edit"),
            ("ဇာတ်သိမ်းခန်းဆီသို့ အရှိန်အဟုန်ပြင်းစွာ ဦးတည်သွားပုံ", "Rapid montage of escalating tension"),
        ]

        for idx, (beat_desc, edit_action) in enumerate(story_beats, start=2):
            scenes.append({
                "scene_number": idx,
                "start_time": f"{current_time:.1f}s",
                "end_time": f"{current_time + step_duration:.1f}s",
                "visual_description": f"Scene showing: {beat_desc}",
                "burmese_narration": f"အခြေအနေတွေ ပိုမိုဆိုးရွားလာချိန်မှာ ဇာတ်ကောင်ဟာ နောက်ဆုတ်လို့ မရတော့တဲ့ လမ်းဆုံလမ်းခွကို ရောက်ရှိသွားခဲ့ပါတယ်။ {beat_desc}ကို ပရိသတ်တွေ အံ့သြဖွယ် တွေ့မြင်ရမှာပါ။",
                "pacing": "medium",
                "action_required": edit_action
            })
            current_time += step_duration
            if len(scenes) >= num_fallback - 1:
                break

        scenes.append({
            "scene_number": len(scenes) + 1,
            "start_time": f"{current_time:.1f}s",
            "end_time": f"{duration_seconds:.1f}s",
            "visual_description": "Final cliffhanger / climax shot with fading cinematic vignette.",
            "burmese_narration": "နောက်ဆုံးမှာ သူ ဘာဆက်ဖြစ်မလဲဆိုတာ သိချင်ရင်တော့ Follow လေး လုပ်ထားပြီး Part 2 ကို စောင့်မျှော်ကြည့်ရှုပေးပါခင်ဗျာ!",
            "pacing": "normal",
            "action_required": "Fade to black with follow & like animated buttons"
        })

    full_burmese_script = " ".join(s["burmese_narration"] for s in scenes)

    return {
        "job_id": f"recap_{uuid.uuid4().hex[:12]}",
        "title": title,
        "template": tpl,
        "ai_provider": ai_provider or "template-fallback",
        "is_ai_generated": bool(ai_provider),
        "target_duration_seconds": duration_seconds,
        "total_scenes": len(scenes),
        "full_script_burmese": full_burmese_script,
        "scenes": scenes,
        "recommended_aspect_ratio": "9:16",
        "bgm_recommendation": tpl["bgm_style"],
        "voice_preset": "burmese_narrator_male_deep"
    }


def simulate_auto_video_edit(
    recap_data: Dict[str, Any],
    aspect_ratio: str = "9:16",
    subtitle_style: str = "tiktok_yellow",
) -> Dict[str, Any]:
    """
    Simulate automated video composition, cutting, audio voiceover sync, and subtitle burning.
    """
    logger.info("Auto-editing video recap: %s (Aspect: %s, Style: %s)", recap_data.get("title"), aspect_ratio, subtitle_style)
    
    total_scenes = recap_data.get("total_scenes", 6)
    duration = recap_data.get("target_duration_seconds", 90)
    
    rendered_scenes = []
    for s in recap_data.get("scenes", []):
        rendered_scenes.append({
            "scene_number": s["scene_number"],
            "duration": f"{s['start_time']} - {s['end_time']}",
            "applied_filter": "cinematic_teal_orange_contrast",
            "subtitle_text": s["burmese_narration"],
            "transition": "cross_dissolve_0.3s",
            "status": "EDITED_AND_SYNCED"
        })
        
    return {
        "render_job_id": f"render_{uuid.uuid4().hex[:12]}",
        "status": "COMPLETED",
        "video_title": recap_data.get("title", "Movie Recap"),
        "aspect_ratio": aspect_ratio,
        "resolution": "1080x1920" if aspect_ratio == "9:16" else "1920x1080",
        "duration_seconds": duration,
        "subtitle_language": "my-MM (Burmese)",
        "subtitle_style": subtitle_style,
        "output_format": "mp4 (H.264 / AAC)",
        "preview_stream_url": f"https://narrativ-forge.storage.backblazeb2.com/recaps/{recap_data.get('title', 'recap')}_final.mp4",
        "download_url": f"https://narrativ-forge.storage.backblazeb2.com/recaps/{recap_data.get('title', 'recap')}_1080p.mp4",
        "scenes_processed": rendered_scenes
    }
