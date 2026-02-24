"""Domain services that touch the database: mastery, progress map, experiment flags."""

from __future__ import annotations

import hashlib
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from readquest.api.schemas import (
    ChildOut,
    GpcMasteryOut,
    MapNodeOut,
    MapStoryOut,
    ProgressMapOut,
)
from readquest.config import get_settings
from readquest.db.models import (
    Child,
    FeatureFlag,
    GpcMastery,
    ReadingSession,
    Story,
    Utterance,
    WordResultRow,
)
from readquest.mastery.bkt import GpcState, level_mastered, weakest
from readquest.phonics.curriculum import load_curriculum
from readquest.scoring.miscues import ERROR_KINDS, READ_CORRECTLY

PROGRESS_MAP_FLAG = "progress_map"
TARGETS_PER_STORY = 2


# -- experiment flags -----------------------------------------------------------


def assign_progress_map(child_id: uuid.UUID, rollout: float) -> bool:
    """Deterministic 50/50 (or `rollout`) assignment, stable per child."""
    bucket = int(hashlib.sha256(f"{PROGRESS_MAP_FLAG}:{child_id}".encode()).hexdigest()[:8], 16)
    return bucket / 0xFFFFFFFF < rollout


async def flag_enabled(db: AsyncSession, child_id: uuid.UUID, key: str) -> bool:
    v = await db.scalar(
        select(FeatureFlag.enabled).where(FeatureFlag.child_id == child_id, FeatureFlag.key == key)
    )
    return bool(v)


async def child_out(db: AsyncSession, child: Child) -> ChildOut:
    return ChildOut(
        id=child.id,
        display_name=child.display_name,
        current_level=child.current_level_id,
        mascot=child.mascot,
        interests=list(child.interests),
        progress_map_enabled=await flag_enabled(db, child.id, PROGRESS_MAP_FLAG),
    )


async def create_child_flags(db: AsyncSession, child: Child) -> None:
    db.add(
        FeatureFlag(
            child_id=child.id,
            key=PROGRESS_MAP_FLAG,
            enabled=assign_progress_map(child.id, get_settings().progress_map_rollout),
        )
    )


# -- mastery ----------------------------------------------------------------------


async def load_mastery(db: AsyncSession, child_id: uuid.UUID) -> dict[str, GpcState]:
    rows = (await db.scalars(select(GpcMastery).where(GpcMastery.child_id == child_id))).all()
    return {r.gpc_id: GpcState(r.p_known, r.attempts, r.correct) for r in rows}


async def choose_targets(db: AsyncSession, child: Child) -> list[str]:
    """Weakest GPCs from the current level, topped up from the level before."""
    cur = load_curriculum()
    states = await load_mastery(db, child.id)
    level = child.current_level_id
    pool = [g.key for g in cur.level(level).gpcs]
    if level > 1:
        pool += [g.key for g in cur.level(level - 1).gpcs]
    return weakest(states, pool, TARGETS_PER_STORY)


async def apply_session_to_mastery(
    db: AsyncSession, session: ReadingSession
) -> dict[str, GpcState]:
    """Update BKT from a finished session.

    If a sentence was read more than once (retry), only the last attempt
    counts, so retries don't double-penalise or double-reward.
    """
    utts = (
        await db.scalars(
            select(Utterance)
            .where(Utterance.session_id == session.id)
            .order_by(Utterance.created_at)
        )
    ).all()
    latest: dict[tuple[int, int], uuid.UUID] = {}
    for u in utts:
        latest[(u.page_idx, u.sentence_idx)] = u.id
    if not latest:
        return await load_mastery(db, session.child_id)

    words = (
        await db.scalars(
            select(WordResultRow)
            .where(WordResultRow.utterance_id.in_(latest.values()))
            .order_by(WordResultRow.utterance_id, WordResultRow.position)
        )
    ).all()
    states = await load_mastery(db, session.child_id)
    for w in words:
        if w.kind in READ_CORRECTLY:
            correct = True
        elif w.kind in ERROR_KINDS:
            correct = False
        else:
            continue
        for gpc_id in w.gpc_ids:
            states.setdefault(gpc_id, GpcState()).observe(correct)

    for gpc_id, st in states.items():
        await db.execute(
            insert(GpcMastery)
            .values(
                child_id=session.child_id,
                gpc_id=gpc_id,
                p_known=st.p_known,
                attempts=st.attempts,
                correct=st.correct,
            )
            .on_conflict_do_update(
                index_elements=[GpcMastery.child_id, GpcMastery.gpc_id],
                set_={
                    "p_known": st.p_known,
                    "attempts": st.attempts,
                    "correct": st.correct,
                    "updated_at": func.now(),
                },
            )
        )
    return states


