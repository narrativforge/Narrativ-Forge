"""
Burmese Two-Person AI Podcast & Audio Drama Engine.
Generates natural conversational scripts between two hosts (ကိုသူရ & မမေ)
and formats them with Edge Neural Burmese TTS parameters.
"""

from typing import List, Dict, Any
import datetime

HOST_A = {
    "name": "ကိုသူရ (Ko Thura)",
    "role": "Host & Curious Questioner",
    "voice_id": "my-MM-ThihaNeural",
    "tone": "Engaging, inquisitive, modern Burmese"
}

HOST_B = {
    "name": "မမေ (Ma May)",
    "role": "Co-host & Insightful Storyteller",
    "voice_id": "my-MM-NilarNeural",
    "tone": "Warm, analytical, descriptive"
}

PODCAST_TEMPLATES = {
    "cinema_deep_dive": {
        "title": "ရုပ်ရှင်အတွေးစကား (Cinema Deep Dive)",
        "intro_hook": "မင်္ဂလာပါ ခင်ဗျာ။ ရုပ်ရှင်ချစ်ပရိသတ်တွေအတွက် ဒီနေ့မှာတော့ မထင်မှတ်ထားတဲ့ အလှည့်အပြောင်းတွေနဲ့ ဇာတ်ကားတစ်ကားအကြောင်း မမေနဲ့အတူ ဆွေးနွေးသွားမှာပါခင်ဗျာ။",
        "bgm_preset": "Cinematic Ambient Lo-Fi",
    },
    "tech_frontier": {
        "title": "နည်းပညာနဲ့ အနာဂတ် (Tech Frontier)",
        "intro_hook": "မင်္ဂလာပါ ပရိသတ်ကြီးရေ။ ဒီတစ်ပတ်မှာ လူပြောများနေတဲ့ AI နည်းပညာတွေအကြောင်း ကိုသူရတို့ ဘယ်လိုမြင်လဲဆိုတာ စကားဝိုင်းလေး စတင်လိုက်ရအောင်နော်။",
        "bgm_preset": "Cyberpunk Synthwave",
    },
    "true_mystery": {
        "title": "လျှို့ဝှက်ဆန်းကြယ် ဇာတ်လမ်းစုံ (Mystery Files)",
        "intro_hook": "နားဆင်နေကြတဲ့ မိတ်ဆွေတို့ရေ... မဖြေရှင်းနိုင်သေးတဲ့ ပဟေဠိဆန်ဆန် ဖြစ်ရပ်တစ်ခုရဲ့ နောက်ကွယ်က လျှို့ဝှက်ချက်တွေကို အတူတူ လိုက်လံစုံစမ်းကြည့်ကြရအောင်။",
        "bgm_preset": "Suspense Dark Strings",
    }
}

def _speaker_profile(raw_speaker: Any, turn_idx: int) -> Dict[str, str]:
    label = str(raw_speaker or "").strip().lower()
    if any(token in label for token in ("မမေ", "ma may", "host_b", "host b", "nilar")):
        return HOST_B
    if any(token in label for token in ("ကိုသူရ", "ko thura", "host_a", "host a", "thiha")):
        return HOST_A
    return HOST_A if turn_idx % 2 == 1 else HOST_B


def _format_timestamp(start_sec: int, end_sec: int) -> str:
    return f"{start_sec // 60:02d}:{start_sec % 60:02d} - {end_sec // 60:02d}:{end_sec % 60:02d}"


