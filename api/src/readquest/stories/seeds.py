from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib import resources

import yaml


@dataclass(frozen=True, slots=True)
class SeedStory:
    level: int
    title: str
    pages: tuple[tuple[str, ...], ...]


@cache
def load_seed_stories() -> tuple[SeedStory, ...]:
    raw = yaml.safe_load(
        resources.files("readquest.stories").joinpath("seeds.yaml").read_text("utf-8")
    )
    return tuple(
        SeedStory(
            level=int(s["level"]),
            title=str(s["title"]),
            pages=tuple(tuple(str(x) for x in page) for page in s["pages"]),
        )
        for s in raw["stories"]
    )


def best_seed_for(level: int) -> SeedStory:
    """Highest-level seed at or below ``level`` (always decodable for the child)."""
    seeds = load_seed_stories()
    eligible = [s for s in seeds if s.level <= level]
    return max(eligible, key=lambda s: s.level) if eligible else min(seeds, key=lambda s: s.level)
