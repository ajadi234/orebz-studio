
import logging

from django.contrib import admin

from .models import Booking
from .email_service import send_transactional_email
from galleries.models import Gallery


logger = logging.getLogger(__name__)


def send_booking_status_email(booking):
    messages = {
        "Confirmed": (
            "Your photography booking has been confirmed. "
            "We look forward to working with you."
        ),
        "Rejected": (
            "Unfortunately, we are unable to accept your "
            "photography booking at this time."
        ),
        "Cancelled": (
            "Your photography booking has been cancelled."
        ),
        "Completed": (
            "Thank you for choosing Orebz Studio. "
            "We appreciate your trust in us."
        ),
    }

    message = messages.get(booking.status)

    if not message:
        return

    subject = f"Your Orebz Studio Booking: {booking.status}"

    html = f"""
    <div style="font-family:Arial,sans-serif;line-height:1.8">
        <h2>OREBZ STUDIO</h2>
        <p>Hello {booking.full_name},</p>
        <p>{message}</p>
        <p>Booking status: <strong>{booking.status}</strong></p>
        <p>Thank you for choosing Orebz Studio.</p>
    </div>
    """

    send_transactional_email(
        email=booking.email,
        subject=subject,
        message=message,
        html_content=html,
        recipient_name=booking.full_name,
    )


def process_booking_status_change(booking):
    if booking.status == "Confirmed":
        Gallery.objects.get_or_create(
            booking=booking,
            defaults={
                "client_name": booking.full_name,
                "client_email": booking.email,
                "title": f"{booking.service} Photography Gallery",
                "description": (
                    f"Private gallery for {booking.full_name}."
                ),
                "is_published": False,
            },
        )

    try:
        send_booking_status_email(booking)
    except Exception:
        logger.exception(
            "Could not send booking status email for booking %s",
            booking.pk,
        )


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):

    list_display = (
        "full_name",
        "email",
        "phone",
        "service",
        "preferred_date",
        "status",
        "created_at",
    )

    list_filter = ("service", "status", "preferred_date")

    search_fields = ("full_name", "email", "phone")

    ordering = ("-created_at",)

    actions = [
        "confirm_bookings",
        "reject_bookings",
        "cancel_bookings",
        "complete_bookings",
    ]

    def save_model(self, request, obj, form, change):
        previous_status = None

        if change:
            previous_status = (
                Booking.objects
                .filter(pk=obj.pk)
                .values_list("status", flat=True)
                .first()
            )

        super().save_model(request, obj, form, change)

        if change and previous_status != obj.status:
            process_booking_status_change(obj)

    @admin.action(description="Confirm selected bookings")
    def confirm_bookings(self, request, queryset):
        self.update_booking_status(queryset, "Confirmed")

    @admin.action(description="Reject selected bookings")
    def reject_bookings(self, request, queryset):
        self.update_booking_status(queryset, "Rejected")

    @admin.action(description="Cancel selected bookings")
    def cancel_bookings(self, request, queryset):
        self.update_booking_status(queryset, "Cancelled")

    @admin.action(description="Mark selected bookings as completed")
    def complete_bookings(self, request, queryset):
        self.update_booking_status(queryset, "Completed")

    def update_booking_status(self, queryset, new_status):
        for booking in queryset:
            if booking.status == new_status:
                continue

            booking.status = new_status
            booking.save(update_fields=["status"])

            process_booking_status_change(booking)
