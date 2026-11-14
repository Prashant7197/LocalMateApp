import asyncio
import smtplib
from email.message import EmailMessage

from localmate.core.config import Settings


class EmailDeliveryError(RuntimeError):
    pass


async def send_action_email(
    settings: Settings,
    recipient: str,
    subject: str,
    action_path: str,
    token: str,
) -> None:
    url = f"{settings.web_base_url.rstrip('/')}/{action_path}?token={token}"
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(
        f"Open this link to continue:\n\n{url}\n\n"
        f"If the screen asks for a token, use:\n\n{token}\n\n"
        "If you did not request this, ignore this email."
    )

    def deliver() -> None:
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
                if settings.smtp_starttls:
                    client.starttls()
                if settings.smtp_username and settings.smtp_password:
                    client.login(settings.smtp_username, settings.smtp_password)
                client.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailDeliveryError("Email delivery unavailable") from exc

    await asyncio.to_thread(deliver)
