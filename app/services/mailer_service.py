"""Pluggable mailer service: console + /dev-mail files in dev, SMTP in production."""

from __future__ import annotations

import smtplib
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path

from app.config import Settings


class MailerService:
    """Send verification and password reset emails via dev files or SMTP."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send_mail(self, *, to_email: str, subject: str, body: str, action_url: str) -> Path | None:
        if self.settings.mailer_mode == "smtp" and self.settings.smtp_host:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = self.settings.mailer_from
            msg["To"] = to_email
            msg.set_content(f"{body}\n\nLink: {action_url}\n")

            with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=10) as smtp:
                if self.settings.smtp_use_tls:
                    smtp.starttls()
                if self.settings.smtp_user:
                    smtp.login(self.settings.smtp_user, self.settings.smtp_password)
                smtp.send_message(msg)
            return None

        # Dev mailer: print clearly to stdout and save under dev-mail/
        self.settings.dev_mail_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        safe_user = "".join(ch if ch.isalnum() else "_" for ch in to_email.split("@")[0])[:32]
        out_path = self.settings.dev_mail_dir / f"{stamp}_{safe_user}.txt"
        content = (
            f"To: {to_email}\n"
            f"From: {self.settings.mailer_from}\n"
            f"Subject: {subject}\n"
            f"Action-URL: {action_url}\n\n"
            f"{body}\n"
        )
        out_path.write_text(content, encoding="utf-8")
        print(f"[DEV-MAIL] To={to_email} | Subject={subject} | Link={action_url} | Saved={out_path}")
        return out_path
