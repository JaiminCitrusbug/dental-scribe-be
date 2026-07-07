"""Resolve the transcription implementation from ACTIVE_ENV in exactly one place."""

from functools import lru_cache

from config.env_config import settings
from src.infrastructure.transcription.base import TranscriptionService


@lru_cache
def get_transcription_service() -> TranscriptionService:
    if settings.flow_for("transcription") == "ACTIVE":
        from src.infrastructure.transcription.deepgram_client import DeepgramTranscription

        return DeepgramTranscription()
    from src.infrastructure.transcription.mock import MockTranscription

    return MockTranscription()
