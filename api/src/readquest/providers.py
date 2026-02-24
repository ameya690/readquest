"""Pick concrete ASR / LLM / moderation backends from settings."""

from __future__ import annotations

from functools import cache

from openai import AsyncOpenAI

from readquest.asr.base import Transcriber
from readquest.asr.fake import FakeTranscriber
from readquest.config import Provider, Settings, get_settings
from readquest.stories.llm import FakeStoryLLM, OpenAIStoryLLM, StoryLLM
from readquest.stories.safety import BlocklistModerator, Moderator, OpenAIModerator


class MissingCredentialsError(RuntimeError):
    pass


def openai_client(settings: Settings) -> AsyncOpenAI:
    key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
    try:
        # Falls back to the standard OPENAI_API_KEY environment variable.
        return AsyncOpenAI(
            api_key=key, base_url=settings.openai_base_url, timeout=settings.openai_timeout_s
        )
    except Exception as e:  # openai raises OpenAIError when no key is found
        raise MissingCredentialsError(
            "provider=openai needs OPENAI_API_KEY (or READQUEST_OPENAI_API_KEY)"
        ) from e


@cache
def get_transcriber() -> Transcriber:
    s = get_settings()
    match s.effective_asr_provider:
        case Provider.OPENAI:
            from readquest.asr.openai_whisper import OpenAIWhisperTranscriber

            return OpenAIWhisperTranscriber(openai_client(s), s.openai_transcribe_model)
        case Provider.LOCAL:
            from readquest.asr.local_whisper import LocalWhisperTranscriber

            return LocalWhisperTranscriber(
                s.whisper_model, s.whisper_device, s.whisper_compute_type
            )
        case _:
            return FakeTranscriber()


@cache
def get_story_llm() -> StoryLLM:
    s = get_settings()
    if s.effective_llm_provider is Provider.OPENAI:
        return OpenAIStoryLLM(openai_client(s), s.openai_story_model)
    return FakeStoryLLM()


@cache
def get_moderator() -> Moderator:
    s = get_settings()
    local = BlocklistModerator.default()
    if s.effective_llm_provider is Provider.OPENAI:
        return OpenAIModerator(openai_client(s), s.openai_moderation_model, fallback=local)
    return local
