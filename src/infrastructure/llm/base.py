"""LLM adapter interface. Concrete flows: StubLLM (TEST) / OpenAILLM (ACTIVE)."""

from abc import ABC, abstractmethod


class LLMService(ABC):
    """Chat + embeddings abstraction used by summary, report, and KB services."""

    @abstractmethod
    async def complete(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 1000,
        json_mode: bool = False,
    ) -> str:
        """Return the model's text (or JSON string when json_mode=True)."""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text."""
