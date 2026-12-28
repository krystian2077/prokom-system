"""A template e-mail refused by the mail server is reported as failed, in the log and to the panel."""
from smtplib import SMTPException
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.authtoken.models import Token

from apps.communications.models import CommunicationLog, MessageTemplate
from apps.repairs.services.public_submit import submit_repair_from_public_form

BACKEND_SEND = "django.core.mail.backends.locmem.EmailBackend.send_messages"


@pytest.fixture
def send(api_client, db):
    user = get_user_model().objects.create_user(
        email="staff@example.com", password="Mocne-Haslo-2026!x", role="staff", email_verified=True
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
    with patch("apps.communications.services.send.send_repair_submission_confirmation"):
        repair, _ = submit_repair_from_public_form(
            first_name="Anna", last_name="Nowak", email="gosc@example.com", phone="600100200",
            category="phone", problem_description="Pęknięty ekran",
        )
    template = MessageTemplate.objects.create(name="Info", channel="email", subject="Temat", body="Treść")
    mail.outbox.clear()
    CommunicationLog.objects.all().delete()
    return lambda: api_client.post(
        "/api/v1/communications/send/", {"template_id": template.id, "repair_id": str(repair.id)}, format="json"
    )


def test_refused_template_email_is_failed(send):
    # The real SMTP backend raises only when it is not silent; the mock keeps that contract.
    def refuse(self, messages):
        if self.fail_silently:
            return 0
        raise SMTPException("refused")

    with patch(BACKEND_SEND, refuse):
        response = send()
    assert response.status_code == 200
    assert response.data["success"] is False
    log = CommunicationLog.objects.get()
    assert (log.status, log.error_message) == ("failed", "refused")


def test_accepted_template_email_is_sent(send):
    response = send()
    assert response.status_code == 201
    assert response.data["success"] is True
    assert CommunicationLog.objects.get().status == "sent"
    assert [m.to for m in mail.outbox] == [["gosc@example.com"]]
