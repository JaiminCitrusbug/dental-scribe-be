"""Knowledge base ORM models (pgvector). Map to `kb_documents` and `kb_chunks`.

Procedure is stored as a slug string (matching scribe_sessions.procedure_type)
for simple filtered retrieval.
"""

from __future__ import annotations

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from config.env_config import settings
from src.utils.custom_models import ActivityTracking


class KbDocument(ActivityTracking):
    __tablename__ = "kb_documents"

    procedure: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="approved")
    kb_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class KbChunk(ActivityTracking):
    __tablename__ = "kb_chunks"

    kb_document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    procedure: Mapped[str | None] = mapped_column(String(120), nullable=True)
    section: Mapped[str | None] = mapped_column(String(80), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embedding_dimensions))
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    citation: Mapped[str | None] = mapped_column(String(512), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        Index("idx_kb_chunks_kb_document_id", "kb_document_id"),
        Index("idx_kb_chunks_procedure", "procedure"),
        Index(
            "idx_kb_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
