"""
Email Service - RoomiAI Hotel Booking Notifications

Sends professional HTML emails for booking confirmations, updates, and cancellations.
Uses Gmail SMTP with App Password from environment variables.
"""

import os
import smtplib
import traceback
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime


def _get_smtp_config():
    """Get Gmail SMTP configuration from environment."""
    return {
        "smtp_server": "smtp.gmail.com",
        "smtp_port": 587,
        "email": os.getenv("GMAIL_ADDRESS", ""),
        "password": os.getenv("GMAIL_APP_PASSWORD", ""),
    }


def _send_email(to_email: str, subject: str, html_body: str) -> bool:
    """Send an HTML email via Gmail SMTP. Returns True on success."""
    config = _get_smtp_config()
    if not config["email"] or not config["password"]:
        print("[EMAIL] GMAIL_ADDRESS or GMAIL_APP_PASSWORD not set, skipping email.")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = f"RoomiAI <{config['email']}>"
        msg["To"] = to_email
        msg["Subject"] = subject

        msg.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP(config["smtp_server"], config["smtp_port"]) as server:
            server.starttls()
            server.login(config["email"], config["password"])
            server.send_message(msg)

        print(f"[EMAIL] SUCCESS - Sent to {to_email}")
        return True
    except Exception as e:
        print(f"[EMAIL] ERROR - Failed to send to {to_email}: {e}")
        traceback.print_exc()
        return False


# ============================================
# HTML Email Templates
# ============================================

_BASE_STYLE = """
<style>
    body { margin: 0; padding: 0; font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%); }
    .container { max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 20px; overflow: hidden; box-shadow: 0 20px 60px rgba(15, 23, 42, 0.12); border: 1px solid rgba(148, 163, 184, 0.15); }
    .header { background: linear-gradient(135deg, rgba(59, 130, 246, 0.95) 0%, rgba(99, 102, 241, 0.9) 100%); padding: 40px 28px; text-align: center; position: relative; overflow: hidden; }
    .header::before { content: ''; position: absolute; top: -50%; right: -50%; width: 300px; height: 300px; background: rgba(255,255,255,0.1); border-radius: 50%; }
    .header h1 { color: #ffffff; font-size: 32px; margin: 0 0 4px; letter-spacing: 0.5px; font-weight: 800; position: relative; z-index: 1; }
    .header p { color: rgba(255,255,255,0.9); font-size: 13px; margin: 0; letter-spacing: 1px; font-weight: 500; position: relative; z-index: 1; }
    .badge { display: inline-block; padding: 8px 20px; border-radius: 25px; font-size: 12px; font-weight: 700; letter-spacing: 0.5px; margin-top: 16px; position: relative; z-index: 1; text-transform: uppercase; }
    .badge-confirmed { background: rgba(34, 197, 94, 0.95); color: #ffffff; box-shadow: 0 8px 24px rgba(34, 197, 94, 0.25); }
    .badge-updated { background: rgba(59, 130, 246, 0.95); color: #ffffff; box-shadow: 0 8px 24px rgba(59, 130, 246, 0.25); }
    .badge-cancelled { background: rgba(239, 68, 68, 0.95); color: #ffffff; box-shadow: 0 8px 24px rgba(239, 68, 68, 0.25); }
    .body-content { padding: 36px 28px; }
    .greeting { font-size: 18px; color: #0f172a; margin-bottom: 12px; font-weight: 700; }
    .intro-text { color: #475569; font-size: 14px; line-height: 1.6; margin-bottom: 24px; }
    .confirmation-box { background: linear-gradient(135deg, rgba(59, 130, 246, 0.08) 0%, rgba(99, 102, 241, 0.05) 100%); border: 2px solid rgba(59, 130, 246, 0.15); border-radius: 14px; padding: 24px; text-align: center; margin: 24px 0; }
    .confirmation-label { color: #64748b; font-size: 11px; margin: 0 0 8px; letter-spacing: 1.5px; text-transform: uppercase; font-weight: 700; }
    .confirmation-number { font-size: 28px; font-weight: 900; color: #3b82f6; letter-spacing: 1px; font-family: 'Courier New', monospace; }
    .details-table { width: 100%; border-collapse: collapse; margin: 24px 0; }
    .details-table td { padding: 14px 0; border-bottom: 1px solid #f1f5f9; font-size: 14px; }
    .details-table td:first-child { color: #64748b; font-weight: 600; width: 40%; }
    .details-table td:last-child { color: #0f172a; font-weight: 600; text-align: right; }
    .total-row td { border-bottom: none; border-top: 2px solid #e2e8f0; padding-top: 16px; }
    .total-row td:first-child { color: #0f172a; font-size: 16px; }
    .total-row td:last-child { color: #3b82f6; font-size: 20px; font-weight: 900; }
    .changes-box { background: linear-gradient(135deg, rgba(59, 130, 246, 0.08) 0%, rgba(99, 102, 241, 0.05) 100%); border: 1px solid rgba(59, 130, 246, 0.15); border-radius: 12px; padding: 18px; margin: 20px 0; }
    .changes-box h3 { color: #3b82f6; margin: 0 0 14px; font-size: 14px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; }
    .change-item { padding: 8px 0; font-size: 13px; color: #475569; }
    .change-old { color: #dc2626; text-decoration: line-through; font-weight: 500; }
    .change-new { color: #16a34a; font-weight: 700; }
    .footer { background: linear-gradient(135deg, rgba(248, 250, 252, 0.8) 0%, rgba(241, 245, 249, 0.6) 100%); padding: 28px; text-align: center; border-top: 1px solid #e2e8f0; }
    .footer p { color: #64748b; font-size: 12px; margin: 6px 0; }
    .footer .roomiai-name { color: #3b82f6; font-weight: 700; font-size: 14px; }
    .cta-note { background: linear-gradient(135deg, rgba(34, 197, 94, 0.08) 0%, rgba(34, 197, 94, 0.04) 100%); border: 1px solid rgba(34, 197, 94, 0.2); border-radius: 10px; padding: 14px 18px; margin: 20px 0; font-size: 13px; color: #15803d; line-height: 1.6; font-weight: 500; }
    .cta-note strong { color: #166534; font-weight: 700; }
</style>
"""


