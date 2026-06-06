"""Fetch real tech news headlines from Hacker News, skipping already-covered stories."""

from __future__ import annotations

import asyncio
from urllib.request import urlopen, Request
import json


HN_TOP = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM = "https://hacker-news.firebaseio.com/v0/item/{}.json"


def _fetch_json(url: str, timeout: int = 5) -> dict | list:
    req = Request(url, headers={"User-Agent": "PixelBrewFM/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


async def fetch_top_stories(
    count: int = 5,
    fetch_depth: int = 30,
    seen_ids: set[int] | None = None,
) -> list[dict]:
    loop = asyncio.get_event_loop()
    try:
        ids = await loop.run_in_executor(None, _fetch_json, HN_TOP)
    except Exception:
        return []

    if seen_ids is None:
        seen_ids = set()

    stories = []
    for story_id in ids[:fetch_depth]:
        if story_id in seen_ids:
            continue
        if len(stories) >= count:
            break
        try:
            item = await loop.run_in_executor(
                None, _fetch_json, HN_ITEM.format(story_id)
            )
            if item and item.get("title"):
                stories.append({
                    "id": story_id,
                    "title": item["title"],
                    "score": item.get("score", 0),
                    "url": item.get("url", ""),
                    "comments": item.get("descendants", 0),
                })
        except Exception:
            continue

    return stories


def format_headlines(stories: list[dict]) -> str:
    if not stories:
        return "No live headlines available right now."
    lines = []
    for i, s in enumerate(stories, 1):
        lines.append(f"{i}. {s['title']} ({s['score']} points, {s['comments']} comments)")
    return "\n".join(lines)
