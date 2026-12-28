"""Panel e-mails leave a copy in the mailbox's "Sent" folder; codes and password resets do not."""
import email
from email import policy

import pytest
from django.core import mail

from apps.communications.services import send as send_service
from apps.communications.services import sent_copy

SMTP = "django.core.mail.backends.smtp.EmailBackend"


class FakeImap:
    instances = []
    fail_on = None
    folders = [b'(\\HasNoChildren) "." INBOX', b'(\\HasNoChildren \\UnMarked \\Sent) "." "Wys&AUI-ane"']

    def __init__(self, host, timeout=None):
        if self.fail_on == "connect":
            raise OSError("no route")
        self.host, self.timeout, self.appended = host, timeout, []
        FakeImap.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def login(self, user, password):
        self.user = user

    def list(self):
        return "OK", self.folders

    def append(self, folder, flags, date, raw):
        self.appended.append((folder, flags, raw))
        return "OK", [b""]


@pytest.fixture
def imap(monkeypatch, settings):
    FakeImap.instances, FakeImap.fail_on = [], None
    settings.EMAIL_SENT_COPY_HOST = "imap.example.com"
    settings.EMAIL_HOST_USER = "kontakt@example.com"
    settings.EMAIL_HOST_PASSWORD = "test-only"
    settings.DEFAULT_FROM_EMAIL = "PRO-KOM Tech <kontakt@example.com>"
    monkeypatch.setattr(sent_copy.imaplib, "IMAP4_SSL", FakeImap)
    # Delivery stays in locmem; only the "is this real SMTP" check sees the SMTP backend.
    monkeypatch.setattr(sent_copy, "SMTP_BACKEND", settings.EMAIL_BACKEND)
    return FakeImap


def test_copy_is_the_same_message_the_client_gets(imap):
    send_service.send_email_html("klient@example.com", "Wycena", "tekst", "<b>Zażółć</b>", keep_copy=True)

    sent = mail.outbox[0]
    folder, flags, raw = imap.instances[0].appended[0]
    copy = email.message_from_bytes(raw, policy=policy.default)
    assert folder == '"Wys&AUI-ane"'
    assert flags == "(\\Seen)"
    assert copy["To"] == "klient@example.com"
    assert "kontakt@example.com" in copy["From"]
    # Same Message-ID, so a client's reply threads with the copy.
    assert copy["Message-ID"] == sent.extra_headers["Message-ID"]
    assert copy["Message-ID"].endswith("@example.com>")
    assert "Zażółć" in copy.get_body(("html",)).get_content()


def test_plain_text_panel_mail_also_leaves_a_copy(imap):
    assert send_service.send_email("klient@example.com", "Temat", "treść", keep_copy=True) == 1
    assert len(imap.instances[0].appended) == 1


def test_no_copy_by_default(imap):
    """Verification codes and password resets use the same helpers and must not land in a shared mailbox."""
    send_service.send_email_html("klient@example.com", "Kod", "123456", "<b>123456</b>")
    send_service.send_email("klient@example.com", "Reset", "link")
    assert len(mail.outbox) == 2
    assert imap.instances == []


def test_imap_failure_does_not_break_sending(imap):
    imap.fail_on = "connect"
    assert send_service.send_email_html("klient@example.com", "Wycena", "t", "<p>t</p>", keep_copy=True) == 1
    assert len(mail.outbox) == 1


def test_failed_send_leaves_no_copy(imap, monkeypatch):
    monkeypatch.setattr(send_service.EmailMultiAlternatives, "send", lambda self, fail_silently=False: 0)
    assert send_service.send_email_html("klient@example.com", "Wycena", "t", "<p>t</p>", keep_copy=True) == 0
    assert imap.instances == []


def test_disabled_without_smtp_or_host(monkeypatch, settings):
    monkeypatch.setattr(sent_copy.imaplib, "IMAP4_SSL", lambda *a, **k: pytest.fail("IMAP must not be used"))
    settings.EMAIL_HOST_USER = settings.EMAIL_HOST_PASSWORD = "x"
    settings.EMAIL_SENT_COPY_HOST = "imap.example.com"
    assert sent_copy.save_copy_to_sent(mail.EmailMessage()) is False  # locmem / console backend
    settings.EMAIL_BACKEND = SMTP
    settings.EMAIL_SENT_COPY_HOST = ""
    assert sent_copy.save_copy_to_sent(mail.EmailMessage()) is False
