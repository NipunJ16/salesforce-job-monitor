import argparse
from concurrent.futures import ThreadPoolExecutor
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


def crossed_notification_threshold(current_score, previous_job, threshold):
    previous_score = previous_job.get("match_score", 0) if previous_job else 0
    return current_score >= threshold and previous_score < threshold


def should_send_no_match_status_email(new_matches, settings):
    return not new_matches and bool(settings.get("send_no_match_status_email", False))


def run(dry_run=False):
    companies = [item for item in load_json("config/companies.json") if item.get("enabled", True)]
    filters = load_json("config/filters.json")
    priority_pages = load_json("config/priority_career_pages.json")
    settings = load_json("config/settings.json")
    history = load_jobs()
    new_matches = []
    collectable = [company for company in companies if company.get("ats") != "link_only"]
    collected_by_name = {}

    # Scan actual data sources concurrently. Link-only companies are deliberately
    # not called; their official, filtered career links are included in every digest.
    with ThreadPoolExecutor(max_workers=4) as executor:
        collected = list(executor.map(collect_company, collectable))
    collected_by_name = {
        company["name"]: result
        for company, result in zip(collectable, collected)
    }

    stats = {
        "companies_in_watchlist": len(companies),
        "automated_sources": len(collectable),
        "link_only_companies": 0,
        "sources_returned_data": 0,
        "sources_with_errors": 0,
        "jobs_seen": 0,
        "new_matches": 0,
        "source_results": [],
        "errors": [],
    }

    for company in companies:
        source_type = company.get("ats", "missing")
        if source_type == "link_only":
            stats["link_only_companies"] += 1
            stats["source_results"].append({
                "company": company["name"],
                "source_type": "link_only",
                "status": "link_only",
                "jobs_found": 0,
                "career_url": company.get("career_url", ""),
            })
            continue

        jobs, error = collected_by_name.get(company["name"], ([], "Source was not scanned"))
        if error:
            stats["sources_with_errors"] += 1
            result = {
                "company": company["name"],
                "source_type": source_type,
                "status": "error",
                "jobs_found": 0,
                "error": error,
            }
            stats["source_results"].append(result)
            stats["errors"].append(result)
            continue

        stats["sources_returned_data"] += 1
        stats["jobs_seen"] += len(jobs)
        stats["source_results"].append({
            "company": company["name"],
            "source_type": source_type,
            "status": "ok",
            "jobs_found": len(jobs),
        })

        for job in jobs:
            job_id = stable_id(job)
            job["job_id"] = job_id
            job["match_score"], _ = score_job(job, filters)
            job["last_checked_at"] = datetime.now(timezone.utc).isoformat()

            previous = history.get(job_id)
            if previous:
                job["first_seen_at"] = previous.get("first_seen_at", job.get("first_seen_at"))
                job["status"] = previous.get("status", "New")
                history[job_id] = {**previous, **job}

                # Notify when a previously low-scoring posting becomes relevant
                # after its description, location or other source fields change.
                if crossed_notification_threshold(
                    job["match_score"], previous, filters["minimum_notification_score"]
                ):
                    new_matches.append(job)
            else:
                job["status"] = "New"
                history[job_id] = job
                if job["match_score"] >= filters["minimum_notification_score"]:
                    new_matches.append(job)

    stats["new_matches"] = len(new_matches)
    print("SOURCE COLLECTION SUMMARY:")
    print(json.dumps(stats, indent=2, ensure_ascii=False))

    if stats["sources_returned_data"] == 0:
        print("WARNING: No automated source returned a parseable feed; status email will report source errors.")

    if dry_run:
        print("DRY-RUN MATCH PREVIEW:")
        for job in sorted(new_matches, key=lambda item: item.get("match_score", 0), reverse=True):
            print(json.dumps({
                "company": job.get("company"),
                "title": job.get("title"),
                "location": job.get("location"),
                "match_score": job.get("match_score"),
                "role_category": job.get("role_category"),
                "url": job.get("url"),
                "matched_skills": job.get("matched_skills", []),
                "match_reasons": job.get("match_reasons", []),
            }, ensure_ascii=False))
        print("PRIORITY CAREER LINKS INCLUDED IN EMAIL:")
        for item in priority_pages:
            print(json.dumps({
                "company": item.get("company"),
                "url": item.get("url"),
                "filter_labels": item.get("filter_labels", []),
            }, ensure_ascii=False))
        print("Dry run: no email sent and history not saved.")
        return stats

    # Send before persisting so an SMTP failure does not mark matches as notified.
    if new_matches:
        send_digest(new_matches, priority_pages, run_stats=stats, status_only=False)
        print(
            f"Sent email digest with {len(new_matches)} new match(es) "
            f"and {len(priority_pages)} priority career links."
        )
    elif should_send_no_match_status_email(new_matches, settings):
        send_digest([], priority_pages, run_stats=stats, status_only=True)
        print("Sent daily status email: no new matches.")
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
