import re
from datetime import datetime, timezone
from html import unescape

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "PersonalJobMonitor/1.0 (public career listings)"})
retry = Retry(
    total=3,
    connect=3,
    read=3,
    backoff_factor=0.6,
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=frozenset(["GET"]),
)
adapter = HTTPAdapter(max_retries=retry)
SESSION.mount("https://", adapter)
SESSION.mount("http://", adapter)
TIMEOUT = 25


def clean_html(value):
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", unescape(value)).strip()


def normalize(company, title, location, url, description="", posted_at=""):
    return {
        "company": company,
        "title": (title or "").strip(),
        "location": (location or "").strip(),
        "url": url or "",
        "description": clean_html(description),
        "posted_at": posted_at or "",
        "source": "career_site",
        "first_seen_at": datetime.now(timezone.utc).isoformat(),
    }


def greenhouse(company):
    board = company["board"]
    endpoint = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    response = SESSION.get(endpoint, timeout=TIMEOUT)
    response.raise_for_status()
    return [
        normalize(company["name"], item.get("title"),
                  (item.get("location") or {}).get("name", ""),
                  item.get("absolute_url"), item.get("content"))
        for item in response.json().get("jobs", [])
    ]


def lever(company):
    endpoint = f"https://api.lever.co/v0/postings/{company['site']}?mode=json"
    response = SESSION.get(endpoint, timeout=TIMEOUT)
    response.raise_for_status()
    jobs = []
    for item in response.json():
        categories = item.get("categories") or {}
        jobs.append(normalize(
            company["name"], item.get("text"), categories.get("location", ""),
            item.get("hostedUrl") or item.get("applyUrl"),
            item.get("descriptionPlain") or item.get("description"),
            item.get("createdAt", ""),
        ))
    return jobs


def ashby(company):
    endpoint = f"https://api.ashbyhq.com/posting-api/job-board/{company['board']}"
    response = SESSION.get(endpoint, timeout=TIMEOUT)
    response.raise_for_status()
    jobs = []
    for item in response.json().get("jobs", []):
        location = item.get("location", "")
        if item.get("isRemote"):
            location = f"{location} (Remote)"
        jobs.append(normalize(
            company["name"], item.get("title"), location, item.get("jobUrl"),
            item.get("description"), item.get("publishedAt", ""),
        ))
    return jobs


def smartrecruiters(company):
    endpoint = f"https://api.smartrecruiters.com/v1/companies/{company['company']}/postings"
    jobs, offset = [], 0
    while True:
        response = SESSION.get(endpoint, params={"limit": 100, "offset": offset}, timeout=TIMEOUT)
        response.raise_for_status()
        items = response.json().get("content", [])
        for item in items:
            loc = item.get("location") or {}
            location = ", ".join(part for part in (loc.get("city"), loc.get("region"), loc.get("country")) if part)
            description = (item.get("jobAd") or {}).get("sections", {}).get("jobDescription", {}).get("text", "")
            jobs.append(normalize(
                company["name"], item.get("name"), location,
                item.get("postingUrl") or item.get("applyUrl"), description,
                item.get("releasedDate", ""),
            ))
        if len(items) < 100:
            break
        offset += len(items)
    return jobs


CONNECTORS = {
    "greenhouse": greenhouse,
    "lever": lever,
    "ashby": ashby,
    "smartrecruiters": smartrecruiters,
}


def collect_company(company):
    connector = CONNECTORS.get(company.get("ats"))
    if connector is None:
        return [], f"ATS not configured: {company.get('ats', 'unknown')}"
    required_key = {
        "greenhouse": "board",
        "lever": "site",
        "ashby": "board",
        "smartrecruiters": "company",
    }[company["ats"]]
    if not company.get(required_key):
        return [], f"Missing verified ATS identifier: {required_key}"
    try:
        return connector(company), None
    except (requests.RequestException, ValueError, KeyError) as exc:
        return [], f"{type(exc).__name__}: {exc}"
