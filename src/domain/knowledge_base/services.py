"""Knowledge base domain services - document/chunk persistence + vector search."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.knowledge_base.models import KbChunk, KbDocument


class KbDomainServices:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_document(
        self,
        procedure: str | None,
        title: str,
        source_name: str | None,
        source_url: str | None,
    ) -> KbDocument:
        existing = (
            await self.session.execute(select(KbDocument).where(KbDocument.title == title))
        ).scalar_one_or_none()
        if existing is not None:
            existing.procedure = procedure
            existing.source_name = source_name
            existing.source_url = source_url
            existing.status = "approved"
            await self.session.flush()
            return existing
        doc = KbDocument(
            procedure=procedure,
            title=title,
            source_name=source_name,
            source_url=source_url,
            status="approved",
        )
        self.session.add(doc)
        await self.session.flush()
        return doc

    async def delete_chunks_for_document(self, document_id: uuid.UUID) -> None:
        await self.session.execute(
            delete(KbChunk).where(KbChunk.kb_document_id == document_id)
        )

    async def add_chunk(
        self,
        kb_document_id: uuid.UUID,
        procedure: str | None,
        section: str | None,
        content: str,
        embedding: list[float],
        citation: str | None,
        content_hash: str,
        token_count: int | None = None,
    ) -> KbChunk:
        chunk = KbChunk(
            kb_document_id=kb_document_id,
            procedure=procedure,
            section=section,
            content=content,
            embedding=embedding,
            citation=citation,
            content_hash=content_hash,
            token_count=token_count,
        )
        self.session.add(chunk)
        await self.session.flush()
        return chunk

    async def count_chunks(self) -> int:
        total = await self.session.scalar(select(func.count()).select_from(KbChunk))
        return int(total or 0)

    async def get_chunks_by_procedure(self, procedure: str) -> list[KbChunk]:
        result = await self.session.execute(
            select(KbChunk).where(
                KbChunk.procedure == procedure, KbChunk.is_active.is_(True)
            )
        )
        return list(result.scalars().all())

    async def list_documents(self) -> list[KbDocument]:
        result = await self.session.execute(
            select(KbDocument)
            .where(KbDocument.is_active.is_(True))
            .order_by(KbDocument.title.asc())
        )
        return list(result.scalars().all())

    async def get_document(self, document_id: uuid.UUID) -> KbDocument | None:
        return await self.session.get(KbDocument, document_id)

    async def get_chunks_for_document(self, document_id: uuid.UUID) -> list[KbChunk]:
        result = await self.session.execute(
            select(KbChunk).where(
                KbChunk.kb_document_id == document_id, KbChunk.is_active.is_(True)
            )
        )
        return list(result.scalars().all())

    async def count_chunks_by_document(self) -> dict[uuid.UUID, int]:
        result = await self.session.execute(
            select(KbChunk.kb_document_id, func.count())
            .where(KbChunk.is_active.is_(True))
            .group_by(KbChunk.kb_document_id)
        )
        return {row[0]: int(row[1]) for row in result.all()}

    async def search(
        self, query_embedding: list[float], procedure: str | None = None, k: int = 6
    ) -> list[tuple[KbChunk, float]]:
        """Return (chunk, similarity) ordered by cosine similarity desc."""
        distance = KbChunk.embedding.cosine_distance(query_embedding).label("distance")
        stmt = select(KbChunk, distance).where(KbChunk.is_active.is_(True))
        if procedure:
            stmt = stmt.where(KbChunk.procedure.in_([procedure, "general"]))
        stmt = stmt.order_by(distance).limit(k)
        rows = (await self.session.execute(stmt)).all()
        return [(row[0], 1.0 - float(row[1])) for row in rows]
