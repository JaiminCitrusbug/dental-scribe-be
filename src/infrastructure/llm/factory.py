"""Resolve the LLM implementation from ACTIVE_ENV in exactly one place."""

from functools import lru_cache

from config.env_config import settings
from src.infrastructure.llm.base import LLMService


@lru_cache
def get_llm_service() -> LLMService:
    if settings.flow_for("llm") == "ACTIVE":
        from src.infrastructure.llm.openai_client import OpenAILLM

        return OpenAILLM()
    from src.infrastructure.llm.stub import StubLLM

    return StubLLM()
