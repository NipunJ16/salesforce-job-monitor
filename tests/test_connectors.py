import json
import unittest
from pathlib import Path

from job_monitor.connectors import (
    CONNECTORS,
    MAX_GENERIC_JOB_PAGES,
    _PageParser,
    _looks_like_job_index,
    _looks_like_job_url,
    extract_job_postings_from_jsonld,
)


class ConnectorTests(unittest.TestCase):
    def test_extracts_schema_org_job_posting(self):
        source = {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": "Salesforce Developer",
            "datePosted": "2026-11-30",
            "description": "<p>Build Salesforce integrations using Apex and LWC.</p>",
            "url": "https://careers.example.com/jobs/salesforce-developer-123",
            "jobLocation": {
                "@type": "Place",
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": "Jaipur",
                    "addressRegion": "Rajasthan",
                    "addressCountry": "IN"
                }
            },
            "hiringOrganization": {"@type": "Organization", "name": "Example Inc"}
        }
        jobs = extract_job_postings_from_jsonld(
            json.dumps(source), "Configured Company", "https://careers.example.com/"
        )
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["company"], "Configured Company")
        self.assertEqual(jobs[0]["title"], "Salesforce Developer")
        self.assertIn("Jaipur", jobs[0]["location"])
        self.assertIn("Apex", jobs[0]["description"])
        self.assertEqual(jobs[0]["posted_at"], "2026-11-30")

    def test_extracts_multiple_job_postings_from_graph(self):
        graph = {
            "@graph": [
                {"@type": "Organization", "name": "Example"},
                {
                    "@type": "JobPosting",
                    "title": "CRM Engineer",
                    "url": "/jobs/crm-engineer-1",
                    "jobLocationType": "TELECOMMUTE"
                },
                {
                    "@type": ["Thing", "JobPosting"],
                    "title": "Salesforce Platform Engineer",
                    "url": "/jobs/salesforce-platform-2"
                }
            ]
        }
        jobs = extract_job_postings_from_jsonld(
            json.dumps(graph), "Example Inc", "https://example.com/careers"
        )
        self.assertEqual(len(jobs), 2)
        self.assertIn("Remote", jobs[0]["location"])
        self.assertTrue(jobs[1]["url"].startswith("https://example.com/"))

    def test_all_configured_source_types_have_collectors_or_are_link_only(self):
        companies = json.loads(Path("config/companies.json").read_text(encoding="utf-8"))
        source_types = {company["ats"] for company in companies if company.get("enabled", True)}
        self.assertEqual(len(companies), 42)
        company_by_name = {company["name"]: company for company in companies}
        self.assertEqual(company_by_name["Copado"]["ats"], "link_only")
        self.assertIn("link_only", source_types)
        self.assertNotIn("unknown", source_types)
        self.assertTrue((source_types - {"link_only"}).issubset(set(CONNECTORS)))
        self.assertNotIn("oracle_hcm", source_types)

    def test_job_openings_urls_are_recognized(self):
        self.assertTrue(_looks_like_job_url(
            "https://www.servicetitan.com/job-openings/salesforce-engineer-123",
            "Salesforce Engineer",
        ))
        self.assertTrue(_looks_like_job_url(
            "https://www.guidewire.com/about/careers/jobs/senior-crm-developer",
            "Senior CRM Developer",
        ))
        self.assertTrue(_looks_like_job_index(
            "https://www.servicetitan.com/job-openings",
            "Job Openings",
        ))

    def test_page_parser_captures_anchor_label_and_next_link(self):
        parser = _PageParser()
        parser.feed(
            '<a href="/job-openings/role-123" aria-label="Next page">'
            '<strong>Salesforce</strong> Developer</a>'
        )
        self.assertEqual(parser.links[0], ("/job-openings/role-123", "Salesforce Developer"))
        self.assertIn("/job-openings/role-123", parser.pagination_links)

    def test_generic_crawler_limit_is_above_five(self):
        self.assertGreaterEqual(MAX_GENERIC_JOB_PAGES, 15)

    def test_oracle_guidewire_and_servicetitan_use_public_career_pages(self):
        companies = json.loads(Path("config/companies.json").read_text(encoding="utf-8"))
        by_name = {item["name"]: item for item in companies}
        self.assertEqual(by_name["Oracle"]["ats"], "career_site")
        self.assertIn("careers.oracle.com", by_name["Oracle"]["career_url"])
        self.assertEqual(by_name["Guidewire"]["ats"], "career_site")
        self.assertIn("guidewire.com/about/careers/jobs", by_name["Guidewire"]["career_url"])
        self.assertEqual(by_name["ServiceTitan"]["ats"], "career_site")
        self.assertIn("servicetitan.com/job-openings", by_name["ServiceTitan"]["career_url"])

    def test_priority_page_links_cover_required_link_only_companies(self):
        links = json.loads(Path("config/priority_career_pages.json").read_text(encoding="utf-8"))
        names = {item["company"] for item in links}
        self.assertTrue({"Akamai", "Workday", "American Express", "Microsoft", "Copado"}.issubset(names))
        for item in links:
            self.assertTrue(item.get("url"))
            self.assertTrue(item.get("filter_labels"))

    def test_priority_links_prefill_only_verified_keyword_parameters(self):
        links = json.loads(Path("config/priority_career_pages.json").read_text(encoding="utf-8"))
        by_company = {item["company"]: item for item in links}

        # Workday uses q= for its public job-board keyword search.
        self.assertIn("q=Salesforce", by_company["Workday"]["url"])

        # Oracle Candidate Experience, Microsoft and Rippling URLs are
        # intentionally not given unverified query parameters.
        self.assertNotIn("keyword=Salesforce", by_company["Akamai"]["url"])
        self.assertIn("selectedWorkplaceTypesFacet=ORA_REMOTE", by_company["Akamai"]["url"])
        self.assertIn("selectedLocationsFacet=300000000469285", by_company["Akamai"]["url"])
        self.assertNotIn("keyword=Salesforce", by_company["American Express"]["url"])
        self.assertNotIn("keywords=Salesforce", by_company["Microsoft"]["url"])
        self.assertNotIn("Salesforce", by_company["Copado"]["url"])

        self.assertIn("Keyword prefilled: Salesforce", by_company["Workday"]["filter_labels"])
        for name in ("Akamai", "American Express", "Microsoft", "Copado"):
            self.assertTrue(
                any("enter Salesforce manually" in label for label in by_company[name]["filter_labels"]),
                name,
            )

    def test_native_sources_have_required_identifiers(self):
        companies = json.loads(Path("config/companies.json").read_text(encoding="utf-8"))
        for company in companies:
            if company["ats"] == "greenhouse":
                self.assertTrue(company.get("board"), company["name"])
            elif company["ats"] == "lever":
                self.assertTrue(company.get("site"), company["name"])
            elif company["ats"] == "workday":
                self.assertTrue(company.get("workday_host"), company["name"])
                self.assertTrue(company.get("tenant"), company["name"])
                self.assertTrue(company.get("site"), company["name"])
            elif company["ats"] == "career_site":
                self.assertTrue(company.get("career_url"), company["name"])


if __name__ == "__main__":
    unittest.main()
