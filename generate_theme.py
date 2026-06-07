#!/usr/bin/env python3
"""Generate music tracks for a theme from a YAML definition.

Usage:
    python generate_theme.py themes/dungeon.yaml
    python generate_theme.py themes/synthwave.yaml --ace-step-venv ace-step/.venv
"""

import argparse
import os
import subprocess
import sys
import time

import yaml


def main():
    parser = argparse.ArgumentParser(description="Generate 8-bit chiptune tracks for a theme")
    parser.add_argument("theme_file", help="Path to theme YAML definition")
    parser.add_argument("--output", default="queue/music", help="Base music output directory")
    parser.add_argument("--ace-step-root", default="ace-step", help="Path to ACE-Step repo")
    args = parser.parse_args()

    with open(args.theme_file) as f:
        theme = yaml.safe_load(f)

    theme_name = theme["name"]
    tracks = theme["tracks"]
    style_prefix = theme.get("style_prefix", "8-bit chiptune")
    output_dir = os.path.join(args.output, theme_name)
    os.makedirs(output_dir, exist_ok=True)

    total_duration = sum(t["duration"] for t in tracks)
    print(f"Theme: {theme_name}")
    print(f"Style: {style_prefix}")
    print(f"Tracks: {len(tracks)}, {total_duration // 60}m {total_duration % 60}s total")
    print(f"Output: {output_dir}")
    print()

    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    sys.path.insert(0, args.ace_step_root)

    from acestep.handler import AceStepHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music

    print("Loading ACE-Step model...")
    t0 = time.time()
    dit = AceStepHandler()
    status, success = dit.initialize_service(
        project_root=args.ace_step_root,
        config_path="acestep-v15-turbo",
        device="auto",
        offload_to_cpu=False,
    )
    if not success:
        print(f"Model init failed: {status}")
        sys.exit(1)
    print(f"Model loaded in {time.time() - t0:.1f}s\n")

    for i, track in enumerate(tracks):
        caption = f"{style_prefix}, {track['caption']}"
        print(f"[{i+1}/{len(tracks)}] {track['name']} ({track['duration']}s, {track['bpm']} BPM)")

        t1 = time.time()
        params = GenerationParams(
            caption=caption,
            lyrics="[Instrumental]",
            instrumental=True,
            bpm=track["bpm"],
            duration=track["duration"],
            keyscale=track.get("keyscale", "C minor"),
            timesignature=track.get("timesignature", "4"),
            thinking=False,
        )
        config = GenerationConfig(batch_size=1, audio_format="wav")
        before = set(os.listdir(output_dir))
        generate_music(dit, None, params, config, save_dir=output_dir)
        after = set(os.listdir(output_dir))
        new_files = after - before
        if new_files:
            old_name = new_files.pop()
            bpm = track["bpm"]
            key = track.get("keyscale", "").replace(" ", "-")
            dur = track["duration"]
            base_name = f"{track['name']}_{bpm}bpm_{key}_{dur}s"
            wav_path = os.path.join(output_dir, old_name)
            mp3_path = os.path.join(output_dir, f"{base_name}.mp3")
            title = base_name.replace("_", " ").replace("-", " ")
            subprocess.run([
                "ffmpeg", "-y", "-i", wav_path, "-b:a", "192k",
                "-metadata", f"title={title}",
                "-metadata", "artist=Just Right FM",
                "-metadata", f"album=Pixel Brew FM — {theme_name}",
                "-metadata", "genre=chiptune / lo-fi 8-bit / retro ambient",
                mp3_path,
            ], capture_output=True)
            os.remove(wav_path)
            print(f"  Saved: {base_name}.mp3")
        print(f"  Done in {time.time() - t1:.1f}s")

    print(f"\nAll {len(tracks)} tracks generated in {time.time() - t0:.0f}s")
    print(f"Play with: python start_station.py --theme {theme_name}")


if __name__ == "__main__":
    main()
