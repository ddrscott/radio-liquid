"""Generate a variety of chiptune tracks for Pixel Brew FM deep study sessions."""

import json
import os
import sys
import time

os.environ["TOKENIZERS_PARALLELISM"] = "false"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "ace-step"))

from loguru import logger
from acestep.handler import AceStepHandler
from acestep.inference import GenerationParams, GenerationConfig, generate_music

PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "ace-step")
SAVE_DIR = os.path.join(os.path.dirname(__file__), "queue", "music")

TRACKS = [
    {
        "caption": "Mellow 8-bit chiptune lo-fi study beat. Gentle square wave arpeggios over a slow, steady beat with soft triangle wave bass. Warm and cozy, like a retro game save room. Ideal for focused deep work. NES-inspired ambient with subtle reverb.",
        "lyrics": "[Instrumental]",
        "bpm": 85,
        "duration": 150,
        "keyscale": "C major",
    },
    {
        "caption": "Upbeat Game Boy-style chiptune with bouncy pulse wave melodies and chip-hop drum patterns. Energetic but not aggressive, like a friendly overworld theme. Catchy melodic hooks with 8-bit charm. Great for productive coding sessions.",
        "lyrics": "[Instrumental]",
        "bpm": 120,
        "duration": 90,
        "keyscale": "G major",
    },
    {
        "caption": "Dreamy chiptune ambient. Slow evolving pad-like square waves with gentle noise channel textures. Sparse melodic notes over a minimal beat. Ethereal and spacious, like floating through a pixel art galaxy. Deep focus music.",
        "lyrics": "[Instrumental]",
        "bpm": 70,
        "duration": 180,
        "keyscale": "D minor",
    },
    {
        "caption": "Romantic chiptune ballad. Tender, heartfelt square wave melodies with gentle arpeggiated accompaniment. Warm and intimate like a love theme from a 16-bit RPG. Soft triangle wave bass with delicate chip percussion. Bittersweet and beautiful.",
        "lyrics": "[Instrumental]",
        "bpm": 78,
        "duration": 135,
        "keyscale": "Ab major",
    },
    {
        "caption": "Melancholic 8-bit chiptune. Sorrowful minor key square wave melody with slow, aching phrases. Sparse arrangement with lonely echoing notes over a minimal heartbeat bass. Like the sad ending screen of a beloved retro game. Deeply emotional pixel music.",
        "lyrics": "[Instrumental]",
        "bpm": 68,
        "duration": 160,
        "keyscale": "F minor",
    },
    {
        "caption": "Epic 8-bit action chiptune. Intense driving pulse wave melodies with rapid arpeggios and pounding chip drums. Boss battle energy with heroic melodic hooks. Fast, urgent, and powerful like charging into a final stage. Adrenaline-pumping retro game soundtrack.",
        "lyrics": "[Instrumental]",
        "bpm": 155,
        "duration": 100,
        "keyscale": "E minor",
    },
    {
        "caption": "Chiptune chase scene. Relentless rapid-fire square wave runs with aggressive noise channel percussion. Tension-building minor key sequences that escalate and resolve. Like an 8-bit pursuit through neon-lit pixel streets. High stakes action music.",
        "lyrics": "[Instrumental]",
        "bpm": 140,
        "duration": 80,
        "keyscale": "B minor",
    },
    {
        "caption": "Gentle chiptune piano study music. Soft melodic lines that sound like a music box crossed with a NES, over minimal percussion. Simple, beautiful, repetitive in a meditative way. Like Satie composed for the Game Boy.",
        "lyrics": "[Instrumental]",
        "bpm": 75,
        "duration": 140,
        "keyscale": "Eb major",
    },
]

TRACK_NAMES = [
    "mellow_lofi_study",
    "bouncy_gameboy",
    "dreamy_ambient",
    "romantic_ballad",
    "melancholic_heartbreak",
    "epic_action",
    "chase_scene",
    "gentle_music_box",
]


def main():
    os.makedirs(SAVE_DIR, exist_ok=True)

    logger.info("Initializing ACE-Step DiT handler (turbo)...")
    t0 = time.time()
    dit = AceStepHandler()
    status_msg, success = dit.initialize_service(
        project_root=PROJECT_ROOT,
        config_path="acestep-v15-turbo",
        device="auto",
        offload_to_cpu=False,
    )
    if not success:
        logger.error(f"Init failed: {status_msg}")
        sys.exit(1)
    logger.info(f"Model loaded in {time.time() - t0:.1f}s — {status_msg}")

    for i, (track, name) in enumerate(zip(TRACKS, TRACK_NAMES)):
        logger.info(f"[{i+1}/{len(TRACKS)}] Generating: {name}")
        logger.info(f"  Style: {track['caption'][:80]}...")

        t1 = time.time()
        params = GenerationParams(
            caption=track["caption"],
            lyrics=track["lyrics"],
            instrumental=True,
            bpm=track["bpm"],
            duration=track["duration"],
            keyscale=track["keyscale"],
            timesignature="4",
            thinking=False,
        )
        config = GenerationConfig(
            batch_size=1,
            audio_format="wav",
        )

        result = generate_music(dit, None, params, config, save_dir=SAVE_DIR)

        elapsed = time.time() - t1
        logger.info(f"  Done in {elapsed:.1f}s")

        if result:
            logger.info(f"  Result type: {type(result)}")
            if isinstance(result, (list, tuple)):
                for p in result:
                    logger.info(f"  Saved: {p}")
            elif hasattr(result, "audio_paths"):
                for p in result.audio_paths:
                    logger.info(f"  Saved: {p}")
            else:
                logger.info(f"  Output: {str(result)[:200]}")

    logger.info(f"\nAll tracks generated in {SAVE_DIR}")


if __name__ == "__main__":
    main()
