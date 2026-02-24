"""Load the phonics scope & sequence (curriculum.yaml) into typed objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

import yaml


@dataclass(frozen=True, slots=True)
class GPC:
    """A grapheme-phoneme correspondence, e.g. ``sh`` -> ``/SH/``."""

    level: int
    grapheme: str
    phonemes: tuple[str, ...]
    example: str

    @property
    def key(self) -> str:
        """Stable identifier, e.g. ``"sh:SH"`` or ``"x:K S"``."""
        return f"{self.grapheme}:{' '.join(self.phonemes)}"

    @property
    def is_split_digraph(self) -> bool:
        return "_" in self.grapheme


@dataclass(frozen=True, slots=True)
class Level:
    ordinal: int
    name: str
    description: str
    gpcs: tuple[GPC, ...]
    sight_words: tuple[str, ...]


@dataclass(frozen=True)
class Curriculum:
    version: int
    levels: tuple[Level, ...]
    _by_key: dict[str, GPC] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_key", {g.key: g for lvl in self.levels for g in lvl.gpcs})

    @property
    def max_level(self) -> int:
        return self.levels[-1].ordinal

    def level(self, ordinal: int) -> Level:
        for lvl in self.levels:
            if lvl.ordinal == ordinal:
                return lvl
        raise KeyError(f"no level {ordinal}")

    def gpc(self, key: str) -> GPC:
        return self._by_key[key]

    def gpcs_up_to(self, ordinal: int) -> tuple[GPC, ...]:
        return tuple(g for lvl in self.levels if lvl.ordinal <= ordinal for g in lvl.gpcs)

    def sight_words_up_to(self, ordinal: int) -> frozenset[str]:
        return frozenset(
            w.lower() for lvl in self.levels if lvl.ordinal <= ordinal for w in lvl.sight_words
        )


def _parse(raw: dict[str, Any]) -> Curriculum:
    levels = []
    for lv in raw["levels"]:
        ordinal = int(lv["ordinal"])
        gpcs = tuple(
            GPC(
                level=ordinal,
                grapheme=str(g["g"]).lower(),
                phonemes=tuple(str(g["p"]).split()),
                example=str(g["ex"]),
            )
            for g in lv["gpcs"]
        )
        levels.append(
            Level(
                ordinal=ordinal,
                name=str(lv["name"]),
                description=str(lv.get("description", "")),
                gpcs=gpcs,
                sight_words=tuple(str(w) for w in lv.get("sight_words", [])),
            )
        )
    levels.sort(key=lambda lvl: lvl.ordinal)
    return Curriculum(version=int(raw["version"]), levels=tuple(levels))


@cache
def load_curriculum() -> Curriculum:
    text = resources.files("readquest.phonics").joinpath("curriculum.yaml").read_text("utf-8")
    return _parse(yaml.safe_load(text))
