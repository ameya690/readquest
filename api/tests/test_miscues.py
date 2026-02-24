import time

from readquest.asr.base import AsrWord, Transcript
from readquest.phonics.curriculum import load_curriculum
from readquest.phonics.decodability import Decoder
from readquest.scoring.align import Op, align
from readquest.scoring.miscues import Kind, score_utterance

EXPECTED = "The cat sat on the mat."


def heard(spec: str, step: float = 0.4) -> Transcript:
    words, t = [], 0.0
    for w in spec.split():
        if w.startswith("~"):
            t += float(w[1:])
            continue
        words.append(AsrWord(w, round(t, 3), round(t + 0.3, 3)))
        t += step
    return Transcript(words=words, model="test")


def kinds(spec: str) -> list[tuple[str | None, str]]:
    s = score_utterance(EXPECTED, heard(spec))
    return [(r.expected or r.heard, r.kind.value) for r in s.results if r.kind is not Kind.CORRECT]


def test_perfect_read() -> None:
    s = score_utterance(EXPECTED, heard("the cat sat on the mat"))
    assert s.accuracy == 1.0 and s.errors == 0 and s.words_correct == 6
    assert all(r.kind is Kind.CORRECT for r in s.results)


def test_substitution_and_omission_are_errors() -> None:
    s = score_utterance(EXPECTED, heard("the cap sat on mat"))
    assert kinds("the cap sat on mat") == [("cat", "substitution"), ("the", "omission")]
    assert s.errors == 2 and s.accuracy == round(1 - 2 / 6, 4)


def test_insertion_does_not_lower_accuracy() -> None:
    s = score_utterance(EXPECTED, heard("the cat sat on the big mat"))
    assert ("big", "insertion") in kinds("the cat sat on the big mat")
    assert s.accuracy == 1.0


def test_repetition() -> None:
    assert kinds("the the cat sat on the mat") == [("the", "repetition")]


def test_self_correction_merges_the_attempt() -> None:
    s = score_utterance(EXPECTED, heard("the cap cat sat on the mat"))
    cat = next(r for r in s.results if r.expected == "cat")
    assert cat.kind is Kind.SELF_CORRECTION and cat.attempts == ["cap"]
    assert len(s.results) == 6 and s.accuracy == 1.0


def test_hesitation_from_timestamps() -> None:
    s = score_utterance(EXPECTED, heard("the cat ~3.5 sat on the mat"), hesitation_s=3.0)
    sat = next(r for r in s.results if r.expected == "sat")
    assert sat.kind is Kind.HESITATION and sat.gap_s is not None and sat.gap_s >= 3.0
    assert s.accuracy == 1.0


def test_homophones_and_numbers_count_as_correct() -> None:
    s = score_utterance("I see two dogs.", heard("i sea 2 dogs"))
    assert s.accuracy == 1.0


def test_alignment_prefers_sound_alike_substitution() -> None:
    ops = align(["the", "big", "dog"], ["the", "pig", "dog"])
    assert [o.op for o in ops] == [Op.MATCH, Op.SUB, Op.MATCH]


def test_gpcs_attached_for_mastery() -> None:
    s = score_utterance(
        EXPECTED, heard("the cat sat on the mat"), decoder=Decoder(load_curriculum(), 3)
    )
    cat = next(r for r in s.results if r.expected == "cat")
    assert cat.gpc_ids == ["c:K", "a:AE", "t:T"]


def test_wcpm() -> None:
    s = score_utterance(EXPECTED, heard("the cat sat on the mat", step=0.5))
    assert s.reading_s == 2.8
    assert s.wcpm == round(6 / (2.8 / 60), 1)


def test_scoring_is_well_inside_the_latency_budget() -> None:
    """Alignment + classification must leave the <1 s budget to ASR."""
    sentence = " ".join(["the cat sat on the mat and the dog ran to the big red log"] * 2)
    spec = sentence.replace("dog", "dot").replace("big", "")
    s0 = time.perf_counter()
    for _ in range(20):
        score_utterance(sentence, heard(spec), decoder=Decoder(load_curriculum(), 5))
    per_call_ms = (time.perf_counter() - s0) * 1000 / 20
    assert per_call_ms < 50, per_call_ms
