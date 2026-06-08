"""Web frontend for Pixel Brew FM — now playing, track history, DJ transcripts."""

from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path

import os

import httpx
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI()

ICECAST_ADMIN = "http://localhost:8888/admin/stats"
ICECAST_AUTH = ("admin", os.environ.get("ICECAST_ADMIN_PASSWORD", "hackme"))
TRANSCRIPT_LOG = Path("queue/logs/transcripts.jsonl")
TRACK_HISTORY: deque[dict] = deque(maxlen=50)
_last_track: str = ""


def _clean_title(raw: str) -> tuple[str, str]:
    """Parse 'Artist - title_120bpm_key_duration' into clean (artist, title)."""
    artist = "Just Right FM"
    title = raw
    if " - " in raw:
        artist, title = raw.split(" - ", 1)
    import re
    title = re.sub(r'\s*\d+bpm.*$', '', title, flags=re.IGNORECASE)
    title = title.replace("_", " ").replace("-", " ").strip()
    return artist, title


def _poll_icecast() -> dict | None:
    global _last_track
    try:
        r = httpx.get(ICECAST_ADMIN, auth=ICECAST_AUTH, timeout=3)
        tree = ET.fromstring(r.text)
        total_listeners = 0
        raw_title = ""
        for src in tree.iter("source"):
            t = src.findtext("title", "")
            if t:
                raw_title = t
            total_listeners += int(src.findtext("listeners", "0"))
        if not raw_title:
            return None
        artist, title = _clean_title(raw_title)
        info = {"title": title, "artist": artist, "listeners": total_listeners, "ts": time.time()}
        if title and title != _last_track:
            _last_track = title
            TRACK_HISTORY.appendleft(info)
        return info
    except Exception:
        return None


def _read_transcripts(n: int = 20) -> list[dict]:
    if not TRANSCRIPT_LOG.exists():
        return []
    lines = TRANSCRIPT_LOG.read_text().strip().splitlines()
    entries = []
    for line in reversed(lines[-n:]):
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


@app.get("/api/now-playing")
def now_playing():
    info = _poll_icecast()
    return info or {"title": "Unknown", "artist": "Just Right FM", "listeners": 0}


@app.get("/api/history")
def history():
    _poll_icecast()
    return list(TRACK_HISTORY)


@app.get("/api/transcripts")
def transcripts():
    return _read_transcripts(20)


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE_HTML


