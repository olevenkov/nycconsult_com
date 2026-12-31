# Contact form backend: Lambda nycconsult-contact-handler (us-east-1), handler index.handler.
# Environment variables: FROM_EMAIL, TO_EMAIL, ALLOWED_ORIGIN. Paste into index.py in the Lambda console.
import json
import os
import re
import boto3

ses = boto3.client("ses")

def _resp(status, body, origin):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "OPTIONS,POST"
        },
        "body": json.dumps(body)
    }

def _sanitize(val, max_len=4000):
    if val is None:
        return ""
    s = str(val).replace("<", "").replace(">", "").strip()
    return s[:max_len]

def handler(event, context):
    origin = os.environ.get("ALLOWED_ORIGIN", "*")
    method = (event.get("httpMethod") or "").upper()

    # CORS preflight
    if method == "OPTIONS":
        return {
            "statusCode": 204,
            "headers": {
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Headers": "Content-Type",
                "Access-Control-Allow-Methods": "OPTIONS,POST"
            },
            "body": ""
        }

    if method != "POST":
        return _resp(405, {"ok": False, "error": "Method Not Allowed"}, origin)

    try:
        payload = json.loads(event.get("body") or "{}")
    except Exception:
        return _resp(400, {"ok": False, "error": "Invalid JSON"}, origin)

    name = _sanitize(payload.get("name"), 120)
    email = _sanitize(payload.get("email"), 200)
    company = _sanitize(payload.get("company"), 200)
    message = _sanitize(payload.get("message"), 4000)

    if not name or not email or not message:
        return _resp(400, {"ok": False, "error": "name, email, and message are required"}, origin)

    if len(message) < 10:
        return _resp(400, {"ok": False, "error": "Message too short"}, origin)

    urgent = re.search(r"\burgent\b", message, re.IGNORECASE) is not None
    subject = "NYCConsult Contact (URGENT)" if urgent else "NYCConsult Contact Request"

    text_body = f"""New NYCConsult Contact Request

Name: {name}
Email: {email}
Company: {company or "N/A"}

Message:
{message}
""".strip()

    message_html = message.replace("\n", "<br/>")
    html_body = f"""
    <h2>New NYCConsult Contact Request</h2>
    <p><strong>Name:</strong> {name}</p>
    <p><strong>Email:</strong> {email}</p>
    <p><strong>Company:</strong> {company or "N/A"}</p>
    <hr/>
    <p><strong>Message:</strong></p>
    <p>{message_html}</p>
    """.strip()

    try:
        ses.send_email(
            Source=os.environ["FROM_EMAIL"],
            Destination={"ToAddresses": [os.environ["TO_EMAIL"]]},
            Message={
                "Subject": {"Data": subject},
                "Body": {
                    "Text": {"Data": text_body},
                    "Html": {"Data": html_body},
                },
            },
            ReplyToAddresses=[email],
        )
    except Exception as e:
        print("SES send_email failed:", str(e))
        return _resp(500, {"ok": False, "error": "Failed to send email"}, origin)

    return _resp(200, {"ok": True}, origin)
