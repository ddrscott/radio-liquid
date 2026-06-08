from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


def _resolve_env_vars(obj):
    """Replace ${VAR} patterns with environment variable values."""
    if isinstance(obj, str):
        return re.sub(
            r'\$\{(\w+)\}',
            lambda m: os.environ.get(m.group(1), m.group(0)),
            obj,
        )
    if isinstance(obj, dict):
        return {k: _resolve_env_vars(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_resolve_env_vars(v) for v in obj]
    return obj


class DJPersona(BaseModel):
    name: str = Field(description="On-air name of the DJ")
    style: str = Field(description="Personality description used in LLM system prompts")
    catchphrases: list[str] = Field(default_factory=list, description="Signature phrases the DJ uses")


class VLLMConfig(BaseModel):
    model: str = "Qwen/Qwen3-8B-AWQ"
    base_url: str = "http://localhost:8100/v1"
    api_key: str = "local-radio"
    gpu_memory_utilization: float = 0.40
    max_model_len: int = 4096


class TTSConfig(BaseModel):
    engine: Literal["dia", "kokoro", "orpheus"] = "dia"
    voice_map: dict[str, str] = Field(
        default_factory=dict,
        description="Mapping of DJ persona name to voice ID or reference audio path",
    )
    sample_rate: int = 44100
    output_format: Literal["wav", "mp3"] = "wav"


class MusicGenConfig(BaseModel):
    enabled: bool = Field(default=False, description="Enable AI music generation")
    engine: Literal["acestep"] = "acestep"
    base_url: str = "http://localhost:8001"
    model_variant: Literal["turbo", "xl-turbo"] = "turbo"
    default_duration: int = Field(default=120, description="Default track duration in seconds")
    default_bpm: int = Field(default=110, description="Default beats per minute")
    inference_steps: int = Field(default=8, description="Diffusion steps (fewer = faster, more = higher quality)")
    guidance_scale: float = Field(default=7.0, description="Prompt adherence strength")
    prompt_template: str = Field(
        default="",
        description="Base prompt template for music generation; the LLM can expand on this per-track",
    )


class MusicConfig(BaseModel):
    library_path: str = Field(description="Path to pre-existing music files (fallback/supplemental)")
    genres: list[str] = Field(default_factory=list)
    fallback_playlist: str = Field(
        default="fallback",
        description="Playlist name to loop when the pipeline falls behind",
    )
    generation: MusicGenConfig = Field(default_factory=MusicGenConfig)


class SegmentTiming(BaseModel):
    music_block_minutes: tuple[int, int] = Field(
        default=(15, 25),
        description="Min/max minutes of music between DJ segments",
    )
    dj_segment_max_seconds: int = Field(
        default=45,
        description="Max length of a DJ speech segment in seconds",
    )
    news_interval_minutes: int = Field(
        default=30,
        description="Approximate minutes between tech news breaks",
    )


class StreamConfig(BaseModel):
    format: Literal["icecast", "rtmp"] = "icecast"
    host: str = "localhost"
    port: int = 8000
    mount: str = "/stream"
    password: str = "hackme"
    bitrate: int = 192
    station_url: str = ""


class ThemeConfig(BaseModel):
    description: str = Field(default="", description="Short description of this theme's vibe")
    prompt_prefix: str = Field(default="8-bit chiptune", description="Prefix added to all music generation prompts to maintain style")


class QueueConfig(BaseModel):
    base_dir: str = Field(default="queue", description="Base directory for all queue files")
    music_dir: str = Field(default="queue/music", description="Directory for music tracks")
    banter_dir: str = Field(default="queue/banter", description="Directory for DJ banter segments")


class NewsConfig(BaseModel):
    source: Literal["hackernews"] = "hackernews"
    stories_per_break: int = Field(default=5, description="Headlines to fetch per news break")
    fetch_depth: int = Field(default=30, description="How deep into the top stories to scan for fresh ones")
    news_chance: float = Field(default=0.25, description="Probability of a random cycle being a news break (0.0-1.0)")
    force_news_every: int = Field(default=2, description="Force a news break every N cycles (0 to disable)")


class StationConfig(BaseModel):
    name: str = Field(description="Station display name")
    tagline: str = Field(default="", description="Short station slogan")
    description: str = Field(default="", description="Longer description of the station concept")
    genre: str = Field(description="Primary genre or vibe")
    tone: str = Field(
        default="",
        description="Overall tone guidance for all generated content",
    )
    dj: DJPersona
    news: NewsConfig = Field(default_factory=NewsConfig)
    news_topics: list[str] = Field(
        default_factory=list,
        description="Topics for news break segments (e.g. 'technology', 'gaming')",
    )
    vllm: VLLMConfig = Field(default_factory=VLLMConfig)
    tts: TTSConfig = Field(default_factory=TTSConfig)
    music: MusicConfig
    themes: dict[str, ThemeConfig] = Field(default_factory=dict, description="Available music themes")
    active_theme: str = Field(default="", description="Currently active theme (subdirectory of music_dir)")
    timing: SegmentTiming = Field(default_factory=SegmentTiming)
    stream: StreamConfig = Field(default_factory=StreamConfig)
    queue: QueueConfig = Field(default_factory=QueueConfig)

    def music_path(self) -> str:
        if self.active_theme:
            return f"{self.queue.music_dir}/{self.active_theme}"
        return self.queue.music_dir


def load_station(path: str | Path, theme: str | None = None) -> StationConfig:
    path = Path(path)
    with path.open() as f:
        raw = _resolve_env_vars(yaml.safe_load(f))
    if theme:
        raw["active_theme"] = theme
    return StationConfig(**raw)
