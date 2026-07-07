"""Transcription adapter interface.

Concrete flows: MockTranscription (TEST) / DeepgramTranscription (ACTIVE).
Covers both a live-streaming interface (used by the scribe WebSocket relay) and
the pre-recorded path.
"""

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class TranscriptSegment:
    """A finalized, speaker-diarized transcript segment (maps to transcript_segments)."""

    sequence_index: int
    text: str
    start_time: float
    end_time: float
    speaker_label: str | None = None
    word_count: int | None = None
    sentiment_label: str | None = None
    sentiment_score: float | None = None


@dataclass
class TranscriptEvent:
    """A streaming transcript event (interim or final).

    `speech_final` marks a genuine end-of-utterance (a real pause / endpoint), used
    to decide when to close off a transcript entry rather than fragmenting on every
    partial result.
    """

    text: str
    is_final: bool
    speaker: str | None = None
    start_time: float | None = None
    end_time: float | None = None
    speech_final: bool = False


# Async callback the relay registers to receive streaming events.
TranscriptCallback = Callable[[TranscriptEvent], Awaitable[None]]


class StreamingTranscriber(ABC):
    """A single live transcription session over a websocket."""

    @abstractmethod
    async def start(self, on_event: TranscriptCallback) -> None:
        """Open the connection and begin delivering events to `on_event`."""

    @abstractmethod
    async def send_audio(self, chunk: bytes) -> None:
        """Feed a chunk of raw audio bytes."""

    @abstractmethod
    async def finish(self) -> None:
        """Flush and close the connection."""


class TranscriptionService(ABC):
    provider_name: str

    @abstractmethod
    def create_stream(
        self, *, encoding: str | None = None, sample_rate: int | None = None
    ) -> StreamingTranscriber:
        """Create a live streaming session."""

    @abstractmethod
    async def transcribe_prerecorded(
        self, audio: bytes, mimetype: str = "audio/wav"
    ) -> list[TranscriptSegment]:
        """Transcribe a complete audio buffer into finalized segments."""
