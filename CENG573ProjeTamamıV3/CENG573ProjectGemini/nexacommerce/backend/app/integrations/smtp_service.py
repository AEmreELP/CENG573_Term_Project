from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("nexacommerce.smtp")


class SmtpEmailIntegration:
    """SMTP email integration configured for Mailpit in local dev and external SMTP in production."""

    def __init__(self) -> None:
        self.host = settings.SMTP_HOST
        self.port = settings.SMTP_PORT
        self.username = settings.SMTP_USERNAME
        self.password = settings.SMTP_PASSWORD
        self.use_tls = settings.SMTP_USE_TLS
        self.sender = settings.EMAIL_FROM

    def get_status(self) -> dict[str, Any]:
        try:
            with smtplib.SMTP(self.host, self.port, timeout=1.5) as server:
                server.noop()
            return {"provider": "smtp", "status": "healthy", "host": self.host, "port": self.port}
        except Exception as exc:
            return {
                "provider": "smtp",
                "status": "degraded",
                "host": self.host,
                "port": self.port,
                "detail": f"SMTP unreachable locally ({type(exc).__name__}); notifications stored in DB queue.",
            }

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
        body_html: str | None = None,
        max_retries: int = 2,
    ) -> tuple[bool, int, str | None]:
        if not settings.EMAIL_ENABLED:
            return True, 0, None

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.sender
        msg["To"] = to_email
        msg.set_content(body_text)
        if body_html:
            msg.add_alternative(body_html, subtype="html")

        last_err: str | None = None
        for attempt in range(max_retries):
            try:
                with smtplib.SMTP(self.host, self.port, timeout=2.0) as server:
                    if self.use_tls:
                        server.starttls()
                    if self.username and self.password:
                        server.login(self.username, self.password)
                    server.send_message(msg)
                logger.info("Sent email '%s' to %s via %s:%s", subject, to_email, self.host, self.port)
                return True, attempt, None
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                logger.debug("SMTP delivery attempt %s failed for %s: %s", attempt + 1, to_email, last_err)

        return False, max_retries, last_err


smtp_integration = SmtpEmailIntegration()
