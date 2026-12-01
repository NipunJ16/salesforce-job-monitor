import os
import smtplib
from collections import defaultdict
from email.message import EmailMessage
from html import escape


def group_jobs_by_company(jobs):
    grouped = defaultdict(list)
    for job in jobs:
        company = (job.get("company") or "Other companies").strip()
        grouped[company].append(job)

    return {
        company: sorted(items, key=lambda item: item.get("match_score", 0), reverse=True)
        for company, items in sorted(grouped.items(), key=lambda pair: pair[0].casefold())
    }


def _job_html(job):
    url = escape(job.get("url", ""), quote=True)
    title = escape(job.get("title", "Untitled role"))
    location = escape(job.get("location") or "Location not specified")
    score = job.get("match_score", 0)
    return f"""
      <tr>
        <td style="padding:14px 16px;border-bottom:1px solid #e5e7eb">
          <div style="font-size:16px;font-weight:600;color:#202124">{title}</div>
          <div style="margin-top:5px;color:#5f6368;font-size:14px">{location}</div>
          <div style="margin-top:7px;color:#5f6368;font-size:12px">Match score: {score}/100</div>
          <div style="margin-top:8px"><a href="{url}" style="color:#1769aa;text-decoration:underline">View job</a></div>
        </td>
      </tr>"""


def _plain_text(grouped, total_jobs):
    company_count = len(grouped)
    lines = [
        "Salesforce Job Monitor",
        f"{total_jobs} new matching job(s) across {company_count} compan{'y' if company_count == 1 else 'ies'}.",
        "",
    ]
    for company, company_jobs in grouped.items():
        lines.append(f"{company} — {len(company_jobs)} opening(s)")
        lines.append("-" * (len(company) + 22))
        for job in company_jobs:
            lines.extend([
                f"• {job.get('title', 'Untitled role')}",
                f"  Location: {job.get('location') or 'Not specified'}",
                f"  Match score: {job.get('match_score', 0)}/100",
                f"  Apply: {job.get('url', '')}",
                "",
            ])
        lines.append("")
    lines.append("Verify role, location and eligibility on the employer's official application page.")
    return "\n".join(lines)


def send_digest(jobs):
    if not jobs:
        return False

    required = ["SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "EMAIL_TO"]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing email secrets: " + ", ".join(missing))

    grouped = group_jobs_by_company(jobs)
    company_sections = []
    for company, company_jobs in grouped.items():
        heading = escape(company)
        count = len(company_jobs)
        opening_label = "opening" if count == 1 else "openings"
        company_sections.append(f"""
        <section style="margin:24px 0 0;border:1px solid #e5e7eb;border-radius:8px;overflow:hidden">
          <h3 style="margin:0;padding:13px 16px;background:#f3f4f6;color:#202124;font-size:16px">
            {heading}
            <span style="font-weight:400;color:#5f6368;font-size:13px"> · {count} {opening_label}</span>
          </h3>
          <table role="presentation" style="border-collapse:collapse;width:100%">
            {''.join(_job_html(job) for job in company_jobs)}
          </table>
        </section>""")

    company_count = len(grouped)
    html = f"""<!doctype html>
    <html><body style="margin:0;padding:24px;font-family:Arial,Helvetica,sans-serif;color:#202124;background:#ffffff">
      <div style="max-width:760px;margin:0 auto">
        <h2 style="margin:0 0 8px;font-size:24px">Salesforce Job Monitor</h2>
        <p style="margin:0;color:#5f6368;font-size:14px">
          {len(jobs)} new matching job(s) across {company_count} compan{'y' if company_count == 1 else 'ies'}.
        </p>
        {''.join(company_sections)}
        <p style="margin-top:24px;color:#6b7280;font-size:12px">
          Verify the role, location and eligibility on the employer's official application page.
        </p>
      </div>
    </body></html>"""

    message = EmailMessage()
    message["Subject"] = (
        f"Job Monitor: {len(jobs)} new match(es) across {company_count} compan"
        f"{'y' if company_count == 1 else 'ies'}"
    )
    message["From"] = os.environ["SMTP_USERNAME"]
    message["To"] = os.environ["EMAIL_TO"]
    message.set_content(_plain_text(grouped, len(jobs)))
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
