"""Sending email over SMTP (Gmail, Brevo, Mailgun, ... — any provider).

Configured with environment variables:
    SMTP_HOST      e.g. smtp.gmail.com
    SMTP_PORT      587 (STARTTLS, default) or 465 (SSL)
    SMTP_USER      login, usually your email address
    SMTP_PASSWORD  for Gmail: an "app password", not your normal password
    SMTP_FROM      sender shown to the user (default: SMTP_USER)

Without SMTP_HOST, nothing is sent: the message is written to the server log
instead, which is handy when developing on your own computer.
"""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

log = logging.getLogger("uvicorn.error")


def is_configured() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD"))


def send_email(to: str, subject: str, text: str, html: str | None = None, sender_name: str = "Мои деньги") -> bool:
    if not is_configured():
        log.warning("SMTP is not configured; email to %s not sent. Content:\n%s", to, text)
        return False
    user = os.environ["SMTP_USER"]
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((sender_name, os.getenv("SMTP_FROM") or user))
    msg["To"] = to
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")

    host, port = os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587"))
    context = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=15) as smtp:
                smtp.login(user, os.environ["SMTP_PASSWORD"])
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as smtp:
                smtp.starttls(context=context)
                smtp.login(user, os.environ["SMTP_PASSWORD"])
                smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        log.error("Could not send email to %s: %s", to, exc)
        return False