def _build_header(badge_text: str, badge_class: str) -> str:
    return f"""
    <div class="header">
        <h1>🏨 RoomiAI</h1>
        <p>SMART HOTEL RESERVATIONS</p>
        <div class="badge {badge_class}">{badge_text}</div>
    </div>
    """


def _build_footer() -> str:
    return """
    <div class="footer">
        <p class="roomiai-name">🏨 RoomiAI — Smart Hotel Management</p>
        <p>Automated Reservation System</p>
        <p>📞 Support available 24/7 · ✉ support@roomiai.com</p>
        <p style="margin-top:14px; color:#94a3b8; font-size:11px;">This is an automated confirmation. Please do not reply to this email. For assistance, contact our support team.</p>
    </div>
    """


def _build_details_table(data: dict) -> str:
    rows = ""
    fields = [
        ("Guest Name", data.get("guest_name", "—")),
        ("Check-in", data.get("check_in", "—")),
        ("Check-out", data.get("check_out", "—")),
        ("Nights", str(data.get("nights", "—"))),
        ("Room Type", data.get("room_type", "—")),
        ("Guests", str(data.get("num_guests", data.get("guests", "2")))),
        ("Rate / Night", f"${data.get('rate_per_night', 0):.2f}"),
        ("Room Total", f"${data.get('room_total', 0):.2f}"),
    ]
    for label, value in fields:
        rows += f'<tr><td>{label}</td><td>{value}</td></tr>'

    # Services line items (Breakfast, Laundry, Pet-Friendly Add-on).
    # Each is rendered as its own row so the guest sees what they're paying for.
    services = data.get("services") or []
    if services:
        for svc in services:
            name = svc.get("name", "Service")
            line_total = float(svc.get("line_total", 0) or 0)
            rows += f'<tr><td>+ {name}</td><td>${line_total:.2f}</td></tr>'
        services_total = float(data.get("services_total", 0) or 0)
        rows += (
            f'<tr><td><strong>Services Subtotal</strong></td>'
            f'<td><strong>${services_total:.2f}</strong></td></tr>'
        )

    rows += f'<tr><td>Taxes (12.5%)</td><td>${data.get("taxes", 0):.2f}</td></tr>'
    grand_total = data.get("grand_total", 0)
    rows += f'<tr class="total-row"><td>Grand Total</td><td>${grand_total:.2f}</td></tr>'
    return f'<table class="details-table">{rows}</table>'


# ============================================
# Public API Functions
# ============================================

