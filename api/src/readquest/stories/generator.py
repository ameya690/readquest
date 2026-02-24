"""Story pipeline: render prompt -> LLM -> validate -> repair (bounded) -> fallback.

The same validator gates every provider, so a story's eval report means the
same thing whether it came from OpenAI, the fake, or a seed.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Literal

from jinja2 import Environment, StrictUndefined

from readquest.phonics.curriculum import GPC, Curriculum
from readquest.phonics.decodability import Decoder
from readquest.stories.llm import (
    RenderedPrompt,
    StoryDraft,
    StoryGenerationError,
    StoryLLM,
    StoryPage,
)
from readquest.stories.safety import Moderator
from readquest.stories.seeds import best_seed_for
from readquest.stories.validator import EvalReport, Gates, band_for_level, evaluate_story

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoryRequest:
    level: int
    target_gpcs: Sequence[str]
    child_name: str | None = None
    interests: Sequence[str] = ()


@dataclass
class GeneratedStory:
    title: str
    pages: list[list[str]]
    status: Literal["passed", "fallback"]
    provider: str
    prompt_version: str
    attempts: int
    report: EvalReport
    attempt_failures: list[list[str]] = field(default_factory=list)


@cache
def _env(version: str) -> Environment:
    return Environment(undefined=StrictUndefined, keep_trailing_newline=True, autoescape=False)


def _template(version: str, name: str) -> str:
    return (
        resources.files("readquest.stories")
        .joinpath("prompts", version, f"{name}.md.j2")
        .read_text("utf-8")
    )


def special_words(req: StoryRequest) -> list[str]:
    words = [req.child_name] if req.child_name else []
    words += [i for i in req.interests if i and " " not in i.strip()]
    return [w.strip() for w in words if w]


def render_prompt(
    curriculum: Curriculum, req: StoryRequest, version: str, gates: Gates = Gates()
) -> RenderedPrompt:
    env = _env(version)
    level = curriculum.level(req.level)
    allowed: list[GPC] = list(curriculum.gpcs_up_to(req.level))
    targets = [curriculum.gpc(k) for k in req.target_gpcs]
    ctx = {
        "level": level,
        "band": band_for_level(req.level),
        "allowed_gpcs": allowed,
        "target_gpcs": targets,
        "min_hits": gates.min_hits_per_target,
        "sight_words": sorted(curriculum.sight_words_up_to(req.level)),
        "child_name": req.child_name,
        "interests": list(req.interests),
        "example_words": sorted({g.example for g in allowed})[:40],
        "min_pages": 2,
        "max_pages": 6,
    }
    return RenderedPrompt(
        system=env.from_string(_template(version, "system")).render(**ctx).strip(),
        user=env.from_string(_template(version, "user")).render(**ctx).strip(),
        version=version,
    )


def render_repair(
    version: str, base: RenderedPrompt, previous: StoryDraft, failures: list[str]
) -> RenderedPrompt:
    repair = (
        _env(version)
        .from_string(_template(version, "repair"))
        .render(previous=previous, failures=failures)
    )
    return RenderedPrompt(
        system=base.system, user=f"{base.user}\n\n{repair.strip()}", version=version
    )


async def generate_story(
    *,
    curriculum: Curriculum,
    req: StoryRequest,
    llm: StoryLLM,
    moderator: Moderator,
    prompt_version: str = "v1",
    max_attempts: int = 3,
    gates: Gates = Gates(),
) -> GeneratedStory:
    decoder = Decoder(curriculum, req.level, extra_allowed=special_words(req))
    base = render_prompt(curriculum, req, prompt_version, gates)
    prompt = base
    history: list[list[str]] = []

    for attempt in range(1, max_attempts + 1):
        try:
            draft = await llm.generate(prompt)
        except StoryGenerationError as e:
            log.warning("story attempt %d failed: %s", attempt, e)
            history.append([f"generation error: {e}"])
            continue
        sentences = [s for p in draft.pages for s in p.sentences]
        mod = await moderator.check(" ".join([draft.title, *sentences]))
        report = evaluate_story(
            draft.title,
            sentences,
            decoder,
            target_gpcs=req.target_gpcs,
            gates=gates,
            moderation=mod,
        )
        if report.passed:
            return GeneratedStory(
                title=draft.title,
                pages=[list(p.sentences) for p in draft.pages],
                status="passed",
                provider=llm.name,
                prompt_version=prompt_version,
                attempts=attempt,
                report=report,
                attempt_failures=history,
            )
        history.append(report.failures)
        prompt = render_repair(prompt_version, base, draft, report.failures)

    seed = best_seed_for(req.level)
    seed_decoder = Decoder(curriculum, req.level)
    report = evaluate_story(
        seed.title, [s for p in seed.pages for s in p], seed_decoder, gates=gates
    )
    return GeneratedStory(
        title=seed.title,
        pages=[list(p) for p in seed.pages],
        status="fallback",
        provider="seed",
        prompt_version=prompt_version,
        attempts=max_attempts,
        report=report,
        attempt_failures=history,
    )


__all__ = [
    "GeneratedStory",
    "StoryDraft",
    "StoryPage",
    "StoryRequest",
    "generate_story",
    "render_prompt",
]
