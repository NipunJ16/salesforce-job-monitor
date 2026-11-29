import re


def _text(job):
    return " ".join((job.get(key) or "") for key in ("title", "description", "location")).lower()


def score_job(job, filters):
    text = _text(job)
    title = (job.get("title") or "").lower()
    location = (job.get("location") or "").lower()

    excluded = any(
        re.search(r"\\b" + re.escape(word) + r"\\b", text)
        for word in filters["exclude_keywords"]
    )
    if excluded:
        job["matched_skills"] = []
        job["match_reasons"] = ["Excluded by keyword"]
        return 0, job["match_reasons"]

    title_hits = [term for term in filters["target_titles"] if term in title]
    skill_hits = [term for term in filters["skill_keywords"] if term in text]
    location_hits = [term for term in filters["preferred_locations"] if term in location]
    remote_india = any(term in location for term in (
        "remote - india", "india remote", "remote, india", "remote india", "remote (india)"
    ))
    generic_remote = "remote" in location and not location_hits and not remote_india

    weights = filters["score_weights"]
    title_score = weights["title"] if title_hits else 0
    skill_score = round(weights["skills"] * min(len(skill_hits) / 5, 1), 1)

    experience_score = round(weights["experience"] * 0.5)
    experience_values = re.findall(
        r"(\\d+)\\s*(?:\\+|to|-|–)?\\s*(?:\\d+\\s*)?(?:years|yrs)", text
    )
    if experience_values:
        years = [int(value) for value in experience_values]
        if any(filters["experience_min_years"] <= value <= filters["experience_max_years"] for value in years):
            experience_score = weights["experience"]
        elif any(filters["experience_min_years"] - 1 <= value <= filters["experience_max_years"] + 1 for value in years):
            experience_score = round(weights["experience"] * 0.6)
        else:
            experience_score = 0

    if location_hits or remote_india:
        location_score = weights["location"]
    elif generic_remote:
        location_score = round(weights["location"] * 0.35)
    elif not location:
        location_score = round(weights["location"] * 0.25)
    else:
        location_score = 0

    compensation_score = 0
    salary = re.search(r"(?:inr|₹|rs\\.?\\s*)(\\d+(?:\\.\\d+)?)\\s*(?:lpa|lakhs?|lac)", text)
    if salary and float(salary.group(1)) >= filters["target_ctc_lpa"]:
        compensation_score = weights["compensation"]

    total = min(100, round(title_score + skill_score + experience_score + location_score + compensation_score))
    reasons = []
    if title_hits:
        reasons.append("Title: " + ", ".join(title_hits[:3]))
    if skill_hits:
        reasons.append("Skills: " + ", ".join(skill_hits[:6]))
    if location_hits or remote_india:
        reasons.append("Location preference match")
    elif generic_remote:
        reasons.append("Remote stated; country eligibility needs verification")
    if not salary:
        reasons.append("Compensation not disclosed")

    job["matched_skills"] = skill_hits
    job["match_reasons"] = reasons
    return total, reasons
