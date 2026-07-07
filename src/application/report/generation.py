"""LLM-driven summary + clinical care report generation.

The transcript is the primary source of truth; the knowledge base only provides
supporting medical context (never copied verbatim). Nothing is pre-selected -
the treatments/diagnoses are inferred from the conversation.

  1. Summary  : concise bullet points of the key discussion (LLM, transcript only).
  2. Retrieve : relevant KB context by similarity to the whole conversation.
  3. Report   : the LLM analyzes the transcript (+ summary + KB context) and fills
                only the relevant clinical fields, enriched by the KB.
  4. Thin talk: too little was said -> summary only, no fabricated report.
"""

from __future__ import annotations

import json
import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from config.env_config import settings
from src.application.knowledge_base.retrieval import KbRetrievalService
from src.domain.clinic.models import Clinic
from src.domain.report.models import Report, Summary
from src.domain.report.services import ReportDomainServices
from src.domain.scribe.services import ScribeDomainServices
from src.infrastructure.llm import get_llm_service

DISCLAIMER = (
    "This report is generated to support - not replace - the clinician's professional "
    "judgement. It is informational and not a substitute for personalized medical advice."
)

SUMMARY_SYSTEM = (
    "You are a dental clinical assistant. Read the visit transcript and produce a SHORT, "
    "scannable summary as bullet points - one point per line, each line starting with '- '. "
    "Use natural language and cover only the key discussion points (why the patient came, what "
    "was found, what was done or planned, and any decisions). 3 to 6 bullets. Base it ONLY on the "
    "transcript; never add anything that was not discussed. Return ONLY the bullet lines."
)

REPORT_SYSTEM = (
    "You are a dental clinical assistant producing a structured post-visit care report. You are "
    "given the visit transcript, a summary, and reference material from a dental knowledge base.\n\n"
    "The TRANSCRIPT is the primary source of truth. Analyze it to identify the patient's concerns, "
    "symptoms, findings, procedures discussed or performed, diagnoses, and recommendations. A visit "
    "may involve MULTIPLE topics - cover all of them. Use the knowledge base ONLY to enrich and add "
    "accurate medical context to the fields; NEVER copy it verbatim and NEVER add care for anything "
    "that was not part of this conversation.\n\n"
    "Fill ONLY the fields that are relevant to what actually happened - leave a field empty (empty "
    "string or empty array) if the conversation does not support it. If the conversation is too brief "
    "or lacks clinical detail to produce a meaningful report (e.g. a request with no diagnosis, "
    "treatment, or guidance actually discussed), set has_report to false and leave the fields empty.\n\n"
    "Return ONLY a JSON object with keys: has_report (boolean), topics (array of short labels of the "
    "procedures/conditions actually discussed), chief_concern (string), assessment (string: clinical "
    "findings and diagnosis), treatment (string: what was performed or planned this visit), precautions "
    "(array), recommendations (array: next steps), offerings (array: recommended continued-care / "
    "follow-up treatments to schedule), follow_up (string: when to return, or empty), warning_signs "
    "(array). Write clearly for patients while keeping correct dental terms, specific to THIS visit."
)


class ReportGenerationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.reports = ReportDomainServices(session)
        self.scribe = ScribeDomainServices(session)
        self.retrieval = KbRetrievalService(session)
        self.llm = get_llm_service()

    def _model_name(self) -> str:
        return settings.openai_model if settings.flow_for("llm") == "ACTIVE" else "test-stub"

    async def generate(self, clinic: Clinic, session_id: uuid.UUID) -> tuple[Report, Summary]:
        scribe_session = await self.scribe.get_session(clinic.id, session_id)
        if scribe_session is None:
            raise HTTPException(status_code=404, detail="Session not found")
        transcript = (scribe_session.transcript_text or "").strip()
        if not transcript:
            raise HTTPException(
                status_code=400, detail="Session has no transcript to generate a report from."
            )

        # 1) Bullet summary (transcript only)
        summary_text = await self._summarize(transcript)
        summary = await self.reports.upsert_summary(session_id, summary_text, self._model_name())

        # Too brief for a meaningful report -> summary only.
        if len(transcript.split()) < settings.report_min_transcript_words:
            report = await self.reports.upsert_report(
                scribe_session_id=session_id,
                clinic_id=clinic.id,
                grounding_source="insufficient",
                content=None,
                max_similarity=None,
                model_name=self._model_name(),
                disclaimer=None,
            )
            return report, summary

        # 2) Retrieve KB context by similarity to the conversation (no procedure filter).
        query = f"{summary_text}\n{transcript}"
        retrieval = await self.retrieval.retrieve(
            procedure=None, query_text=query, k=settings.kb_context_chunks
        )
        chunks = retrieval["chunks"]
        max_similarity = retrieval["max_similarity"]
        kb_context = "\n\n".join(f"[{c.get('section') or 'info'}] {c['content']}" for c in chunks)
        relevant_citations = [
            c["citation"]
            for c in chunks
            if c.get("citation") and c["similarity"] >= settings.kb_similarity_low
        ]

        # 3) LLM extracts the structured clinical report.
        data = await self._generate_report_json(transcript, summary_text, kb_context)

        if not data or not data.get("has_report", False):
            content: dict | None = None
            grounding = "insufficient"
        else:
            content = {
                "chief_concern": _as_text(data.get("chief_concern")),
                "assessment": _as_text(data.get("assessment")),
                "treatment": _as_text(data.get("treatment")),
                "precautions": _as_list(data.get("precautions")),
                "recommendations": _as_list(data.get("recommendations")),
                "offerings": _as_list(data.get("offerings")),
                "follow_up": _as_text(data.get("follow_up")),
                "warning_signs": _as_list(data.get("warning_signs")),
                "citations": relevant_citations[:8],
            }
            if not _has_any_content(content):
                content, grounding = None, "insufficient"
            else:
                grounding = "kb" if max_similarity >= settings.kb_similarity_low else "llm_fallback"
                topics = _as_list(data.get("topics"))
                if topics:
                    await self.scribe.set_procedure_type(
                        scribe_session, ", ".join(topics)[:120]
                    )

        report = await self.reports.upsert_report(
            scribe_session_id=session_id,
            clinic_id=clinic.id,
            grounding_source=grounding,
            content=content,
            max_similarity=max_similarity if content else None,
            model_name=self._model_name(),
            disclaimer=DISCLAIMER if content else None,
        )
        return report, summary

    async def _summarize(self, transcript: str) -> str:
        text = await self.llm.complete(SUMMARY_SYSTEM, transcript, max_tokens=400, temperature=0.3)
        if text.startswith("[TEST LLM]") or not text.strip():
            # Deterministic bullet fallback for TEST mode.
            sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", transcript) if s.strip()]
            points = [f"- {s[:120]}" for s in sentences[:5]] or ["- Visit recorded."]
            return "\n".join(points)
        # Normalize to clean bullet lines.
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        points = [f"- {re.sub(r'^[-*]\s*', '', ln).strip()}" for ln in lines if ln.strip("-* ")]
        return "\n".join(points) if points else "- Visit recorded."

    async def _generate_report_json(
        self, transcript: str, summary: str, kb_context: str
    ) -> dict | None:
        user = (
            f"TRANSCRIPT:\n{transcript}\n\n"
            f"SUMMARY:\n{summary}\n\n"
            f"KNOWLEDGE BASE CONTEXT (supporting reference only):\n{kb_context or '(none)'}"
        )
        raw = await self.llm.complete(
            REPORT_SYSTEM, user, max_tokens=1400, temperature=0.2, json_mode=True
        )
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None


def _as_text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_list(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value if str(v).strip()]


def _has_any_content(content: dict) -> bool:
    return any(
        content.get(k)
        for k in (
            "chief_concern",
            "assessment",
            "treatment",
            "precautions",
            "recommendations",
            "offerings",
            "follow_up",
            "warning_signs",
        )
    )
