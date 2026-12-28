"""
Copy of panel e-mails in the mailbox's "Sent" folder.

SMTP only delivers a message; the sending mailbox keeps nothing, so staff could not see what the
client got. After a successful send we append the very same message to "Sent" over IMAP, with the
account the application already sends from. Best effort: a failure here never affects the send.
"""
import imaplib
import logging
import re
import time

from django.conf import settings

logger = logging.getLogger(__name__)

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
IMAP_TIMEOUT_SECONDS = 8
DEFAULT_SENT_FOLDER = "Sent"


def _find_sent_folder(imap) -> str:
    """Folder flagged \\Sent by the server (RFC 6154), otherwise "Sent"."""
    status, rows = imap.list()
    if status == "OK":
        for row in rows or []:
            line = row.decode("utf-8", "replace") if isinstance(row, bytes) else ""
            match = re.match(r'^\((?P<flags>[^)]*)\) (?:"[^"]*"|NIL) (?P<name>.+)$', line)
            if match and "\\sent" in match["flags"].lower().split():
                return match["name"].strip().strip('"')
    return DEFAULT_SENT_FOLDER


def save_copy_to_sent(message) -> bool:
    """Append an already sent EmailMessage to the "Sent" folder. Returns True when stored."""
    host = getattr(settings, "EMAIL_SENT_COPY_HOST", "")
    user = getattr(settings, "EMAIL_HOST_USER", "")
    password = getattr(settings, "EMAIL_HOST_PASSWORD", "")
    if settings.EMAIL_BACKEND != SMTP_BACKEND or not (host and user and password):
        return False
    try:
        with imaplib.IMAP4_SSL(host, timeout=IMAP_TIMEOUT_SECONDS) as imap:
            imap.login(user, password)
            folder = _find_sent_folder(imap)
            status, _ = imap.append(
                f'"{folder}"',
                "(\\Seen)",
                imaplib.Time2Internaldate(time.time()),
                message.message().as_bytes(linesep="\r\n"),
            )
        if status != "OK":
            logger.warning("Copy of a panel e-mail was not stored in Sent (IMAP status %s)", status)
            return False
        return True
    except Exception as exc:
        # Type only: IMAP errors can quote the account name.
        logger.warning("Copy of a panel e-mail was not stored in Sent (%s)", type(exc).__name__)
        return False
