import unittest

from job_monitor.notify import build_digest_bodies, group_jobs_by_company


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

    def test_no_match_status_email_contains_scan_summary_and_priority_links(self):
        priority_pages = [{
            "company": "Akamai",
            "url": "https://careers.example.com/akamai",
            "filter_labels": ["Location: India", "Keyword: Salesforce"],
            "instructions": "Select remote roles."
        }]
        run_stats = {
            "companies_in_watchlist": 41,
            "automated_sources": 37,
            "sources_returned_data": 34,
            "sources_with_errors": 3,
            "jobs_seen": 1200,
            "errors": [{"company": "Oracle", "error": "Public listing page not parseable"}]
        }
        plain, html = build_digest_bodies(
            [], priority_pages, run_stats=run_stats, status_only=True
        )
        self.assertIn("No new matching jobs", plain)
        self.assertIn("34 / 37", plain)
        self.assertIn("Oracle", plain)
        self.assertIn("Akamai", plain)
        self.assertIn("Daily scan complete", html)
        self.assertIn("Sources needing attention", html)
        self.assertIn("Akamai", html)

    def test_priority_pages_appear_in_both_html_and_text_digests(self):
        priority_pages = [
            {
                "company": "Akamai",
                "url": "https://careers.example.com/akamai?keyword=Salesforce",
                "filter_labels": ["Keyword: Salesforce", "Location: India"],
                "instructions": "Remote filter is preselected."
            },
            {
                "company": "Workday",
                "url": "https://careers.example.com/workday?search=Salesforce",
                "filter_labels": ["Keyword: Salesforce", "Location: India"],
                "instructions": "Select India."
            },
            {
                "company": "American Express",
                "url": "https://careers.example.com/amex?keyword=Salesforce",
                "filter_labels": ["Keyword: Salesforce", "Location: India"],
                "instructions": "India location is applied."
            },
            {
                "company": "Microsoft",
                "url": "https://careers.example.com/microsoft?lc=India",
                "filter_labels": ["Keyword: Salesforce", "Location: India"],
                "instructions": "India location is applied."
            }
        ]
        plain, html = build_digest_bodies(
            [{"company": "Conga", "title": "Salesforce Developer", "url": "https://example.com", "match_score": 80}],
            priority_pages,
        )
        for name in ("Akamai", "Workday", "American Express", "Microsoft"):
            self.assertIn(name, plain)
            self.assertIn(name, html)
        self.assertIn("https://careers.example.com/akamai?keyword=Salesforce", plain)
        self.assertIn("Priority career pages", html)
        self.assertIn("Location: India", plain)


if __name__ == "__main__":
    unittest.main()
