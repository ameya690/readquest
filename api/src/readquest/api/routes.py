"""HTTP endpoints, all under /v1."""

from __future__ import annotations

import io
import time
import uuid
import wave
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError

from readquest.api.deps import DB, CurrentGuardian, owned_child, owned_session
from readquest.api.schemas import (
    ChildCreate,
    ChildOut,
    ChildUpdate,
    Credentials,
    EventBatch,
    GpcMasteryOut,
    GpcOut,
    LevelOut,
    ProgressMapOut,
    SessionComplete,
    SessionCreate,
    SessionOut,
    StoryOut,
    TokenOut,
    UtteranceOut,
    WordResultOut,
)
from readquest.asr.base import TranscriptionError
from readquest.config import get_settings
from readquest.db.models import (
    AppEvent,
    Child,
    Guardian,
    ReadingSession,
    Story,
    Utterance,
    WordResultRow,
)
from readquest.phonics.curriculum import load_curriculum
from readquest.phonics.decodability import Decoder
from readquest.providers import get_moderator, get_story_llm, get_transcriber
from readquest.scoring.miscues import score_utterance
from readquest.security import create_token, hash_password, verify_password
from readquest.services import (
    apply_session_to_mastery,
    child_out,
    choose_targets,
    create_child_flags,
    mastery_out,
    maybe_level_up,
    progress_map,
    stars_for,
)
from readquest.stories.generator import StoryRequest, generate_story

router = APIRouter(prefix="/v1")
MAX_AUDIO_BYTES = 2 * 1024 * 1024


# -- auth -----------------------------------------------------------------------


@router.post("/auth/signup", response_model=TokenOut, status_code=201, tags=["auth"])
async def signup(body: Credentials, db: DB) -> TokenOut:
    g = Guardian(email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(g)
    try:
        await db.commit()
    except IntegrityError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, "email already registered") from e
    return TokenOut(access_token=create_token(g.id))


@router.post("/auth/login", response_model=TokenOut, tags=["auth"])
async def login(body: Credentials, db: DB) -> TokenOut:
    g = await db.scalar(select(Guardian).where(Guardian.email == body.email.lower()))
    if g is None or not verify_password(body.password, g.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong email or password")
    return TokenOut(access_token=create_token(g.id))


# -- children -------------------------------------------------------------------


@router.get("/children", response_model=list[ChildOut], tags=["children"])
async def list_children(db: DB, me: CurrentGuardian) -> list[ChildOut]:
    kids = (
        await db.scalars(select(Child).where(Child.guardian_id == me.id).order_by(Child.created_at))
    ).all()
    return [await child_out(db, c) for c in kids]


@router.post("/children", response_model=ChildOut, status_code=201, tags=["children"])
async def create_child(body: ChildCreate, db: DB, me: CurrentGuardian) -> ChildOut:
    child = Child(
        id=uuid.uuid4(),
        guardian_id=me.id,
        display_name=body.display_name.strip(),
        interests=body.interests,
        mascot=body.mascot,
        current_level_id=1,
    )
    db.add(child)
    await db.flush()
    await create_child_flags(db, child)
    await db.commit()
    return await child_out(db, child)


@router.get("/children/{child_id}", response_model=ChildOut, tags=["children"])
async def get_child(child_id: uuid.UUID, db: DB, me: CurrentGuardian) -> ChildOut:
    return await child_out(db, await owned_child(db, me, child_id))


@router.patch("/children/{child_id}", response_model=ChildOut, tags=["children"])
async def update_child(
    child_id: uuid.UUID, body: ChildUpdate, db: DB, me: CurrentGuardian
) -> ChildOut:
    child = await owned_child(db, me, child_id)
    if body.display_name is not None:
        child.display_name = body.display_name.strip()
    if body.interests is not None:
        child.interests = ChildCreate(display_name="x", interests=body.interests).interests
    if body.mascot is not None:
        child.mascot = body.mascot
    await db.commit()
    return await child_out(db, child)


# -- curriculum -----------------------------------------------------------------


@router.get("/curriculum/levels", response_model=list[LevelOut], tags=["curriculum"])
async def levels() -> list[LevelOut]:
    return [
        LevelOut(
            ordinal=lvl.ordinal,
            name=lvl.name,
            description=lvl.description,
            gpcs=[
                GpcOut(
                    id=g.key,
                    grapheme=g.grapheme,
                    phoneme=" ".join(g.phonemes),
                    example_word=g.example,
                )
                for g in lvl.gpcs
            ],
            sight_words=list(lvl.sight_words),
        )
        for lvl in load_curriculum().levels
    ]


# -- stories --------------------------------------------------------------------


def _story_out(s: Story) -> StoryOut:
    return StoryOut(
        id=s.id,
        title=s.title,
        level=s.level_id,
        pages=s.pages["pages"],
        target_gpc_ids=list(s.target_gpc_ids),
        provider=s.provider,
        prompt_version=s.prompt_version,
        status=s.status,
        eval_report=s.eval_report,
    )


@router.post(
    "/children/{child_id}/stories:generate",
    response_model=StoryOut,
    status_code=201,
    tags=["stories"],
    summary="Generate a decodable story personalised to the child",
)
async def generate(child_id: uuid.UUID, db: DB, me: CurrentGuardian) -> StoryOut:
    child = await owned_child(db, me, child_id)
    settings = get_settings()
    targets = await choose_targets(db, child)
    result = await generate_story(
        curriculum=load_curriculum(),
        req=StoryRequest(
            level=child.current_level_id,
            target_gpcs=targets,
            child_name=child.display_name,
            interests=list(child.interests),
        ),
        llm=get_story_llm(),
        moderator=get_moderator(),
        prompt_version=settings.story_prompt_version,
        max_attempts=settings.story_max_attempts,
    )
    report = result.report.to_dict() | {
        "attempts": result.attempts,
        "attempt_failures": result.attempt_failures,
    }
    story = Story(
        id=uuid.uuid4(),
        level_id=child.current_level_id,
        child_id=child.id,
        title=result.title,
        pages={"pages": result.pages},
        target_gpc_ids=list(targets),
        provider=result.provider,
        prompt_version=result.prompt_version,
        eval_report=report,
        status=result.status,
    )
    db.add(story)
    await db.commit()
    return _story_out(story)


@router.get("/stories/{story_id}", response_model=StoryOut, tags=["stories"])
async def get_story(story_id: uuid.UUID, db: DB, me: CurrentGuardian) -> StoryOut:
    story = await db.get(Story, story_id)
    if story is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "story not found")
    if story.child_id is not None:
        await owned_child(db, me, story.child_id)
    return _story_out(story)


