"""Knowledge base read endpoints (browse the dental care library)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from config.db_connection import get_db_session
from src.application.auth.dependencies import get_current_clinic
from src.domain.clinic.models import Clinic
from src.domain.knowledge_base.services import KbDomainServices
from src.infrastructure.custom_response import CustomResponse

router = APIRouter(prefix="/knowledge-base", tags=["knowledge-base"])

# Canonical section ordering (fuzzy keyword match) for readable display.
_ORDER_KEYWORDS: list[tuple[str, ...]] = [
    ("overview",),
    ("aftercare", "precaution"),
    ("do's", "dos", "don't"),
    ("pain", "bleeding", "swelling"),
    ("diet",),
    ("oral hygiene",),
    ("warning",),
    ("follow-up", "follow up"),
    ("offering", "recall", "continued"),
    ("faq",),
]


def _order_index(section: str | None) -> int:
    text = (section or "").lower()
    for i, keywords in enumerate(_ORDER_KEYWORDS):
        if any(k in text for k in keywords):
            return i
    return len(_ORDER_KEYWORDS)


def _section_body(content: str) -> str:
    parts = content.split("\n", 1)
    return parts[1].strip() if len(parts) > 1 else content.strip()


@router.get("/documents")
async def list_documents(
    _: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    kb = KbDomainServices(session)
    documents = await kb.list_documents()
    counts = await kb.count_chunks_by_document()
    data = [
        {
            "id": str(doc.id),
            "procedure": doc.procedure,
            "title": doc.title,
            "source_name": doc.source_name,
            "source_url": doc.source_url,
            "section_count": counts.get(doc.id, 0),
        }
        for doc in documents
    ]
    return CustomResponse.success(data, meta={"total": len(data)})


@router.get("/documents/{document_id}")
async def get_document(
    document_id: uuid.UUID,
    _: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    kb = KbDomainServices(session)
    doc = await kb.get_document(document_id)
    if doc is None or not doc.is_active:
        raise HTTPException(status_code=404, detail="Document not found")

    chunks = await kb.get_chunks_for_document(document_id)
    chunks.sort(key=lambda c: _order_index(c.section))
    sections = [
        {"section": c.section, "content": _section_body(c.content)} for c in chunks
    ]
    return CustomResponse.success(
        {
            "id": str(doc.id),
            "procedure": doc.procedure,
            "title": doc.title,
            "source_name": doc.source_name,
            "source_url": doc.source_url,
            "sections": sections,
        }
    )
