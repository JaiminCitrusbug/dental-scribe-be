"""Knowledge base ingestion: parse markdown -> chunk by section -> embed -> store.

Idempotent per document (re-ingest replaces a document's chunks). Uses the
configured LLM embedder (StubLLM in TEST, OpenAI in ACTIVE) - re-run after adding
an OpenAI key to get real semantic embeddings.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.knowledge_base.services import KbDomainServices
from src.infrastructure.llm import get_llm_service
from src.utils.logging_config import get_logger

logger = get_logger()

_FRONT_MATTER = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.DOTALL)


def _parse_markdown(text: str) -> tuple[dict, list[tuple[str, str]]]:
    front: dict = {}
    body = text
    match = _FRONT_MATTER.match(text)
    if match:
        fm_text, body = match.group(1), match.group(2)
        proc = re.search(r"^procedure:\s*(.+)$", fm_text, re.MULTILINE)
        title = re.search(r"^title:\s*(.+)$", fm_text, re.MULTILINE)
        url = re.search(r"url:\s*(.+)$", fm_text, re.MULTILINE)
        name = re.search(r"name:\s*(.+)$", fm_text, re.MULTILINE)
        front = {
            "procedure": proc.group(1).strip() if proc else None,
            "title": title.group(1).strip() if title else None,
            "source_url": url.group(1).strip() if url else None,
            "source_name": name.group(1).strip() if name else None,
        }

    sections: list[tuple[str, str]] = []
    current_title: str | None = None
    current_lines: list[str] = []
    for line in body.splitlines():
        if line.startswith("## "):
            if current_title:
                sections.append((current_title, "\n".join(current_lines).strip()))
            current_title = line[3:].strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_title:
        sections.append((current_title, "\n".join(current_lines).strip()))
    return front, sections


async def ingest_directory(session: AsyncSession, directory: str) -> dict:
    kb = KbDomainServices(session)
    llm = get_llm_service()
    files = sorted(Path(directory).glob("*.md"))

    total_docs = 0
    total_chunks = 0
    for path in files:
        text = path.read_text(encoding="utf-8")
        front, sections = _parse_markdown(text)
        title = front.get("title") or path.stem
        procedure = front.get("procedure")
        source_url = front.get("source_url")

        doc = await kb.upsert_document(procedure, title, front.get("source_name"), source_url)
        await kb.delete_chunks_for_document(doc.id)

        contents: list[str] = []
        section_names: list[str] = []
        for section, body in sections:
            if not body:
                continue
            contents.append(f"{section}\n{body}")
            section_names.append(section)

        if not contents:
            continue

        embeddings = await llm.embed(contents)
        for content, section, embedding in zip(contents, section_names, embeddings):
            citation = f"{title} - {section}"
            if source_url:
                citation += f" ({source_url})"
            content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            await kb.add_chunk(
                kb_document_id=doc.id,
                procedure=procedure,
                section=section,
                content=content,
                embedding=embedding,
                citation=citation[:512],
                content_hash=content_hash,
                token_count=len(content.split()),
            )
            total_chunks += 1
        total_docs += 1
        logger.info("Ingested %s (%d chunks)", title, len(contents))

    await session.commit()
    return {"documents": total_docs, "chunks": total_chunks}
