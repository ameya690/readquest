"""Deterministic transcriber for tests, CI and offline demos.

It "hears" the expected sentence at a steady pace. A script of miscues can be
injected (tests do this) to exercise the scoring path end to end.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass, field

from readquest.asr.base import AsrWord, Transcript
from readquest.phonics.decodability import tokenize


@dataclass
class FakeTranscriber:
    name: str = "fake"
    word_s: float = 0.35
    gap_s: float = 0.12
    # Replace the next transcript(s) with these word lists, for tests.
    scripted: list[list[str]] = field(default_factory=list)

    async def transcribe(self, audio_wav: bytes, *, expected_text: str | None = None) -> Transcript:
        words = self.scripted.pop(0) if self.scripted else tokenize(expected_text or "")
        t = 0.25
        out: list[AsrWord] = []
        for w in words:
            if w.startswith("<pause:") and w.endswith(">"):
                t += float(w[7:-1])
                continue
            out.append(
                AsrWord(text=w, start=round(t, 3), end=round(t + self.word_s, 3), probability=0.99)
            )
            t += self.word_s + self.gap_s
        return Transcript(words=out, model="fake", duration_s=_wav_duration(audio_wav) or t)


def _wav_duration(audio_wav: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(audio_wav)) as w:
            return float(w.getnframes()) / float(w.getframerate())
    except (wave.Error, EOFError):
        return None
