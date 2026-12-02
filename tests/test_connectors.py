import json
import unittest
from pathlib import Path

from job_monitor.connectors import (
    CONNECTORS,
    _oracle_requisitions_from_payload,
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

    def test_oracle_hcm_response_envelope_is_parsed(self):
        payload = {
            "items": [
                {
                    "TotalJobsCount": 2,
                    "requisitionList": [
                        {
                            "Id": 1001,
                            "Title": "Salesforce Developer",
                            "RequisitionNumber": "REQ1001",
                            "PrimaryLocation": "Bengaluru, India",
                            "ExternalApplyURL": "https://careers.oracle.com/job/REQ1001"
                        },
                        {
                            "Id": 1002,
                            "Title": "Business Systems Analyst",
                            "RequisitionNumber": "REQ1002"
                        }
                    ]
                }
            ]
        }
        rows = _oracle_requisitions_from_payload(payload)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["Title"], "Salesforce Developer")

    def test_all_configured_source_types_have_collectors_or_are_link_only(self):
        companies = json.loads(Path("config/companies.json").read_text(encoding="utf-8"))
        source_types = {company["ats"] for company in companies if company.get("enabled", True)}
        self.assertEqual(len(companies), 41)
        self.assertIn("link_only", source_types)
        self.assertNotIn("unknown", source_types)
        self.assertTrue((source_types - {"link_only"}).issubset(set(CONNECTORS)))

    def test_priority_page_links_cover_required_link_only_companies(self):
        links = json.loads(Path("config/priority_career_pages.json").read_text(encoding="utf-8"))
        names = {item["company"] for item in links}
        self.assertEqual(names, {"Akamai", "Workday", "American Express", "Microsoft"})
        for item in links:
            self.assertTrue(item.get("url"))
            self.assertTrue(item.get("filter_labels"))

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
            elif company["ats"] == "oracle_hcm":
                self.assertTrue(company.get("oracle_host"), company["name"])
                self.assertTrue(company.get("oracle_site"), company["name"])
            elif company["ats"] == "career_site":
                self.assertTrue(company.get("career_url"), company["name"])


if __name__ == "__main__":
    unittest.main()
