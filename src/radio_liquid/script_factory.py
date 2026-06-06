from __future__ import annotations

import json
import random
import uuid

from openai import AsyncOpenAI

from .config import StationConfig
from .models import RadioSegment

DJ_MOODS = [
    {"name": "quick", "weight": 3, "segue": "1 punchy sentence", "news": "2-3 sentences, snappy", "max_tokens": 150},
    {"name": "standard", "weight": 4, "segue": "2-3 sentences", "news": "4-5 sentences", "max_tokens": 300},
    {"name": "extended", "weight": 2, "segue": "3-5 sentences, tell a quick anecdote or joke", "news": "6-8 sentences, go deeper on one story and editorialize", "max_tokens": 500},
    {"name": "deep_dive", "weight": 1, "segue": "A LONG 500-700 word monologue (~4 minutes of talking). Tell a sprawling nerdy story with multiple parts — start with one topic, branch into a tangent, then another tangent, weave in a personal anecdote, a hot take, and circle back. Cover retro gaming memories, programming rants, pixel art theories, tech history, or all of the above. Do NOT wrap up early. Keep going. Fill the full length", "news": "A LONG 500-700 word editorial (~5 minutes of talking). Pick the most interesting headline and do a full deep dive — give background context, share multiple hot takes, connect it to retro gaming and coding culture, tell 2-3 related anecdotes, go on tangents about the industry, and really unpack the implications. Do NOT wrap up early. Keep going. This is your feature segment, make it count", "max_tokens": 2000},
]

_SEGMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "segment_id": {"type": "string"},
        "segment_type": {
            "type": "string",
            "enum": ["intro", "music_segue", "news_break", "outro"],
        },
        "music_context": {"type": "string"},
        "spoken_script": {"type": "string"},
    },
    "required": ["segment_id", "segment_type", "music_context", "spoken_script"],
    "additionalProperties": False,
}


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
- Be conversational and natural, like you're talking to a friend who's coding.
- Reference the music context when transitioning between tracks.
- For news breaks, be informative but keep your quirky personality.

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
) -> RadioSegment:
    seg_id = uuid.uuid4().hex[:8]
    mood = random.choices(DJ_MOODS, weights=[m["weight"] for m in DJ_MOODS])[0]

    length_guide = mood["news"] if segment_type == "news_break" else mood["segue"]

    prompt = {
        "intro": f"Generate an intro segment to open the show. Context: {context}",
        "music_segue": f"Generate a transition between tracks. Context: {context}",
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
