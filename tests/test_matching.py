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
        self.assertIn("Preferred India/location match", reasons)

    def test_software_engineer_salesforce_title_order_is_accepted(self):
        job = {
            "title": "Software Engineer, Salesforce",
            "location": "Bengaluru, India",
            "description": "4 years of Apex and Lightning Web Components development",
        }
        score, _ = score_job(job, FILTERS)
        self.assertGreater(score, 0)

    def test_generic_crm_engineer_without_salesforce_evidence_is_rejected(self):
        job = {
            "title": "CRM Engineer",
            "location": "India",
            "description": "4 years working on customer relationship management software.",
        }
        score, _ = score_job(job, FILTERS)
        self.assertEqual(score, 0)

    def test_crm_engineer_with_sfdc_and_apex_evidence_is_accepted(self):
        job = {
            "title": "CRM Engineer",
            "location": "India",
            "description": "4 years supporting SFDC integrations with Apex and Salesforce Flows.",
        }
        score, _ = score_job(job, FILTERS)
        self.assertGreater(score, 0)

    def test_business_systems_analyst_with_strong_salesforce_evidence_is_accepted(self):
        job = {
            "title": "Business Systems Analyst",
            "location": "India",
            "description": (
                "Own Salesforce platform enhancements. Work with Apex, Lightning Web Components, "
                "Sales Cloud and Service Cloud. 4 years of relevant experience."
            ),
        }
        score, reasons = score_job(job, FILTERS)
        self.assertGreaterEqual(score, 65)
        self.assertEqual(job["role_category"], "adjacent")
        self.assertTrue(any("Adjacent business-systems role" in reason for reason in reasons))

    def test_enterprise_applications_engineer_with_sfdc_and_apex_is_accepted(self):
        job = {
            "title": "Enterprise Applications Engineer",
            "location": "Jaipur, Rajasthan, India",
            "description": "Maintain SFDC integrations using Apex and Visualforce. 4 years experience.",
        }
        score, _ = score_job(job, FILTERS)
        self.assertGreater(score, 50)
        self.assertEqual(job["role_category"], "adjacent")

    def test_generic_software_engineer_with_salesforce_mentioned_in_description_is_rejected(self):
        job = {
            "title": "Software Engineer",
            "location": "India",
            "description": "Works with several systems, including Salesforce, Apex and LWC. 4 years experience.",
        }
        score, _ = score_job(job, FILTERS)
        self.assertEqual(score, 0)

    def test_adjacent_role_without_strong_salesforce_evidence_is_rejected(self):
        job = {
            "title": "Business Systems Analyst",
            "location": "India",
            "description": "Supports internal business applications and CRM users. 4 years experience.",
        }
        score, _ = score_job(job, FILTERS)
        self.assertEqual(score, 0)

    def test_remote_us_role_is_excluded(self):
        job = {
            "title": "Salesforce Engineer",
            "location": "Remote - United States",
            "description": "4 years Salesforce, Apex and LWC",
        }
        score, reasons = score_job(job, FILTERS)
        self.assertEqual(score, 0)
        self.assertIn("Location is outside the India/India-remote target", reasons)

    def test_remote_without_country_is_retained_for_manual_review(self):
        job = {
            "title": "Salesforce Engineer",
            "location": "Remote",
            "description": "4 years Salesforce, Apex and LWC",
        }
        score, reasons = score_job(job, FILTERS)
        self.assertGreater(score, 0)
        self.assertIn("Remote role; country eligibility needs manual verification", reasons)

    def test_missing_location_is_excluded(self):
        job = {
            "title": "Salesforce Engineer",
            "location": "",
            "description": "4 years Salesforce, Apex and LWC",
        }
        score, reasons = score_job(job, FILTERS)
        self.assertEqual(score, 0)
        self.assertIn("Job location is not disclosed; excluded until location can be verified", reasons)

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
        self.assertEqual(reasons, ["Excluded by job-title filter"])

    def test_technical_support_is_excluded_even_when_salesforce_is_in_title(self):
        job = {
            "title": "Salesforce Technical Support Engineer",
            "location": "India",
            "description": "4 years supporting Salesforce users and incidents.",
        }
        score, _ = score_job(job, FILTERS)
        self.assertEqual(score, 0)

    def test_generic_technical_consultant_role_is_excluded(self):
        job = {
            "title": "Technical Consultant",
            "location": "India - Ahmedabad, Bangalore",
            "description": "4 years of technical consulting with Salesforce and CRM products",
        }
        score, _ = score_job(job, FILTERS)
        self.assertEqual(score, 0)

    def test_matching_does_not_mutate_exclusion_filters(self):
        filters = json.loads(json.dumps(FILTERS))
        before = list(filters["exclude_keywords"])
        for _ in range(3):
            score_job({
                "title": "Salesforce Developer",
                "location": "India",
                "description": "Apex, LWC and Salesforce development",
            }, filters)
        self.assertEqual(filters["exclude_keywords"], before)


if __name__ == "__main__":
    unittest.main()
