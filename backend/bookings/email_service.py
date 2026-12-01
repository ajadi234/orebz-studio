
import json
import os
import urllib.request
import urllib.error


def send_transactional_email(
    email,
    subject,
    message,
    html_content,
    recipient_name=None,
):
    api_key = os.environ.get("BREVO_API_KEY")
    from_email = os.environ.get("BREVO_FROM_EMAIL")
    from_name = os.environ.get(
        "BREVO_FROM_NAME",
        "OREBZ STUDIO"
    )

    if not api_key:
        raise ValueError("BREVO_API_KEY is not configured.")

    if not from_email:
        raise ValueError("BREVO_FROM_EMAIL is not configured.")

    payload = {
        "sender": {
            "name": from_name,
            "email": from_email,
        },
        "to": [
            {
                "email": email,
                **(
                    {"name": recipient_name}
                    if recipient_name else {}
                ),
            }
        ],
        "subject": subject,
        "textContent": message,
        "htmlContent": html_content,
    }

    request = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:
            result = json.loads(
                response.read().decode("utf-8")
            )

            if response.status not in (200, 201):
                raise ValueError(
                    "Brevo did not accept the email."
                )

            if not result.get("messageId"):
                raise ValueError(
                    "Brevo returned no message ID."
                )

            return result

    except urllib.error.HTTPError as error:
        error_body = error.read().decode(
            "utf-8",
            errors="replace"
        )

        raise RuntimeError(
            f"Brevo email error ({error.code}): {error_body}"
        ) from error
