"""Knowledge base retrieval: embed the query and fetch grounded context."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.knowledge_base.services import KbDomainServices
from src.infrastructure.llm import get_llm_service


class KbRetrievalService:
    def __init__(self, session: AsyncSession) -> None:
        self.kb = KbDomainServices(session)
        self.llm = get_llm_service()

    async def retrieve(self, procedure: str | None, query_text: str, k: int = 6) -> dict:
        embedding = (await self.llm.embed([query_text]))[0]
        results = await self.kb.search(embedding, procedure=procedure, k=k)
        chunks = [
            {
                "content": chunk.content,
                "citation": chunk.citation,
                "section": chunk.section,
                "procedure": chunk.procedure,
                "similarity": round(similarity, 4),
            }
            for chunk, similarity in results
        ]
        max_similarity = max((c["similarity"] for c in chunks), default=0.0)
        return {
            "chunks": chunks,
            "max_similarity": max_similarity,
            "num_chunks": len(chunks),
        }
