"""ACTIVE transcription flow: Deepgram live streaming (deepgram-sdk 7.4.0).

Verified against the installed SDK's real API:
  async with client.listen.v1.connect(model=..., ...) as connection:  # AsyncV1SocketClient
      await connection.send_media(bytes)
      async for message in connection:   # ListenV1Results | Metadata | UtteranceEnd | ...
          message.channel.alternatives[0].transcript ; message.is_final
      await connection.send_finalize(); await connection.send_close_stream()

Encoding/sample_rate are left unset so Deepgram auto-detects the browser's
webm/opus container stream.
"""

import asyncio

from config.env_config import settings
from src.infrastructure.transcription.base import (
    StreamingTranscriber,
    TranscriptCallback,
    TranscriptEvent,
    TranscriptionService,
    TranscriptSegment,
)
from src.utils.logging_config import get_logger

logger = get_logger()


def _split_by_speaker(words) -> list[tuple[object, str]]:
    """Group consecutive diarized words into (speaker, text) runs.

    Deepgram tags each WORD with a speaker; a single result can span a speaker
    change. Grouping by consecutive speaker keeps those distinct instead of
    labelling the whole result by the first word's speaker.
    """
    runs: list[list] = []  # [speaker, [word, ...]]
    for w in words:
        spk = getattr(w, "speaker", None)
        text = (getattr(w, "punctuated_word", None) or getattr(w, "word", "") or "").strip()
        if not text:
            continue
        if runs and runs[-1][0] == spk:
            runs[-1][1].append(text)
        else:
            runs.append([spk, [text]])
    return [(spk, " ".join(ws)) for spk, ws in runs]


class DeepgramStreamingTranscriber(StreamingTranscriber):
    def __init__(self, api_key: str, model: str, encoding: str | None, sample_rate: int | None) -> None:
        self._api_key = api_key
        self._model = model
        self._encoding = encoding
        self._sample_rate = sample_rate
        self._cm = None
        self._conn = None
        self._reader_task: asyncio.Task | None = None
        self._on_event: TranscriptCallback | None = None

    async def start(self, on_event: TranscriptCallback) -> None:
        from deepgram import AsyncDeepgramClient

        self._on_event = on_event
        client = AsyncDeepgramClient(api_key=self._api_key)

        options: dict = {
            "model": self._model,
            "language": "en",
            "smart_format": True,
            "interim_results": True,
            "diarize": True,
            # Natural utterance boundaries: finalize after ~300ms of silence and
            # emit UtteranceEnd after ~1s, so we merge fragments into full sentences.
            "endpointing": 300,
            "utterance_end_ms": 1000,
            "vad_events": True,
        }
        if self._encoding:
            options["encoding"] = self._encoding
        if self._sample_rate:
            options["sample_rate"] = self._sample_rate

        self._cm = client.listen.v1.connect(**options)
        self._conn = await self._cm.__aenter__()
        self._reader_task = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        try:
            async for message in self._conn:  # type: ignore[union-attr]
                if isinstance(message, (bytes, bytearray)):
                    continue
                channel = getattr(message, "channel", None)
                if channel is None:
                    continue
                alternatives = getattr(channel, "alternatives", None) or []
                if not alternatives:
                    continue
                transcript = (getattr(alternatives[0], "transcript", "") or "").strip()
                if not transcript:
                    continue
                is_final = bool(getattr(message, "is_final", False))
                speech_final = bool(getattr(message, "speech_final", False))
                if self._on_event is None:
                    continue

                words = getattr(alternatives[0], "words", None) or []
                runs = _split_by_speaker(words) if (is_final and words) else []

                if runs:
                    # Emit one event per speaker run so a speaker change WITHIN a
                    # single result is preserved (not collapsed onto word[0]'s speaker).
                    for i, (spk, run_text) in enumerate(runs):
                        if not run_text:
                            continue
                        await self._on_event(
                            TranscriptEvent(
                                text=run_text,
                                is_final=True,
                                speaker=f"speaker_{spk}" if spk is not None else None,
                                # Only the last run closes a genuine end-of-utterance.
                                speech_final=speech_final and i == len(runs) - 1,
                            )
                        )
                else:
                    # Interim (or no word-level info): emit as a single event.
                    speaker = None
                    if words:
                        spk = getattr(words[0], "speaker", None)
                        speaker = f"speaker_{spk}" if spk is not None else None
                    await self._on_event(
                        TranscriptEvent(
                            text=transcript,
                            is_final=is_final,
                            speaker=speaker,
                            speech_final=speech_final,
                        )
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Deepgram read loop ended with an error")

    async def send_audio(self, chunk: bytes) -> None:
        if self._conn is not None:
            await self._conn.send_media(chunk)

    async def finish(self) -> None:
        try:
            if self._conn is not None:
                await self._conn.send_finalize()
                await self._conn.send_close_stream()
        except Exception:
            logger.exception("Deepgram finalize failed")

        # Let the reader drain any remaining final messages, then stop it.
        if self._reader_task is not None:
            try:
                await asyncio.wait_for(self._reader_task, timeout=3.0)
            except (asyncio.TimeoutError, Exception):
                self._reader_task.cancel()

        try:
            if self._cm is not None:
                await self._cm.__aexit__(None, None, None)
        except Exception:
            logger.exception("Deepgram connection close failed")


class DeepgramTranscription(TranscriptionService):
    provider_name = "deepgram"

    def __init__(self) -> None:
        if not settings.deepgram_api_key:
            raise RuntimeError("DEEPGRAM_API_KEY is required when transcription flow is ACTIVE.")

    def create_stream(
        self, *, encoding: str | None = None, sample_rate: int | None = None
    ) -> StreamingTranscriber:
        return DeepgramStreamingTranscriber(
            settings.deepgram_api_key, settings.deepgram_model, encoding, sample_rate
        )

    async def transcribe_prerecorded(
        self, audio: bytes, mimetype: str = "audio/wav"
    ) -> list[TranscriptSegment]:
        raise NotImplementedError(
            "Deepgram pre-recorded transcription is not implemented; the scribe uses the streaming path."
        )
