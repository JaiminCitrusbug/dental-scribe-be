"""Scribe endpoints: session REST + live-transcription WebSocket relay.

The WebSocket authenticates via a first JSON message ({"token": "..."}) so the
JWT never appears in the URL. Browser audio chunks are relayed to the transcription
provider; finalized transcript events are streamed back and persisted progressively.
"""

from __future__ import annotations

import asyncio
import json
import math
import time
import uuid

from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from config.db_connection import get_db_session, get_sessionmaker
from src.application.auth.dependencies import get_current_clinic
from src.application.scribe.services import ScribeAppServices
from src.constants.common import DEFAULT_PAGE, DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from src.domain.clinic.models import Clinic
from src.domain.scribe.models import ScribeSession
from src.domain.scribe.services import ScribeDomainServices
from src.infrastructure.custom_response import CustomResponse
from src.infrastructure.rate_limit import limiter
from src.infrastructure.security import decode_token
from src.infrastructure.storage import get_storage_service
from src.infrastructure.transcription import get_transcription_service
from src.schemas.scribe import (
    ScribeSessionResponse,
    ScribeSessionStart,
    TranscriptSegmentResponse,
)
from src.utils.logging_config import get_logger
from src.utils.response_messages import Messages

logger = get_logger()
router = APIRouter(prefix="/scribe", tags=["scribe"])


def _serialize(session: ScribeSession, patient_name: str | None = None) -> dict:
    data = ScribeSessionResponse.model_validate(session).model_dump(mode="json")
    data["patient_name"] = patient_name
    return data


