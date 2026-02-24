"""PostgreSQL data model.

No audio is ever stored: utterances keep only the transcript and per-word
results needed for feedback, mastery and the parent view.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

MASCOTS = ("owly", "kiko", "gummo")
WORD_KINDS = (
    "correct",
    "substitution",
    "omission",
    "insertion",
    "repetition",
    "self_correction",
    "hesitation",
)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {dict[str, Any]: JSONB, list[str]: ARRAY(Text)}


class _Row:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Guardian(_Row, Base):
    __tablename__ = "guardians"
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(100), nullable=False)
    children: Mapped[list[Child]] = relationship(back_populates="guardian")


class PhonicsLevel(Base):
    __tablename__ = "phonics_levels"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # == ordinal
    ordinal: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")


class Gpc(Base):
    __tablename__ = "gpcs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # e.g. "sh:SH"
    level_id: Mapped[int] = mapped_column(ForeignKey("phonics_levels.id"), nullable=False)
    grapheme: Mapped[str] = mapped_column(String(8), nullable=False)
    phoneme: Mapped[str] = mapped_column(String(16), nullable=False)
    example_word: Mapped[str] = mapped_column(String(32), nullable=False)
    __table_args__ = (Index("ix_gpcs_level", "level_id"),)


class SightWord(Base):
    __tablename__ = "sight_words"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    level_id: Mapped[int] = mapped_column(ForeignKey("phonics_levels.id"), nullable=False)
    word: Mapped[str] = mapped_column(String(32), nullable=False)
    __table_args__ = (UniqueConstraint("level_id", "word"),)


class Child(_Row, Base):
    __tablename__ = "children"
    guardian_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("guardians.id", ondelete="CASCADE"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(40), nullable=False)
    current_level_id: Mapped[int] = mapped_column(
        ForeignKey("phonics_levels.id"), nullable=False, default=1
    )
    mascot: Mapped[str] = mapped_column(String(16), nullable=False, default="owly")
    interests: Mapped[list[str]] = mapped_column(nullable=False, default=list)
    guardian: Mapped[Guardian] = relationship(back_populates="children")
    __table_args__ = (
        CheckConstraint(f"mascot IN {MASCOTS!r}", name="ck_children_mascot"),
        CheckConstraint("cardinality(interests) <= 3", name="ck_children_interests_max3"),
        Index("ix_children_guardian", "guardian_id"),
    )


class Story(_Row, Base):
    __tablename__ = "stories"
    level_id: Mapped[int] = mapped_column(ForeignKey("phonics_levels.id"), nullable=False)
    child_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE")
    )  # NULL = shared seed story
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    pages: Mapped[dict[str, Any]] = mapped_column(
        nullable=False
    )  # {"pages": [[sentence, ...], ...]}
    target_gpc_ids: Mapped[list[str]] = mapped_column(nullable=False, default=list)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(16), nullable=False)
    eval_report: Mapped[dict[str, Any]] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    __table_args__ = (
        CheckConstraint("status IN ('passed', 'fallback')", name="ck_stories_status"),
        Index("ix_stories_child", "child_id"),
    )


class ReadingSession(_Row, Base):
    __tablename__ = "reading_sessions"
    child_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE"), nullable=False
    )
    story_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stories.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accuracy: Mapped[float | None] = mapped_column(Float)
    wcpm: Mapped[float | None] = mapped_column(Float)
    stars: Mapped[int | None] = mapped_column(Integer)
    __table_args__ = (
        CheckConstraint("stars BETWEEN 0 AND 3", name="ck_sessions_stars"),
        Index("ix_sessions_child_started", "child_id", "started_at"),
    )


class Utterance(_Row, Base):
    __tablename__ = "utterances"
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reading_sessions.id", ondelete="CASCADE"), nullable=False
    )
    page_idx: Mapped[int] = mapped_column(Integer, nullable=False)
    sentence_idx: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_text: Mapped[str] = mapped_column(Text, nullable=False)
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    asr_model: Mapped[str] = mapped_column(String(64), nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    words_correct: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_count: Mapped[int] = mapped_column(Integer, nullable=False)
    reading_s: Mapped[float | None] = mapped_column(Float)
    asr_ms: Mapped[float] = mapped_column(Float, nullable=False)
    scoring_ms: Mapped[float] = mapped_column(Float, nullable=False)
    __table_args__ = (Index("ix_utterances_session", "session_id"),)


class WordResultRow(_Row, Base):
    __tablename__ = "word_results"
    utterance_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("utterances.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_index: Mapped[int | None] = mapped_column(Integer)
    expected: Mapped[str | None] = mapped_column(String(64))
    heard: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    start_s: Mapped[float | None] = mapped_column(Float)
    end_s: Mapped[float | None] = mapped_column(Float)
    gap_s: Mapped[float | None] = mapped_column(Float)
    attempts: Mapped[list[str]] = mapped_column(nullable=False, default=list)
    gpc_ids: Mapped[list[str]] = mapped_column(nullable=False, default=list)
    __table_args__ = (
        CheckConstraint(f"kind IN {WORD_KINDS!r}", name="ck_word_results_kind"),
        Index("ix_word_results_utterance", "utterance_id"),
    )


class GpcMastery(Base):
    __tablename__ = "gpc_mastery"
    child_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE"), primary_key=True
    )
    gpc_id: Mapped[str] = mapped_column(ForeignKey("gpcs.id"), primary_key=True)
    p_known: Mapped[float] = mapped_column(Float, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class FeatureFlag(_Row, Base):
    __tablename__ = "feature_flags"
    child_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    __table_args__ = (UniqueConstraint("child_id", "key"),)


class AppEvent(_Row, Base):
    __tablename__ = "app_events"
    child_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    props: Mapped[dict[str, Any]] = mapped_column(nullable=False, default=dict)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (Index("ix_app_events_child_ts", "child_id", "ts"),)
