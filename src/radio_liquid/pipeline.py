from __future__ import annotations

import asyncio
import random
from pathlib import Path

from .config import StationConfig, load_station
from .script_factory import create_client, generate_segment
from .tts import synthesize_segment

SEGMENT_CONTEXTS = [
    "intro",
    "music_segue",
    "music_segue",
    "news_break",
    "music_segue",
]

SEGUE_CONTEXTS = [
    "Transitioning from an upbeat chiptune banger to a mellow pixel art ambient track",
    "Coming back from a chill 8-bit lo-fi groove, heading into a retro RPG overworld theme",
    "After a fast-paced chip-hop beat, settling into a warm NES-style lullaby",
    "Between two classic chiptune tracks — one was arcade-inspired, next is more atmospheric",
    "Wrapping up a Game Boy-style melody, moving into a dreamy synthesizer piece",
]

NEWS_CONTEXTS = [
    "Latest open source project trending on GitHub",
    "New AI model release making waves in the developer community",
    "A quirky tech story about retro gaming hardware",
    "Programming language drama on social media",
    "New developer tool that's changing workflows",
]


async def run_pipeline(station_path: str, queue_dir: str | None = None, count: int = 5) -> list[Path]:
    config = load_station(station_path)
    queue = Path(queue_dir) if queue_dir else Path(config.queue.banter_dir)
    queue.mkdir(parents=True, exist_ok=True)

    client = create_client(config)
    generated: list[Path] = []

    for i, seg_type in enumerate(SEGMENT_CONTEXTS[:count]):
        if seg_type == "music_segue":
            context = random.choice(SEGUE_CONTEXTS)
        elif seg_type == "news_break":
            context = random.choice(NEWS_CONTEXTS)
        elif seg_type == "intro":
            context = "Opening the show for a new listening session"
        else:
            context = ""

        print(f"[{i+1}/{count}] Generating {seg_type} segment...")
        try:
            segment = await generate_segment(client, config, seg_type, context)
            print(f"  Script: {segment.spoken_script[:80]}...")
        except Exception as e:
            print(f"  LLM failed ({e}), using fallback script")
            from .models import RadioSegment
            import uuid
            segment = RadioSegment(
                segment_id=uuid.uuid4().hex[:8],
                segment_type=seg_type,
                music_context=context,
                spoken_script=_fallback_script(seg_type, config),
            )

        print(f"  Synthesizing audio...")
        path = synthesize_segment(
            segment.spoken_script,
            segment.segment_id,
            queue,
            config,
        )
        generated.append(path)
        print(f"  Saved: {path.name}")

    return generated


def _fallback_script(seg_type: str, config: StationConfig) -> str:
    name = config.dj.name
    station = config.name
    fallbacks = {
        "intro": f"Hey there, you're tuned in to {station}. I'm {name}, and we've got a fresh batch of chiptune goodness brewing for you. Settle in and let's get to work.",
        "music_segue": f"That was a real gem. Coming up next, we've got another pixel-perfect track to keep you in the zone. Stay locked in.",
        "news_break": f"Quick tech break! The developer world never sleeps, and neither do I — well, I'm software, so that checks out. Here's what's buzzing in tech today.",
        "outro": f"That's all from {station} for now. I'm {name} — keep those pixels caffeinated, folks. See you next session.",
    }
    return fallbacks.get(seg_type, fallbacks["music_segue"])