def send_booking_confirmation_email(booking_data: dict) -> bool:
    """Send confirmation email after a new booking is created."""
    to_email = booking_data.get("email", "")
    if not to_email:
        print("[EMAIL] No email address provided, skipping confirmation email.")
        return False

    confirmation_number = booking_data.get("confirmation_number", "N/A")
    guest_name = booking_data.get("guest_name", "Guest")

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>{_BASE_STYLE}</head>
    <body>
        <div class="container">
            {_build_header("✓ BOOKING CONFIRMED", "badge-confirmed")}
            <div class="body-content">
                <p class="greeting">Hello {guest_name}! 👋</p>
                <p class="intro-text">
                    Your booking has been confirmed! We're excited to welcome you. Below is your complete reservation information.
                </p>
                <div class="confirmation-box">
                    <p class="confirmation-label">📋 Your Confirmation Number</p>
                    <p class="confirmation-number">{confirmation_number}</p>
                </div>
                {_build_details_table(booking_data)}
                <div class="cta-note">
                    ⏰ <strong>Check-in:</strong> From 2:00 PM &nbsp;|&nbsp; <strong>Check-out:</strong> Until 11:00 AM<br>
                    Keep your confirmation number ready for a smooth check-in experience!
                </div>
                <p style="color:#64748b; font-size:13px; line-height:1.6; margin-top:20px;">
                    If you have any questions or need to make changes to your reservation, please don't hesitate to contact our support team.
                </p>
            </div>
            {_build_footer()}
        </div>
    </body>
    </html>
    """

    return _send_email(
        to_email,
        f"✓ Booking Confirmed — {confirmation_number} | RoomiAI",
        html
    )


def send_booking_update_email(booking_data: dict, changes: dict = None) -> bool:
    """Send notification email after a booking is updated."""
    to_email = booking_data.get("email", "")
    if not to_email:
        print("[EMAIL] No email address for update notification, skipping.")
        return False

    confirmation_number = booking_data.get("confirmation_number", "N/A")
    guest_name = booking_data.get("guest_name", "Guest")

    changes_html = ""
    if changes:
        items = ""
        for field, detail in changes.items():
            if isinstance(detail, str) and "→" in detail:
                old_val, new_val = detail.split("→", 1)
                items += f'<div class="change-item">✓ <strong>{field}:</strong> <span class="change-old">{old_val.strip()}</span> <strong style="color:#64748b;">→</strong> <span class="change-new">{new_val.strip()}</span></div>'
            else:
                items += f'<div class="change-item">✓ <strong>{field}:</strong> <span class="change-new">{detail}</span></div>'
        changes_html = f'<div class="changes-box"><h3>📝 Changes Made</h3>{items}</div>'

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>{_BASE_STYLE}</head>
    <body>
        <div class="container">
            {_build_header("✎ BOOKING UPDATED", "badge-updated")}
            <div class="body-content">
                <p class="greeting">Hello {guest_name}! 👋</p>
                <p class="intro-text">
                    Your reservation has been updated successfully. Please review the changes below.
                </p>
                <div class="confirmation-box">
                    <p class="confirmation-label">📋 Your Confirmation Number</p>
                    <p class="confirmation-number">{confirmation_number}</p>
                </div>
                {changes_html}
                {_build_details_table(booking_data)}
                <div class="cta-note">
                    ℹ️ Your confirmation number remains the same. Keep it for future reference and check-in.
                </div>
            </div>
            {_build_footer()}
        </div>
    </body>
    </html>
    """

    return _send_email(
        to_email,
        f"✎ Booking Updated — {confirmation_number} | RoomiAI",
        html
    )


def send_booking_cancellation_email(booking_data: dict) -> bool:
    """Send notification email after a booking is cancelled."""
    to_email = booking_data.get("email", "")
    if not to_email:
        print("[EMAIL] No email address for cancellation notification, skipping.")
        return False

    confirmation_number = booking_data.get("confirmation_number", "N/A")
    cancellation_ref = booking_data.get("cancellation_reference", f"CXL-{confirmation_number}")
    guest_name = booking_data.get("guest_name", "Guest")

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>{_BASE_STYLE}</head>
    <body>
        <div class="container">
            {_build_header("✕ BOOKING CANCELLED", "badge-cancelled")}
            <div class="body-content">
                <p class="greeting">Hello {guest_name}!</p>
                <p class="intro-text">
                    Your reservation has been cancelled as requested. We understand and appreciate your business. We hope to welcome you again in the future!
                </p>
                <div class="confirmation-box">
                    <p class="confirmation-label">📋 Cancelled Booking Reference</p>
                    <p class="confirmation-number" style="color:#dc2626;">{confirmation_number}</p>
                    <p style="color:#64748b; font-size:12px; margin-top:10px;">Cancellation Ref: <strong>{cancellation_ref}</strong></p>
                </div>
                {_build_details_table(booking_data)}
                <div class="cta-note" style="background: linear-gradient(135deg, rgba(34, 197, 94, 0.08) 0%, rgba(34, 197, 94, 0.04) 100%); border-color: rgba(34, 197, 94, 0.2); color: #15803d;">
                    💰 <strong>Refund Status:</strong> If applicable, your refund will be processed within 5-7 business days to your original payment method.
                </div>
                <p style="color:#64748b; font-size:13px; line-height:1.6; margin-top:20px;">
                    If you cancelled this booking by mistake or have questions, our support team is available 24/7 to assist you.
                </p>
            </div>
            {_build_footer()}
        </div>
    </body>
    </html>
    """

    return _send_email(
        to_email,
        f"✕ Booking Cancelled — {confirmation_number} | RoomiAI",
        html
    )
