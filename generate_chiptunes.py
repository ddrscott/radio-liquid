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
        "duration": 120,
        "keyscale": "C major",
    },
    {
        "caption": "Upbeat Game Boy-style chiptune with bouncy pulse wave melodies and chip-hop drum patterns. Energetic but not aggressive, like a friendly overworld theme. Catchy melodic hooks with 8-bit charm. Great for productive coding sessions.",
        "lyrics": "[Instrumental]",
        "bpm": 120,
        "duration": 120,
        "keyscale": "G major",
    },
    {
        "caption": "Dreamy chiptune ambient. Slow evolving pad-like square waves with gentle noise channel textures. Sparse melodic notes over a minimal beat. Ethereal and spacious, like floating through a pixel art galaxy. Deep focus music.",
        "lyrics": "[Instrumental]",
        "bpm": 70,
        "duration": 120,
        "keyscale": "D minor",
    },
    {
        "caption": "Retro arcade jazz fusion chiptune. Smooth triangle wave bass walking lines with syncopated chip drums and playful square wave melodies that swing. Like if a jazz trio played through a NES sound chip. Sophisticated but fun.",
        "lyrics": "[Instrumental]",
        "bpm": 105,
        "duration": 120,
        "keyscale": "F major",
    },
    {
        "caption": "Chill chiptune bossa nova. Gentle nylon-like triangle wave guitar patterns with soft 8-bit percussion. Warm, sunny, relaxing. Brazilian coffeehouse meets pixel art. Smooth and unobtrusive background music for studying.",
        "lyrics": "[Instrumental]",
        "bpm": 95,
        "duration": 120,
        "keyscale": "A major",
    },
    {
        "caption": "Dark atmospheric chiptune. Minor key square wave drones with glitchy noise textures and a slow, heavy beat. Mysterious and brooding like a dungeon crawl soundtrack. Deep bass pulses with haunting melodic fragments.",
        "lyrics": "[Instrumental]",
        "bpm": 80,
        "duration": 120,
        "keyscale": "E minor",
    },
    {
        "caption": "Uplifting chiptune synthwave. Bright arpeggiated square waves over a driving 4-on-the-floor beat with retro drum machine sounds. Nostalgic 80s synth vibes filtered through 8-bit hardware. Motivational and forward-moving.",
        "lyrics": "[Instrumental]",
        "bpm": 128,
        "duration": 120,
        "keyscale": "Bb major",
    },
    {
        "caption": "Gentle chiptune piano study music. Soft melodic lines that sound like a music box crossed with a NES, over minimal percussion. Simple, beautiful, repetitive in a meditative way. Like Satie composed for the Game Boy.",
        "lyrics": "[Instrumental]",
        "bpm": 75,
        "duration": 120,
        "keyscale": "Eb major",
    },
]

TRACK_NAMES = [
    "mellow_lofi_study",
    "bouncy_gameboy",
    "dreamy_ambient",
    "arcade_jazz",
    "chip_bossa",
    "dark_dungeon",
    "uplifting_synthwave",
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
