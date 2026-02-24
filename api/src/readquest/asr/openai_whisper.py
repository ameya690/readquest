"""OpenAI Whisper API backend (needs OPENAI_API_KEY).

Uses ``verbose_json`` with ``timestamp_granularities=["word"]`` so each word
comes back with start/end times.
"""

from __future__ import annotations

from typing import Any

from openai import APIError, AsyncOpenAI

from readquest.asr.base import AsrWord, Transcript, TranscriptionError


class OpenAIWhisperTranscriber:
    name = "openai"

    def __init__(self, client: AsyncOpenAI, model: str = "whisper-1") -> None:
        self._client = client
        self._model = model

    async def transcribe(self, audio_wav: bytes, *, expected_text: str | None = None) -> Transcript:
        # expected_text is intentionally NOT sent as `prompt`: it would bias
        # Whisper toward the correct words and mask the child's miscues.
        try:
            resp: Any = await self._client.audio.transcriptions.create(
                model=self._model,
                file=("utterance.wav", audio_wav, "audio/wav"),
                language="en",
                temperature=0.0,
                response_format="verbose_json",
                timestamp_granularities=["word"],
            )
        except APIError as e:
            raise TranscriptionError(f"OpenAI transcription failed: {e}") from e

        words = [
            AsrWord(text=str(w.word).strip(), start=float(w.start), end=float(w.end))
            for w in (getattr(resp, "words", None) or [])
        ]
        return Transcript(
            words=words,
            model=self._model,
            duration_s=float(getattr(resp, "duration", 0.0) or 0.0) or None,
            text=str(getattr(resp, "text", "")),
        )
