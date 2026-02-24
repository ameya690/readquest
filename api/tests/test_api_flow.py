"""End-to-end through the HTTP API with the fake ASR/LLM and a real Postgres."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from readquest.asr.fake import FakeTranscriber
from readquest.db.session import get_sessionmaker
from readquest.providers import get_transcriber

from .conftest import make_wav


async def signup(client: httpx.AsyncClient) -> dict[str, str]:
    r = await client.post(
        "/v1/auth/signup",
        json={"email": f"p{uuid.uuid4().hex[:8]}@example.com", "password": "hunter22!"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def make_child(client: httpx.AsyncClient, h: dict[str, str], **kw: Any) -> dict[str, Any]:
    body = {"display_name": "Mia", "interests": ["Space", "cats"], "mascot": "kiko"} | kw
    r = await client.post("/v1/children", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


async def read_story(
    client: httpx.AsyncClient, h: dict[str, str], child_id: str, story: dict[str, Any]
) -> dict[str, Any]:
    r = await client.post(
        "/v1/sessions", json={"child_id": child_id, "story_id": story["id"]}, headers=h
    )
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    for pi, page in enumerate(story["pages"]):
        for si, _ in enumerate(page):
            r = await client.post(
                f"/v1/sessions/{sid}/utterances",
                headers=h,
                data={"page_idx": str(pi), "sentence_idx": str(si)},
                files={"audio": ("u.wav", make_wav(1.5), "audio/wav")},
            )
            assert r.status_code == 201, r.text
    r = await client.post(f"/v1/sessions/{sid}/complete", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def test_auth(client: httpx.AsyncClient) -> None:
    assert (await client.get("/v1/children")).status_code == 401
    email = f"a{uuid.uuid4().hex[:8]}@example.com"
    assert (
        await client.post("/v1/auth/signup", json={"email": email, "password": "password1"})
    ).status_code == 201
    assert (
        await client.post("/v1/auth/signup", json={"email": email, "password": "password1"})
    ).status_code == 409
    assert (
        await client.post("/v1/auth/login", json={"email": email, "password": "wrongpass"})
    ).status_code == 401
    assert (
        await client.post("/v1/auth/login", json={"email": email, "password": "password1"})
    ).status_code == 200


async def test_children_are_private_to_their_guardian(client: httpx.AsyncClient) -> None:
    h1, h2 = await signup(client), await signup(client)
    kid = await make_child(client, h1)
    assert kid["current_level"] == 1 and kid["interests"] == ["space", "cats"]
    assert isinstance(kid["progress_map_enabled"], bool)
    assert (await client.get(f"/v1/children/{kid['id']}", headers=h2)).status_code == 404
    r = await client.patch(f"/v1/children/{kid['id']}", json={"mascot": "gummo"}, headers=h1)
    assert r.json()["mascot"] == "gummo"


async def test_curriculum(client: httpx.AsyncClient) -> None:
    levels = (await client.get("/v1/curriculum/levels")).json()
    assert len(levels) == 20 and levels[0]["gpcs"][0]["id"] == "m:M"


async def test_full_reading_loop(client: httpx.AsyncClient) -> None:
    h = await signup(client)
    kid = await make_child(client, h)

    r = await client.post(f"/v1/children/{kid['id']}/stories:generate", headers=h)
    assert r.status_code == 201, r.text
    story = r.json()
    assert story["level"] == 1 and story["pages"]
    assert story["eval_report"]["metrics"]["decodable_ratio"] >= 0.95

    # One scripted miscue on the first sentence: "Sam sat." read as "Sam set."
    fake = get_transcriber()
    assert isinstance(fake, FakeTranscriber)
    fake.scripted.append(["Sam", "set"])
    r = await client.post(
        "/v1/sessions", json={"child_id": kid["id"], "story_id": story["id"]}, headers=h
    )
    sid = r.json()["id"]
    r = await client.post(
        f"/v1/sessions/{sid}/utterances",
        headers=h,
        data={"page_idx": "0", "sentence_idx": "0"},
        files={"audio": ("u.wav", make_wav(), "audio/wav")},
    )
    assert r.status_code == 201, r.text
    assert "asr;dur=" in r.headers["server-timing"]
    body = r.json()
    if story["pages"][0][0] == "Sam sat.":
        assert [w["kind"] for w in body["words"]] == ["correct", "substitution"]
        assert body["accuracy"] == 0.5

    # Retry the same sentence correctly: only the latest attempt counts.
    r = await client.post(
        f"/v1/sessions/{sid}/utterances",
        headers=h,
        data={"page_idx": "0", "sentence_idx": "0"},
        files={"audio": ("u.wav", make_wav(), "audio/wav")},
    )
    assert r.json()["accuracy"] == 1.0
    done = (await client.post(f"/v1/sessions/{sid}/complete", headers=h)).json()
    assert done["stars"] == 3 and done["accuracy"] == 1.0
    assert (await client.post(f"/v1/sessions/{sid}/complete", headers=h)).status_code == 409

    mastery = (await client.get(f"/v1/children/{kid['id']}/mastery", headers=h)).json()
    assert any(m["attempts"] > 0 for m in mastery)

    pm = (await client.get(f"/v1/children/{kid['id']}/progress-map", headers=h)).json()
    assert pm["total_stars"] == 3 and pm["streak_days"] == 1
    assert pm["nodes"][0]["state"] == "current" and pm["nodes"][1]["state"] == "locked"


async def test_bad_audio_and_bad_sentence(client: httpx.AsyncClient) -> None:
    h = await signup(client)
    kid = await make_child(client, h)
    story = (await client.post(f"/v1/children/{kid['id']}/stories:generate", headers=h)).json()
    sid = (
        await client.post(
            "/v1/sessions", json={"child_id": kid["id"], "story_id": story["id"]}, headers=h
        )
    ).json()["id"]
    r = await client.post(
        f"/v1/sessions/{sid}/utterances",
        headers=h,
        data={"page_idx": "0", "sentence_idx": "0"},
        files={"audio": ("u.mp3", b"ID3notawav", "audio/mpeg")},
    )
    assert r.status_code == 415
    r = await client.post(
        f"/v1/sessions/{sid}/utterances",
        headers=h,
        data={"page_idx": "99", "sentence_idx": "0"},
        files={"audio": ("u.wav", make_wav(), "audio/wav")},
    )
    assert r.status_code == 422


@pytest.mark.parametrize("n_sessions", [12])
async def test_mastery_drives_level_up(client: httpx.AsyncClient, n_sessions: int) -> None:
    h = await signup(client)
    kid = await make_child(client, h)
    leveled = False
    for _ in range(n_sessions):
        story = (await client.post(f"/v1/children/{kid['id']}/stories:generate", headers=h)).json()
        done = await read_story(client, h, kid["id"], story)
        if done["leveled_up"]:
            leveled = True
            break
    assert leveled, "perfect reading should master level 1 within a few sessions"
    assert (await client.get(f"/v1/children/{kid['id']}", headers=h)).json()["current_level"] == 2


async def test_events_and_repeat_session_view(client: httpx.AsyncClient) -> None:
    h = await signup(client)
    kid = await make_child(client, h)
    r = await client.post(
        "/v1/events",
        headers=h,
        json={
            "events": [
                {"name": "progress_map.viewed", "child_id": kid["id"], "ts": "2026-12-11T10:00:00Z"}
            ]
        },
    )
    assert r.status_code == 202 and r.json() == {"accepted": 1}
    other = await signup(client)
    r = await client.post(
        "/v1/events",
        headers=other,
        json={"events": [{"name": "x", "child_id": kid["id"], "ts": "2026-12-11T10:00:00Z"}]},
    )
    assert r.status_code == 404

    async with get_sessionmaker()() as db:
        rows = (await db.execute(text("SELECT * FROM v_repeat_session_rate"))).mappings().all()
    # The view is queryable; with only fresh sign-ups the 7-day cohort is empty.
    assert all(set(r) >= {"progress_map_enabled", "children", "repeat_rate"} for r in rows)
