import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)


def email_enabled():
    return settings.EMAIL_ENABLED


def send_document(document, pdf_bytes, data):
    """Email an invoice or quote PDF. Returns False if the mail server refused it."""
    owner = document.owner
    email = EmailMessage(
        subject=data["subject"],
        body=data["message"],
        to=[data["to"]],
        reply_to=[owner.email] if owner.email else None,
    )
    email.attach(f"{document.number}.pdf", pdf_bytes, "application/pdf")
    try:
        email.send()
    except (SMTPException, OSError):
        logger.exception("Could not email %s", document.number)
        return False
    return True
