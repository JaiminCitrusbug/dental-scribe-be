"""Optional email sender.

Gated by settings.enable_emails. When disabled (default) the message is logged
to the TEST sink instead of sent - no provider needed. When enabled with
ACTIVE_ENV=ACTIVE, SendGrid is used (implemented when the email flow is turned on).
"""

from dataclasses import dataclass

from config.env_config import settings
from src.utils.logging_config import get_logger

logger = get_logger()


@dataclass
class EmailMessage:
    to: str
    subject: str
    body: str


async def send_email(message: EmailMessage) -> bool:
    """Send (or log) an email. Returns True if handled."""
    if not settings.enable_emails:
        logger.info(
            "[EMAIL:TEST-SINK] to=%s | subject=%s\n%s",
            message.to,
            message.subject,
            message.body,
        )
        return True

    if settings.active_env == "ACTIVE":
        # SendGrid integration is wired when the email flow is enabled for production.
        raise NotImplementedError(
            "ACTIVE email sending (SendGrid) is enabled per configuration but not yet "
            "implemented. Set ENABLE_EMAILS=false to use the TEST sink."
        )

    logger.info("[EMAIL:TEST-SINK] to=%s | subject=%s\n%s", message.to, message.subject, message.body)
    return True
