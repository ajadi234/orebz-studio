
import io
import zipfile
import logging

from pathlib import Path

from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.urls import reverse
from django.utils import timezone

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from bookings.email_service import send_transactional_email

from .models import (
    Gallery,
    GalleryLoginToken,
    GalleryDownloadToken,
)

from .serializers import GallerySerializer


logger = logging.getLogger(__name__)


# ==========================================
# BREVO EMAIL SERVICE
# ==========================================

def send_gallery_email(email, subject, message, login_link):

    html_content = f"""
    <div style="
        font-family: Arial, sans-serif;
        line-height: 1.8;
        color: #222;
        max-width: 600px;
        margin: auto;
        padding: 25px;
    ">

        <h2 style="letter-spacing: 2px;">
            OREBZ STUDIO
        </h2>

        <p>Hello,</p>

        <p>
            Your beautiful photographs from Orebz Studio
            are ready!
        </p>

        <p>
            Use the secure link below to access your
            private gallery:
        </p>

        <p style="margin: 30px 0;">
            <a href="{login_link}"
               style="
                    background: #222;
                    color: white;
                    padding: 14px 24px;
                    text-decoration: none;
                    border-radius: 5px;
                    display: inline-block;
               ">
                View My Gallery
            </a>
        </p>

        <p>
            This private access link expires in 30 minutes.
        </p>

        <p>
            Thank you for choosing Orebz Studio.
            We hope you enjoy your memories!
        </p>

        <p>
            Best regards,<br>
            <strong>OREBZ STUDIO</strong>
        </p>

    </div>
    """

    return send_transactional_email(
        email=email,
        subject=subject,
        message=message,
        html_content=html_content,
        recipient_name=None,
    )


# ==========================================
# DIRECT GALLERY ACCESS
# ==========================================

