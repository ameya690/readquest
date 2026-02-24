"""Runtime configuration, read from environment variables (prefix ``READQUEST_``)."""

from __future__ import annotations

from enum import StrEnum
from functools import cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Provider(StrEnum):
    FAKE = "fake"  # deterministic, offline; used by tests and demos
    LOCAL = "local"  # local faster-whisper for ASR; LLM falls back to fake
    OPENAI = "openai"  # OpenAI Whisper + OpenAI chat models (needs OPENAI_API_KEY)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="READQUEST_", env_file=".env", extra="ignore")

    provider: Provider = Provider.FAKE
    asr_provider: Provider | None = None  # overrides `provider` for ASR only
    llm_provider: Provider | None = None  # overrides `provider` for stories only

    database_url: str = "postgresql+asyncpg://readquest:readquest@localhost:5432/readquest"

    jwt_secret: SecretStr = SecretStr("dev-only-change-me-dev-only-change-me")
    jwt_ttl_minutes: int = 60 * 24 * 7

    # OpenAI. The key is read from OPENAI_API_KEY (standard SDK variable) if unset here.
    openai_api_key: SecretStr | None = Field(default=None)
    openai_base_url: str | None = None
    openai_transcribe_model: str = "whisper-1"
    openai_story_model: str = "gpt-4.1-mini"
    openai_moderation_model: str = "omni-moderation-latest"
    openai_timeout_s: float = 20.0

    # Local Whisper (pip install 'readquest[local-asr]').
    whisper_model: str = "distil-small.en"
    whisper_device: str = "auto"  # "cpu", "cuda", "auto"
    whisper_compute_type: str = "int8"

    # Scoring
    hesitation_s: float = 3.0
    max_utterance_s: float = 30.0

    # Story pipeline
    story_max_attempts: int = 3
    story_prompt_version: str = "v1"

    # Experiment: share of new children who see the progress map (0..1).
    progress_map_rollout: float = 0.5

    cors_origins: list[str] = ["*"]

    @property
    def effective_asr_provider(self) -> Provider:
        return self.asr_provider or self.provider

    @property
    def effective_llm_provider(self) -> Provider:
        p = self.llm_provider or self.provider
        # There is no local LLM adapter; "local" means local ASR + fake stories.
        return Provider.FAKE if p is Provider.LOCAL else p


@cache
def get_settings() -> Settings:
    return Settings()
