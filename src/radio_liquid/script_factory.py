from __future__ import annotations

import json
import random
import uuid

from openai import AsyncOpenAI

from .config import StationConfig
from .models import RadioSegment

DJ_MOODS = {
    "short": [
        {"name": "quick", "weight": 5, "segue": "1 dry, deadpan sentence", "intro": "1 dry sentence introducing the next track by name", "news": "1-2 sentences per headline, dark humor, state the punchline like it's obvious", "max_tokens": 150},
        {"name": "standard", "weight": 3, "segue": "2-3 sentences, sardonic observation", "intro": "1-2 sentences, name the track and a wry comment about it", "news": "2-3 sentences per headline, find the darkest funniest angle on each", "max_tokens": 300},
    ],
    "long": [
        {"name": "extended", "weight": 3, "segue": "3-5 sentences, a short deadpan editorial or dark observation about the industry", "intro": "2-3 sentences, introduce the track with a sardonic observation", "news": "4-6 sentences, pick the most absurd headline and do a straight-faced satirical take", "max_tokens": 500},
        {"name": "deep_dive", "weight": 1, "segue": "A LONG 400-600 word monologue (~4 minutes). Deadpan editorial delivered completely straight. Pick one topic and methodically dismantle it with escalating dark humor. Each sentence should land harder than the last. State uncomfortable truths as if reading a weather report. Do NOT be upbeat. Do NOT wrap up with a positive spin. Fill the full length", "intro": "2-3 sentences, introduce the track with a sardonic observation", "news": "A LONG 400-600 word editorial (~4 minutes). Pick the most absurd headline and deliver a full Onion-style deep dive — straight-faced satirical analysis, dark implications stated as obvious facts, fake-reasonable conclusions that reveal the absurdity. Do NOT be upbeat. Do NOT wrap up with hope. Keep the deadpan going the entire time. Fill the full length", "max_tokens": 2000},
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
- Be direct and dry. No filler, no enthusiasm, no exclamation marks. State things matter-of-factly.
- Never say "folks", "friends", "guys", or address the audience warmly. You're talking AT them.
- For news, find the darkest or most absurd angle and state it like it's obvious. Think Onion News headlines.
- Humor comes from understatement and stating uncomfortable truths as if reading a grocery list.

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
