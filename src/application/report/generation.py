"""LLM + KB two-section care report generation.

The report's value is a transcript-vs-knowledge-base gap analysis. It has two
clearly separated sections:

  Section 1  Doctor's Recommendations       - ONLY what the doctor communicated,
                                              derived directly from the transcript.
  Section 2  Additional Recommendations     - standard-of-care guidance for the
             / Missed Considerations          identified procedures/conditions that
                                              the doctor did NOT mention, produced by
                                              comparing the transcript against the KB.

Pipeline:
  1. Summary      : concise bullet points of the discussion (LLM, transcript only).
  2. Call A       : transcript-only extraction -> topics + Section 1. No KB in
                    context, so it cannot leak KB guidance into the doctor's section.
  3. Retrieval    : topic-aware - retrieve KB guidance per identified topic, merged.
  4. Call B       : transcript + Section 1 + KB -> Section 2 (the gap). Never repeats
                    what the doctor said, never copies the KB verbatim.
  5. Thin talk    : too little discussed -> summary only, no fabricated report.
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

# Call A - transcript ONLY. Captures what the doctor actually communicated.
DOCTOR_SYSTEM = (
    "You are a dental clinical assistant. Read the visit transcript and capture ONLY what the "
    "doctor actually communicated during this consultation. This is the DOCTOR'S section - every "
    "item must come directly from the transcript. Do NOT add standard advice, do NOT infer, do NOT "
    "include anything the doctor did not actually say.\n\n"
    "A visit may cover MULTIPLE procedures or conditions - capture all of them. If the conversation "
    "is too brief or lacks any real diagnosis, treatment, or guidance to document, set has_report to "
    "false.\n\n"
    "Return ONLY a JSON object with keys: has_report (boolean); topics (array of short labels for the "
    "procedures/conditions actually discussed, e.g. \"root canal\", \"braces\", \"gum disease\"); "
    "chief_concern (string: why the patient came, as discussed); assessment (string: the findings / "
    "diagnosis the doctor stated); treatment (string: what was performed or planned this visit); "
    "recommendations (array: the specific instructions, aftercare, precautions, or follow-up the "
    "DOCTOR actually gave - empty array if none were stated). Write clearly for patients while keeping "
    "correct dental terms. Never include guidance the doctor did not mention."
)

# Call B - transcript + Section 1 + KB. Finds the MISSED considerations (the gap).
GAP_SYSTEM = (
    "You are a dental clinical assistant performing a gap analysis. You are given: the visit "
    "transcript, a structured record of what the DOCTOR ALREADY COMMUNICATED, and reference clinical "
    "guidance from a dental knowledge base for the relevant procedures/conditions.\n\n"
    "Your job is to identify ADDITIONAL RECOMMENDATIONS - clinically relevant, standard-of-care "
    "guidance for this patient's specific situation that the doctor did NOT mention. These are the "
    "MISSED considerations.\n\n"
    "Rules:\n"
    "- Compare the doctor's communicated items against the knowledge base guidance for the identified "
    "topics.\n"
    "- Include ONLY items the doctor did NOT already cover. Never repeat what the doctor said.\n"
    "- NEVER copy the knowledge base verbatim. Write natural, contextual, patient-appropriate guidance "
    "specific to THIS visit and the treatments/conditions actually involved. Reflect ALL the conditions "
    "discussed, not a single assumed pathway.\n"
    "- Reason from the transcript, the identified treatment/diagnosis, the clinical context, and the "
    "knowledge base to decide what is appropriate. Do not invent generic filler, and leave a group "
    "empty if nothing relevant is missing.\n\n"
    "Return ONLY a JSON object with these keys (each an array of strings):\n"
    "- aftercare: aftercare and precautions the doctor did not mention.\n"
    "- preventive_care: preventive measures the doctor did not mention.\n"
    "- warning_signs: symptoms that should prompt the patient to return, if not already stated.\n"
    "- follow_up: the near-term appointment needed to complete or verify the treatment performed or "
    "started this visit when it is not yet fully finished, with timing when the context supports it "
    "(empty if no completion step is needed).\n"
    "- clinic_offerings: this key is specifically about WHEN THE PATIENT SHOULD RETURN TO THE CLINIC and "
    "for what. Based on the patient's treatments and conditions, recommend the appropriate return visits "
    "- follow-up reviews, aftercare appointments, recall cleanings, ongoing monitoring, and any future "
    "procedures the clinical context indicates - each with a suggested timeframe when it can be "
    "reasonably inferred. Derive these dynamically from the clinical context and knowledge base. Do NOT "
    "put generic advice, patient education, or aftercare instructions here (those belong in "
    "aftercare/preventive_care)."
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

    async def _require_transcript(self, clinic: Clinic, session_id: uuid.UUID):
        scribe_session = await self.scribe.get_session(clinic.id, session_id)
        if scribe_session is None:
            raise HTTPException(status_code=404, detail="Session not found")
        transcript = (scribe_session.transcript_text or "").strip()
        if not transcript:
            raise HTTPException(
                status_code=400, detail="Session has no transcript to generate a report from."
            )
        return scribe_session, transcript

    async def generate(self, clinic: Clinic, session_id: uuid.UUID) -> tuple[Report, Summary]:
        scribe_session, transcript = await self._require_transcript(clinic, session_id)
        summary_text = await self._summarize(transcript)
        summary = await self.reports.upsert_summary(session_id, summary_text, self._model_name())
        report = await self._build_report(clinic, scribe_session, transcript, summary_text)
        return report, summary

    async def regenerate_summary(self, clinic: Clinic, session_id: uuid.UUID) -> Summary:
        """Re-run only the bullet summary (transcript-only)."""
        _, transcript = await self._require_transcript(clinic, session_id)
        summary_text = await self._summarize(transcript)
        return await self.reports.upsert_summary(session_id, summary_text, self._model_name())

    async def regenerate_report(
        self, clinic: Clinic, session_id: uuid.UUID
    ) -> tuple[Report, Summary]:
        """Re-run only the care report, reusing the existing summary (or making one)."""
        scribe_session, transcript = await self._require_transcript(clinic, session_id)
        summary = await self.reports.get_summary(session_id)
        if summary is None:
            summary_text = await self._summarize(transcript)
            summary = await self.reports.upsert_summary(
                session_id, summary_text, self._model_name()
            )
        report = await self._build_report(
            clinic, scribe_session, transcript, summary.content or ""
        )
        return report, summary

    async def _build_report(
        self, clinic: Clinic, scribe_session, transcript: str, summary_text: str
    ) -> Report:
        session_id = scribe_session.id

        async def summary_only() -> Report:
            return await self.reports.upsert_report(
                scribe_session_id=session_id,
                clinic_id=clinic.id,
                grounding_source="insufficient",
                content=None,
                max_similarity=None,
                model_name=self._model_name(),
                disclaimer=None,
            )

        # Too brief for a meaningful report -> summary only.
        if len(transcript.split()) < settings.report_min_transcript_words:
            return await summary_only()

        # 1) Call A - what the doctor actually communicated (Section 1) + topics.
        doc = await self._extract_doctor(transcript, summary_text)
        if not doc or not doc.get("has_report", False):
            return await summary_only()

        topics = _as_list(doc.get("topics"))
        doctor_section = {
            "chief_concern": _as_text(doc.get("chief_concern")),
            "assessment": _as_text(doc.get("assessment")),
            "treatment": _as_text(doc.get("treatment")),
            "recommendations": _as_list(doc.get("recommendations")),
        }

        # 2) Topic-aware KB retrieval (one query per topic, merged + deduped).
        chunks, max_similarity = await self._retrieve_topic_aware(
            topics, fallback_query=f"{summary_text}\n{transcript}"
        )
        kb_context = "\n\n".join(f"[{c.get('section') or 'info'}] {c['content']}" for c in chunks)
        citations = _dedupe(
            c["citation"]
            for c in chunks
            if c.get("citation") and c["similarity"] >= settings.kb_similarity_low
        )

        # 3) Call B - gap analysis against the KB (Section 2).
        gap = await self._gap_analysis(transcript, doctor_section, kb_context)
        additional = {
            "aftercare": _as_list(gap.get("aftercare")) if gap else [],
            "preventive_care": _as_list(gap.get("preventive_care")) if gap else [],
            "follow_up": _as_list(gap.get("follow_up")) if gap else [],
            "warning_signs": _as_list(gap.get("warning_signs")) if gap else [],
            "clinic_offerings": _as_list(gap.get("clinic_offerings")) if gap else [],
        }

        content = {
            "topics": topics,
            "doctor": doctor_section,
            "additional": additional,
            "citations": citations[:8],
        }

        if not _has_any_content(content):
            return await summary_only()

        grounding = "kb" if max_similarity >= settings.kb_similarity_low else "llm_fallback"
        if topics:
            await self.scribe.set_procedure_type(scribe_session, ", ".join(topics)[:120])

        return await self.reports.upsert_report(
            scribe_session_id=session_id,
            clinic_id=clinic.id,
            grounding_source=grounding,
            content=content,
            max_similarity=max_similarity,
            model_name=self._model_name(),
            disclaimer=DISCLAIMER,
        )

    async def _summarize(self, transcript: str) -> str:
        text = await self.llm.complete(SUMMARY_SYSTEM, transcript, max_tokens=400, temperature=0.3)
        if text.startswith("[TEST LLM]") or not text.strip():
            sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", transcript) if s.strip()]
            points = [f"- {s[:120]}" for s in sentences[:5]] or ["- Visit recorded."]
            return "\n".join(points)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        points = [f"- {re.sub(r'^[-*]\s*', '', ln).strip()}" for ln in lines if ln.strip("-* ")]
        return "\n".join(points) if points else "- Visit recorded."

    async def _extract_doctor(self, transcript: str, summary: str) -> dict | None:
        user = f"TRANSCRIPT:\n{transcript}\n\nSUMMARY:\n{summary}"
        raw = await self.llm.complete(
            DOCTOR_SYSTEM, user, max_tokens=900, temperature=0.2, json_mode=True
        )
        return _parse_json(raw)

    async def _gap_analysis(
        self, transcript: str, doctor_section: dict, kb_context: str
    ) -> dict | None:
        communicated = json.dumps(doctor_section, ensure_ascii=False, indent=2)
        user = (
            f"TRANSCRIPT:\n{transcript}\n\n"
            f"WHAT THE DOCTOR ALREADY COMMUNICATED:\n{communicated}\n\n"
            f"KNOWLEDGE BASE GUIDANCE (reference only, never copy verbatim):\n{kb_context or '(none)'}"
        )
        raw = await self.llm.complete(
            GAP_SYSTEM, user, max_tokens=1200, temperature=0.2, json_mode=True
        )
        return _parse_json(raw)

    async def _retrieve_topic_aware(
        self, topics: list[str], fallback_query: str
    ) -> tuple[list[dict], float]:
        queries = [t for t in topics if t.strip()] or [fallback_query]
        seen: set = set()
        merged: list[dict] = []
        for q in queries:
            result = await self.retrieval.retrieve(
                procedure=None, query_text=q, k=settings.kb_context_chunks
            )
            for c in result["chunks"]:
                key = (c.get("citation"), c["content"][:80])
                if key in seen:
                    continue
                seen.add(key)
                merged.append(c)
        merged.sort(key=lambda c: c["similarity"], reverse=True)
        merged = merged[: settings.kb_context_chunks + 4]
        max_similarity = max((c["similarity"] for c in merged), default=0.0)
        return merged, max_similarity


def _parse_json(raw) -> dict | None:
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
    return [str(v).strip() for v in value if str(v).strip()]


def _dedupe(values) -> list[str]:
    seen: set = set()
    out: list[str] = []
    for v in values:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def _has_any_content(content: dict) -> bool:
    doctor = content.get("doctor") or {}
    additional = content.get("additional") or {}
    if any(
        doctor.get(k) for k in ("chief_concern", "assessment", "treatment", "recommendations")
    ):
        return True
    return any(
        additional.get(k)
        for k in ("aftercare", "preventive_care", "follow_up", "warning_signs", "clinic_offerings")
    )