def maybe_level_up(child: Child, states: dict[str, GpcState]) -> bool:
    cur = load_curriculum()
    level = child.current_level_id
    if level >= cur.max_level:
        return False
    if level_mastered([g.key for g in cur.level(level).gpcs], states):
        child.current_level_id = level + 1
        return True
    return False


def stars_for(accuracy: float) -> int:
    # Running-record bands: >=97% independent, >=92% comfortable, else instructional.
    if accuracy >= 0.97:
        return 3
    if accuracy >= 0.92:
        return 2
    return 1


async def mastery_out(db: AsyncSession, child: Child) -> list[GpcMasteryOut]:
    cur = load_curriculum()
    states = await load_mastery(db, child.id)
    out = []
    for g in cur.gpcs_up_to(child.current_level_id):
        st = states.get(g.key, GpcState())
        out.append(
            GpcMasteryOut(
                gpc_id=g.key,
                grapheme=g.grapheme,
                level=g.level,
                p_known=round(st.p_known, 4),
                attempts=st.attempts,
                mastered=st.mastered,
            )
        )
    return out


# -- progress map -----------------------------------------------------------------


def streak_days(days: set[date], today: date) -> int:
    """Consecutive days with a finished session, ending today (or yesterday)."""
    start = today if today in days else today - timedelta(days=1)
    n = 0
    while start - timedelta(days=n) in days:
        n += 1
    return n


async def progress_map(db: AsyncSession, child: Child) -> ProgressMapOut:
    cur = load_curriculum()
    rows = (
        await db.execute(
            select(Story.id, Story.title, Story.level_id, func.max(ReadingSession.stars))
            .join(ReadingSession, ReadingSession.story_id == Story.id)
            .where(ReadingSession.child_id == child.id, ReadingSession.ended_at.is_not(None))
            .group_by(Story.id, Story.title, Story.level_id)
        )
    ).all()
    by_level: dict[int, list[MapStoryOut]] = defaultdict(list)
    total = 0
    for story_id, title, level_id, best in rows:
        by_level[level_id].append(MapStoryOut(story_id=story_id, title=title, best_stars=best or 0))
        total += best or 0

    ended = (
        await db.scalars(
            select(ReadingSession.ended_at).where(
                ReadingSession.child_id == child.id, ReadingSession.ended_at.is_not(None)
            )
        )
    ).all()
    days = {e.astimezone(UTC).date() for e in ended if e is not None}

    states = await load_mastery(db, child.id)
    nodes = []
    for lvl in cur.levels:
        keys = [g.key for g in lvl.gpcs]
        mastered = sum(1 for k in keys if k in states and states[k].mastered)
        state = (
            "completed"
            if lvl.ordinal < child.current_level_id
            else "current"
            if lvl.ordinal == child.current_level_id
            else "locked"
        )
        nodes.append(
            MapNodeOut(
                level=lvl.ordinal,
                name=lvl.name,
                state=state,
                stories=by_level.get(lvl.ordinal, []),
                mastery=round(mastered / len(keys), 3) if keys else 1.0,
            )
        )
    return ProgressMapOut(
        child_id=child.id,
        current_level=child.current_level_id,
        total_stars=total,
        streak_days=streak_days(days, datetime.now(UTC).date()),
        nodes=nodes,
    )
