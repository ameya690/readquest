"""Content safety for generated children's stories.

A local blocklist always runs (offline, deterministic). With provider=openai
the OpenAI moderation endpoint runs as well; if it errors we fall back to the
local check rather than blocking story generation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol

from openai import APIError, AsyncOpenAI

# Deliberately small and conservative: words that have no place in an
# early-reader story. The model is also instructed to avoid these themes.
_DEFAULT_BLOCKLIST = frozenset(
    {
        "kill",
        "killed",
        "killing",
        "dead",
        "die",
        "died",
        "death",
        "blood",
        "bloody",
        "gun",
        "guns",
        "knife",
        "knives",
        "weapon",
        "bomb",
        "war",
        "fight",
        "punch",
        "stab",
        "hate",
        "stupid",
        "dumb",
        "idiot",
        "shut",
        "ugly",
        "fat",
        "beer",
        "wine",
        "drunk",
        "drug",
        "drugs",
        "smoke",
        "cigarette",
        "sex",
        "sexy",
        "naked",
        "kiss",
        "hell",
        "damn",
        "devil",
        "scary",
        "monster",
        "ghost",
    }
)
_WORD = re.compile(r"[a-z']+")


@dataclass(frozen=True, slots=True)
class ModerationResult:
    flagged: bool
    reasons: tuple[str, ...] = ()
    source: str = "blocklist"


class Moderator(Protocol):
    async def check(self, text: str) -> ModerationResult: ...


@dataclass
class BlocklistModerator:
    words: frozenset[str] = field(default_factory=lambda: _DEFAULT_BLOCKLIST)

    @classmethod
    def default(cls) -> BlocklistModerator:
        return cls()

    def check_sync(self, text: str) -> ModerationResult:
        hits = sorted({w for w in _WORD.findall(text.lower()) if w in self.words})
        return ModerationResult(
            flagged=bool(hits), reasons=tuple(f"blocked word: {h}" for h in hits)
        )

    async def check(self, text: str) -> ModerationResult:
        return self.check_sync(text)


class OpenAIModerator:
    def __init__(self, client: AsyncOpenAI, model: str, fallback: BlocklistModerator) -> None:
        self._client = client
        self._model = model
        self._fallback = fallback

    async def check(self, text: str) -> ModerationResult:
        local = self._fallback.check_sync(text)
        try:
            resp = await self._client.moderations.create(model=self._model, input=text)
        except APIError:
            return local
        result = resp.results[0]
        cats = [name for name, hit in result.categories.model_dump().items() if hit]
        reasons = local.reasons + tuple(f"moderation: {c}" for c in cats)
        return ModerationResult(
            flagged=local.flagged or bool(result.flagged),
            reasons=reasons,
            source="openai+blocklist",
        )
