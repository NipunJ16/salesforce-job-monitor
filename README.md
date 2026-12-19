# Salesforce Job Monitor

A cloud-run Python job tracker for Salesforce / CRM engineering roles. It uses public job-board feeds where available, collects public career-page listings where permitted, scores relevance, stores job history as JSON, and sends **email-only** digests over SMTP. It does not depend on Salesforce or an always-on personal computer.

## Current implementation

- 42 target companies in `config/companies.json`.
- Native Greenhouse and Lever connectors, plus a bounded generic public career-page collector.
- Oracle, Guidewire and ServiceTitan use their official public career pages rather than an Oracle-internal REST endpoint or rate-limited Workday CXS endpoints.
- Five link-only priority pages (Akamai, Workday, American Express, Microsoft and Copado) appear in every job-alert and no-match status email.
- Generic career-page collection follows up to 4 linked index/pagination pages and up to 20 detail pages by default (company-specific overrides are supported). It respects robots.txt and uses modest request delays.
- Job alert emails group roles by company. A daily status email is sent when there are no new matches; it includes scan counts, source errors and priority links.
- Rule-based relevance scoring; no paid AI service.
- JSON-based history, duplicate detection and notification when an existing role crosses the relevance threshold after its details change.
- Daily GitHub Actions schedule: 09:00 India Standard Time (03:30 UTC), plus manual dispatch.
- Python unit tests run on pushes and pull requests. Changes to `data/jobs.json` alone do not trigger another test run.

## Source handling and limitations
- **Copado:** its official Rippling-hosted careers board currently returns HTTP 403 to the GitHub Actions collector. Copado remains enabled as a link-only priority company, so its official job board and recommended filters are included in every email without producing a recurring source error.


- **Oracle:** uses the public Oracle Careers search page with an India filter. Oracle's documentation marks the `recruitingCEJobRequisitions` Candidate Experience REST resource as internal-use only, so this monitor deliberately does not call it. The public careers search is a dynamic application; the generic collector may return partial data or need further adjustment if listings are not exposed in crawlable HTML.
- **Guidewire:** uses its official [Search Jobs page](https://www.guidewire.com/about/careers/jobs) rather than the rate-limited Workday CXS endpoint. The page provides public listings and location-type filters, including Remote.
- **ServiceTitan:** uses its official [Job Openings page](https://www.servicetitan.com/job-openings) rather than the rate-limited Workday CXS endpoint. The page presents public job openings.
- Workday CXS requests for Guidewire and ServiceTitan are no longer used. The generic collector does not bypass bot checks, robots.txt, authentication or access controls.
- A valid but empty native feed is different from a source error. Failed sources are reported in status emails.

## Daily emails

The scheduled job runs once a day at **09:00 IST**:
- When new matching jobs are found, it sends a grouped job digest with the four priority career links.
- When no new matching jobs are found, it sends a daily status email with scan coverage, source errors and the same four priority links.

The no-match status email is controlled by `config/settings.json`:
```json
{
  "send_no_match_status_email": true,
  "status_email_include_source_errors": true
}
```

Manual workflow runs default to `dry_run=true`; select `false` only when you intend to send an email and update job history. Scheduled runs are live.

## Run a full source dry run

Use Actions → **Full Career Source Dry Run** → Run workflow to check all configured company sources without sending email or writing job history. This workflow runs the unit tests first, then runs `python -m job_monitor.main --dry-run`.

It also runs when `config/full-source-scan-trigger.txt` changes on `main`. Ordinary code changes do not trigger the full scan. The daily live monitor is a separate workflow.

## Email setup

Keep these repository Actions secrets configured:

- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USERNAME`
- `SMTP_PASSWORD`
- `EMAIL_TO`

For Gmail, use `smtp.gmail.com`, port `465` (SSL/TLS), and a Google App Password stored as `SMTP_PASSWORD`. Never commit SMTP credentials.

## Test

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m job_monitor.main --dry-run
```

The dry run collects and scores jobs without sending email or saving history.

## Security and cost

- Keep the repository private.
- Store SMTP credentials only in GitHub Actions Secrets.
- Do not add passwords or private application notes to source files or tracked job JSON.
- The project uses GitHub Actions, Python, public career listings and your SMTP account; Actions quotas and email-provider sending limits still apply.
