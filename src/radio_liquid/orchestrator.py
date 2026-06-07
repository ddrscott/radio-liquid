"""Continuous orchestrator — generates DJ banter and queues it into Liquidsoap."""

from __future__ import annotations

import asyncio
import json
import random
import re
import socket
import time
import uuid
from pathlib import Path

from .config import StationConfig, load_station
from .models import RadioSegment
from .news import fetch_top_stories, format_headlines
from .script_factory import create_client, generate_segment
from .tts import synthesize_segment

SEGUE_CONTEXTS = [
    "Transitioning between tracks",
    "Coming back from something mellow, heading into a different vibe",
    "Between two tracks — make a sardonic observation about the music or life in general",
    "Just finished a track, moving on to the next one",
]

TRACK_INTROS = [
    "And now for something completely different.",
    "Hold your ears, they're about to dance away.",
    "Brain activation in 3, 2, 1.",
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
    station = config.name
    fallbacks = {
        "intro": f"You're listening to {station}. Glad you're here.",
        "music_segue": "Anyway. More music.",
        "track_intro": random.choice(TRACK_INTROS),
        "news_break": "That's the news. Mostly bad. Back to the good stuff.",
        "outro": f"That's {station}. Thanks for listening. Here's something better than the headlines.",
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


LOG_DIR = Path("queue/logs")


def _log_transcript(segment: RadioSegment, base_dir: Path) -> None:
    log_dir = base_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": time.time(),
        "id": segment.segment_id,
        "type": segment.segment_type,
        "script": segment.spoken_script,
    }
    with open(log_dir / "transcripts.jsonl", "a") as f:
        f.write(json.dumps(entry) + "\n")


async def generate_and_queue(
    config: StationConfig,
    seg_type: str,
    context: str,
    banter_dir: Path,
    mood_pool: str = "short",
) -> Path | None:
    """Generate a single DJ segment and queue it."""
    client = create_client(config)

    try:
        segment = await generate_segment(client, config, seg_type, context, mood_pool=mood_pool)
        print(f"  [script] {segment.spoken_script}")
    except Exception as e:
        print(f"  [fallback] LLM failed ({e})")
        segment = RadioSegment(
            segment_id=uuid.uuid4().hex[:8],
            segment_type=seg_type,
            music_context=context,
            spoken_script=_fallback_script(seg_type, config),
        )

    _log_transcript(segment, banter_dir.parent)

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


async def _get_next_track_name(config: StationConfig, telnet_port: int = 1234) -> str | None:
    """Ask Liquidsoap what track is queued next."""
    playlist_id = config.active_theme or "music"
    try:
        with socket.create_connection(("localhost", telnet_port), timeout=5) as sock:
            sock.sendall(f"{playlist_id}.next\n".encode())
            resp = sock.recv(4096).decode().strip()
            if resp and "END" in resp:
                resp = resp.replace("END", "").strip()
            if resp and "ERROR" not in resp:
                name = resp.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                name = re.sub(r'_\d+bpm.*$', '', name)
                return name.replace("_", " ").replace("-", " ")
    except (ConnectionRefusedError, OSError):
        pass
    return None


SHORT_INTERVAL = 10
LONG_INTERVAL = 60


async def run(station_path: str, theme: str | None = None):
    """Main orchestrator loop — runs forever."""
    config = load_station(station_path, theme=theme)
    banter_dir = Path(config.queue.banter_dir)
    banter_dir.mkdir(parents=True, exist_ok=True)
    nc = config.news
    seen_ids: set[int] = set()

    print(f"=== {config.name} Orchestrator ===")
    print(f"DJ: {config.dj.name}")
    print(f"Schedule: short break every {SHORT_INTERVAL}min, long-form every {LONG_INTERVAL}min")
    print(f"News: {nc.stories_per_break} stories/break, scanning top {nc.fetch_depth}")
    print()

    print("[intro] Opening the show...")
    await generate_and_queue(
        config, "intro", "Opening the show for a new listening session", banter_dir
    )

    cycle = 0
    minutes_since_long = 0
    while True:
        wait = SHORT_INTERVAL
        print(f"\n[wait] Music playing for {wait} minutes...")
        await asyncio.sleep(wait * 60)

        cycle += 1
        minutes_since_long += wait
        is_long = minutes_since_long >= LONG_INTERVAL

        if is_long:
            minutes_since_long = 0
            seg_type, context = await _fetch_news(config, seen_ids)
            mood_pool = "long"
            print(f"[{seg_type}] Long-form segment #{cycle}...")
        elif random.random() < 0.4:
            track_name = await _get_next_track_name(config)
            if track_name:
                opener = random.choice(TRACK_INTROS)
                context = f'Use this opener: "{opener}" then introduce the track called "{track_name}".'
            else:
                context = f'Use this opener: "{random.choice(TRACK_INTROS)}" then introduce the next track.'
            seg_type = "track_intro"
            mood_pool = "short"
            print(f"[track_intro] Introducing next track #{cycle}...")
        elif random.random() < nc.news_chance:
            seg_type, context = await _fetch_news(config, seen_ids)
            mood_pool = "short"
            print(f"[{seg_type}] Short news #{cycle}...")
        else:
            seg_type, context = "music_segue", random.choice(SEGUE_CONTEXTS)
            mood_pool = "short"
            print(f"[music_segue] Short break #{cycle}...")

        await generate_and_queue(config, seg_type, context, banter_dir, mood_pool)
