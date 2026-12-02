# Salesforce Job Monitor

A cloud-run Python job tracker for Salesforce / CRM engineering roles. It uses public job-board feeds where available, collects public career-page listings where permitted, scores relevance, stores job history as JSON, and sends **email-only** digests over SMTP. It does not depend on Salesforce or an always-on personal computer.

## Current implementation

- 41 target companies configured in `config/companies.json`.
- 37 automated sources:
  - Greenhouse: Conga, GitLab, Druva, Rubrik, Smartsheet, OneTrust and Twilio.
  - Lever: Veeva Systems and Freshworks.
  - Workday CXS: Guidewire and ServiceTitan (currently rate-limited with HTTP 429 in GitHub Actions).
  - Oracle HCM public-candidate endpoint: Oracle (the current endpoint response is non-JSON, so this connector is not working yet).
  - Generic public career-page crawler for 25 more companies; it reads Schema.org JobPosting JSON-LD and follows public job links from the career page, linked job indexes and sitemaps, subject to robots.txt.
- 4 link-only priority career pages on every alert email: **Akamai, Workday, American Express and Microsoft**. Their official pages and recommended Salesforce/CRM, India and experience filters are maintained in `config/priority_career_pages.json`.
- Email layout groups postings by company and sorts each company's openings by match score.
- Rule-based matching; no paid AI API.
- JSON-based history, duplicate detection and alerts when an existing posting crosses the relevance threshold after its details change.
- SMTP email digest, supporting implicit TLS (port 465) and STARTTLS (commonly port 587).
- Manual GitHub Actions job-monitor workflow with a safe dry-run option. Daily scheduling is **not enabled**.
- Automated unit tests on pushes and pull requests.

## Latest full-source dry run

The latest full dry-run on **2 December 2026** completed successfully:

| Measure | Result |
|---|---:|
| Companies in watchlist | 41 |
| Automated sources attempted | 37 |
| Link-only priority companies | 4 |
| Automated sources returning a response | 34 |
| Automated source errors | 3 |
| Job records scanned | 1,836 |
| Candidates above notification threshold | 1 |

The 34 successful responses include 33 sources with one or more job records and Freshworks' valid but empty Lever feed. The three current automated-source errors are:

- **Oracle:** its configured Oracle HCM candidate endpoint returned a non-JSON response.
- **Guidewire:** its Workday CXS endpoint returned HTTP 429.
- **ServiceTitan:** its Workday CXS endpoint returned HTTP 429.

The single candidate was **GitLab — Release Engineer, Salesforce**, Bangalore, India, with a match score of 54/100. This is Salesforce-related release engineering rather than a conventional Salesforce Developer title, so review the job description before treating it as a close match.

The full scan was a dry run: no email was sent and no job history was saved.

## Priority career-page emails

Every **job-alert email** includes career links for Akamai, Workday, American Express and Microsoft, even though these four are not scraped automatically. The email includes the recommended filters next to each link.

The application currently sends an email when it discovers new matching jobs. It does **not** send a separate no-match email when there are no new matches. Thus the priority links appear in every job-alert email, not in an empty daily status email.

Some filters are preselected in the URL; others are provided as instructions for manual selection. A generic Remote label must not be assumed to mean India-eligible.

## Career source limitations

This is not exhaustive coverage of every live opening on every company website. For generic career pages, the crawler follows at most 5 job-detail pages by default (NetApp and Times Internet have higher overrides). Some sites render listings only through JavaScript or proprietary endpoints. Some public Workday endpoints rate-limit automated requests. The application does not bypass robots.txt, bot checks, authentication or access controls. A source returning a valid but empty feed is different from a failed source.

## Source configuration

Edit `config/companies.json` and `config/priority_career_pages.json`.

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

**Workday**
```json
{
  "name": "Example Company",
  "ats": "workday",
  "workday_host": "example.wd5.myworkdayjobs.com",
  "tenant": "example",
  "site": "external",
  "career_url": "https://example.wd5.myworkdayjobs.com/external",
  "enabled": true
}
```

**Oracle HCM**
```json
{
  "name": "Example Company",
  "ats": "oracle_hcm",
  "oracle_host": "careers.example.com",
  "oracle_site": "jobsearch",
  "career_url": "https://careers.example.com/",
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

For a priority company that should be linked but not scraped, set `ats: "link_only"` in `config/companies.json` and add its URL plus filter instructions to `config/priority_career_pages.json`. Never assume the company name is its ATS board slug. Verify the official career page and ATS before adding a native board identifier.

## Matching profile

The current rules reflect the target profile:

- Experience: 3–6 years.
- Location: India and Indian technology hubs including Jaipur; India-remote roles are preferred.
- Explicit non-India locations are rejected. Country-unspecified Remote roles are kept at a lower score for manual eligibility review. Roles with no disclosed location are excluded.
- Direct matches: Salesforce/SFDC/Apex titles with developer, engineer, administrator, analyst, consultant, architect or platform responsibilities.
- Generic CRM titles must also include Salesforce/SFDC and at least one strong Salesforce-specific technology in the description.
- Adjacent Business Systems / Enterprise Applications roles qualify only when the description contains Salesforce/SFDC and at least two Salesforce-specific technologies (for example Apex, LWC, Aura, Visualforce, Flow, Sales Cloud or Service Cloud).
- Generic technical support, application support, customer support, internships and unrelated sales roles are excluded.
- Target compensation: ₹30 LPA; compensation points are awarded only when an amount is explicitly disclosed. Undisclosed salary is not inferred.

A match score is a triage aid, not a guarantee of role suitability. Review the job description and country eligibility before applying.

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

A job-alert email contains company-grouped job cards plus the four priority career-page links with suggested filters. No separate no-match email is sent.

## Run and test

1. Keep this repository private.
2. Keep SMTP values only in GitHub Actions Secrets.
3. Open Actions → **Daily Job Monitor** → Run workflow.
4. Leave `dry_run` enabled to collect and score without emailing or saving job history.
5. Set `dry_run` to false for a live run that sends a digest (when new matches exist) and saves job history.
6. The daily schedule remains disabled until source coverage, match quality and email delivery are accepted.

Automated tests: **29 tests passed** in the latest full-source dry-run workflow.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m job_monitor.main --dry-run
```

## Security and cost

- Keep the repository private.
- Store SMTP credentials only in GitHub Actions Secrets.
- Never commit passwords, App Passwords or mailbox credentials.
- Do not add sensitive personal information or private application notes to the JSON job history.
- Do not publish the job database through a public static site.
- The project uses Python, public job listings, GitHub Actions and SMTP; GitHub Actions quotas and the email provider's sending rules still apply.
