from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

from .config import StationConfig

_pipeline: KPipeline | None = None


def get_pipeline() -> KPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    return _pipeline


def _normalize(audio: np.ndarray, target_db: float = -3.0) -> np.ndarray:
    peak = np.max(np.abs(audio))
    if peak < 1e-6:
        return audio
    target_peak = 10 ** (target_db / 20)
    return audio * (target_peak / peak)


def synthesize(text: str, output_path: Path, voice: str = "af_heart", speed: float = 1.0) -> Path:
    pipe = get_pipeline()
    chunks: list[np.ndarray] = []
    for _gs, _ps, audio in pipe(text, voice=voice, speed=speed):
        chunks.append(audio)
    combined = _normalize(np.concatenate(chunks))
    sf.write(str(output_path), combined, 24000)
    return output_path


def synthesize_segment(
    text: str,
    segment_id: str,
    output_dir: Path,
    config: StationConfig,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{segment_id}.wav"
    voice = config.tts.voice_map.get(config.dj.name, "af_heart")
    return synthesize(text, output_path, voice=voice)
