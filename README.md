# Salesforce Job Monitor

A cloud-run Python job tracker for Salesforce / CRM engineering roles. It uses configured public job-board endpoints, scores relevance, stores job history as JSON, and sends **email-only** digests over SMTP. It does not depend on Salesforce or an always-on personal computer.

## Current implementation

- Public job-board connectors for Greenhouse, Lever, Ashby and SmartRecruiters.
- Configuration for the 41 target companies discussed. Conga is mapped to its public Greenhouse board (`conga`) and Veeva Systems to its Lever board (`veeva`); the remaining company ATS mappings are pending verification.
- Rule-based job scoring; no paid AI API.
- Email digest grouped into company sections, with each company's openings sorted by match score.
- A role-title relevance gate to avoid generic technical-support/consulting roles merely mentioning Salesforce in the description.
- JSON-based history and duplicate detection.
- SMTP email digest, supporting implicit TLS (port 465) and STARTTLS (commonly port 587).
- Manual GitHub Actions workflow with a safe dry-run option. The daily schedule is intentionally not enabled until the first live collection and email delivery are tested.
- Unit tests for core matching rules.

## Important limitations

1. The 41 company entries are a watchlist, **not 41 active collectors yet**. Conga and Veeva Systems are the first two configured sources; the other 39 career portals must be mapped to their real ATS and board/company identifiers before they can be scanned.
2. Workday and custom career sites need dedicated adapters. The project does not guess slugs or bypass access controls.
3. Some public job boards expose only limited details. Descriptions, posting dates, salary and remote eligibility may be unavailable.
4. Salary is not inferred. When compensation is undisclosed, the tracker records it as unknown rather than rejecting a potentially suitable role.
5. Email delivery depends on your SMTP provider and its account policy. No sender can guarantee inbox placement.
6. GitHub scheduled workflows can be delayed. This is a daily job digest, not a real-time alerting system.

## Configure company sources

Edit `config/companies.json`.

**Greenhouse**
```json
{
  "name": "Example Company",
  "ats": "greenhouse",
  "board": "verified-board-token",
  "career_url": "https://boards.greenhouse.io/example-company",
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

Ashby uses `ats: "ashby"` and a verified `board` identifier. SmartRecruiters uses `ats: "smartrecruiters"` and a verified `company` identifier.

Never assume the company name is the board slug. Verify the official career page and its ATS first. Entries marked `unknown` are skipped and counted in the run summary.

## Matching defaults

- Around 4 years of experience; initial range 3–6 years.
- India / Remote India / Jaipur preferred, with other Indian tech hubs retained as alternatives.
- Salesforce development, platform engineering and relevant CRM engineering roles.
- ₹30 LPA target, credited only when the job text explicitly states compensation.

A generic `Remote` label is not assumed to mean India-eligible.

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

The app sends one digest when newly discovered jobs cross the notification threshold. The HTML and plain-text email versions group postings under company headings, with each company's roles sorted by match score. Generic technical support/consulting roles are excluded unless the role title itself identifies a Salesforce/CRM developer, engineer, administrator, platform or consultant role. No email is sent when there are no new matches.

## Deploy to GitHub Actions

1. Keep this repository private.
2. Add the five email secrets listed above under Settings → Secrets and variables → Actions.
3. The Conga Greenhouse and Veeva Lever sources are preconfigured. Confirm them in `config/companies.json` before the first run.
4. Open Actions → Daily Job Monitor → Run workflow and leave `dry_run` enabled for the first test. This collects and scores jobs without emailing or saving history.
5. Check the run logs. After the sources are returning jobs and SMTP email succeeds, enable the daily schedule in `.github/workflows/job-monitor.yml`.

Private repositories have a monthly GitHub Actions allowance. This project is designed for a short daily run; check your account usage.

## Test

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
