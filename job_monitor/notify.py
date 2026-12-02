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
    role_category = escape(job.get("role_category", ""))
    role_label = (
        "Adjacent business-systems match"
        if role_category == "adjacent"
        else "Direct Salesforce/CRM match"
    )
    return f"""
      <tr>
        <td style="padding:14px 16px;border-bottom:1px solid #e5e7eb">
          <div style="font-size:16px;font-weight:600;color:#202124">{title}</div>
          <div style="margin-top:5px;color:#5f6368;font-size:14px">{location}</div>
          <div style="margin-top:7px;color:#5f6368;font-size:12px">Match score: {score}/100 · {role_label}</div>
          <div style="margin-top:8px"><a href="{url}" style="color:#1769aa;text-decoration:underline">View job</a></div>
        </td>
      </tr>"""


def _priority_pages_html(priority_pages):
    if not priority_pages:
        return ""
    sections = []
    for item in priority_pages:
        company = escape(item.get("company", "Career page"))
        url = escape(item.get("url", ""), quote=True)
        labels = item.get("filter_labels", [])
        tags = "".join(
            f'<span style="display:inline-block;margin:4px 5px 0 0;padding:4px 8px;background:#f3f4f6;border-radius:12px;color:#374151;font-size:12px">{escape(label)}</span>'
            for label in labels
        )
        instructions = escape(item.get("instructions", "Use the listed keywords and location filters on the official site."))
        sections.append(f"""
          <div style="padding:13px 0;border-bottom:1px solid #e5e7eb">
            <div style="font-weight:600;color:#202124">{company}</div>
            <div style="margin-top:5px"><a href="{url}" style="color:#1769aa;text-decoration:underline">Open career search ↗</a></div>
            <div style="margin-top:5px">{tags}</div>
            <div style="margin-top:6px;color:#5f6368;font-size:12px">{instructions}</div>
          </div>""")
    return f"""
      <section style="margin:28px 0 0;padding:16px;border:1px solid #dbe3ef;border-radius:8px">
        <h3 style="margin:0 0 6px;font-size:17px;color:#202124">Priority career pages</h3>
        <p style="margin:0 0 8px;color:#5f6368;font-size:13px">
          These companies are included in every matching-job email even when automated listings are unavailable.
        </p>
        {''.join(sections)}
      </section>"""


def _plain_text(grouped, total_jobs, priority_pages):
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

    if priority_pages:
        lines.extend(["PRIORITY CAREER PAGES", "======================"])
        for item in priority_pages:
            lines.extend([
                f"{item.get('company', 'Career page')}: {item.get('url', '')}",
                "Suggested filters: " + "; ".join(item.get("filter_labels", [])),
                item.get("instructions", ""),
                "",
            ])
    lines.append("Verify role, location and eligibility on the employer's official application page.")
    return "\n".join(lines)


def build_digest_bodies(jobs, priority_pages=None):
    priority_pages = priority_pages or []
    grouped = group_jobs_by_company(jobs or [])
    total_jobs = len(jobs or [])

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
    if total_jobs:
        summary = f"{total_jobs} new matching job(s) across {company_count} compan{'y' if company_count == 1 else 'ies'}."
    else:
        summary = "No new matching jobs were found in this run."

    html = f"""<!doctype html>
    <html><body style="margin:0;padding:24px;font-family:Arial,Helvetica,sans-serif;color:#202124;background:#ffffff">
      <div style="max-width:760px;margin:0 auto">
        <h2 style="margin:0 0 8px;font-size:24px">Salesforce Job Monitor</h2>
        <p style="margin:0;color:#5f6368;font-size:14px">{summary}</p>
        {''.join(company_sections)}
        {_priority_pages_html(priority_pages)}
        <p style="margin-top:24px;color:#6b7280;font-size:12px">
          Verify role, location and eligibility on the employer's official application page.
        </p>
      </div>
    </body></html>"""

    plain = _plain_text(grouped, total_jobs, priority_pages)
    return plain, html


def send_digest(jobs, priority_pages=None):
    if not jobs:
        return False

    required = ["SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "EMAIL_TO"]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing email secrets: " + ", ".join(missing))

    priority_pages = priority_pages or []
    plain, html = build_digest_bodies(jobs, priority_pages)
    grouped = group_jobs_by_company(jobs)
    company_count = len(grouped)

    message = EmailMessage()
    message["Subject"] = (
        f"Job Monitor: {len(jobs)} new match(es) across {company_count} compan"
        f"{'y' if company_count == 1 else 'ies'}"
    )
    message["From"] = os.environ["SMTP_USERNAME"]
    message["To"] = os.environ["EMAIL_TO"]
    message.set_content(plain)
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
