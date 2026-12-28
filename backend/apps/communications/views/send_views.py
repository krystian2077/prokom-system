"""Wysyłka wiadomości z szablonu do naprawy."""
from rest_framework import views, status
from apps.common.permissions import IsStaffOrAdmin
from rest_framework.response import Response

from apps.communications.models import MessageTemplate
from apps.communications.serializers import CommunicationLogSerializer
from apps.communications.services import send_freeform_email_to_repair_client, send_template_to_repair
from apps.communications.services.send import (
    client_email_is_deliverable,
    get_repair_context,
    render_template_body,
)

MAX_CONTENT_LENGTH = 8000  # same limit as SendClientEmailSerializer


class SendMessageAction(views.APIView):
    """
    POST: Wyślij wiadomość z szablonu do klienta powiązanego z naprawą.
    Body: { "template_id": <id>, "repair_id": "<uuid>" }
    Albo gotowa treść (okno „Zmień status”): { "repair_id", "channel": "email", "content": "..." }.
    """
    permission_classes = [IsStaffOrAdmin]

    def post(self, request):
        template_id = request.data.get("template_id")
        repair_id = request.data.get("repair_id")
        if not template_id and repair_id and request.data.get("content"):
            return self._send_content(request, repair_id)
        if not template_id or not repair_id:
            return Response(
                {"detail": "Wymagane: template_id i repair_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            template = MessageTemplate.objects.get(pk=template_id, is_active=True)
        except MessageTemplate.DoesNotExist:
            return Response(
                {"detail": "Nie znaleziono szablonu."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            from apps.repairs.models import RepairRequest
            repair = RepairRequest.objects.get(pk=repair_id)
        except RepairRequest.DoesNotExist:
            return Response(
                {"detail": "Nie znaleziono naprawy."},
                status=status.HTTP_404_NOT_FOUND,
            )
        log, success = send_template_to_repair(template, repair, sent_by=request.user)
        return Response(
            {
                "log": CommunicationLogSerializer(log).data,
                "success": success,
            },
            status=status.HTTP_201_CREATED if success else status.HTTP_200_OK,
        )

    def _send_content(self, request, repair_id):
        """The status window treats every 2xx as "sent", so each failure here must be an error response."""
        from apps.repairs.models import RepairRequest
        from apps.repairs.services.messaging import apply_staff_public_reply_timestamps

        def error(detail, code=status.HTTP_400_BAD_REQUEST):
            return Response({"detail": detail}, status=code)

        channel = request.data.get("channel")
        if channel == "sms":
            return error("SMS nie został wysłany: bramka SMS nie jest podłączona.")
        if channel != "email":
            return error("Nieobsługiwany kanał wiadomości.")
        repair = RepairRequest.objects.filter(pk=repair_id).select_related("client", "device").first()
        if repair is None:
            return error("Nie znaleziono naprawy.", status.HTTP_404_NOT_FOUND)
        if not client_email_is_deliverable(repair.client.email):
            return error("E-mail nie został wysłany: klient nie ma adresu e-mail.")
        # The window shows the raw template, so the {{variables}} are filled in here.
        content = render_template_body(str(request.data["content"]), get_repair_context(repair)).strip()
        if not content or len(content) > MAX_CONTENT_LENGTH:
            return error("Treść wiadomości jest pusta albo za długa.")
        log, success = send_freeform_email_to_repair_client(
            repair,
            f"Status naprawy: {repair.get_status_display()}",
            content,
            sent_by=request.user,
            fail_silently=False,
        )
        if not success:
            return error("E-mail nie został wysłany: serwer pocztowy go odrzucił.")
        apply_staff_public_reply_timestamps(repair)
        return Response(
            {"log": CommunicationLogSerializer(log).data, "success": True}, status=status.HTTP_201_CREATED
        )
