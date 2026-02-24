"""Load curriculum + seed stories into the database (idempotent).

uv run python -m readquest.db.seed
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from readquest.db.models import Gpc, PhonicsLevel, SightWord, Story
from readquest.db.session import get_sessionmaker
from readquest.phonics.curriculum import load_curriculum
from readquest.phonics.decodability import Decoder
from readquest.stories.seeds import load_seed_stories
from readquest.stories.validator import evaluate_story


async def seed_curriculum(db: AsyncSession) -> None:
    cur = load_curriculum()
    for lvl in cur.levels:
        await db.execute(
            insert(PhonicsLevel)
            .values(id=lvl.ordinal, ordinal=lvl.ordinal, name=lvl.name, description=lvl.description)
            .on_conflict_do_update(
                index_elements=[PhonicsLevel.id],
                set_={"name": lvl.name, "description": lvl.description},
            )
        )
        for g in lvl.gpcs:
            await db.execute(
                insert(Gpc)
                .values(
                    id=g.key,
                    level_id=lvl.ordinal,
                    grapheme=g.grapheme,
                    phoneme=" ".join(g.phonemes),
                    example_word=g.example,
                )
                .on_conflict_do_nothing(index_elements=[Gpc.id])
            )
        for w in lvl.sight_words:
            await db.execute(
                insert(SightWord).values(level_id=lvl.ordinal, word=w).on_conflict_do_nothing()
            )

    existing = set(
        (await db.execute(select(Story.title).where(Story.child_id.is_(None)))).scalars()
    )
    for s in load_seed_stories():
        if s.title in existing:
            continue
        report = evaluate_story(s.title, [x for p in s.pages for x in p], Decoder(cur, s.level))
        db.add(
            Story(
                level_id=s.level,
                child_id=None,
                title=s.title,
                pages={"pages": [list(p) for p in s.pages]},
                target_gpc_ids=[],
                provider="seed",
                prompt_version="seed",
                eval_report=report.to_dict(),
                status="passed" if report.passed else "fallback",
            )
        )
    await db.commit()


async def _main() -> None:
    async with get_sessionmaker()() as db:
        await seed_curriculum(db)
    print("seeded curriculum and seed stories")


if __name__ == "__main__":
    asyncio.run(_main())
