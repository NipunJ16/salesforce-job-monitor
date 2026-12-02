import json
import re
import time
import xml.etree.ElementTree as ET
import urllib.robotparser
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from threading import local

_SESSION_LOCAL = local()
USER_AGENT = "PersonalJobMonitor/1.0 (public career listings)"
TIMEOUT = 10


def _session():
    session = getattr(_SESSION_LOCAL, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/html, application/xml;q=0.9, */*;q=0.8",
        })
        retry = Retry(
            total=1,
            connect=1,
            read=1,
            backoff_factor=0.3,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(["GET", "POST"]),
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _SESSION_LOCAL.session = session
    return session


MAX_WORKDAY_JOBS = 500
MAX_GENERIC_JOB_PAGES = 5
_ROBOTS_CACHE = {}


def clean_html(value):
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", str(value))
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
    response = _session().get(endpoint, timeout=TIMEOUT)
    response.raise_for_status()
    return [
        normalize(company["name"], item.get("title"),
                  (item.get("location") or {}).get("name", ""),
                  item.get("absolute_url"), item.get("content"), item.get("updated_at", ""))
        for item in response.json().get("jobs", [])
    ]


def lever(company):
    endpoint = f"https://api.lever.co/v0/postings/{company['site']}?mode=json"
    response = _session().get(endpoint, timeout=TIMEOUT)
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
    response = _session().get(endpoint, timeout=TIMEOUT)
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
        response = _session().get(endpoint, params={"limit": 100, "offset": offset}, timeout=TIMEOUT)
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


def _workday_location(item):
    value = item.get("locationsText") or item.get("location") or ""
    if isinstance(value, list):
        return ", ".join(str(part) for part in value if part)
    if isinstance(value, dict):
        return ", ".join(str(part) for part in value.values() if part)
    return str(value)


def workday(company):
    host = company["workday_host"]
    tenant = company["tenant"]
    site = company["site"]
    base = f"https://{host}/wday/cxs/{tenant}/{site}"
    endpoint = f"{base}/jobs"
    jobs = []
    offset = 0
    total = None

    while offset < MAX_WORKDAY_JOBS and (total is None or offset < total):
        payload = {
            "appliedFacets": {},
            "limit": 20,
            "offset": offset,
            "searchText": "",
        }
        response = _session().post(endpoint, json=payload, timeout=TIMEOUT)
        response.raise_for_status()
        data = response.json()
        postings = data.get("jobPostings") or []
        if total is None:
            total = int(data.get("total") or len(postings))
        if not postings:
            break

        for item in postings:
            title = item.get("title") or ""
            external_path = item.get("externalPath") or ""
            job_url = urljoin(f"https://{host}", external_path)
            location = _workday_location(item)
            description = ""

            # Descriptions are fetched only for Salesforce/CRM-title jobs, avoiding
            # one detail request for every unrelated listing on large Workday boards.
            if re.search(
                r"\b(salesforce|sfdc|crm|business systems|enterprise applications|business applications|corporate systems)\b",
                title,
                re.IGNORECASE,
            ) and external_path:
                # Workday's CXS detail resource uses /job/{jobId}, while
                # externalPath is the public browser URL (/en-US/.../job/...).
                path_match = re.search(r"/job/([^/?#]+)", external_path, re.IGNORECASE)
                job_id = item.get("jobId") or (path_match.group(1) if path_match else "")
                if job_id:
                    detail_response = _session().get(f"{base}/job/{job_id}", timeout=TIMEOUT)
                    detail_response.raise_for_status()
                    details = detail_response.json().get("jobPostingInfo") or {}
                    description = details.get("jobDescription") or ""
                    location = details.get("location") or location
                    job_url = details.get("externalUrl") or job_url

            jobs.append(normalize(
                company["name"], title, location, job_url,
                description, item.get("postedOn", ""),
            ))
        offset += len(postings)
        if len(postings) < 20:
            break
        time.sleep(0.15)

    return jobs


def _oracle_requisitions_from_payload(payload):
    """Return job requisition rows across Oracle HCM response envelope variants."""
    rows = []
    for item in payload.get("items", []) if isinstance(payload, dict) else []:
        if not isinstance(item, dict):
            continue
        nested = item.get("requisitionList") or item.get("items") or item.get("requisitions")
        if isinstance(nested, list):
            rows.extend(row for row in nested if isinstance(row, dict))
        elif any(key in item for key in ("Title", "title", "Id", "RequisitionNumber")):
            rows.append(item)
    if not rows and isinstance(payload, dict):
        for key in ("requisitionList", "requisitions", "jobs"):
            value = payload.get(key)
            if isinstance(value, list):
                rows.extend(row for row in value if isinstance(row, dict))
    return rows


def _oracle_value(row, *keys):
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return ""


def oracle_hcm(company):
    """Read public job requisitions exposed by an Oracle Candidate Experience site."""
    host = company["oracle_host"]
    site = company["oracle_site"]
    base = f"https://{host}"
    endpoint = f"{base}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
    offset = 0
    limit = 100
    jobs_by_id = {}

    while offset < 1200:
        finder = f"findReqs;siteNumber={site},limit={limit},offset={offset},sortBy=POSTING_DATES_DESC"
        params = {
            "onlyData": "true",
            "expand": "requisitionList.secondaryLocations",
            "finder": finder,
        }
        response = _session().get(endpoint, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        payload = response.json()
        rows = _oracle_requisitions_from_payload(payload)
        if not rows:
            break

        for row in rows:
            req_id = _oracle_value(row, "Id", "id", "RequisitionId", "requisitionId")
            title = _oracle_value(row, "Title", "title", "JobTitle", "jobTitle")
            req_number = _oracle_value(row, "RequisitionNumber", "requisitionNumber")
            location = _oracle_value(
                row, "PrimaryLocation", "primaryLocation", "LocationName",
                "locationName", "PrimaryLocationName"
            )
            description = _oracle_value(
                row, "ExternalDescriptionStr", "externalDescriptionStr",
                "JobDescription", "jobDescription", "Description", "description"
            )
            apply_url = _oracle_value(
                row, "ExternalApplyURL", "externalApplyURL", "ExternalUrl",
                "externalUrl", "ExternalURL"
            )
            if not apply_url:
                apply_url = (
                    f"{base}/hcmUI/CandidateExperience/en/sites/{site}/"
                    f"job/{req_number or req_id}"
                )
            key = str(req_id or req_number or apply_url)
            jobs_by_id[key] = normalize(
                company["name"], title, location, urljoin(base, apply_url),
                description,
                _oracle_value(row, "PostedDate", "postedDate", "PostingDate", "postingDate"),
            )

        if len(rows) < limit:
            break
        offset += len(rows)
        time.sleep(0.1)

    # Some Oracle boards put descriptions only in the detail endpoint. Fetch details
    # only for Salesforce/CRM or adjacent business-platform titles to limit requests.
    for key, job in list(jobs_by_id.items()):
        title = job.get("title", "")
        if not re.search(
            r"\b(salesforce|sfdc|crm|business systems|enterprise applications|business applications)\b",
            title,
            re.IGNORECASE,
        ):
            continue
        if job.get("description"):
            continue
        detail_endpoint = f"{base}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
        finder = f'ById;Id="{key}",siteNumber={site}'
        try:
            detail_response = _session().get(
                detail_endpoint,
                params={"onlyData": "true", "expand": "all", "finder": finder},
                timeout=TIMEOUT,
            )
            detail_response.raise_for_status()
            detail_payload = detail_response.json()
            detail_rows = detail_payload.get("items", []) if isinstance(detail_payload, dict) else []
            detail = detail_rows[0] if detail_rows and isinstance(detail_rows[0], dict) else {}
            description = _oracle_value(
                detail, "ExternalDescriptionStr", "externalDescriptionStr",
                "JobDescription", "jobDescription", "Description", "description"
            )
            if description:
                job["description"] = clean_html(description)
        except (requests.RequestException, ValueError):
            continue

    return list(jobs_by_id.values())


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.meta = {}
        self.json_ld = []
        self.title_parts = []
        self._in_title = False
        self._in_json = False
        self._json_chunks = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.append((attrs["href"], ""))
        if tag == "meta":
            key = attrs.get("property") or attrs.get("name") or attrs.get("itemprop")
            if key and attrs.get("content"):
                self.meta[key.lower()] = attrs["content"]
        if tag == "title":
            self._in_title = True
        if tag == "script" and attrs.get("type", "").lower() == "application/ld+json":
            self._in_json = True
            self._json_chunks = []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script" and self._in_json:
            self._in_json = False
            value = "".join(self._json_chunks).strip()
            if value:
                self.json_ld.append(value)

    def handle_data(self, data):
        if self._in_title:
            self.title_parts.append(data)
        if self._in_json:
            self._json_chunks.append(data)
        if self.links and self.links[-1][1] == "":
            href, _ = self.links[-1]
            self.links[-1] = (href, data.strip())


def _walk_json(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_json(child)


def extract_job_postings_from_jsonld(raw, company_name, page_url):
    """Extract schema.org JobPosting records for deterministic tests and HTML sources."""
    jobs = []
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return jobs

    for item in _walk_json(data):
        kind = item.get("@type", [])
        kinds = [kind] if isinstance(kind, str) else kind
        if not any(str(value).lower() == "jobposting" for value in kinds):
            continue

        title = item.get("title") or item.get("name") or ""
        location_values = item.get("jobLocation") or item.get("applicantLocationRequirements") or []
        if isinstance(location_values, dict):
            location_values = [location_values]
        locations = []
        for loc in location_values if isinstance(location_values, list) else []:
            if not isinstance(loc, dict):
                continue
            address = loc.get("address") or loc
            if isinstance(address, dict):
                bits = [address.get(k) for k in ("addressLocality", "addressRegion", "addressCountry")]
                place = ", ".join(str(bit) for bit in bits if bit)
                if place:
                    locations.append(place)
        if str(item.get("jobLocationType", "")).upper() == "TELECOMMUTE":
            locations.append("Remote")
        url = item.get("url") or item.get("sameAs") or page_url
        organization = item.get("hiringOrganization") or {}
        company = organization.get("name") if isinstance(organization, dict) else None
        jobs.append(normalize(
            company_name or company or "Unknown company",
            title,
            "; ".join(dict.fromkeys(locations)),
            urljoin(page_url, url),
            item.get("description") or "",
            item.get("datePosted") or "",
        ))
    return jobs



def _robots_allowed(url):
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    robots_url = urljoin(origin, "/robots.txt")
    if robots_url not in _ROBOTS_CACHE:
        parser = urllib.robotparser.RobotFileParser()
        parser.set_url(robots_url)
        try:
            response = _session().get(robots_url, timeout=TIMEOUT)
            if response.status_code == 404:
                _ROBOTS_CACHE[robots_url] = None
            elif response.ok:
                parser.parse(response.text.splitlines())
                _ROBOTS_CACHE[robots_url] = parser
            else:
                _ROBOTS_CACHE[robots_url] = False
        except requests.RequestException:
            _ROBOTS_CACHE[robots_url] = False

    rules = _ROBOTS_CACHE[robots_url]
    if rules is None:
        return True
    if rules is False:
        return False
    return rules.can_fetch(USER_AGENT, url)

def _looks_like_job_url(url, text=""):
    parts = urlsplit(url)
    path = parts.path.lower()
    label = (text or "").strip()
    if not label or len(label) < 3 or len(label) > 160:
        label = ""
    patterns = (
        r"/(jobs?|positions?|requisitions?|openings?|vacancies?)/[^/]{2,}",
        r"/(job|position|requisition|opening)[-_][a-z0-9-]{3,}",
        r"/jobdetail/",
        r"/job-details/",
        r"/job-detail/",
        r"/careers/job/",
    )
    return (
        any(re.search(pattern, path) for pattern in patterns)
        or "gh_jid=" in url.lower()
        or "jobid=" in url.lower()
        or "job_id=" in url.lower()
        or bool(label and re.search(r"\b(apply|view job|job details)\b", label, re.I) and "job" in path)
    )


def _looks_like_job_index(url, text=""):
    path = urlsplit(url).path.lower()
    label = (text or "").lower()
    return (
        bool(re.search(r"/(jobs?|job-search|job-listing|open-positions|vacancies)(/|$)", path))
        or any(term in label for term in (
            "view all jobs", "view jobs", "search jobs", "explore jobs",
            "open positions", "current openings", "see opportunities",
            "explore opportunities", "view open roles",
        ))
    )


def _collect_sitemap_urls(root_url, company_name):
    root = urlsplit(root_url)
    origin = f"{root.scheme}://{root.netloc}"
    robots_url = urljoin(origin, "/robots.txt")
    sitemap_urls = []
    try:
        robots = _session().get(robots_url, timeout=TIMEOUT)
        if robots.ok:
            for line in robots.text.splitlines():
                if line.lower().startswith("sitemap:"):
                    sitemap_urls.append(line.split(":", 1)[1].strip())
    except requests.RequestException:
        pass
    sitemap_urls.extend([
        urljoin(origin, "/sitemap.xml"),
        urljoin(root_url, "sitemap.xml"),
    ])

    visited = set()
    job_urls = []
    for sitemap in sitemap_urls[:6]:
        if sitemap in visited:
            continue
        visited.add(sitemap)
        try:
            response = _session().get(sitemap, timeout=TIMEOUT)
            if not response.ok or not response.text.lstrip().startswith("<"):
                continue
            tree = ET.fromstring(response.content)
        except (requests.RequestException, ET.ParseError):
            continue

        locs = [
            node.text.strip() for node in tree.iter()
            if node.tag.lower().endswith("loc") and node.text
        ]
        child_maps = [loc for loc in locs if "sitemap" in urlsplit(loc).path.lower()]
        if child_maps:
            for child in child_maps[:4]:
                if child in visited:
                    continue
                visited.add(child)
                try:
                    child_response = _session().get(child, timeout=TIMEOUT)
                    if not child_response.ok:
                        continue
                    child_tree = ET.fromstring(child_response.content)
                    locs.extend(
                        node.text.strip() for node in child_tree.iter()
                        if node.tag.lower().endswith("loc") and node.text
                    )
                except (requests.RequestException, ET.ParseError):
                    continue

        for loc in locs:
            if _looks_like_job_url(loc, "job details"):
                job_urls.append(loc)
        if job_urls:
            break

    return list(dict.fromkeys(job_urls))


def _parse_career_page(company_name, page_url, html):
    parser = _PageParser()
    parser.feed(html)
    jobs = []
    for raw in parser.json_ld:
        jobs.extend(extract_job_postings_from_jsonld(raw, company_name, page_url))
    links = [
        (urljoin(page_url, href), text)
        for href, text in parser.links
        if urljoin(page_url, href).startswith(("http://", "https://"))
    ]
    return parser, jobs, links


def career_site(company):
    career_url = company.get("career_url")
    if not career_url:
        return []

    if not _robots_allowed(career_url):
        raise RuntimeError("Blocked by the site's robots.txt rules.")
    response = _session().get(career_url, timeout=TIMEOUT)
    response.raise_for_status()
    final_url = response.url
    landing_parser, jobs, landing_links = _parse_career_page(
        company["name"], final_url, response.text
    )

    # Some vendors' career home pages only link to a separate job search page.
    # Follow a small number of explicit job-index links first.
    index_urls = []
    for link_url, label in landing_links:
        if _looks_like_job_index(link_url, label) and link_url != final_url:
            index_urls.append(link_url)
    index_urls = [
        url for url in list(dict.fromkeys(index_urls))
        if _robots_allowed(url)
    ][:3]

    candidate_details = []
    for link_url, label in landing_links:
        if _looks_like_job_url(link_url, label):
            candidate_details.append((link_url, label))

    for index_url in index_urls:
        try:
            index_response = _session().get(index_url, timeout=TIMEOUT)
            if not index_response.ok:
                continue
            _, index_jobs, index_links = _parse_career_page(
                company["name"], index_response.url, index_response.text
            )
            jobs.extend(index_jobs)
            for link_url, label in index_links:
                if _looks_like_job_url(link_url, label):
                    candidate_details.append((link_url, label))
        except requests.RequestException:
            continue

    for sitemap_url in _collect_sitemap_urls(final_url, company["name"]):
        candidate_details.append((sitemap_url, ""))

    # Stable de-duplication. Only pages explicitly linked from the career page,
    # a career index linked from that page, or its public sitemap are followed.
    detail_links = []
    seen = set()
    for link_url, label in candidate_details:
        if link_url not in seen:
            seen.add(link_url)
            detail_links.append((link_url, label))

    page_limit = int(company.get("max_job_pages", MAX_GENERIC_JOB_PAGES))
    crawled = 0
    for job_url, anchor_text in detail_links:
        if crawled >= page_limit:
            break
        if not _robots_allowed(job_url):
            continue
        crawled += 1
        try:
            detail = _session().get(job_url, timeout=TIMEOUT)
            if not detail.ok:
                continue
            detail_parser, page_jobs, _ = _parse_career_page(
                company["name"], detail.url, detail.text
            )
            if page_jobs:
                jobs.extend(page_jobs)
                continue

            page_title = (
                detail_parser.meta.get("og:title")
                or detail_parser.meta.get("twitter:title")
                or " ".join(detail_parser.title_parts).strip()
                or anchor_text
            )
            page_title = re.sub(
                r"\s*[|–-]\s*(careers?|jobs?)\s*.*$",
                "",
                page_title,
                flags=re.IGNORECASE,
            ).strip()
            generic_titles = {
                "careers", "jobs", "job search", "search jobs",
                "open positions", "career opportunities",
            }
            if page_title and page_title.lower() not in generic_titles and len(page_title) <= 160:
                jobs.append(normalize(
                    company["name"],
                    page_title,
                    detail_parser.meta.get("joblocation", ""),
                    detail.url,
                    detail_parser.meta.get("description", ""),
                    detail_parser.meta.get("dateposted", ""),
                ))
        except requests.RequestException:
            continue

    unique = {}
    for job in jobs:
        if not job.get("title"):
            continue
        key = (job["title"].casefold(), job.get("url", "").casefold())
        unique[key] = job
    return list(unique.values())


CONNECTORS = {
    "greenhouse": greenhouse,
    "lever": lever,
    "ashby": ashby,
    "smartrecruiters": smartrecruiters,
    "workday": workday,
    "oracle_hcm": oracle_hcm,
    "career_site": career_site,
}


def collect_company(company):
    ats = company.get("ats")
    connector = CONNECTORS.get(ats)
    if connector is None:
        return [], f"Unsupported source type: {ats or 'missing'}"
    required_keys = {
        "greenhouse": ["board"],
        "lever": ["site"],
        "ashby": ["board"],
        "smartrecruiters": ["company"],
        "workday": ["workday_host", "tenant", "site"],
        "oracle_hcm": ["oracle_host", "oracle_site"],
        "career_site": ["career_url"],
    }[ats]
    missing = [key for key in required_keys if not company.get(key)]
    if missing:
        return [], "Missing source configuration: " + ", ".join(missing)
    try:
        jobs = connector(company)
        if ats in {"career_site", "oracle_hcm"} and not jobs:
            return [], "Career source returned no parseable job postings; the page may require a dedicated API/JavaScript adapter."
        return jobs, None
    except (requests.RequestException, ValueError, KeyError, TypeError, RuntimeError) as exc:
        return [], f"{type(exc).__name__}: {exc}"
