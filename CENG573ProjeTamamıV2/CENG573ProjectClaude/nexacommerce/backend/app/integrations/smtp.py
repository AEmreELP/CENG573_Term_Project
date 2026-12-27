import smtplib
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.integrations.base import with_retry
from app.models import IntegrationSetting


def config(db: Session) -> dict:
    """Host, port and sender may be overridden by the super administrator. The password never leaves env."""
    row = db.scalar(select(IntegrationSetting).where(IntegrationSetting.name == "smtp"))
    override = row.config if row else {}
    return {"host": override.get("host") or settings.SMTP_HOST, "port": int(override.get("port") or settings.SMTP_PORT),
            "from": override.get("email_from") or settings.EMAIL_FROM, "enabled": row.enabled if row else True}


def _connect(cfg: dict) -> smtplib.SMTP:
    client = smtplib.SMTP(cfg["host"], cfg["port"], timeout=5)
    # Credentials are only sent to the host configured in the environment, over TLS.
    if settings.SMTP_USERNAME and cfg["host"] == settings.SMTP_HOST:
        client.starttls()
        client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
    return client


def send(db: Session, recipient: str, subject: str, body: str) -> None:
    cfg = config(db)
    if not cfg["enabled"]:
        raise ConnectionError("SMTP integration is disabled")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = cfg["from"], recipient, subject.replace("\n", " ")
    message.set_content(body)
    client = with_retry("smtp.connect", lambda: _connect(cfg))
    with client:
        client.send_message(message)


def check(db: Session) -> str:
    try:
        with _connect(config(db)) as client:
            client.noop()
        return "ok"
    except (OSError, smtplib.SMTPException):
        return "unreachable"
