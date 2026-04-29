"""Email service - Support for Resend API and Gmail SMTP."""
import os
import smtplib
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# ============================================================================
# RESEND API CONFIGURATION (if using Resend)
# ============================================================================
try:
    import resend
    RESEND_AVAILABLE = True
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
    if RESEND_API_KEY:
        resend.api_key = RESEND_API_KEY
except ImportError:
    RESEND_AVAILABLE = False
    RESEND_API_KEY = None

RESEND_SENDER = os.environ.get("RESEND_SENDER_EMAIL", "onboarding@resend.dev")

# ============================================================================
# GMAIL SMTP CONFIGURATION
# ============================================================================
GMAIL_SENDER_EMAIL = os.environ.get("GMAIL_SENDER_EMAIL", "your_email@gmail.com")
GMAIL_APP_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")  # Use app-specific password

# ============================================================================
# RESEND METHOD
# ============================================================================

def send_email_resend(
    to_email: str,
    subject: str,
    html_content: str,
    plain_text: str = None,
    attachments: list | None = None,
):
    """Send email using Resend API."""
    if not RESEND_AVAILABLE or not RESEND_API_KEY:
        return False, "Resend not configured (missing RESEND_API_KEY or library not installed)."
    
    try:
        payload = {
            "from": RESEND_SENDER,
            "to": to_email,
            "subject": subject,
            "html": html_content,
            "text": plain_text or "See HTML version."
        }
        if attachments:
            payload["attachments"] = [
                {
                    "filename": item["filename"],
                    "content": base64.b64encode(item["content"]).decode("utf-8"),
                }
                for item in attachments
            ]
        response = resend.Emails.send(payload)
        return True, response.get("id", "sent")
    except Exception as e:
        return False, f"Resend error: {str(e)}"

# ============================================================================
# GMAIL SMTP METHOD
# ============================================================================

def send_email_gmail(
    to_email: str,
    subject: str,
    html_content: str,
    plain_text: str = None,
    attachments: list | None = None,
):
    """Send email using Gmail SMTP."""
    if not GMAIL_APP_PASSWORD:
        return False, "Gmail not configured (missing GMAIL_APP_PASSWORD in .env)."
    
    try:
        # Create message
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = GMAIL_SENDER_EMAIL
        msg["To"] = to_email
        
        # Attach plain text and HTML versions
        if plain_text:
            msg.attach(MIMEText(plain_text, "plain"))
        msg.attach(MIMEText(html_content, "html"))

        # Attach files
        for item in attachments or []:
            mime_type = item.get("mime_type", "application/octet-stream")
            maintype, subtype = mime_type.split("/", 1) if "/" in mime_type else ("application", "octet-stream")
            part = MIMEBase(maintype, subtype)
            part.set_payload(item["content"])
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename={item['filename']}")
            msg.attach(part)
        
        # Send via Gmail SMTP
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as server:
            server.login(GMAIL_SENDER_EMAIL, GMAIL_APP_PASSWORD)
            server.send_message(msg)
        
        return True, "Email sent successfully via Gmail"
    except smtplib.SMTPAuthenticationError:
        return False, "Gmail authentication failed. Check GMAIL_SENDER_EMAIL and GMAIL_APP_PASSWORD."
    except smtplib.SMTPException as e:
        return False, f"Gmail SMTP error: {str(e)}"
    except Exception as e:
        return False, f"Gmail error: {str(e)}"

# ============================================================================
# PRIMARY SEND FUNCTION (tries Resend first, falls back to Gmail)
# ============================================================================

def send_email(
    to_email: str,
    subject: str,
    html_content: str,
    plain_text: str = None,
    use_resend: bool = True,
    attachments: list | None = None,
):
    """
    Send email with automatic fallback.
    If use_resend=True and Resend is available, use it. Otherwise fall back to Gmail.
    """
    if use_resend and RESEND_AVAILABLE and RESEND_API_KEY:
        success, message = send_email_resend(to_email, subject, html_content, plain_text, attachments=attachments)
        if success:
            return success, message
        # Fall back to Gmail if Resend fails
    
    # Try Gmail
    return send_email_gmail(to_email, subject, html_content, plain_text, attachments=attachments)

# ============================================================================
# BULK EMAIL FUNCTION
# ============================================================================

def send_bulk_email(recipient_emails: list, subject: str, html_content: str, plain_text: str = None):
    """Send email to multiple recipients."""
    results = {"success": 0, "failed": 0, "errors": []}
    
    for email in recipient_emails:
        success, message = send_email(email, subject, html_content, plain_text)
        if success:
            results["success"] += 1
        else:
            results["failed"] += 1
            results["errors"].append(f"{email}: {message}")
    
    return results

# ============================================================================
# EMAIL TEMPLATES
# ============================================================================

