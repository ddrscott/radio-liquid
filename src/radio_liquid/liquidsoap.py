"""Generate a Liquidsoap .liq script from station config."""

from __future__ import annotations

from pathlib import Path

from .config import StationConfig


def generate_liq_script(
    config: StationConfig,
    project_root: Path,
    local_only: bool = False,
) -> str:
    music_dir = (project_root / config.music_path()).resolve()
    s = config.stream

    output_block = _local_output() if local_only else _icecast_output(config)

    return f'''
# {config.name} — "{config.tagline}"
# Auto-generated Liquidsoap script

settings.server.telnet.set(true)
settings.server.telnet.port.set(1234)

# ─── Music source ───
music = playlist(
  mode="randomize",
  reload_mode="watch",
  "{music_dir}"
)

# ─── DJ Banter source ───
banter = request.queue(id="banter")
banter = audio_to_stereo(banter)

# ─── Boost banter and duck music ───
banter = amplify(1.5, banter)
radio = smooth_add(
  normal=music,
  special=banter,
  p=0.2,
)

# ─── Fallback safety ───
emergency = sine(duration=1.0, 440.0)
radio = fallback(track_sensitive=false, [radio, music, emergency])

# ─── Stream metadata ───
def fix_meta(m) =
  fn = m["filename"]
  title = if fn != "" then
    t = string.replace(pattern=".*/", fun (_) -> "", fn)
    t = string.replace(pattern="\\.[^.]+$", fun (_) -> "", t)
    t = string.replace(pattern="[-_]", fun (_) -> " ", t)
    t
  else
    "{config.name}"
  end
  theme = "{config.active_theme}"
  [
    ("title", title),
    ("artist", "Just Right FM"),
    ("album", if theme != "" then "Theme: #{{theme}}" else "{config.name}" end),
    ("comment", "{config.tagline}"),
    ("genre", "{config.genre}"),
  ]
end
radio = metadata.map(fix_meta, radio)

{output_block}
'''


def _icecast_output(config: StationConfig) -> str:
    s = config.stream
    ogg_mount = s.mount.rstrip("/") + ".ogg"
    return f'''# ─── Output to Icecast (MP3 — browser/general) ───
output.icecast(
  %mp3(bitrate={s.bitrate}),
  host="{s.host}",
  port={s.port},
  password="{s.password}",
  mount="{s.mount}",
  name="{config.name}",
  description="{config.tagline}",
  genre="{config.genre}",
  url="{s.station_url}",
  radio
)

# ─── Output to Icecast (OGG — VLC with metadata) ───
output.icecast(
  %ogg(%vorbis(quality=0.5)),
  host="{s.host}",
  port={s.port},
  password="{s.password}",
  mount="{ogg_mount}",
  name="{config.name}",
  description="{config.tagline}",
  genre="{config.genre}",
  url="{s.station_url}",
  radio
)'''


def _local_output() -> str:
    return '''# ─── Local output for testing (no Icecast needed) ───
output.file(
  %mp3(bitrate=192),
  "/tmp/pixelbrew_live.mp3",
  radio,
  fallible=true,
  reopen_on_metadata=false
)'''


def write_liq_script(
    config: StationConfig,
    project_root: Path,
    local_only: bool = False,
) -> Path:
    script = generate_liq_script(config, project_root, local_only=local_only)
    out = project_root / "station.liq"
    out.write_text(script)
    return out