class GalleryAccessView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):

        email = request.data.get("email", "").strip()
        access_token = request.data.get("access_token", "").strip()

        if not email or not access_token:
            return Response(
                {
                    "error": (
                        "Email and gallery access code are required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        gallery = Gallery.objects.filter(
            client_email__iexact=email,
            access_token=access_token,
            is_published=True
        ).prefetch_related("photos").first()

        if not gallery:
            return Response(
                {
                    "error": (
                        "Gallery not found or access details "
                        "are incorrect."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = GallerySerializer(
            gallery,
            context={"request": request}
        )

        return Response(serializer.data)


# ==========================================
# REQUEST PRIVATE GALLERY LOGIN
# ==========================================

class GalleryLoginRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):

        email = request.data.get("email", "").strip().lower()

        if not email:
            return Response(
                {
                    "message": "Please enter your email address."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        galleries = Gallery.objects.filter(
            client_email__iexact=email
        )

        if not galleries.exists():
            return Response(
                {
                    "found": False,
                    "message": (
                        "No gallery was found for this email address."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        published_galleries = galleries.filter(
            is_published=True
        )

        if not published_galleries.exists():
            return Response(
                {
                    "found": True,
                    "ready": False,
                    "message": (
                        "Your photographs are not ready yet."
                    )
                },
                status=status.HTTP_200_OK
            )

        # Invalidate previous unused login links.
        GalleryLoginToken.objects.filter(
            email__iexact=email,
            is_used=False
        ).delete()

        # Create a new secure login token.
        login_token = GalleryLoginToken.objects.create(
            email=email
        )

        frontend_url = settings.FRONTEND_URL.rstrip("/")

        login_link = (
            f"{frontend_url}/client-galleries"
            f"?token={login_token.token}"
        )

        subject = "Your Orebz Studio Gallery Is Ready!"

        message = f"""
Hello,

Your beautiful photographs from Orebz Studio are ready!

You can access your private gallery using the secure link below:

{login_link}

This private access link expires in 30 minutes.

Thank you for choosing Orebz Studio.

We hope you enjoy your memories!

Best regards,

OREBZ STUDIO
"""

        try:
            send_gallery_email(
                email=email,
                subject=subject,
                message=message,
                login_link=login_link,
            )

        except Exception:
            logger.exception(
                "Failed to send gallery login email to %s",
                email
            )

            login_token.delete()

            return Response(
                {
                    "message": (
                        "We could not send your gallery access email. "
                        "Please try again."
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

        published_galleries.update(
            delivered_at=timezone.now()
        )

        return Response(
            {
                "found": True,
                "ready": True,
                "message": (
                    "Your private gallery link has been sent "
                    "to your email. Please check your inbox."
                )
            },
            status=status.HTTP_200_OK
        )


# ==========================================
# VERIFY PRIVATE GALLERY LOGIN
# ==========================================

class GalleryVerifyLoginView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):

        token = request.query_params.get("token", "").strip()

        if not token:
            return Response(
                {
                    "message": "Login token is required."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        login_token = GalleryLoginToken.objects.filter(
            token=token,
            is_used=False
        ).first()

        if not login_token or not login_token.is_valid():
            return Response(
                {
                    "message": (
                        "Your login link is invalid or expired. "
                        "Please request a new one."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        galleries = Gallery.objects.filter(
            client_email__iexact=login_token.email,
            is_published=True
        ).prefetch_related("photos")

        if not galleries.exists():
            return Response(
                {
                    "message": "No published galleries were found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = GallerySerializer(
            galleries,
            many=True,
            context={"request": request}
        )

        # Create a separate seven-day download token.
        download_token = GalleryDownloadToken.objects.create(
            email=login_token.email
        )

        download_path = reverse(
            "gallery-download",
            kwargs={"token": download_token.token}
        )

        download_link = request.build_absolute_uri(download_path)

        # Mark login link as used.
        login_token.is_used = True
        login_token.save(update_fields=["is_used"])

        return Response(
            {
                "email": login_token.email,
                "galleries": serializer.data,
                "download_url": download_link,
                "download_expires_in": "7 days",
            },
            status=status.HTTP_200_OK
        )


# ==========================================
# DOWNLOAD PRIVATE GALLERY PHOTOS
# ==========================================

class GalleryDownloadView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, token):

        download_token = GalleryDownloadToken.objects.filter(
            token=token
        ).first()

        if not download_token or not download_token.is_valid():

            return HttpResponse(
                """
                <!DOCTYPE html>
                <html lang="en">
                <head>
                    <meta charset="UTF-8">
                    <meta name="viewport"
                          content="width=device-width, initial-scale=1.0">
                    <meta name="robots" content="noindex, nofollow">
                    <title>Link Expired | Orebz Studio</title>
                    <style>
                        * { box-sizing: border-box; }

                        body {
                            margin: 0;
                            min-height: 100vh;
                            display: flex;
                            align-items: center;
                            justify-content: center;
                            padding: 20px;
                            background: #f7f7f7;
                            color: #222;
                            font-family: Arial, sans-serif;
                            text-align: center;
                        }

                        .container {
                            width: 100%;
                            max-width: 440px;
                            padding: 45px 28px;
                            background: white;
                            border-radius: 12px;
                            box-shadow: 0 5px 25px rgba(0,0,0,0.06);
                        }

                        .icon {
                            font-size: 48px;
                            margin-bottom: 15px;
                        }

                        h1 {
                            font-size: 26px;
                            margin-bottom: 14px;
                        }

                        p {
                            color: #666;
                            font-size: 15px;
                            line-height: 1.8;
                        }

                        a {
                            display: inline-block;
                            margin-top: 22px;
                            padding: 14px 25px;
                            background: #222;
                            color: white;
                            text-decoration: none;
                            border-radius: 5px;
                            font-size: 14px;
                        }

                        a:hover {
                            background: #444;
                        }
                    </style>
                </head>

                <body>
                    <main class="container">
                        <div class="icon">&#9203;</div>

                        <h1>Sorry, your link has expired</h1>

                        <p>
                            This gallery download link is no longer valid.
                            Please visit Orebz Studio to request a new
                            download link.
                        </p>

                        <a href="https://orebz-studio.netlify.app/">
                            Visit Orebz Studio
                        </a>
                    </main>
                </body>
                </html>
                """,
                status=404,
                content_type="text/html; charset=utf-8"
            )

        galleries = Gallery.objects.filter(
            client_email__iexact=download_token.email,
            is_published=True
        ).prefetch_related("photos")

        if not galleries.exists():
            return Response(
                {
                    "message": (
                        "No published photographs were found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        zip_buffer = io.BytesIO()
        photo_count = 0

        with zipfile.ZipFile(
            zip_buffer,
            mode="w",
            compression=zipfile.ZIP_DEFLATED
        ) as zip_file:

            for gallery in galleries:

                for photo in gallery.photos.all():

                    if not photo.image:
                        continue

                    try:
                        photo.image.open("rb")

                        try:
                            image_data = photo.image.read()
                        finally:
                            photo.image.close()

                        original_name = Path(
                            photo.image.name
                        ).name

                        folder_name = (
                            f"{gallery.pk}_{gallery.title}"
                        )

                        zip_filename = (
                            f"{folder_name}/"
                            f"{photo.pk}_{original_name}"
                        )

                        zip_file.writestr(
                            zip_filename,
                            image_data
                        )

                        photo_count += 1

                    except (OSError, ValueError):
                        logger.exception(
                            "Could not add gallery photo %s to ZIP",
                            photo.pk
                        )
                        continue

        if photo_count == 0:
            return Response(
                {
                    "message": (
                        "There are no downloadable photographs "
                        "in your gallery."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        zip_buffer.seek(0)

        return FileResponse(
            zip_buffer,
            as_attachment=True,
            filename="Orebz_Studio_Photos.zip",
            content_type="application/zip"
        )
