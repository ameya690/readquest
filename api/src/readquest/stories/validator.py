"""Readability and decodability evaluation for a story draft.

Runs on every story, from any provider. A story *passes* only if every gate
holds; the failure messages are written to be fed straight back to the LLM
in the repair prompt.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from readquest.phonics.decodability import Decoder, syllable_count, tokenize
from readquest.stories.safety import BlocklistModerator, ModerationResult


@dataclass(frozen=True, slots=True)
class Band:
    words: tuple[int, int]
    max_sentence_words: int
    max_word_syllables: int


def band_for_level(level: int) -> Band:
    if level <= 4:
        return Band(words=(12, 60), max_sentence_words=8, max_word_syllables=2)
    if level <= 10:
        return Band(words=(20, 120), max_sentence_words=10, max_word_syllables=2)
    return Band(words=(30, 200), max_sentence_words=12, max_word_syllables=3)


@dataclass(frozen=True, slots=True)
class Gates:
    min_decodable_ratio: float = 0.95
    min_hits_per_target: int = 2


@dataclass
class EvalReport:
    passed: bool
    failures: list[str]
    metrics: dict[str, Any]
    target_gpcs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def flesch_kincaid_grade(sentences: Sequence[Sequence[str]]) -> float:
    words = [w for s in sentences for w in s]
    if not words or not sentences:
        return 0.0
    syllables = sum(syllable_count(w) for w in words)
    return round(0.39 * len(words) / len(sentences) + 11.8 * syllables / len(words) - 15.59, 2)


def evaluate_story(
    title: str,
    sentences: Iterable[str],
    decoder: Decoder,
    *,
    target_gpcs: Sequence[str] = (),
    gates: Gates = Gates(),
    moderation: ModerationResult | None = None,
) -> EvalReport:
    sents = [tokenize(s) for s in sentences]
    sents = [s for s in sents if s]
    words = [w for s in sents for w in s] + tokenize(title)
    band = band_for_level(decoder.level)
    failures: list[str] = []

    analyses = [decoder.analyze(w) for w in words]
    bad = sorted({a.word.lower() for a in analyses if not a.ok})
    ok_count = sum(1 for a in analyses if a.ok)
    ratio = ok_count / len(analyses) if analyses else 0.0
    if ratio < gates.min_decodable_ratio:
        failures.append(
            f"Only {ratio:.0%} of words are decodable at level {decoder.level} "
            f"(need {gates.min_decodable_ratio:.0%}). Replace: {', '.join(bad[:20])}."
        )

    gpc_hits: Counter[str] = Counter()
    for a in analyses:
        gpc_hits.update(a.gpcs)
    target_hits = {t: gpc_hits.get(t, 0) for t in target_gpcs}
    weak_targets = [t for t, n in target_hits.items() if n < gates.min_hits_per_target]
    if weak_targets:
        failures.append(
            "Use more words that practise: "
            + ", ".join(f"'{t.split(':')[0]}' ({target_hits[t]} so far)" for t in weak_targets)
            + f". Each needs at least {gates.min_hits_per_target}."
        )

    n_words = len(words)
    if not band.words[0] <= n_words <= band.words[1]:
        failures.append(f"Story has {n_words} words; aim for {band.words[0]}-{band.words[1]}.")

    sentence_lengths = [len(s) for s in sents]
    too_long = [" ".join(s) for s in sents if len(s) > band.max_sentence_words]
    if too_long:
        failures.append(
            f"Sentences must be at most {band.max_sentence_words} words. Shorten: "
            + " | ".join(too_long[:3])
        )

    long_words = sorted(
        {w.lower() for w in words if syllable_count(w) > band.max_word_syllables}
        - {a.word.lower() for a in analyses if a.sight_word or a.allowed_extra}
    )
    if long_words:
        failures.append(
            f"Words must have at most {band.max_word_syllables} syllables: {', '.join(long_words)}."
        )

    mod = moderation or BlocklistModerator.default().check_sync(" ".join(words))
    if mod.flagged:
        failures.append("Content not suitable for young children: " + "; ".join(mod.reasons))

    lowered = [w.lower() for w in words]
    metrics: dict[str, Any] = {
        "level": decoder.level,
        "word_count": n_words,
        "sentence_count": len(sents),
        "decodable_ratio": round(ratio, 4),
        "non_decodable": bad,
        "target_hits": target_hits,
        "avg_sentence_words": round(sum(sentence_lengths) / len(sents), 2) if sents else 0.0,
        "max_sentence_words": max(sentence_lengths, default=0),
        "max_word_syllables": max((syllable_count(w) for w in words), default=0),
        "type_token_ratio": round(len(set(lowered)) / len(lowered), 3) if lowered else 0.0,
        # Reported, not gated: FK is calibrated on adult prose and says little
        # about decodable text, but it is a familiar sanity number.
        "flesch_kincaid_grade": flesch_kincaid_grade(sents),
        "moderation": {"flagged": mod.flagged, "source": mod.source, "reasons": list(mod.reasons)},
    }
    return EvalReport(
        passed=not failures, failures=failures, metrics=metrics, target_gpcs=list(target_gpcs)
    )
