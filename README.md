# Salesforce Job Monitor

A cloud-run Python job tracker for Salesforce / CRM engineering roles. It uses public job-board feeds where available, collects public career-page listings where permitted, scores relevance, stores job history as JSON, and sends **email-only** digests over SMTP. It does not depend on Salesforce or an always-on personal computer.

## Current implementation

- 41 target companies configured in `config/companies.json`.
- Native public job-board connectors:
  - Greenhouse: Conga, GitLab, Druva, Rubrik, Smartsheet, OneTrust and Twilio.
  - Lever: Veeva Systems and Freshworks.
- A best-effort public career-page connector for the other 32 companies. It reads JSON-LD JobPosting records and follows job links from the official career page and its linked job indexes/sitemaps, subject to robots.txt.
- Workday and SmartRecruiters connector code is present, but no current watchlist company is configured to use those connectors as a verified native source.
- Rule-based job scoring; no paid AI API.
- Email digest grouped into company sections, with each company's openings sorted by match score.
- A role relevance gate to avoid generic technical-support/consulting roles merely mentioning Salesforce in their description.
- JSON-based history and duplicate detection.
- SMTP email digest, supporting implicit TLS (port 465) and STARTTLS (commonly port 587).
- Manual GitHub Actions workflow with a safe dry-run option. The daily schedule remains disabled until source coverage and email delivery are accepted.
- Automated unit tests on pushes and pull requests.

## Collection coverage and limitations

A full dry-run on **1 December 2026** checked all 41 configured sources:

- 34 sources returned a parseable response (33 returned one or more job records; Freshworks returned a valid, empty Lever feed).
- 7 sources need dedicated handling or are not crawlable with the current public-page collector: Akamai, Oracle, Guidewire, Workday, ServiceTitan, American Express and Microsoft.
- 1,824 job records were seen in that run. The dry-run found one title/skill match: GitLab — “Release Engineer, Salesforce”, Bangalore, India. It sent no email and saved no history.

This is not yet exhaustive coverage of every opening at every company. For generic career pages, the crawler follows at most 5 job-detail pages by default (individual overrides are set for NetApp and Times Internet). Some pages render jobs only in JavaScript or through proprietary endpoints, and some sites return HTTP 429 or disallow automated access in robots.txt. The app does not bypass robots.txt, bot checks, authentication or access controls. Such companies stay in the watchlist with their official career URL, but are reported as source errors until a permitted, reliable connector is available.

Freshworks currently returns an empty Lever feed; this is treated as a valid feed with no open postings, not as a connector failure.

## Configuring a company source

Edit `config/companies.json`.

**Greenhouse**
```json
{
  "name": "Example Company",
  "ats": "greenhouse",
  "board": "verified-board-token",
  "career_url": "https://job-boards.greenhouse.io/example-company",
  "enabled": true
}
```

**Lever**
```json
{
  "name": "Example Company",
  "ats": "lever",
  "site": "verified-site-token",
  "career_url": "https://jobs.lever.co/example-company",
  "enabled": true
}
```

**Generic public career page**
```json
{
  "name": "Example Company",
  "ats": "career_site",
  "career_url": "https://example.com/careers",
  "enabled": true
}
```

Ashby uses `ats: "ashby"` and a verified `board` identifier. SmartRecruiters uses `ats: "smartrecruiters"` and a verified `company` identifier. Workday requires `workday_host`, `tenant` and `site`; however, Workday public CXS endpoints may return anti-bot challenges/HTTP 429, so do not attempt to circumvent them.

Never assume the company name is its board slug. Verify the official career page and ATS before adding a native board identifier.

## Matching defaults

- Experience target: 3–6 years.
- India / Remote India / Jaipur preferred, with other Indian tech hubs retained as alternatives.
- Salesforce development, platform engineering and relevant CRM engineering roles.
- ₹30 LPA target; compensation is only credited when explicitly disclosed.

A generic “Remote” label is not assumed to mean India-eligible. Salary is not inferred; undisclosed compensation remains unknown rather than causing an automatic rejection. The current title/skill rules are a first pass and should be refined against real job results.

## Email setup

The app is provider-neutral and uses your own SMTP account. Add these as **GitHub Actions repository secrets** (never commit them):

- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USERNAME`
- `SMTP_PASSWORD`
- `EMAIL_TO`

Common settings:

| Provider | SMTP host | Port | Security |
|---|---|---:|---|
| Gmail | `smtp.gmail.com` | `465` | SSL/TLS |
| Gmail | `smtp.gmail.com` | `587` | STARTTLS |
| Outlook / Microsoft 365 | `smtp.office365.com` | `587` | STARTTLS |

For Gmail, use an App Password if your account is eligible and has 2-Step Verification enabled; do not use your normal account password. Microsoft 365 SMTP AUTH may be disabled by the account or tenant administrator.

The app sends one digest when newly discovered jobs cross the notification threshold. The HTML and plain-text versions group postings under company headings, with each company's roles sorted by match score. No email is sent when there are no new matches.

## Deploy to GitHub Actions

1. Keep this repository private.
2. Add the five email secrets under Settings → Secrets and variables → Actions.
3. Review `config/companies.json` and the full-source coverage notes above.
4. Open Actions → Daily Job Monitor → Run workflow. Leave `dry_run` enabled to collect and score without emailing or saving history.
5. Set `dry_run` to false only when you want a live run to send an email and save the current job history.
6. Enable a daily schedule in `.github/workflows/job-monitor.yml` only after you are comfortable with which sources are fully supported and which remain best-effort.

Private repositories have a monthly GitHub Actions allowance. This project is designed for a short daily run; check your account usage.

## Tests

Optional one-time development test (not required for deployment):

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m job_monitor.main --dry-run
```

## Security

- Keep the repository private.
- Store SMTP credentials only in GitHub Actions Secrets.
- Never commit passwords, App Passwords, or mailbox credentials.
- Do not add sensitive personal information or private application notes to the JSON job history.
- Do not publish the job database through a public static site.
