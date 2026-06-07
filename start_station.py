#!/usr/bin/env python3
"""Start Pixel Brew FM — launches all station services."""

import argparse
import asyncio
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from src.radio_liquid.config import load_station
from src.radio_liquid.liquidsoap import write_liq_script

PROJECT_ROOT = Path(__file__).parent
PROCESSES: list[subprocess.Popen] = []


def cleanup(*_):
    print("\n[shutdown] Stopping all services...")
    for p in reversed(PROCESSES):
        try:
            p.terminate()
            p.wait(timeout=5)
        except Exception:
            p.kill()
    print("[shutdown] Done.")
    sys.exit(0)


def wait_for_port(host: str, port: int, timeout: int = 120) -> bool:
    import socket
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection((host, port), timeout=2):
                return True
        except OSError:
            time.sleep(1)
    return False


def start_icecast(config) -> subprocess.Popen | None:
    import socket
    try:
        with socket.create_connection(("localhost", config.stream.port), timeout=1):
            print(f"[icecast] Already running on port {config.stream.port}")
            return None
    except OSError:
        pass

    if not shutil.which("icecast2"):
        print("[icecast] Not installed — run: sudo apt install icecast2")
        return None

    print(f"[icecast] Starting on port {config.stream.port}...")
    p = subprocess.Popen(
        ["icecast2", "-c", str(PROJECT_ROOT / "icecast" / "icecast.xml"), "-b"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if wait_for_port("localhost", config.stream.port, timeout=10):
        print(f"[icecast] Ready on port {config.stream.port}")
    else:
        print("[icecast] Warning: may not be ready yet")
    return p


def start_vllm(config) -> subprocess.Popen | None:
    import socket
    parsed = urlparse(config.vllm.base_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 8100

    try:
        with socket.create_connection((host, port), timeout=1):
            print(f"[vllm] Already running on {host}:{port}")
            return None
    except OSError:
        pass

    print(f"[vllm] Starting {config.vllm.model} on port {port}...")
    p = subprocess.Popen(
        [
            "uv", "run", "vllm", "serve", config.vllm.model,
            "--port", str(port),
            "--host", "0.0.0.0",
            "--gpu-memory-utilization", str(config.vllm.gpu_memory_utilization),
            "--max-model-len", str(config.vllm.max_model_len),
            "--tool-call-parser", "hermes",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(PROJECT_ROOT),
    )
    print(f"[vllm] Waiting for model to load (this takes ~90s)...")
    if wait_for_port(host, port, timeout=180):
        print(f"[vllm] Ready on {host}:{port}")
    else:
        print("[vllm] Warning: may not be ready yet")
    return p


def start_liquidsoap(liq_path: Path) -> subprocess.Popen | None:
    if not shutil.which("liquidsoap"):
        print("[liquidsoap] Not installed — run: sudo apt install liquidsoap")
        return None

    print(f"[liquidsoap] Starting with {liq_path.name}...")
    p = subprocess.Popen(
        ["liquidsoap", str(liq_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    time.sleep(3)
    if p.poll() is not None:
        out = p.stdout.read().decode() if p.stdout else ""
        print(f"[liquidsoap] Failed to start:\n{out[:500]}")
        return None
    print("[liquidsoap] Running")
    return p


def main():
    parser = argparse.ArgumentParser(description="Start the radio station")
    parser.add_argument("station", nargs="?", default="stations/8bit_coffeehouse.yaml",
                        help="Path to station config YAML")
    parser.add_argument("--theme", type=str, default=None,
                        help="Music theme to play (subdirectory of queue/music/)")
    parser.add_argument("--local", action="store_true",
                        help="Output to local file instead of Icecast (no icecast needed)")
    parser.add_argument("--no-vllm", action="store_true",
                        help="Skip starting vLLM (use if already running)")
    args = parser.parse_args()

    config = load_station(args.station, theme=args.theme)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    print(f"╔══════════════════════════════════════╗")
    print(f"║  {config.name:^34s}  ║")
    print(f"║  {config.tagline:^34s}  ║")
    if config.active_theme:
        theme_label = f"Theme: {config.active_theme}"
        print(f"║  {theme_label:^34s}  ║")
    print(f"╚══════════════════════════════════════╝")
    print()

    # Ensure queue dirs exist
    Path(config.queue.music_dir).mkdir(parents=True, exist_ok=True)
    Path(config.queue.banter_dir).mkdir(parents=True, exist_ok=True)

    # 1. Start vLLM
    if not args.no_vllm:
        p = start_vllm(config)
        if p:
            PROCESSES.append(p)

    # 2. Start Icecast (skip in local mode)
    if not args.local:
        p = start_icecast(config)
        if p:
            PROCESSES.append(p)

    # 3. Generate Liquidsoap script and start it
    liq_path = write_liq_script(config, PROJECT_ROOT, local_only=args.local)
    print(f"[liquidsoap] Generated {liq_path}")
    p = start_liquidsoap(liq_path)
    if p:
        PROCESSES.append(p)

    # 4. Run the orchestrator
    print()
    print("=== All services started — beginning broadcast ===")
    if args.local:
        print("Output: /tmp/pixelbrew_live.mp3 (local file mode)")
    else:
        print(f"Listen: http://localhost:{config.stream.port}{config.stream.mount}")
    print()

    from src.radio_liquid.orchestrator import run
    try:
        asyncio.run(run(args.station, theme=args.theme))
    except KeyboardInterrupt:
        cleanup()


if __name__ == "__main__":
    main()