@router.post("/sessions", status_code=201)
@limiter.limit("30/minute")
async def start_session(
    request: Request,
    payload: ScribeSessionStart,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ScribeAppServices(session)
    scribe_session = await app.start_session(clinic, payload)
    name = await app.patient_name(clinic, scribe_session.patient_id)
    return CustomResponse.success(_serialize(scribe_session, name), Messages.CREATED, 201)


@router.get("/sessions")
async def list_sessions(
    page: int = Query(default=DEFAULT_PAGE, ge=1),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    patient_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    status: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ScribeAppServices(session)
    items, total = await app.list_sessions(
        clinic, page, page_size, patient_id, search, sort_by, order, status, date_from, date_to
    )
    data = [_serialize(s, await app.patient_name(clinic, s.patient_id)) for s in items]
    meta = {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if page_size else 0,
    }
    return CustomResponse.success(data, meta=meta)


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ScribeAppServices(session)
    scribe_session = await app.get_session(clinic, session_id)
    segments = await ScribeDomainServices(session).get_segments(session_id)
    name = await app.patient_name(clinic, scribe_session.patient_id)
    data = _serialize(scribe_session, name)
    data["segments"] = [
        TranscriptSegmentResponse.model_validate(seg).model_dump(mode="json") for seg in segments
    ]

    keys = scribe_session.audio_keys or (
        [scribe_session.audio_storage_key] if scribe_session.audio_storage_key else []
    )
    storage = get_storage_service()
    parts: list[dict] = []
    for i, key in enumerate(keys):
        if not key:
            continue
        try:
            url = await storage.get_url(key)
        except Exception:
            url = None
        if url:
            parts.append({"index": i + 1, "url": url})
    data["audio_parts"] = parts
    return CustomResponse.success(data)


@router.post("/sessions/{session_id}/finish")
async def finish_session(
    session_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    app = ScribeAppServices(session)
    finished = await app.finish_session(clinic, session_id)
    name = await app.patient_name(clinic, finished.patient_id)
    return CustomResponse.success(_serialize(finished, name), "Session finished")


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: uuid.UUID,
    clinic: Clinic = Depends(get_current_clinic),
    session: AsyncSession = Depends(get_db_session),
):
    await ScribeAppServices(session).delete_session(clinic, session_id)
    return CustomResponse.success(message="Session deleted")


@router.websocket("/ws/{session_id}")
async def scribe_ws(websocket: WebSocket, session_id: uuid.UUID) -> None:
    await websocket.accept()

    # --- Auth handshake: first message must carry the access token ---
    try:
        first = await websocket.receive_json()
    except Exception:
        await websocket.close(code=4401)
        return
    token = first.get("token") if isinstance(first, dict) else None
    if not token:
        await websocket.close(code=4401)
        return
    try:
        claims = decode_token(token)
    except HTTPException:
        await websocket.close(code=4401)
        return
    if claims.get("type") != "access":
        await websocket.close(code=4401)
        return
    try:
        clinic_id = uuid.UUID(claims.get("sub", ""))
    except ValueError:
        await websocket.close(code=4401)
        return

    session_factory = get_sessionmaker()

    # Verify session ownership + mark recording. Continue-aware sequence start.
    start_seq = 0
    async with session_factory() as db:
        svc = ScribeDomainServices(db)
        scribe_session = await svc.get_session(clinic_id, session_id)
        if scribe_session is None:
            await websocket.close(code=4404)
            return
        start_seq = await svc.segment_count(session_id)
        await svc.update_status(scribe_session, "recording")
        await db.commit()

    await websocket.send_json({"type": "ready"})
    part_start = time.monotonic()

    transcriber = get_transcription_service().create_stream()
    queue: asyncio.Queue = asyncio.Queue()
    audio_buffer = bytearray()

    async def on_event(event) -> None:
        await queue.put(event)

    async def drain() -> None:
        """Aggregate fragments into utterances: append same-speaker text and only
        close an entry on a speaker change or a genuine end-of-utterance."""
        buffer: dict | None = None
        seq = start_seq

        async def flush() -> None:
            nonlocal buffer, seq
            if buffer and buffer["text"].strip():
                text = buffer["text"].strip()
                async with session_factory() as db:
                    await ScribeDomainServices(db).append_segment(
                        scribe_session_id=session_id,
                        sequence_index=seq,
                        content=text,
                        speaker_label=buffer["speaker"],
                        word_count=len(text.split()),
                    )
                    await db.commit()
                try:
                    await websocket.send_json(
                        {"type": "segment", "index": seq, "speaker": buffer["speaker"], "text": text}
                    )
                except Exception:
                    pass
                seq += 1
            buffer = None

        while True:
            event = await queue.get()
            if event is None:
                await flush()
                break

            if not event.is_final:
                speaker = buffer["speaker"] if buffer else event.speaker
                partial = (f"{buffer['text']} " if buffer else "") + event.text
                try:
                    await websocket.send_json(
                        {"type": "partial", "speaker": speaker, "text": partial.strip()}
                    )
                except Exception:
                    pass
                continue

            if buffer is None:
                buffer = {"speaker": event.speaker, "text": event.text}
            elif buffer["speaker"] == event.speaker:
                buffer["text"] = f"{buffer['text']} {event.text}".strip()
            else:
                await flush()
                buffer = {"speaker": event.speaker, "text": event.text}

            if event.speech_final:
                await flush()

    drain_task = asyncio.create_task(drain())

    try:
        await transcriber.start(on_event)
    except Exception:
        # Do NOT log the exception object - provider errors can include the API key.
        logger.error("Failed to start the transcription provider")
        try:
            await websocket.send_json(
                {
                    "type": "error",
                    "message": "Could not start transcription. Please check the transcription provider configuration or account billing.",
                }
            )
        except Exception:
            pass
        await queue.put(None)
        try:
            await drain_task
        except Exception:
            pass
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
        return

    finished = False
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes"):
                audio_buffer.extend(message["bytes"])
                await transcriber.send_audio(message["bytes"])
            elif message.get("text"):
                try:
                    control = json.loads(message["text"])
                except json.JSONDecodeError:
                    control = {}
                ctype = control.get("type")
                if ctype == "finish":
                    finished = True
                    break
                if ctype in ("pause", "stop"):
                    # Save this sitting; the session stays in-progress and continuable.
                    break
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await transcriber.finish()
        except Exception:
            logger.exception("Transcriber finish failed")
        await queue.put(None)
        await drain_task

        # Archive this sitting's audio as a new part (best-effort) via the storage
        # flow (local when STORAGE_ENV=TEST, S3 when ACTIVE).
        if audio_buffer:
            try:
                async with session_factory() as db:
                    svc = ScribeDomainServices(db)
                    current = await svc.get_session(clinic_id, session_id)
                    part_index = len(current.audio_keys or []) if current else 0
                    key = f"sessions/{session_id}/part-{part_index}.webm"
                    await get_storage_service().save_bytes(key, bytes(audio_buffer), "audio/webm")
                    if current is not None:
                        await svc.append_audio_key(current, key)
                        await db.commit()
            except Exception:
                logger.exception("Failed to archive session audio part")

        # Aggregate transcript across all parts; complete only on an explicit finish.
        part_seconds = max(0, int(time.monotonic() - part_start))
        async with session_factory() as db:
            svc = ScribeDomainServices(db)
            current = await svc.get_session(clinic_id, session_id)
            if current is not None:
                segments = await svc.get_segments(session_id)
                transcript_text = "\n".join(
                    f"{(seg.speaker_label or 'speaker')}: {seg.content}" for seg in segments
                )
                await svc.save_transcript(current, transcript_text, completed=finished)
                await svc.add_duration(current, part_seconds)
                await db.commit()

        try:
            await websocket.send_json({"type": "done" if finished else "paused"})
        except Exception:
            pass
        try:
            await websocket.close()
        except Exception:
            pass
