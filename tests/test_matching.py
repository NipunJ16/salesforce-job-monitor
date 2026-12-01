import json
import unittest
from pathlib import Path

from job_monitor.matching import score_job

FILTERS = json.loads(Path("config/filters.json").read_text(encoding="utf-8"))


class MatchingTests(unittest.TestCase):
    def test_salesforce_remote_india_role_scores_well(self):
        job = {
            "title": "Salesforce Developer",
            "location": "Remote - India",
            "description": "4+ years Apex, LWC, Aura, Visualforce and Salesforce REST API experience",
        }
        score, reasons = score_job(job, FILTERS)
        self.assertGreaterEqual(score, 80)
        self.assertIn("Location preference match", reasons)

    def test_software_engineer_salesforce_title_order_is_accepted(self):
        job = {
            "title": "Software Engineer, Salesforce",
            "location": "Bengaluru, India",
            "description": "4 years of Apex and Lightning Web Components development",
        }
        score, _ = score_job(job, FILTERS)
        self.assertGreater(score, 0)

    def test_generic_remote_needs_country_verification(self):
        job = {
            "title": "Salesforce Engineer",
            "location": "Remote - United States",
            "description": "4 years Salesforce, Apex and LWC",
        }
        _, reasons = score_job(job, FILTERS)
        self.assertNotIn("Location preference match", reasons)
        self.assertIn("Remote stated; country eligibility needs verification", reasons)

    def test_internal_is_not_mistaken_for_internship(self):
        job = {
            "title": "Salesforce Developer",
            "location": "Jaipur, India",
            "description": "Work with internal Salesforce teams; 4 years Apex and LWC",
        }
        score, _ = score_job(job, FILTERS)
        self.assertGreater(score, 0)

    def test_internship_is_excluded(self):
        job = {
            "title": "Salesforce Developer Intern",
            "location": "India",
            "description": "Apex and LWC",
        }
        score, reasons = score_job(job, FILTERS)
        self.assertEqual(score, 0)
        self.assertEqual(reasons, ["Excluded by keyword"])

    def test_generic_technical_support_role_is_excluded(self):
        job = {
            "title": "Sr. Software Engineer - Technical Support",
            "location": "India - Ahmedabad, Bangalore",
            "description": "4 years of experience supporting enterprise software, Salesforce exposure preferred",
        }
        score, reasons = score_job(job, FILTERS)
        self.assertEqual(score, 0)
        self.assertEqual(reasons, ["Title is not a targeted Salesforce/CRM engineering role"])

    def test_generic_technical_consultant_role_is_excluded(self):
        job = {
            "title": "Technical Consultant",
            "location": "India - Ahmedabad, Bangalore",
            "description": "4 years of technical consulting with Salesforce and CRM products",
        }
        score, _ = score_job(job, FILTERS)
        self.assertEqual(score, 0)


if __name__ == "__main__":
    unittest.main()
