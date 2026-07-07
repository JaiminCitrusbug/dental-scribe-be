"""ACTIVE LLM flow: OpenAI chat completions + embeddings (async, lazy-imported)."""

from config.env_config import settings
from src.infrastructure.llm.base import LLMService


class OpenAILLM(LLMService):
    def __init__(self) -> None:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when ACTIVE_ENV=ACTIVE.")
        from openai import AsyncOpenAI  # lazy import

        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._chat_model = settings.openai_model
        self._embed_model = settings.embedding_model

    async def complete(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 1000,
        json_mode: bool = False,
    ) -> str:
        kwargs: dict = {
            "model": self._chat_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = await self._client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.embeddings.create(
            model=self._embed_model, input=texts
        )
        return [item.embedding for item in response.data]
