"""Shared enums mirroring the fixed system constants in DATABASE_SCHEMA.dbml."""

from enum import Enum


class SessionStatus(str, Enum):
    RECORDING = "recording"
    TRANSCRIBING = "transcribing"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ReportStatus(str, Enum):
    DRAFT = "draft"
    FINAL = "final"


class GroundingSource(str, Enum):
    KB = "kb"
    LLM_FALLBACK = "llm_fallback"
    INSUFFICIENT = "insufficient"


class SentimentLabel(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class KbDocumentStatus(str, Enum):
    DRAFT = "draft"
    APPROVED = "approved"


class EmailPurpose(str, Enum):
    VERIFICATION = "verification"
    PASSWORD_RESET = "password_reset"
    REPORT_SHARE = "report_share"


class EmailStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class ActiveEnv(str, Enum):
    TEST = "TEST"
    ACTIVE = "ACTIVE"
