"""
Transactional email through Brevo's HTTP API (no SMTP, no extra dependency).
Sending never raises: callers get True/False so account flows cannot be
used to probe which addresses exist.
"""
import html
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
_ENDPOINT = "https://api.brevo.com/v3/smtp/email"


async def send_email(to: str, subject: str, text: str, html_body: str) -> bool:
    if not settings.email_enabled:
        return False
    body = {
        "sender": {"name": settings.EMAIL_FROM_NAME, "email": settings.EMAIL_FROM},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
        "htmlContent": html_body,
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                _ENDPOINT, json=body, headers={"api-key": settings.BREVO_API_KEY, "accept": "application/json"}
            )
        if resp.status_code not in (200, 201, 202):
            logger.warning("Brevo rejected email (%s): %s", resp.status_code, resp.text[:200])
            return False
        return True
    except Exception:
        logger.warning("Brevo request failed", exc_info=True)
        return False


def _wrap(title: str, intro: str, link: str, button: str, footer: str) -> str:
    t, i, l, b, f = (html.escape(x) for x in (title, intro, link, button, footer))
    return (
        "<div style=\"font-family:Georgia,serif;max-width:480px;margin:0 auto;padding:32px;color:#141414\">"
        f"<h2 style=\"font-weight:400;font-size:28px;margin:0 0 16px\">{t}</h2>"
        f"<p style=\"font:15px/1.6 system-ui,sans-serif;color:#444\">{i}</p>"
        f"<p style=\"margin:28px 0\"><a href=\"{l}\" style=\"background:#141414;color:#faf8f3;padding:12px 22px;"
        f"border-radius:12px;text-decoration:none;font:15px system-ui,sans-serif\">{b}</a></p>"
        f"<p style=\"font:13px/1.5 system-ui,sans-serif;color:#777\">{f}</p></div>"
    )


async def send_verification_email(to: str, token: str) -> bool:
    link = f"{settings.FRONTEND_URL.rstrip('/')}/verify?token={token}"
    text = f"Confirm this email address for your SnapIT account:\n{link}\n\nThe link works for 24 hours. If this wasn't you, ignore this email."
    page = _wrap("Confirm your email", "Confirm this address to enable password reset on your SnapIT account.",
                 link, "Confirm email", "The link works for 24 hours. If this wasn't you, you can ignore this email.")
    return await send_email(to, "Confirm your email for SnapIT", text, page)


async def send_reset_email(to: str, token: str) -> bool:
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset?token={token}"
    text = f"Reset your SnapIT password:\n{link}\n\nThe link works once and expires in 1 hour. If you didn't ask for this, ignore this email; your password is unchanged."
    page = _wrap("Reset your password", "Use the button below to choose a new password for your SnapIT account.",
                 link, "Reset password", "The link works once and expires in 1 hour. If you didn't ask for this, ignore this email; your password is unchanged.")
    return await send_email(to, "Reset your SnapIT password", text, page)
