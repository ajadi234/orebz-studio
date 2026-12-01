
import logging

from django.utils.html import escape

from rest_framework import generics
from rest_framework.permissions import AllowAny

from .models import Booking
from .serializers import BookingSerializer
from .email_service import send_transactional_email


logger = logging.getLogger(__name__)


class BookingCreateView(generics.CreateAPIView):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer
    permission_classes = [AllowAny]

    def perform_create(self, serializer):
        booking = serializer.save()

        subject = "We Received Your Orebz Studio Booking!"

        message = (
            f"Hello {booking.full_name}, "
            "thank you for booking with Orebz Studio. "
            "We have received your booking request and "
            "will contact you regarding confirmation."
        )

        html = f"""
        <div style="font-family:Arial,sans-serif;line-height:1.8">
            <h2>OREBZ STUDIO</h2>
            <p>Hello {escape(booking.full_name)},</p>
            <p>
                Thank you for choosing Orebz Studio.
                We have received your photography booking request.
            </p>
            <h3>Booking details</h3>
            <p><strong>Service:</strong> {escape(booking.get_service_display())}</p>
            <p><strong>Date:</strong> {booking.preferred_date}</p>
            <p><strong>Location:</strong> {escape(booking.location)}</p>
            <p><strong>Status:</strong> Pending</p>
            <p>
                Our team will review your request and get back to you.
            </p>
            <p>Best regards,<br><strong>OREBZ STUDIO</strong></p>
        </div>
        """

        try:
            send_transactional_email(
                email=booking.email,
                subject=subject,
                message=message,
                html_content=html,
                recipient_name=booking.full_name,
            )

        except Exception:
            logger.exception(
                "Booking %s was saved but acknowledgement email failed.",
                booking.pk
            )
