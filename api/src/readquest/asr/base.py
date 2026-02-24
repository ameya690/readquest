"""Speech-to-text interface.

Every backend returns word-level timestamps, which miscue detection
(hesitations, reading rate) depends on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class AsrWord:
    text: str
    start: float  # seconds from the start of the clip
    end: float
    probability: float | None = None


@dataclass(slots=True)
class Transcript:
    words: list[AsrWord]
    model: str
    duration_s: float | None = None
    text: str = field(default="")

    def __post_init__(self) -> None:
        if not self.text:
            self.text = " ".join(w.text for w in self.words)


class TranscriptionError(RuntimeError):
    """Raised when a backend fails; the API maps it to a 502."""


@runtime_checkable
class Transcriber(Protocol):
    name: str

    async def transcribe(self, audio_wav: bytes, *, expected_text: str | None = None) -> Transcript:
        """Transcribe a 16 kHz mono WAV clip.

        ``expected_text`` is used **only** by the fake backend to synthesize a
        plausible transcript. Real backends deliberately ignore it: prompting
        Whisper with the target sentence biases it toward hearing the correct
        words and hides exactly the miscues we want to catch.
        """
        ...
