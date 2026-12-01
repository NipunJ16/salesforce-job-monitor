import unittest

from job_monitor.notify import group_jobs_by_company


class NotificationGroupingTests(unittest.TestCase):
    def test_jobs_are_grouped_by_company_and_sorted_by_match_score(self):
        jobs = [
            {"company": "Conga", "title": "Apex Developer", "match_score": 72},
            {"company": "Veeva Systems", "title": "CRM Engineer", "match_score": 81},
            {"company": "Conga", "title": "Salesforce Developer", "match_score": 91},
        ]

        grouped = group_jobs_by_company(jobs)

        self.assertEqual(list(grouped.keys()), ["Conga", "Veeva Systems"])
        self.assertEqual(
            [job["title"] for job in grouped["Conga"]],
            ["Salesforce Developer", "Apex Developer"],
        )
        self.assertEqual(len(grouped["Veeva Systems"]), 1)

    def test_missing_company_uses_fallback_group(self):
        grouped = group_jobs_by_company([
            {"title": "Salesforce Developer", "match_score": 50}
        ])
        self.assertIn("Other companies", grouped)


if __name__ == "__main__":
    unittest.main()
