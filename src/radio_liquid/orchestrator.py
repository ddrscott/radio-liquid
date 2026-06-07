"""Continuous orchestrator — generates DJ banter and queues it into Liquidsoap."""

from __future__ import annotations

import asyncio
import random
import socket
import uuid
from pathlib import Path

from .config import StationConfig, load_station
from .models import RadioSegment
from .news import fetch_top_stories, format_headlines
from .script_factory import create_client, generate_segment
from .tts import synthesize_segment

SEGUE_CONTEXTS = [
    "Transitioning from an upbeat chiptune banger to a mellow pixel art ambient track",
    "Coming back from a chill 8-bit lo-fi groove, heading into a retro RPG overworld theme",
    "After a fast-paced chip-hop beat, settling into a warm NES-style lullaby",
    "Between two classic chiptune tracks — one was arcade-inspired, next is more atmospheric",
    "Wrapping up a Game Boy-style melody, moving into a dreamy synthesizer piece",
    "Just finished a glitchy noise-textured piece, now into something warm and mellow",
    "Coming off a high-energy synthwave track, cooling down with ambient chiptune",
    "After a dark dungeon crawl soundtrack, switching to something bright and bouncy",
]

NEWS_CONTEXTS = [
    "Latest open source project trending on GitHub",
    "New AI model release making waves in the developer community",
    "A quirky tech story about retro gaming hardware",
    "Programming language drama on social media",
    "New developer tool that's changing workflows",
    "A breakthrough in chip design or hardware engineering",
    "Something interesting happening in the indie game dev scene",
    "A fun story about vintage computing or retro tech",
]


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


def queue_to_liquidsoap(wav_path: Path, telnet_port: int = 1234) -> bool:
    """Push a banter WAV into Liquidsoap's request queue via telnet."""
    try:
        with socket.create_connection(("localhost", telnet_port), timeout=5) as sock:
            cmd = f"banter.push {wav_path.resolve()}\n"
            sock.sendall(cmd.encode())
            response = sock.recv(1024).decode()
            return "OK" in response or len(response) > 0
    except (ConnectionRefusedError, OSError):
        return False


async def generate_and_queue(
    config: StationConfig,
    seg_type: str,
    context: str,
    banter_dir: Path,
) -> Path | None:
    """Generate a single DJ segment and queue it."""
    client = create_client(config)

    try:
        segment = await generate_segment(client, config, seg_type, context)
        print(f"  [script] {segment.spoken_script[:80]}...")
    except Exception as e:
        print(f"  [fallback] LLM failed ({e})")
        segment = RadioSegment(
            segment_id=uuid.uuid4().hex[:8],
            segment_type=seg_type,
            music_context=context,
            spoken_script=_fallback_script(seg_type, config),
        )

    wav_path = synthesize_segment(
        segment.spoken_script,
        segment.segment_id,
        banter_dir,
        config,
    )

    queued = queue_to_liquidsoap(wav_path)
    status = "queued" if queued else "saved (liquidsoap not connected)"
    print(f"  [{status}] {wav_path.name}")

    return wav_path


async def _fetch_news(config: StationConfig, seen_ids: set[int]) -> tuple[str, str]:
    """Fetch fresh headlines, mark them seen, return segment type and context."""
    nc = config.news
    stories = await fetch_top_stories(
        count=nc.stories_per_break,
        fetch_depth=nc.fetch_depth,
        seen_ids=seen_ids,
    )
    if stories:
        for s in stories:
            seen_ids.add(s["id"])
        headlines = format_headlines(stories)
        context = (
            f"Here are today's top tech headlines from Hacker News:\n{headlines}\n\n"
            f"Pick 2-3 of these to riff on in your news break."
        )
        print(f"  [news] Fetched {len(stories)} fresh headlines ({len(seen_ids)} total seen)")
        return "news_break", context

    print("  [news] No fresh headlines, using generic context")
    return "news_break", random.choice(NEWS_CONTEXTS)


async def run(station_path: str, theme: str | None = None):
    """Main orchestrator loop — runs forever."""
    config = load_station(station_path, theme=theme)
    banter_dir = Path(config.queue.banter_dir)
    banter_dir.mkdir(parents=True, exist_ok=True)
    timing = config.timing
    nc = config.news
    seen_ids: set[int] = set()

    print(f"=== {config.name} Orchestrator ===")
    print(f"DJ: {config.dj.name}")
    print(f"Music block: {timing.music_block_minutes[0]}-{timing.music_block_minutes[1]} min")
    print(f"News: {nc.stories_per_break} stories/break, "
          f"force every {nc.force_news_every} cycles, "
          f"{nc.news_chance:.0%} random chance, "
          f"scanning top {nc.fetch_depth}")
    print()

    print("[intro] Opening the show...")
    await generate_and_queue(
        config, "intro", "Opening the show for a new listening session", banter_dir
    )

    cycle = 0
    while True:
        wait_minutes = random.randint(*timing.music_block_minutes)
        print(f"\n[wait] Music playing for {wait_minutes} minutes...")
        await asyncio.sleep(wait_minutes * 60)

        cycle += 1

        is_news = False
        if nc.force_news_every > 0 and cycle % nc.force_news_every == 0:
            is_news = True
        elif random.random() < nc.news_chance:
            is_news = True

        if is_news:
            seg_type, context = await _fetch_news(config, seen_ids)
        else:
            seg_type, context = "music_segue", random.choice(SEGUE_CONTEXTS)

        print(f"[{seg_type}] Generating segment #{cycle}...")
        await generate_and_queue(config, seg_type, context, banter_dir)
