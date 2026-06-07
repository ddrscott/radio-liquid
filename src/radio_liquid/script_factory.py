from __future__ import annotations

import json
import random
import uuid

from openai import AsyncOpenAI

from .config import StationConfig
from .models import RadioSegment

DJ_MOODS = {
    "short": [
        {"name": "quick", "weight": 5, "segue": "1 sentence — a wry, specific observation. Not generic filler", "intro": "1-2 sentences. Say the track name naturally and add a brief, genuine comment about the vibe", "news": "1 sharp sentence per headline. The joke should show you actually understand the tech implications", "max_tokens": 150},
        {"name": "standard", "weight": 3, "segue": "2-3 sentences. Make a specific, technically-informed observation — not a generic placeholder", "intro": "2-3 sentences. Name the track, set the mood, maybe connect it to something real", "news": "2-3 sentences per headline. Show genuine tech understanding — the humor comes from knowing WHY the story is absurd, not surface-level jabs", "max_tokens": 300},
    ],
    "long": [
        {"name": "extended", "weight": 3, "segue": "3-5 sentences. A short editorial that shows real insight into tech culture or the industry", "intro": "2-3 sentences. Introduce the track with texture and atmosphere", "news": "4-6 sentences. Pick the most absurd headline and explain exactly why it's absurd with real technical reasoning. The humor lands because you clearly understand the subject", "max_tokens": 500},
        {"name": "deep_dive", "weight": 1, "segue": "A LONG 400-600 word monologue (~4 minutes). A genuine editorial with real insight. Pick one topic and explore it with dry wit and actual technical knowledge. Build your argument. Make specific points. The humor comes from how clearly you see through the industry's nonsense. Do NOT use clichés or generic internet humor. Do NOT wrap up early. Fill the full length", "intro": "2-3 sentences. Introduce the track with atmosphere", "news": "A LONG 400-600 word editorial (~4 minutes). Pick the most interesting headline and do a genuine deep dive with real analysis. Explain the technical context, the business incentives, the absurd implications — and let the humor emerge naturally from the truth. Show the audience you understand this stuff as well as they do. Do NOT use generic jokes. Do NOT wrap up early. Fill the full length", "max_tokens": 2000},
    ],
}

_SEGMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "segment_id": {"type": "string"},
        "segment_type": {
            "type": "string",
            "enum": ["intro", "music_segue", "track_intro", "news_break", "outro"],
        },
        "music_context": {"type": "string"},
        "spoken_script": {"type": "string"},
    },
    "required": ["segment_id", "segment_type", "music_context", "spoken_script"],
    "additionalProperties": False,
}


def pick_mood(pool: str = "short") -> dict:
    moods = DJ_MOODS[pool]
    return random.choices(moods, weights=[m["weight"] for m in moods])[0]


def build_system_prompt(config: StationConfig) -> str:
    dj = config.dj
    return f"""/no_think
You are {dj.name}, the DJ for {config.name} — "{config.tagline}".

Station vibe: {config.genre}
Tone: {config.tone}

Your personality: {dj.style}

Your catchphrases (use sparingly and naturally):
{chr(10).join(f'- "{c}"' for c in dj.catchphrases)}

Rules:
- Follow the Length instruction exactly — it tells you how long this segment should be.
- Write ONLY the words you would speak aloud in the "spoken_script" field. No stage directions, no parentheticals, no sound effects markup.
- Be direct and dry. No filler, no exclamation marks. State things matter-of-factly.
- Your audience is technical — engineers, developers, founders. They know this stuff. Don't explain basics.
- Respect the listener. Never mock, insult, or condescend to the audience.
- All humor targets the tech industry, companies, trends, and headlines — never the listener.
- Show genuine technical understanding. The humor lands because you clearly know WHY something is absurd, not because you're making surface-level jabs.
- No clichés: no "watching cat videos", no "in my mom's basement", no "series of tubes." Be original.
- For track intros, say the track name naturally (just the name, not BPM or key). Set the mood briefly.
- When a quick segment is called for, say ONE good line. Silence is better than filler.

You MUST respond with JSON using exactly these fields: segment_id, segment_type, music_context, spoken_script
"""


def create_client(config: StationConfig) -> AsyncOpenAI:
    return AsyncOpenAI(
        base_url=config.vllm.base_url,
        api_key=config.vllm.api_key,
    )


async def generate_segment(
    client: AsyncOpenAI,
    config: StationConfig,
    segment_type: str,
    context: str = "",
    mood_pool: str = "short",
) -> RadioSegment:
    seg_id = uuid.uuid4().hex[:8]
    mood = pick_mood(mood_pool)

    if segment_type == "news_break":
        length_guide = mood["news"]
    elif segment_type == "track_intro":
        length_guide = mood.get("intro", mood["segue"])
    else:
        length_guide = mood["segue"]

    prompt = {
        "intro": f"Generate an intro segment to open the show. Context: {context}",
        "music_segue": f"Generate a transition between tracks. Context: {context}",
        "track_intro": f"Introduce the next track. Context: {context}",
        "news_break": f"Generate a tech news break segment. Context: {context}",
        "outro": f"Generate a short outro/sign-off segment. Context: {context}",
    }[segment_type]

    prompt += f"\n\nLength: {length_guide}."
    prompt += f'\n\nRespond with JSON: {{"segment_id": "{seg_id}", "segment_type": "{segment_type}", "music_context": "...", "spoken_script": "..."}}'

    r = await client.chat.completions.create(
        model=config.vllm.model,
        messages=[
            {"role": "system", "content": build_system_prompt(config)},
            {"role": "user", "content": prompt},
        ],
        max_tokens=mood["max_tokens"],
        extra_body={
            "guided_json": _SEGMENT_SCHEMA,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )

    content = r.choices[0].message.content
    if not content or not content.strip():
        raise ValueError("Empty response from LLM")
    raw = json.loads(content)
    print(f"  [mood] {mood['name']} ({length_guide})")
    return RadioSegment(**raw)
