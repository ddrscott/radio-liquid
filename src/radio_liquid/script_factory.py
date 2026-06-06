from __future__ import annotations

import json
import uuid

from openai import AsyncOpenAI

from .config import StationConfig
from .models import RadioSegment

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
- Keep segments SHORT — 2-4 sentences max for segues, 4-6 for news breaks.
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

    prompt = {
        "intro": f"Generate an intro segment to open the show. Context: {context}",
        "music_segue": f"Generate a short transition between tracks. Context: {context}",
        "news_break": f"Generate a tech news break segment. Context: {context}",
        "outro": f"Generate a short outro/sign-off segment. Context: {context}",
    }[segment_type]

    prompt += f'\n\nRespond with JSON: {{"segment_id": "{seg_id}", "segment_type": "{segment_type}", "music_context": "...", "spoken_script": "..."}}'

    r = await client.chat.completions.create(
        model=config.vllm.model,
        messages=[
            {"role": "system", "content": build_system_prompt(config)},
            {"role": "user", "content": prompt},
        ],
        max_tokens=400,
        extra_body={
            "guided_json": _SEGMENT_SCHEMA,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )

    content = r.choices[0].message.content
    if not content or not content.strip():
        raise ValueError("Empty response from LLM")
    raw = json.loads(content)
    return RadioSegment(**raw)
