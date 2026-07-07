"""TEST transcription flow: deterministic canned dental-visit segments.

Streams the canned segments progressively as audio arrives, so the scribe UI
shows a live-transcript feel without a Deepgram key.
"""

from src.infrastructure.transcription.base import (
    StreamingTranscriber,
    TranscriptCallback,
    TranscriptEvent,
    TranscriptionService,
    TranscriptSegment,
)

_CANNED: list[tuple[str, str, float, float]] = [
    ("speaker_0", "Hello, how have you been feeling since your last visit?", 0.0, 3.4),
    ("speaker_1", "The tooth still aches a little, especially with cold water.", 3.6, 7.9),
    ("speaker_0", "Alright. We completed the root canal today and it went well.", 8.2, 12.5),
    ("speaker_0", "Avoid chewing on that side for a couple of days and take the prescribed pain relief.", 12.7, 18.1),
    ("speaker_1", "Understood. When should I come back?", 18.4, 20.6),
    ("speaker_0", "Let's schedule a cleaning and check-up in about three months.", 20.8, 24.9),
]

# Roughly how many bytes of audio before advancing to the next canned segment.
_BYTES_PER_SEGMENT = 24_000


class MockStreamingTranscriber(StreamingTranscriber):
    def __init__(self) -> None:
        self._on_event: TranscriptCallback | None = None
        self._bytes = 0
        self._index = 0

    async def start(self, on_event: TranscriptCallback) -> None:
        self._on_event = on_event

    async def send_audio(self, chunk: bytes) -> None:
        self._bytes += len(chunk)
        while (
            self._on_event
            and self._index < len(_CANNED)
            and self._bytes >= (self._index + 1) * _BYTES_PER_SEGMENT
        ):
            await self._emit(self._index)
            self._index += 1

    async def finish(self) -> None:
        while self._on_event and self._index < len(_CANNED):
            await self._emit(self._index)
            self._index += 1

    async def _emit(self, i: int) -> None:
        assert self._on_event is not None
        speaker, text, start, end = _CANNED[i]
        # Each canned line is a complete utterance.
        await self._on_event(
            TranscriptEvent(
                text=text,
                is_final=True,
                speaker=speaker,
                start_time=start,
                end_time=end,
                speech_final=True,
            )
        )


class MockTranscription(TranscriptionService):
    provider_name = "mock"

    def create_stream(
        self, *, encoding: str | None = None, sample_rate: int | None = None
    ) -> StreamingTranscriber:
        return MockStreamingTranscriber()

    async def transcribe_prerecorded(
        self, audio: bytes, mimetype: str = "audio/wav"
    ) -> list[TranscriptSegment]:
        return [
            TranscriptSegment(
                sequence_index=i,
                speaker_label=speaker,
                text=text,
                start_time=start,
                end_time=end,
                word_count=len(text.split()),
                sentiment_label="neutral",
                sentiment_score=0.0,
            )
            for i, (speaker, text, start, end) in enumerate(_CANNED)
        ]
