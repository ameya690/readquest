from __future__ import annotations

import io
import os
import wave
from collections.abc import AsyncIterator

import pytest

TEST_DB_URL = os.environ.get(
    "READQUEST_TEST_DATABASE_URL",
    "postgresql+asyncpg://readquest:readquest@localhost:5432/readquest_test",
)
# Must be set before readquest.config is imported anywhere.
os.environ["READQUEST_DATABASE_URL"] = TEST_DB_URL
os.environ.setdefault("READQUEST_PROVIDER", "fake")
os.environ.setdefault("READQUEST_JWT_SECRET", "test-secret-test-secret-test-secret-123")


def make_wav(seconds: float = 1.0, rate: int = 16_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


async def _db_reachable() -> bool:
    import asyncpg

    url = TEST_DB_URL.replace("postgresql+asyncpg://", "postgresql://")
    admin = url.rsplit("/", 1)[0] + "/postgres"
    dbname = url.rsplit("/", 1)[1]
    try:
        conn = await asyncpg.connect(admin, timeout=3)
    except (OSError, asyncpg.PostgresError):
        return False
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", dbname)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{dbname}"')
    finally:
        await conn.close()
    return True


@pytest.fixture(scope="session")
async def migrated_db() -> AsyncIterator[None]:
    if not await _db_reachable():
        pytest.skip(f"Postgres not reachable at {TEST_DB_URL}")
    import asyncio

    from alembic import command
    from alembic.config import Config

    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option(
        "script_location", os.path.join(os.path.dirname(__file__), "..", "migrations")
    )
    # Alembic's env.py runs its own event loop; keep it off ours.
    await asyncio.to_thread(command.downgrade, cfg, "base")
    await asyncio.to_thread(command.upgrade, cfg, "head")

    from readquest.db.seed import seed_curriculum
    from readquest.db.session import get_sessionmaker

    async with get_sessionmaker()() as db:
        await seed_curriculum(db)
    yield


@pytest.fixture
async def client(migrated_db: None) -> AsyncIterator[object]:
    import httpx

    from readquest.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if "client" in getattr(item, "fixturenames", ()) or "migrated_db" in getattr(
            item, "fixturenames", ()
        ):
            item.add_marker(pytest.mark.db)
