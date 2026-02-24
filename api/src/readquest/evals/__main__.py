"""Story readability eval harness.

    python -m readquest.evals                    # validator vs golden verdicts (offline, CI gate)
    python -m readquest.evals --provider fake    # generate per case with the fake LLM
    python -m readquest.evals --provider openai  # generate with OpenAI (needs OPENAI_API_KEY)

Writes a markdown report (default reports/evals.md) and exits non-zero when
the gate fails: any golden verdict disagrees (fixtures mode), or the
first-pass rate drops below --min-pass-rate (generation modes).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from readquest.phonics.curriculum import load_curriculum
from readquest.phonics.decodability import Decoder
from readquest.stories.generator import StoryRequest, generate_story, special_words
from readquest.stories.llm import FakeStoryLLM, StoryLLM
from readquest.stories.safety import BlocklistModerator, Moderator
from readquest.stories.validator import EvalReport, evaluate_story

FAILURE_MARKERS = {
    "decodable": "decodable at level",
    "targets": "practise",
    "sentence_length": "Sentences must be",
    "safety": "not suitable",
    "length": "words; aim for",
    "syllables": "syllables",
}


@dataclass
class Row:
    case_id: str
    level: int
    expect: str
    report: EvalReport
    ok: bool
    note: str = ""
    attempts: int | None = None
    status: str | None = None


def load_cases() -> list[dict[str, Any]]:
    text = resources.files("readquest.evals").joinpath("golden.yaml").read_text("utf-8")
    return list(yaml.safe_load(text)["cases"])


def _request(case: dict[str, Any]) -> StoryRequest:
    return StoryRequest(
        level=int(case["level"]),
        target_gpcs=list(case.get("targets", [])),
        child_name=case.get("name"),
        interests=list(case.get("interests", [])),
    )


def run_fixtures(cases: list[dict[str, Any]]) -> list[Row]:
    cur = load_curriculum()
    rows = []
    for c in cases:
        req = _request(c)
        story = c["story"]
        report = evaluate_story(
            story["title"],
            [s for page in story["pages"] for s in page],
            Decoder(cur, req.level, extra_allowed=special_words(req)),
            target_gpcs=req.target_gpcs,
        )
        expect_pass = c["expect"] == "pass"
        ok = report.passed == expect_pass
        note = ""
        if ok and not expect_pass and (marker := FAILURE_MARKERS.get(c.get("fails_on", ""))):
            ok = any(marker in f for f in report.failures)
            note = "" if ok else f"failed, but not on {c['fails_on']}"
        rows.append(Row(c["id"], req.level, c["expect"], report, ok, note))
    return rows


async def run_generation(
    cases: list[dict[str, Any]], llm: StoryLLM, moderator: Moderator
) -> list[Row]:
    cur = load_curriculum()
    rows = []
    for c in cases:
        if c["expect"] != "pass":
            continue  # negative fixtures only make sense in fixtures mode
        out = await generate_story(curriculum=cur, req=_request(c), llm=llm, moderator=moderator)
        rows.append(
            Row(
                c["id"],
                int(c["level"]),
                "generate",
                out.report,
                out.status == "passed",
                attempts=out.attempts,
                status=out.status,
            )
        )
    return rows


def render(rows: list[Row], mode: str) -> str:
    lines = [
        f"# Story eval report ({mode})",
        "",
        "| case | level | expect | verdict | ok | decodable | words | avg sent "
        "| FK grade | TTR | attempts | failures |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        m = r.report.metrics
        verdict = "pass" if r.report.passed else "fail"
        fails = "; ".join(r.report.failures)[:160].replace("|", "/") or "-"
        lines.append(
            f"| {r.case_id} | {r.level} | {r.expect} | {verdict} | {'✅' if r.ok else '❌'} "
            f"| {m['decodable_ratio']:.0%} | {m['word_count']} | {m['avg_sentence_words']} "
            f"| {m['flesch_kincaid_grade']} | {m['type_token_ratio']} "
            f"| {r.attempts if r.attempts is not None else '-'} "
            f"| {fails}{' — ' + r.note if r.note else ''} |"
        )
    passed = sum(r.ok for r in rows)
    lines += ["", f"**{passed}/{len(rows)} ok**", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m readquest.evals")
    ap.add_argument("--provider", choices=["fixtures", "fake", "openai"], default="fixtures")
    ap.add_argument("--out", type=Path, default=Path("reports/evals.md"))
    ap.add_argument("--min-pass-rate", type=float, default=0.8)
    args = ap.parse_args(argv)

    cases = load_cases()
    if args.provider == "fixtures":
        rows = run_fixtures(cases)
        gate_ok = all(r.ok for r in rows)
    else:
        if args.provider == "openai":
            from readquest.config import get_settings
            from readquest.providers import openai_client
            from readquest.stories.llm import OpenAIStoryLLM
            from readquest.stories.safety import OpenAIModerator

            s = get_settings()
            client = openai_client(s)
            llm: StoryLLM = OpenAIStoryLLM(client, s.openai_story_model)
            moderator: Moderator = OpenAIModerator(
                client, s.openai_moderation_model, fallback=BlocklistModerator()
            )
        else:
            llm, moderator = FakeStoryLLM(), BlocklistModerator()
        rows = asyncio.run(run_generation(cases, llm, moderator))
        rate = sum(r.ok for r in rows) / len(rows) if rows else 0.0
        gate_ok = rate >= args.min_pass_rate

    report = render(rows, args.provider)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(report)
    print(f"gate: {'PASS' if gate_ok else 'FAIL'} -> {args.out}")
    return 0 if gate_ok else 1


if __name__ == "__main__":
    sys.exit(main())
