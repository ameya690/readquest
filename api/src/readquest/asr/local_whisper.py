"""Local Whisper via faster-whisper (CTranslate2). No API key needed.

This is the backend that makes "<1 s from end of utterance to feedback"
realistic: a sentence-length clip (~3-6 s of audio) through
``distil-small.en`` with greedy decoding on a modern CPU/GPU, plus alignment,
fits the budget. ``asr_ms`` and ``scoring_ms`` are measured per request and
returned in the ``Server-Timing`` header so the claim is checkable.

Install with ``uv sync --extra local-asr``. The model weights are downloaded
from Hugging Face on first use.
"""

from __future__ import annotations

import asyncio
import io
from typing import Any

from readquest.asr.base import AsrWord, Transcript, TranscriptionError


class LocalWhisperTranscriber:
    name = "local"

    def __init__(self, model: str, device: str = "auto", compute_type: str = "int8") -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:  # pragma: no cover - depends on optional extra
            raise RuntimeError(
                "faster-whisper is not installed; run `uv sync --extra local-asr`"
            ) from e
        self._model_name = model
        self._model: Any = WhisperModel(model, device=device, compute_type=compute_type)
        # CTranslate2 releases the GIL but a single model isn't re-entrant.
        self._lock = asyncio.Lock()

    async def transcribe(self, audio_wav: bytes, *, expected_text: str | None = None) -> Transcript:
        async with self._lock:
            try:
                return await asyncio.to_thread(self._run, audio_wav)
            except Exception as e:
                raise TranscriptionError(f"local whisper failed: {e}") from e

    def _run(self, audio_wav: bytes) -> Transcript:
        segments, info = self._model.transcribe(
            io.BytesIO(audio_wav),
            language="en",
            beam_size=1,  # greedy: fastest, and kids' sentences are short
            temperature=0.0,
            word_timestamps=True,
            condition_on_previous_text=False,
            vad_filter=False,  # the app already endpoints the utterance
        )
        words = [
            AsrWord(
                text=w.word.strip(),
                start=float(w.start),
                end=float(w.end),
                probability=float(w.probability),
            )
            for seg in segments
            for w in (seg.words or [])
        ]
        return Transcript(words=words, model=self._model_name, duration_s=float(info.duration))
