import re


NON_INDIA_REMOTE_LOCATIONS = (
    "united states", "usa", "u.s.a.", "canada", "united kingdom", "uk",
    "ireland", "poland", "czech", "germany", "france", "spain", "italy",
    "netherlands", "switzerland", "sweden", "norway", "denmark", "finland",
    "australia", "new zealand", "singapore", "japan", "south korea",
    "brazil", "mexico", "argentina", "israel", "united arab emirates",
)


def _text(job):
    return " ".join((job.get(key) or "") for key in ("title", "description", "location")).lower()


def _contains_phrase(text, phrase):
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])", text) is not None


def _is_excluded_title(title, filters):
    excluded = list(filters.get("excluded_title_keywords", [])) + list(filters.get("exclude_keywords", []))
    return any(_contains_phrase(title, term) for term in excluded)


def _role_relevance(title, description, filters):
    target_titles = filters.get("target_titles", [])
    title_hits = [term for term in target_titles if term in title]

    explicit_salesforce_title = any(
        _contains_phrase(title, term) for term in ("salesforce", "sfdc", "force.com", "apex")
    )
    crm_title = _contains_phrase(title, "crm")
    role_terms = (
        "developer", "engineer", "administrator", "admin", "analyst",
        "architect", "consultant", "technical lead", "platform",
        "product owner", "business systems", "enterprise applications",
        "business applications", "corporate systems", "commercial systems",
        "internal applications",
    )
    role_title = any(term in title for term in role_terms)

    has_salesforce_context = any(
        _contains_phrase(description, term) for term in ("salesforce", "sfdc", "force.com")
    )
    strong_hits = [
        term for term in filters.get("strong_salesforce_skills", [])
        if _contains_phrase(description, term)
    ]

    if explicit_salesforce_title and role_title:
        return "direct", title_hits
    if crm_title and role_title and has_salesforce_context and len(strong_hits) >= 1:
        return "direct", title_hits

    # Adjacent internal application roles need Salesforce plus at least two
    # Salesforce-specific technologies in the job description.
    adjacent_terms = filters.get("adjacent_role_title_terms", [])
    is_adjacent_title = any(term in title for term in adjacent_terms)
    if is_adjacent_title and has_salesforce_context and len(strong_hits) >= 2:
        return "adjacent", title_hits

    return None, title_hits


def _experience_score(text, filters, weight):
    values = re.findall(
        r"(\d+)\s*(?:\+|[-–]\s*\d+|to\s+\d+)?\s*(?:years?|yrs?)",
        text,
        flags=re.IGNORECASE,
    )
    if not values:
        return round(weight * 0.5)

    min_years = filters["experience_min_years"]
    max_years = filters["experience_max_years"]
    years = [int(value) for value in values]

    if any(min_years <= value <= max_years for value in years):
        return weight
    if any(min_years - 1 <= value <= max_years + 1 for value in years):
        return round(weight * 0.6)
    return 0


def score_job(job, filters):
    title = (job.get("title") or "").strip().lower()
    description = (job.get("description") or "").lower()
    location = (job.get("location") or "").lower()
    text = _text(job)

    if _is_excluded_title(title, filters):
        job["matched_skills"] = []
        job["match_reasons"] = ["Excluded by job-title filter"]
        job["role_category"] = "excluded"
        return 0, job["match_reasons"]

    role_category, title_hits = _role_relevance(title, description, filters)
    skill_hits = [
        term for term in filters.get("skill_keywords", [])
        if _contains_phrase(text, term)
    ]

    if not role_category:
        job["matched_skills"] = skill_hits
        job["match_reasons"] = [
            "No direct Salesforce/CRM title match or strong Salesforce evidence for an adjacent business-systems role"
        ]
        job["role_category"] = "not_relevant"
        return 0, job["match_reasons"]

    location_hits = [
        term for term in filters["preferred_locations"]
        if _contains_phrase(location, term)
    ]
    remote_india = any(term in location for term in (
        "remote - india", "india remote", "remote, india", "remote india", "remote (india)"
    ))
    generic_remote = "remote" in location and not location_hits and not remote_india

    # A specified non-India location is outside the user's target market.
    # A country-unspecified Remote role is retained at a low location score for manual review.
    foreign_remote = generic_remote and any(
        _contains_phrase(location, country) for country in NON_INDIA_REMOTE_LOCATIONS
    )
    if foreign_remote or (location and not location_hits and not remote_india and not generic_remote):
        job["matched_skills"] = skill_hits
        job["match_reasons"] = ["Location is outside the India/India-remote target"]
        job["role_category"] = role_category
        return 0, job["match_reasons"]

    if not location:
        job["matched_skills"] = skill_hits
        job["match_reasons"] = ["Job location is not disclosed; excluded until location can be verified"]
        job["role_category"] = role_category
        return 0, job["match_reasons"]

    weights = filters["score_weights"]
    title_score = weights["title"] if role_category == "direct" else round(weights["title"] * 0.8)
    skill_score = round(weights["skills"] * min(len(skill_hits) / 5, 1), 1)
    experience_score = _experience_score(text, filters, weights["experience"])

    if location_hits or remote_india:
        location_score = weights["location"]
    else:
        location_score = round(weights["location"] * 0.25)

    compensation_score = 0
    salary = re.search(
        r"(?:inr|₹|rs\.?\s*)(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|lac)",
        text,
    )
    if salary and float(salary.group(1)) >= filters["target_ctc_lpa"]:
        compensation_score = weights["compensation"]

    total = min(
        100,
        round(title_score + skill_score + experience_score + location_score + compensation_score),
    )

    reasons = [
        "Direct Salesforce/CRM role title match"
        if role_category == "direct"
        else "Adjacent business-systems role with strong Salesforce technology evidence"
    ]
    if title_hits:
        reasons.append("Title keywords: " + ", ".join(title_hits[:4]))
    if skill_hits:
        reasons.append("Skills: " + ", ".join(skill_hits[:8]))
    if location_hits or remote_india:
        reasons.append("Preferred India/location match")
    else:
        reasons.append("Remote role; country eligibility needs manual verification")
    if not salary:
        reasons.append("Compensation not disclosed")

    job["matched_skills"] = skill_hits
    job["match_reasons"] = reasons
    job["role_category"] = role_category
    return total, reasons
