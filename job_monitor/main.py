import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .connectors import collect_company
from .matching import score_job
from .notify import send_digest
from .storage import load_jobs, save_jobs


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def stable_id(job):
    raw_url = (job.get("url") or "").strip()
    if raw_url:
        parts = urlsplit(raw_url)
        canonical_url = urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))
    else:
        canonical_url = ""
    raw = "|".join((
        (job.get("company") or "").strip().lower(),
        (job.get("title") or "").strip().lower(),
        (job.get("location") or "").strip().lower(),
        canonical_url,
    ))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def run(dry_run=False):
    companies = [item for item in load_json("config/companies.json") if item.get("enabled", True)]
    filters = load_json("config/filters.json")
    history = load_jobs()
    new_matches = []
    stats = {
        "companies": len(companies), "configured": 0, "skipped_unconfigured": 0,
        "jobs_seen": 0, "new_matches": 0, "errors": [],
    }

    for company in companies:
        jobs, error = collect_company(company)
        if error:
            if error.startswith("ATS not configured") or error.startswith("Missing verified"):
                stats["skipped_unconfigured"] += 1
            else:
                stats["errors"].append({"company": company["name"], "error": error})
            continue

        stats["configured"] += 1
        for job in jobs:
            stats["jobs_seen"] += 1
            job_id = stable_id(job)
            job["job_id"] = job_id
            job["match_score"], _ = score_job(job, filters)
            job["last_checked_at"] = datetime.now(timezone.utc).isoformat()

            previous = history.get(job_id)
            if previous:
                job["first_seen_at"] = previous.get("first_seen_at", job.get("first_seen_at"))
                job["status"] = previous.get("status", "New")
                history[job_id] = {**previous, **job}
            else:
                job["status"] = "New"
                history[job_id] = job
                if job["match_score"] >= filters["minimum_notification_score"]:
                    new_matches.append(job)

    stats["new_matches"] = len(new_matches)
    print(json.dumps(stats, indent=2))

    if stats["configured"] == 0:
        raise SystemExit("No verified ATS source is configured. Add at least one verified company board before enabling scheduled scans.")

    if dry_run:
        print("DRY-RUN MATCH PREVIEW:")
        for job in sorted(new_matches, key=lambda item: item.get("match_score", 0), reverse=True):
            print(json.dumps({
                "company": job.get("company"),
                "title": job.get("title"),
                "location": job.get("location"),
                "match_score": job.get("match_score"),
                "url": job.get("url"),
                "matched_skills": job.get("matched_skills", []),
                "match_reasons": job.get("match_reasons", []),
            }, ensure_ascii=False))
        print("Dry run: no email sent and history not saved.")
        return stats

    # Send first, then persist, so a failed email does not mark jobs as notified.
    if new_matches:
        send_digest(new_matches)
        print(f"Sent email digest with {len(new_matches)} new match(es).")
    else:
        print("No new matching jobs. No email sent.")
    save_jobs(history)
    return stats


def main():
    parser = argparse.ArgumentParser(description="Collect and score public job postings.")
    parser.add_argument("--dry-run", action="store_true", help="Do not email or save history.")
    args = parser.parse_args()
    run(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