# -- sessions -------------------------------------------------------------------


@router.post("/sessions", response_model=SessionOut, status_code=201, tags=["sessions"])
async def start_session(body: SessionCreate, db: DB, me: CurrentGuardian) -> ReadingSession:
    await owned_child(db, me, body.child_id)
    story = await db.get(Story, body.story_id)
    if story is None or (story.child_id not in (None, body.child_id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "story not found")
    s = ReadingSession(id=uuid.uuid4(), child_id=body.child_id, story_id=body.story_id)
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return s


def _wav_seconds(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data)) as w:
            return float(w.getnframes()) / float(w.getframerate())
    except (wave.Error, EOFError) as e:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "audio must be a WAV file"
        ) from e


@router.post(
    "/sessions/{session_id}/utterances",
    response_model=UtteranceOut,
    status_code=201,
    tags=["sessions"],
    summary="Score one read-aloud sentence",
    description=(
        "Upload a 16 kHz mono WAV of the child reading one sentence. The expected "
        "text is looked up server-side from the story. Audio is processed in memory "
        "and never stored. Timing is reported in the `Server-Timing` header."
    ),
)
async def post_utterance(
    session_id: uuid.UUID,
    db: DB,
    me: CurrentGuardian,
    response: Response,
    audio: Annotated[UploadFile, File(description="16 kHz mono WAV")],
    page_idx: Annotated[int, Form(ge=0)],
    sentence_idx: Annotated[int, Form(ge=0)],
) -> UtteranceOut:
    t0 = time.perf_counter()
    session, child = await owned_session(db, me, session_id)
    if session.ended_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "session already completed")
    story = await db.get(Story, session.story_id)
    assert story is not None
    try:
        expected = story.pages["pages"][page_idx][sentence_idx]
    except IndexError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "no such sentence") from e

    data = await audio.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "audio too large")
    if _wav_seconds(data) > get_settings().max_utterance_s:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "utterance too long")

    t_asr = time.perf_counter()
    try:
        transcript = await get_transcriber().transcribe(data, expected_text=expected)
    except TranscriptionError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    finally:
        del data  # audio is never persisted
    asr_ms = (time.perf_counter() - t_asr) * 1000

    t_score = time.perf_counter()
    scored = score_utterance(
        expected,
        transcript,
        decoder=Decoder(load_curriculum(), child.current_level_id),
        hesitation_s=get_settings().hesitation_s,
    )
    scoring_ms = (time.perf_counter() - t_score) * 1000

    utt = Utterance(
        id=uuid.uuid4(),
        session_id=session.id,
        page_idx=page_idx,
        sentence_idx=sentence_idx,
        expected_text=expected,
        transcript=transcript.text,
        asr_model=transcript.model,
        accuracy=scored.accuracy,
        words_correct=scored.words_correct,
        expected_count=scored.expected_count,
        reading_s=scored.reading_s,
        asr_ms=round(asr_ms, 2),
        scoring_ms=round(scoring_ms, 2),
    )
    db.add(utt)
    db.add_all(
        WordResultRow(
            utterance_id=utt.id,
            position=r.position,
            expected_index=r.expected_index,
            expected=r.expected,
            heard=r.heard,
            kind=r.kind.value,
            start_s=r.start_s,
            end_s=r.end_s,
            gap_s=r.gap_s,
            attempts=r.attempts,
            gpc_ids=r.gpc_ids,
        )
        for r in scored.results
    )
    await db.commit()
    total_ms = (time.perf_counter() - t0) * 1000
    response.headers["Server-Timing"] = (
        f"asr;dur={asr_ms:.1f}, score;dur={scoring_ms:.1f}, total;dur={total_ms:.1f}"
    )
    return UtteranceOut(
        id=utt.id,
        page_idx=page_idx,
        sentence_idx=sentence_idx,
        transcript=transcript.text,
        accuracy=scored.accuracy,
        words_correct=scored.words_correct,
        expected_count=scored.expected_count,
        wcpm=scored.wcpm,
        asr_ms=utt.asr_ms,
        scoring_ms=utt.scoring_ms,
        words=[
            WordResultOut(
                position=r.position,
                kind=r.kind.value,
                expected=r.expected,
                expected_index=r.expected_index,
                heard=r.heard,
                start_s=r.start_s,
                end_s=r.end_s,
                gap_s=r.gap_s,
                attempts=r.attempts,
            )
            for r in scored.results
        ],
    )