PAGE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pixel Brew FM</title>
<style>
  :root { --bg: #0a0a0f; --card: #12121a; --border: #1e1e2e; --text: #c8c8d8; --dim: #666680; --accent: #7c6fe0; --accent2: #e07c6f; }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { background: var(--bg); color: var(--text); font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace; font-size: 14px; line-height: 1.6; min-height: 100vh; }
  .container { max-width: 720px; margin: 0 auto; padding: 24px 16px; }
  h1 { font-size: 20px; color: #fff; font-weight: 600; }
  h1 span { color: var(--accent); }
  .tagline { color: var(--dim); font-size: 12px; margin-top: 2px; }
  .player-card { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 20px; margin: 20px 0; }
  .now-playing { display: flex; align-items: center; gap: 16px; margin-bottom: 16px; }
  .pulse { width: 10px; height: 10px; background: var(--accent2); border-radius: 50%; animation: pulse 2s ease-in-out infinite; }
  @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
  .now-label { font-size: 11px; color: var(--dim); text-transform: uppercase; letter-spacing: 1px; }
  .track-title { font-size: 16px; color: #fff; font-weight: 500; }
  .track-artist { font-size: 12px; color: var(--dim); }
  .listeners { font-size: 11px; color: var(--dim); margin-left: auto; }
  audio { width: 100%; margin-top: 8px; height: 36px; }
  .section { margin: 24px 0; }
  .section-header { font-size: 12px; color: var(--accent); text-transform: uppercase; letter-spacing: 1.5px; margin-bottom: 12px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }
  .entry { padding: 10px 0; border-bottom: 1px solid var(--border); }
  .entry:last-child { border-bottom: none; }
  .entry-time { font-size: 11px; color: var(--dim); }
  .entry-title { color: #ddd; }
  .entry-type { font-size: 10px; color: var(--accent); text-transform: uppercase; letter-spacing: 1px; margin-right: 8px; }
  .transcript-text { color: var(--text); font-style: italic; margin-top: 4px; }
  .footer { text-align: center; color: var(--dim); font-size: 11px; margin-top: 40px; padding-top: 16px; border-top: 1px solid var(--border); }
  .footer a { color: var(--accent); text-decoration: none; }
  .format-toggle { display: flex; gap: 8px; margin-top: 12px; }
  .format-btn { background: var(--border); color: var(--dim); border: none; padding: 4px 12px; border-radius: 4px; cursor: pointer; font-family: inherit; font-size: 11px; }
  .format-btn.active { background: var(--accent); color: #fff; }
</style>
</head>
<body>
<div class="container">
  <h1><span>Pixel Brew</span> FM</h1>
  <div class="tagline">Lo-fi beats. High-res focus.</div>

  <div class="player-card">
    <div class="now-playing">
      <div class="pulse"></div>
      <div>
        <div class="now-label">Now Playing</div>
        <div class="track-title" id="track-title">Loading...</div>
        <div class="track-artist" id="track-artist"></div>
      </div>
      <div class="listeners" id="listeners"></div>
    </div>
    <audio id="player" controls preload="none">
      <source id="audio-src" src="/pixelbrew.ogg" type="audio/ogg">
    </audio>
    <div class="format-toggle">
      <button class="format-btn active" onclick="setFormat('ogg')">OGG</button>
      <button class="format-btn" onclick="setFormat('mp3')">MP3</button>
    </div>
  </div>

  <div class="section">
    <div class="section-header">Track History</div>
    <div id="history">Loading...</div>
  </div>

  <div class="section">
    <div class="section-header">DJ Transcripts</div>
    <div id="transcripts">Loading...</div>
  </div>

  <div class="footer">
    A product of <a href="https://justright.fm">Just Right FM</a>
  </div>
</div>

<script>
function setFormat(fmt) {
  const player = document.getElementById('player');
  const src = document.getElementById('audio-src');
  const wasPlaying = !player.paused;
  player.pause();
  if (fmt === 'mp3') {
    src.src = '/pixelbrew';
    src.type = 'audio/mpeg';
  } else {
    src.src = '/pixelbrew.ogg';
    src.type = 'audio/ogg';
  }
  document.querySelectorAll('.format-btn').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');
  player.load();
  if (wasPlaying) player.play();
}

function timeAgo(ts) {
  const diff = Math.floor(Date.now() / 1000 - ts);
  if (diff < 60) return 'just now';
  if (diff < 3600) return Math.floor(diff / 60) + 'm ago';
  if (diff < 86400) return Math.floor(diff / 3600) + 'h ago';
  return Math.floor(diff / 86400) + 'd ago';
}

function cleanTitle(t) {
  return t.replace(/\\d+bpm.*$/i, '').replace(/[_-]/g, ' ').trim();
}

async function updateNowPlaying() {
  try {
    const r = await fetch('/api/now-playing');
    const d = await r.json();
    document.getElementById('track-title').textContent = cleanTitle(d.title || 'Unknown');
    document.getElementById('track-artist').textContent = d.artist || '';
    document.getElementById('listeners').textContent = d.listeners ? d.listeners + ' listening' : '';
  } catch(e) {}
}

async function updateHistory() {
  try {
    const r = await fetch('/api/history');
    const items = await r.json();
    const el = document.getElementById('history');
    if (!items.length) { el.innerHTML = '<div class="entry"><span class="entry-title" style="color:var(--dim)">No history yet</span></div>'; return; }
    el.innerHTML = items.slice(0, 20).map(t =>
      '<div class="entry"><span class="entry-time">' + timeAgo(t.ts) + '</span> <span class="entry-title">' + cleanTitle(t.title) + '</span></div>'
    ).join('');
  } catch(e) {}
}

async function updateTranscripts() {
  try {
    const r = await fetch('/api/transcripts');
    const items = await r.json();
    const el = document.getElementById('transcripts');
    if (!items.length) { el.innerHTML = '<div class="entry"><span class="transcript-text" style="color:var(--dim)">No transcripts yet</span></div>'; return; }
    el.innerHTML = items.map(t =>
      '<div class="entry"><span class="entry-type">' + t.type.replace('_', ' ') + '</span><span class="entry-time">' + timeAgo(t.ts) + '</span><div class="transcript-text">"' + t.script.replace(/</g, '&lt;') + '"</div></div>'
    ).join('');
  } catch(e) {}
}

updateNowPlaying();
updateHistory();
updateTranscripts();
setInterval(updateNowPlaying, 15000);
setInterval(updateHistory, 30000);
setInterval(updateTranscripts, 30000);
</script>
</body>
</html>"""
