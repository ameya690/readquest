from dataclasses import dataclass, field

import pytest

from readquest.phonics.curriculum import load_curriculum
from readquest.phonics.decodability import Decoder
from readquest.stories.generator import StoryRequest, generate_story, render_prompt
from readquest.stories.llm import FakeStoryLLM, RenderedPrompt, StoryDraft, StoryPage
from readquest.stories.safety import BlocklistModerator
from readquest.stories.seeds import best_seed_for, load_seed_stories
from readquest.stories.validator import evaluate_story

CUR = load_curriculum()


def draft(*pages: list[str], title: str = "A Cat") -> StoryDraft:
    return StoryDraft(title=title, pages=[StoryPage(sentences=p) for p in pages])


@dataclass
class ScriptedLLM:
    """Returns the given drafts in order and records every prompt it saw."""

    drafts: list[StoryDraft]
    name: str = "scripted"
    prompts: list[RenderedPrompt] = field(default_factory=list)

    async def generate(self, prompt: RenderedPrompt) -> StoryDraft:
        self.prompts.append(prompt)
        return self.drafts.pop(0)


GOOD_L3 = draft(
    ["Dad has a hot dog.", "The dog is Tom."],
    ["Tom can hop.", "Tom hops on a pot."],
    ["Tom got the cap.", "Dad and Tom nap."],
    title="Tom the Dog",
)
BAD_L3 = draft(
    ["The enormous dinosaur stomped through the jungle."],
    ["Everyone screamed and ran away quickly."],
    title="Dino Day",
)


@pytest.mark.parametrize("seed", load_seed_stories(), ids=lambda s: f"L{s.level}")
def test_every_seed_passes_at_its_level(seed) -> None:  # type: ignore[no-untyped-def]
    r = evaluate_story(seed.title, [x for p in seed.pages for x in p], Decoder(CUR, seed.level))
    assert r.passed, r.failures


def test_validator_flags_non_decodable_words_with_actionable_message() -> None:
    r = evaluate_story(
        BAD_L3.title, [s for p in BAD_L3.pages for s in p.sentences], Decoder(CUR, 3)
    )
    assert not r.passed
    assert any("dinosaur" in f and "Replace" in f for f in r.failures)
    assert r.metrics["decodable_ratio"] < 0.95


def test_validator_counts_target_hits() -> None:
    sents = [s for p in GOOD_L3.pages for s in p.sentences]
    r = evaluate_story(GOOD_L3.title, sents, Decoder(CUR, 3), target_gpcs=["o:AA", "g:G"])
    assert r.metrics["target_hits"]["o:AA"] >= 2
    assert r.passed, r.failures


def test_safety_blocklist() -> None:
    assert BlocklistModerator().check_sync("The cat had a gun.").flagged
    assert not BlocklistModerator().check_sync("The cat had a hat.").flagged


def test_prompt_contains_level_targets_and_personalisation() -> None:
    p = render_prompt(
        CUR,
        StoryRequest(level=8, target_gpcs=["sh:SH"], child_name="Mia", interests=["space"]),
        "v1",
    )
    assert "Phonics level: 8" in p.user
    assert '- sh as in "ship"' in p.user
    assert "Mia" in p.user and "space" in p.user
    assert p.version == "v1"


async def test_pipeline_passes_first_time() -> None:
    llm = ScriptedLLM([GOOD_L3])
    out = await generate_story(
        curriculum=CUR,
        req=StoryRequest(level=3, target_gpcs=["o:AA"]),
        llm=llm,
        moderator=BlocklistModerator(),
    )
    assert out.status == "passed" and out.attempts == 1 and out.provider == "scripted"


async def test_pipeline_repairs_using_validator_feedback() -> None:
    llm = ScriptedLLM([BAD_L3, GOOD_L3])
    out = await generate_story(
        curriculum=CUR,
        req=StoryRequest(level=3, target_gpcs=["o:AA"]),
        llm=llm,
        moderator=BlocklistModerator(),
    )
    assert out.status == "passed" and out.attempts == 2
    repair_prompt = llm.prompts[1].user
    assert "did not pass" in repair_prompt and "dinosaur" in repair_prompt


async def test_pipeline_falls_back_to_seed_after_budget() -> None:
    llm = ScriptedLLM([BAD_L3, BAD_L3, BAD_L3])
    out = await generate_story(
        curriculum=CUR,
        req=StoryRequest(level=3, target_gpcs=[]),
        llm=llm,
        moderator=BlocklistModerator(),
        max_attempts=3,
    )
    assert out.status == "fallback" and out.provider == "seed"
    assert out.title == best_seed_for(3).title
    assert len(out.attempt_failures) == 3


async def test_fake_llm_is_deterministic_and_level_appropriate() -> None:
    p = render_prompt(CUR, StoryRequest(level=9, target_gpcs=[]), "v1")
    a, b = await FakeStoryLLM().generate(p), await FakeStoryLLM().generate(p)
    assert a == b
    r = evaluate_story(a.title, [s for pg in a.pages for s in pg.sentences], Decoder(CUR, 9))
    assert r.passed, r.failures
