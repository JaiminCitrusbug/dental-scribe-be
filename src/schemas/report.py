"""Report response contracts."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scribe_session_id: uuid.UUID
    status: str
    grounding_source: str
    content: dict | None
    max_similarity: float | None
    disclaimer: str | None
    created_at: datetime


class ShareResponse(BaseModel):
    token: str
    url: str
    expires_at: datetime
