"""Story LLM interface, the OpenAI adapter, and an offline fake."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Protocol

from openai import APIError, AsyncOpenAI
from pydantic import BaseModel, Field

from readquest.stories.seeds import load_seed_stories


class StoryPage(BaseModel):
    sentences: list[str] = Field(min_length=1, max_length=4)


class StoryDraft(BaseModel):
    """The structured output we ask the model for (strict JSON schema)."""

    title: str = Field(max_length=60)
    pages: list[StoryPage] = Field(min_length=2, max_length=8)

    @property
    def text(self) -> str:
        return " ".join(s for p in self.pages for s in p.sentences)


@dataclass(frozen=True, slots=True)
class RenderedPrompt:
    system: str
    user: str
    version: str


class StoryGenerationError(RuntimeError):
    pass


class StoryLLM(Protocol):
    name: str

    async def generate(self, prompt: RenderedPrompt) -> StoryDraft: ...


class OpenAIStoryLLM:
    """Structured outputs via the Responses API: the SDK turns the Pydantic
    model into a strict JSON schema and parses the reply back into it."""

    name = "openai"

    def __init__(self, client: AsyncOpenAI, model: str) -> None:
        self._client = client
        self.model = model

    async def generate(self, prompt: RenderedPrompt) -> StoryDraft:
        try:
            resp = await self._client.responses.parse(
                model=self.model,
                instructions=prompt.system,
                input=prompt.user,
                text_format=StoryDraft,
                temperature=0.8,
                max_output_tokens=1200,
            )
        except APIError as e:
            raise StoryGenerationError(f"OpenAI story generation failed: {e}") from e
        draft = resp.output_parsed
        if draft is None:
            raise StoryGenerationError("model returned no parsable story (refusal or truncation)")
        return draft


class FakeStoryLLM:
    """Returns a hand-written seed story for the level named in the prompt.

    Deterministic (keyed on the prompt), so tests and the eval harness are
    reproducible without network access.
    """

    name = "fake"

    async def generate(self, prompt: RenderedPrompt) -> StoryDraft:
        level = _level_from_prompt(prompt.user)
        seeds = [s for s in load_seed_stories() if s.level <= level] or load_seed_stories()
        top = max(s.level for s in seeds)
        candidates = [s for s in seeds if s.level == top]
        pick = int(hashlib.sha256(prompt.user.encode()).hexdigest(), 16) % len(candidates)
        seed = candidates[pick]
        return StoryDraft(
            title=seed.title, pages=[StoryPage(sentences=list(p)) for p in seed.pages]
        )


def _level_from_prompt(user_prompt: str) -> int:
    for line in user_prompt.splitlines():
        if line.lower().startswith("phonics level:"):
            digits = "".join(ch for ch in line.split(":", 1)[1] if ch.isdigit())
            if digits:
                return int(digits)
    return 1
