"""TEST LLM flow: deterministic canned responses + hash-based embeddings.

Exercises the same code paths as the real provider without an API key.
Embeddings are deterministic pseudo-vectors (stable per input text) so KB
retrieval can be developed end-to-end offline.
"""

import hashlib
import json
import math

from config.env_config import settings
from src.infrastructure.llm.base import LLMService


class StubLLM(LLMService):
    async def complete(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 1000,
        json_mode: bool = False,
    ) -> str:
        if json_mode:
            # Report-shaped placeholders so the two-call pipeline runs end-to-end in TEST.
            if "gap analysis" in system.lower():
                # Call B - Section 2 (missed considerations).
                return json.dumps(
                    {
                        "aftercare": ["[TEST] Aftercare step the doctor did not mention."],
                        "preventive_care": ["[TEST] Preventive recommendation (e.g. fluoride, hygiene)."],
                        "follow_up": ["[TEST] Suggested follow-up / recall visit with timing."],
                        "warning_signs": ["[TEST] Symptom that should prompt a return."],
                        "clinic_offerings": ["[TEST] Recommended service to schedule (e.g. 6-month cleaning)."],
                    }
                )
            # Call A - Section 1 (what the doctor communicated).
            return json.dumps(
                {
                    "has_report": True,
                    "topics": ["general dental care"],
                    "chief_concern": "[TEST] Reason for visit inferred from the conversation.",
                    "assessment": "[TEST] Clinical findings and assessment stated by the doctor.",
                    "treatment": "[TEST] Treatment discussed or performed during the visit.",
                    "recommendations": ["[TEST] Instruction the doctor actually gave during the visit."],
                }
            )
        return (
            "[TEST LLM] Deterministic stub response. "
            "Configure LLM_ENV=ACTIVE and OPENAI_API_KEY for real generation."
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._pseudo_embedding(t) for t in texts]

    @staticmethod
    def _pseudo_embedding(text: str) -> list[float]:
        dims = settings.embedding_dimensions
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        # Expand the 32-byte digest deterministically to `dims` floats in [-1, 1].
        raw = [
            (digest[i % len(digest)] ^ ((i * 131) & 0xFF)) / 127.5 - 1.0
            for i in range(dims)
        ]
        norm = math.sqrt(sum(v * v for v in raw)) or 1.0
        return [v / norm for v in raw]
