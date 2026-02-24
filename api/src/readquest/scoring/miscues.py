"""Turn an alignment into running-record style word results.

Kinds follow the running-record convention teachers use:

* ``substitution`` and ``omission`` are **errors** (lower accuracy);
* ``insertion``, ``repetition``, ``self_correction`` and ``hesitation`` are
  recorded for the teacher/parent view but **do not** lower accuracy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from readquest.asr.base import AsrWord, Transcript
from readquest.phonics.decodability import Decoder, tokenize
from readquest.scoring.align import Op, align, looks_like_attempt, normalize

DEFAULT_HESITATION_S = 3.0
REPETITION_WINDOW = 3


class Kind(StrEnum):
    CORRECT = "correct"
    SUBSTITUTION = "substitution"
    OMISSION = "omission"
    INSERTION = "insertion"
    REPETITION = "repetition"
    SELF_CORRECTION = "self_correction"
    HESITATION = "hesitation"


ERROR_KINDS = frozenset({Kind.SUBSTITUTION, Kind.OMISSION})
READ_CORRECTLY = frozenset({Kind.CORRECT, Kind.SELF_CORRECTION, Kind.HESITATION})


@dataclass(slots=True)
class WordResult:
    position: int
    kind: Kind
    expected: str | None
    expected_index: int | None
    heard: str | None
    start_s: float | None = None
    end_s: float | None = None
    gap_s: float | None = None
    attempts: list[str] = field(default_factory=list)
    gpc_ids: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ScoredUtterance:
    expected_text: str
    transcript_text: str
    results: list[WordResult]
    expected_count: int
    errors: int
    words_correct: int
    accuracy: float
    reading_s: float | None

    @property
    def wcpm(self) -> float | None:
        """Words correct per minute for this utterance."""
        if not self.reading_s or self.reading_s <= 0:
            return None
        return round(self.words_correct / (self.reading_s / 60.0), 1)


def score_utterance(
    expected_text: str,
    transcript: Transcript,
    *,
    decoder: Decoder | None = None,
    hesitation_s: float = DEFAULT_HESITATION_S,
) -> ScoredUtterance:
    expected_raw = tokenize(expected_text)
    expected = [normalize(w) for w in expected_raw]
    hyp_words: list[AsrWord] = [w for w in transcript.words if normalize(w.text)]
    heard = [normalize(w.text) for w in hyp_words]
    ops = align(expected, heard)

    results: list[WordResult] = []
    pending_attempts: list[tuple[int, str]] = []  # (results index, word) of fresh insertions
    prev_end: float | None = None

    for op in ops:
        hw = hyp_words[op.hyp_idx] if op.hyp_idx is not None else None
        if op.op is Op.INS:
            assert hw is not None and op.hyp_idx is not None
            results.append(
                WordResult(
                    position=len(results),
                    kind=Kind.INSERTION,
                    expected=None,
                    expected_index=None,
                    heard=heard[op.hyp_idx],
                    start_s=hw.start,
                    end_s=hw.end,
                )
            )
            pending_attempts.append((len(results) - 1, heard[op.hyp_idx]))
            prev_end = hw.end
            continue

        assert op.exp_idx is not None
        exp = expected[op.exp_idx]
        if op.op is Op.DEL:
            results.append(
                WordResult(len(results), Kind.OMISSION, expected_raw[op.exp_idx], op.exp_idx, None)
            )
            pending_attempts.clear()
            continue

        assert hw is not None and op.hyp_idx is not None
        gap = None if prev_end is None else round(max(0.0, hw.start - prev_end), 3)
        kind = Kind.CORRECT if op.op is Op.MATCH else Kind.SUBSTITUTION
        attempts: list[str] = []
        if kind is Kind.CORRECT and pending_attempts:
            # "c-cap... cat": earlier tries that sound like this word are a
            # self-correction, not separate insertions.
            tries = [(ri, w) for ri, w in pending_attempts if looks_like_attempt(exp, w)]
            if tries:
                kind = Kind.SELF_CORRECTION
                attempts = [w for _, w in tries]
                drop = {ri for ri, _ in tries}
                results = [r for k, r in enumerate(results) if k not in drop]
                for k, r in enumerate(results):
                    r.position = k
        if kind is Kind.CORRECT and gap is not None and gap >= hesitation_s:
            kind = Kind.HESITATION
        pending_attempts.clear()
        results.append(
            WordResult(
                position=len(results),
                kind=kind,
                expected=expected_raw[op.exp_idx],
                expected_index=op.exp_idx,
                heard=heard[op.hyp_idx],
                start_s=hw.start,
                end_s=hw.end,
                gap_s=gap,
                attempts=attempts,
            )
        )
        prev_end = hw.end

    _mark_repetitions(results, expected)

    if decoder is not None:
        for r in results:
            if r.expected is not None:
                r.gpc_ids = list(decoder.analyze(r.expected).gpcs)

    n_expected = len(expected)
    errors = sum(1 for r in results if r.kind in ERROR_KINDS)
    correct = sum(1 for r in results if r.kind in READ_CORRECTLY)
    timed = [w for w in hyp_words if w.end > w.start]
    reading_s = (timed[-1].end - timed[0].start) if timed else None
    accuracy = 1.0 if n_expected == 0 else max(0.0, 1.0 - errors / n_expected)
    return ScoredUtterance(
        expected_text=expected_text,
        transcript_text=transcript.text,
        results=results,
        expected_count=n_expected,
        errors=errors,
        words_correct=correct,
        accuracy=round(accuracy, 4),
        reading_s=round(reading_s, 3) if reading_s is not None else None,
    )


def _mark_repetitions(results: list[WordResult], expected: list[str]) -> None:
    """An inserted word that repeats a nearby expected word is a repetition."""
    last_exp_idx = -1
    for r in results:
        if r.expected_index is not None:
            last_exp_idx = r.expected_index
            continue
        if r.kind is not Kind.INSERTION or r.heard is None:
            continue
        lo = max(0, last_exp_idx - REPETITION_WINDOW + 1)
        hi = min(len(expected), last_exp_idx + 2)
        if r.heard in expected[lo:hi]:
            r.kind = Kind.REPETITION
