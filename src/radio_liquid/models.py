from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RadioSegment(BaseModel):
    segment_id: str = Field(description="Unique identifier for this segment")
    segment_type: Literal["intro", "music_segue", "track_intro", "news_break", "outro"] = Field(
        description="Type of radio segment"
    )
    music_context: str = Field(
        default="",
        description="Description of the music playing before/after this segment",
    )
    spoken_script: str = Field(
        description="Clean spoken text for the DJ — no stage directions, no markup"
    )
