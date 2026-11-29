import os
import smtplib
from email.message import EmailMessage
from html import escape


def send_digest(jobs):
    if not jobs:
        return False

    required = ["SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "EMAIL_TO"]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing email secrets: " + ", ".join(missing))

    rows = []
    for job in sorted(jobs, key=lambda item: item.get("match_score", 0), reverse=True):
        url = escape(job.get("url", ""), quote=True)
        rows.append(f"""
        <tr><td style="padding:12px;border-bottom:1px solid #ddd">
          <strong>{escape(job.get('title', ''))}</strong><br>
          {escape(job.get('company', ''))} · {escape(job.get('location', 'Unknown location'))}<br>
          <small>Match score: {job.get('match_score', 0)}/100</small><br>
          <a href="{url}">View job</a>
        </td></tr>""")

    html = f"""<html><body style="font-family:Arial,sans-serif">
    <h2>Salesforce Job Monitor</h2>
    <p>{len(jobs)} new matching job(s) found.</p>
    <table style="border-collapse:collapse;width:100%">{''.join(rows)}</table>
    <p style="color:#666;font-size:12px">Verify role, location and eligibility on the employer's official application page.</p>
    </body></html>"""

    message = EmailMessage()
    message["Subject"] = f"Job Monitor: {len(jobs)} new matching opportunity(ies)"
    message["From"] = os.environ["SMTP_USERNAME"]
    message["To"] = os.environ["EMAIL_TO"]
    message.set_content(f"{len(jobs)} new matching job(s) found. View this email in an HTML-capable mail client.")
    message.add_alternative(html, subtype="html")

    host, port = os.environ["SMTP_HOST"], int(os.environ["SMTP_PORT"])
    username, password = os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"]

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=30) as server:
            server.login(username, password)
            server.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(username, password)
            server.send_message(message)
    return True