@router.post("/sessions/{session_id}/complete", response_model=SessionComplete, tags=["sessions"])
async def complete_session(session_id: uuid.UUID, db: DB, me: CurrentGuardian) -> SessionComplete:
    session, child = await owned_session(db, me, session_id)
    if session.ended_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "session already completed")

    # Aggregate over the latest attempt of each sentence.
    latest = (
        select(Utterance)
        .where(Utterance.session_id == session.id)
        .ext(distinct_on(Utterance.page_idx, Utterance.sentence_idx))
        .order_by(Utterance.page_idx, Utterance.sentence_idx, Utterance.created_at.desc())
        .subquery()
    )
    agg = (
        await db.execute(
            select(
                func.coalesce(func.sum(latest.c.words_correct), 0),
                func.coalesce(func.sum(latest.c.expected_count), 0),
                func.sum(latest.c.reading_s),
                func.sum(latest.c.accuracy * latest.c.expected_count),
            )
        )
    ).one()
    words_correct, expected_count, reading_s, weighted_acc = agg
    accuracy = float(weighted_acc) / expected_count if expected_count else 0.0
    wcpm = round(words_correct / (reading_s / 60.0), 1) if reading_s else None

    states = await apply_session_to_mastery(db, session)
    leveled = maybe_level_up(child, states)
    session.ended_at = datetime.now(UTC)
    session.accuracy = round(accuracy, 4)
    session.wcpm = wcpm
    session.stars = stars_for(accuracy) if expected_count else 0
    await db.commit()
    return SessionComplete(
        stars=session.stars,
        accuracy=session.accuracy,
        wcpm=wcpm,
        leveled_up=leveled,
        new_level=child.current_level_id,
    )


# -- progress -------------------------------------------------------------------


@router.get("/children/{child_id}/progress-map", response_model=ProgressMapOut, tags=["progress"])
async def get_progress_map(child_id: uuid.UUID, db: DB, me: CurrentGuardian) -> ProgressMapOut:
    return await progress_map(db, await owned_child(db, me, child_id))


@router.get("/children/{child_id}/mastery", response_model=list[GpcMasteryOut], tags=["progress"])
async def get_mastery(child_id: uuid.UUID, db: DB, me: CurrentGuardian) -> list[GpcMasteryOut]:
    return await mastery_out(db, await owned_child(db, me, child_id))


# -- events ---------------------------------------------------------------------


@router.post("/events", status_code=202, tags=["events"])
async def ingest_events(body: EventBatch, db: DB, me: CurrentGuardian) -> dict[str, int]:
    child_ids = {e.child_id for e in body.events if e.child_id is not None}
    if child_ids:
        owned = set(
            (
                await db.scalars(
                    select(Child.id).where(Child.id.in_(child_ids), Child.guardian_id == me.id)
                )
            ).all()
        )
        if owned != child_ids:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "child not found")
    db.add_all(
        AppEvent(child_id=e.child_id, name=e.name, props=e.props, ts=e.ts) for e in body.events
    )
    await db.commit()
    return {"accepted": len(body.events)}
