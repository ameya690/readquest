"""Request/response models (the OpenAPI contract the Flutter client is written against)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Mascot = Literal["owly", "kiko", "gummo"]
WordKind = Literal[
    "correct",
    "substitution",
    "omission",
    "insertion",
    "repetition",
    "self_correction",
    "hesitation",
]


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# -- auth ---------------------------------------------------------------------


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


# -- children -----------------------------------------------------------------


class ChildCreate(BaseModel):
    display_name: str = Field(
        min_length=1, max_length=40, description="First name or nickname only"
    )
    interests: list[str] = Field(default_factory=list, max_length=3)
    mascot: Mascot = "owly"

    @field_validator("interests")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        return [i.strip().lower()[:24] for i in v if i.strip()]


class ChildUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=40)
    interests: list[str] | None = Field(default=None, max_length=3)
    mascot: Mascot | None = None


class ChildOut(_Out):
    id: uuid.UUID
    display_name: str
    current_level: int
    mascot: Mascot
    interests: list[str]
    progress_map_enabled: bool


# -- curriculum ---------------------------------------------------------------


class GpcOut(BaseModel):
    id: str
    grapheme: str
    phoneme: str
    example_word: str


class LevelOut(BaseModel):
    ordinal: int
    name: str
    description: str
    gpcs: list[GpcOut]
    sight_words: list[str]


# -- stories ------------------------------------------------------------------


class StoryOut(_Out):
    id: uuid.UUID
    title: str
    level: int
    pages: list[list[str]]
    target_gpc_ids: list[str]
    provider: str
    prompt_version: str
    status: Literal["passed", "fallback"]
    eval_report: dict[str, Any]


# -- sessions -----------------------------------------------------------------


class SessionCreate(BaseModel):
    child_id: uuid.UUID
    story_id: uuid.UUID


class SessionOut(_Out):
    id: uuid.UUID
    child_id: uuid.UUID
    story_id: uuid.UUID
    started_at: datetime
    ended_at: datetime | None
    accuracy: float | None
    wcpm: float | None
    stars: int | None


class WordResultOut(BaseModel):
    position: int
    kind: WordKind
    expected: str | None
    expected_index: int | None
    heard: str | None
    start_s: float | None
    end_s: float | None
    gap_s: float | None
    attempts: list[str]


class UtteranceOut(BaseModel):
    id: uuid.UUID
    page_idx: int
    sentence_idx: int
    transcript: str
    accuracy: float
    words_correct: int
    expected_count: int
    wcpm: float | None
    asr_ms: float
    scoring_ms: float
    words: list[WordResultOut]


class SessionComplete(BaseModel):
    stars: int
    accuracy: float
    wcpm: float | None
    leveled_up: bool
    new_level: int


# -- progress / mastery -------------------------------------------------------


class GpcMasteryOut(BaseModel):
    gpc_id: str
    grapheme: str
    level: int
    p_known: float
    attempts: int
    mastered: bool


class MapStoryOut(BaseModel):
    story_id: uuid.UUID
    title: str
    best_stars: int


class MapNodeOut(BaseModel):
    level: int
    name: str
    state: Literal["completed", "current", "locked"]
    stories: list[MapStoryOut]
    mastery: float = Field(description="Share of this level's GPCs mastered (0..1)")


class ProgressMapOut(BaseModel):
    child_id: uuid.UUID
    current_level: int
    total_stars: int
    streak_days: int
    nodes: list[MapNodeOut]


# -- events -------------------------------------------------------------------


class EventIn(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_.]*$")
    child_id: uuid.UUID | None = None
    props: dict[str, Any] = Field(default_factory=dict)
    ts: datetime


class EventBatch(BaseModel):
    events: list[EventIn] = Field(min_length=1, max_length=200)
