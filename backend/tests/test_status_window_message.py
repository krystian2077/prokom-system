"""The panel's "Zmień status" window: suggested message for the status, then sending it as plain content."""
from smtplib import SMTPException
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.authtoken.models import Token

from apps.communications.models import CommunicationLog, MessageTemplate
from apps.repairs.services.public_submit import submit_repair_from_public_form

URL = "/api/v1/communications/send/"


@pytest.fixture
def staff(api_client, db):
    user = get_user_model().objects.create_user(
        email="staff@example.com", password="Mocne-Haslo-2026!x", role="staff", email_verified=True
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
    return api_client


@pytest.fixture
def repair(db):
    with patch("apps.communications.services.send.send_repair_submission_confirmation"):
        repair, _ = submit_repair_from_public_form(
            first_name="Anna", last_name="Nowak", email="gosc@example.com", phone="600100200",
            category="phone", problem_description="Pęknięty ekran",
        )
    mail.outbox.clear()
    CommunicationLog.objects.all().delete()
    return repair


def _post(client, repair, **data):
    return client.post(URL, {"repair_id": str(repair.id), "content": "Sprzęt gotowy.", **data}, format="json")


def test_suggestion_matches_the_status_and_has_the_text(staff):
    MessageTemplate.objects.create(name="A", channel="panel", body="W naprawie", suggested_for_status="in_repair")
    MessageTemplate.objects.create(name="B", channel="panel", body="Gotowe", suggested_for_status="ready_for_pickup")
    data = staff.get("/api/v1/communications/templates/?trigger=ready_for_pickup&channel=panel").data
    rows = data["results"] if isinstance(data, dict) else data
    assert [r["body"] for r in rows] == ["Gotowe"]
    data = staff.get("/api/v1/communications/templates/?channel=panel").data
    assert len(data["results"] if isinstance(data, dict) else data) == 2


def test_email_content_is_sent_with_variables_filled_in(staff, repair):
    response = _post(staff, repair, channel="email", content="Zgłoszenie {{repair_number}} jest gotowe.")
    assert response.status_code == 201 and response.data["success"] is True
    (message,) = mail.outbox
    assert message.to == ["gosc@example.com"]
    assert repair.repair_number in message.subject
    assert f"Zgłoszenie {repair.repair_number} jest gotowe." in message.body
    assert CommunicationLog.objects.get().status == "sent"


def test_sms_says_it_was_not_sent(staff, repair):
    response = _post(staff, repair, channel="sms")
    assert response.status_code == 400 and "bramka SMS" in response.data["detail"]
    assert not CommunicationLog.objects.exists()


def test_failures_are_errors_not_success(staff, repair):
    with patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=SMTPException("refused")):
        response = _post(staff, repair, channel="email")
    assert response.status_code == 400 and "odrzucił" in response.data["detail"]
    assert CommunicationLog.objects.get().status == "failed"
    repair.client.email = ""
    repair.client.save()
    assert _post(staff, repair, channel="email").status_code == 400
    assert _post(staff, repair, channel="panel").status_code == 400
    assert _post(staff, repair, channel="email", content=" ").status_code == 400
    assert staff.post(URL, {"repair_id": str(repair.id)}, format="json").status_code == 400
    assert not mail.outbox


def test_client_cannot_use_it(api_client, repair):
    user = get_user_model().objects.create_user(
        email="klient@example.com", password="Mocne-Haslo-2026!x", role="client", email_verified=True
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
    assert _post(api_client, repair, channel="email").status_code == 403
    assert not mail.outbox