def template_announcement(title: str, content: str, author_name: str):
    """Template for announcement emails."""
    html = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #ddd; border-radius: 8px;">
                <h2 style="color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px;">📢 New Announcement</h2>
                <h3 style="color: #3498db;">{title}</h3>
                <p>{content}</p>
                <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #7f8c8d; font-size: 0.9em;">From: <strong>{author_name}</strong></p>
                <p style="color: #7f8c8d; font-size: 0.9em;">Log in to the portal for more details.</p>
            </div>
        </body>
    </html>
    """
    plain_text = f"{title}\n\n{content}\n\nFrom: {author_name}"
    return html, plain_text

def template_request_status(student_name: str, request_type: str, status: str, reason: str = ""):
    """Template for request status update emails."""
    status_color = {"approved": "#27ae60", "rejected": "#e74c3c", "pending": "#f39c12", "in_review": "#3498db"}
    html = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #ddd; border-radius: 8px;">
                <h2 style="color: #2c3e50;">Your Request Has Been Updated</h2>
                <p>Hi {student_name},</p>
                <p>Your <strong>{request_type}</strong> request has been <strong style="color: {status_color.get(status, '#3498db')};">{status.upper()}</strong>.</p>
                {f"<p><strong>Reason:</strong> {reason}</p>" if reason else ""}
                <p>Log in to the portal to view details.</p>
                <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">
                <p style="color: #7f8c8d; font-size: 0.9em;">Student Information System</p>
            </div>
        </body>
    </html>
    """
    plain_text = f"Your {request_type} request has been {status.upper()}.\n{reason if reason else 'No additional details.'}"
    return html, plain_text

def template_schedule(student_name: str, schedule_text: str):
    """Template for formatted schedule emails."""
    html = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #ddd; border-radius: 8px;">
                <h2 style="color: #2c3e50;">Your Class Schedule</h2>
                <p>Hi {student_name},</p>
                <pre style="background: #f5f5f5; padding: 15px; border-radius: 5px; overflow: auto;">{schedule_text}</pre>
                <p style="color: #7f8c8d; font-size: 0.9em;">Generated from your Student Information System</p>
            </div>
        </body>
    </html>
    """
    plain_text = f"Your Class Schedule\n\n{schedule_text}"
    return html, plain_text


def template_grades(student_name: str, gpa: float, grade_rows: list[dict]):
    """Template for sending a student's grades by email."""
    safe_rows = grade_rows or []
    # Build a simple HTML table.
    header = ["Subject Code", "Subject Title", "Grade", "Semester", "Term", "Credits"]
    body_rows = []
    for r in safe_rows:
        body_rows.append(
            [
                str(r.get("code", "")),
                str(r.get("title", "")),
                "" if r.get("grade") is None else str(r.get("grade")),
                str(r.get("semester", "")),
                str(r.get("term_name", "")),
                "" if r.get("credits") is None else str(r.get("credits")),
            ]
        )

    def _row_html(cols: list[str]) -> str:
        tds = "".join([f"<td style='padding:8px; border-bottom:1px solid #eee;'>{c}</td>" for c in cols])
        return f"<tr>{tds}</tr>"

    table_html = (
        "<table style='width:100%; border-collapse:collapse; font-size: 14px;'>"
        "<thead>"
        + _row_html([f"<strong>{h}</strong>" for h in header])
        + "</thead><tbody>"
        + "".join([_row_html([str(c) for c in row]) for row in body_rows])
        + "</tbody></table>"
    )

    html = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 760px; margin: 0 auto; padding: 20px; border: 1px solid #ddd; border-radius: 8px;">
                <h2 style="color: #2c3e50;">Your Grade Report</h2>
                <p>Hi {student_name},</p>
                <p><strong>Cumulative GPA:</strong> {gpa:.1f} (1.0 highest • &gt;3.0 failing)</p>
                <hr style="border: none; border-top: 1px solid #ddd; margin: 16px 0;">
                {table_html}
                <p style="color: #7f8c8d; font-size: 0.9em; margin-top: 18px;">Generated from your Student Information System</p>
            </div>
        </body>
    </html>
    """

    lines = [
        "Your Grade Report",
        f"Student: {student_name}",
        f"Cumulative GPA: {gpa:.1f} (1.0 highest; >3.0 failing)",
        "",
    ]
    for r in safe_rows:
        lines.append(
            f"- {r.get('code','')}: {r.get('grade','')} ({r.get('semester','')} - {r.get('term_name','')})"
        )
    plain_text = "\n".join(lines)
    return html, plain_text

# ============================================================================
# CONFIGURATION CHECK
# ============================================================================

def get_email_status():
    """Return current email service status."""
    status = {
        "resend_available": RESEND_AVAILABLE and bool(RESEND_API_KEY),
        "gmail_available": bool(GMAIL_APP_PASSWORD),
        "resend_email": RESEND_SENDER if (RESEND_AVAILABLE and RESEND_API_KEY) else "Not configured",
        "gmail_email": GMAIL_SENDER_EMAIL if GMAIL_APP_PASSWORD else "Not configured",
    }
    return status
