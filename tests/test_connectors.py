import json
import unittest
from pathlib import Path

from job_monitor.connectors import CONNECTORS, extract_job_postings_from_jsonld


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

    def test_all_configured_source_types_have_collectors(self):
        companies = json.loads(
            Path("config/companies.json").read_text(encoding="utf-8")
        )
        source_types = {company["ats"] for company in companies if company.get("enabled", True)}
        self.assertEqual(len(companies), 41)
        self.assertNotIn("unknown", source_types)
        self.assertTrue(source_types.issubset(set(CONNECTORS)))

    def test_native_ats_configuration_has_required_identifiers(self):
        companies = json.loads(
            Path("config/companies.json").read_text(encoding="utf-8")
        )
        for company in companies:
            if company["ats"] == "greenhouse":
                self.assertTrue(company.get("board"), company["name"])
            elif company["ats"] == "lever":
                self.assertTrue(company.get("site"), company["name"])
            elif company["ats"] == "career_site":
                self.assertTrue(company.get("career_url"), company["name"])


if __name__ == "__main__":
    unittest.main()