def generate_burmese_duo_podcast(
    topic: str,
    synopsis: str,
    template_key: str = "cinema_deep_dive",
    brain_soul_prefix: str = "",
) -> Dict[str, Any]:
    template = PODCAST_TEMPLATES.get(template_key, PODCAST_TEMPLATES["cinema_deep_dive"])
    clean_topic = (topic or "Untitled Topic").strip()
    clean_synopsis = (synopsis or "").strip()

    ai_provider: str | None = None
    ai_dialogues: List[Dict[str, Any]] = []
    parsed: Dict[str, Any] | None = None
    try:
        from .ai_adapter import generate_structured_json

        system_prompt = (
            f"{brain_soul_prefix}"
            "You write natural, engaging Burmese two-host podcast scripts between "
            f"{HOST_A['name']} ({HOST_A['role']}) and {HOST_B['name']} ({HOST_B['role']}). "
            f"Style theme: {template['title']}. "
            "Respond ONLY with valid JSON: "
            '{"estimated_duration_seconds": 120, "dialogues": ['
            '{"speaker": "ကိုသူရ (Ko Thura) or မမေ (Ma May)", "burmese_text": "...", "cue": "..."}'
            "]} "
            "Write 5 to 8 conversational turns tailored directly to the given topic and synopsis."
        )
        user_prompt = (
            f"Topic: {clean_topic}\n"
            f"Template Opening Theme: {template['intro_hook']}\n"
            f"Synopsis / Notes: {clean_synopsis[:2500] if clean_synopsis else clean_topic}"
        )
        parsed, provider = generate_structured_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            task="podcast_duo",
            temperature=0.65,
            max_tokens=1800,
        )
        if isinstance(parsed, dict) and isinstance(parsed.get("dialogues"), list):
            raw_turns = [t for t in parsed["dialogues"] if isinstance(t, dict) and str(t.get("burmese_text") or "").strip()]
            if len(raw_turns) >= 3:
                cur_sec = 0
                step_sec = 20
                for idx, item in enumerate(raw_turns[:10], start=1):
                    host = _speaker_profile(item.get("speaker"), idx)
                    text = str(item["burmese_text"]).strip()
                    cue = str(item.get("cue") or f"Natural conversational delivery ({host['tone']})").strip()
                    end_sec = cur_sec + step_sec
                    timestamp = str(item.get("timestamp") or "").strip() or _format_timestamp(cur_sec, end_sec)
                    ai_dialogues.append({
                        "turn": idx,
                        "speaker": host["name"],
                        "voice_id": host["voice_id"],
                        "timestamp": timestamp,
                        "burmese_text": text,
                        "cue": cue,
                    })
                    cur_sec = end_sec
                ai_provider = provider
    except Exception:
        ai_dialogues = []

    if ai_dialogues:
        est_raw = parsed.get("estimated_duration_seconds") if isinstance(parsed, dict) else None
        total_est_seconds = int(est_raw) if isinstance(est_raw, (int, float)) and est_raw >= 30 else len(ai_dialogues) * 20
        return {
            "status": "success",
            "topic": clean_topic,
            "template": template["title"],
            "bgm_preset": template["bgm_preset"],
            "hosts": [HOST_A, HOST_B],
            "total_dialogue_turns": len(ai_dialogues),
            "estimated_duration": f"{total_est_seconds // 60}m {total_est_seconds % 60}s",
            "ai_provider": ai_provider,
            "dialogues": ai_dialogues,
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }

    synopsis_snippet = clean_synopsis[:60] if clean_synopsis else clean_topic
    dialogues: List[Dict[str, Any]] = [
        {
            "turn": 1,
            "speaker": HOST_A["name"],
            "voice_id": HOST_A["voice_id"],
            "timestamp": "00:00 - 00:15",
            "burmese_text": template["intro_hook"],
            "cue": "Warm opening, background music fades from 100% to 20%",
        },
        {
            "turn": 2,
            "speaker": HOST_B["name"],
            "voice_id": HOST_B["voice_id"],
            "timestamp": "00:16 - 00:35",
            "burmese_text": f"ဟုတ်ကဲ့ပါ ကိုသူရရေ။ အခု ဆွေးနွေးမယ့် '{clean_topic}' ဆိုတဲ့ အကြောင်းအရာက အပြင်မှာ တကယ်ပဲ စိတ်ဝင်စားစရာ ကောင်းတာနော်။ အထူးသဖြင့် {synopsis_snippet}... ဆိုတဲ့ အချက်က ပရိသတ်တွေကို အတော်လေး ဆွဲဆောင်သွားစေတာပါ။",
            "cue": "Enthusiastic tone, smiling voice",
        },
        {
            "turn": 3,
            "speaker": HOST_A["name"],
            "voice_id": HOST_A["voice_id"],
            "timestamp": "00:36 - 00:55",
            "burmese_text": "အဲဒီနေရာမှာ ကျွန်တော် သတိထားမိတာတစ်ခုရှိတယ် မမေ။ ဇာတ်ကောင်ရဲ့ ရွေးချယ်မှုက သာမန်လူတွေ တွေးထားသလို မဟုတ်ဘဲ လုံးဝ အလှည့်အပြောင်း ဖြစ်သွားတာလေ။ မမေကော အဲဒီအခန်းကို ဘယ်လို ခံစားရလဲ?",
            "cue": "Reflective question with dramatic pause",
        },
        {
            "turn": 4,
            "speaker": HOST_B["name"],
            "voice_id": HOST_B["voice_id"],
            "timestamp": "00:56 - 01:25",
            "burmese_text": "အင်း... အဲဒါက ဒီဇာတ်လမ်းရဲ့ အသက်ပဲ ကိုသူရ။ လူတိုင်းက မထင်ထားတဲ့ လှည့်ကွက်တစ်ခုကို ဒါရိုက်တာက သိမ်သိမ်မွေ့မွေ့လေး ထည့်ပေးလိုက်တာ။ အဆုံးသတ်ရောက်သွားတဲ့အခါ အားလုံးရဲ့ ရင်ထဲမှာ မေးခွန်းတွေ အများကြီး ကျန်ခဲ့စေတယ်လေ။",
            "cue": "Deep emotional tone, subtle chime effect",
        },
        {
            "turn": 5,
            "speaker": HOST_A["name"],
            "voice_id": HOST_A["voice_id"],
            "timestamp": "01:26 - 01:45",
            "burmese_text": "တကယ်ပဲ အချိန်ပေးပြီး နားဆင်ထိုက်တဲ့ အကြောင်းအရာပါပဲ။ နားဆင်ပေးခဲ့ကြတဲ့ မိတ်ဆွေအားလုံးကို ကျေးဇူးတင်ပါတယ်။ နောက်အပိုင်းတွေမှာလည်း စိတ်ဝင်စားစရာ ကောင်းတာတွေကို ဆက်လက် တင်ဆက်ပေးသွားမှာမို့ Subscribe လုပ်ထားကြပါဦးခင်ဗျာ။",
            "cue": "Closing beat, BGM swells to 100%",
        }
    ]

    total_est_seconds = 105
    return {
        "status": "success",
        "topic": clean_topic,
        "template": template["title"],
        "bgm_preset": template["bgm_preset"],
        "hosts": [HOST_A, HOST_B],
        "total_dialogue_turns": len(dialogues),
        "estimated_duration": f"{total_est_seconds // 60}m {total_est_seconds % 60}s",
        "ai_provider": "template_fallback",
        "dialogues": dialogues,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
