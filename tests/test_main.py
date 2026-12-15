import unittest

from job_monitor.main import crossed_notification_threshold, should_send_no_match_status_email


class NotificationThresholdTests(unittest.TestCase):
    def test_new_matching_job_triggers_notification(self):
        self.assertTrue(crossed_notification_threshold(70, None, 45))

    def test_existing_low_score_job_triggers_when_it_becomes_relevant(self):
        previous = {"match_score": 0}
        self.assertTrue(crossed_notification_threshold(61, previous, 45))

    def test_existing_matching_job_does_not_trigger_duplicate_notification(self):
        previous = {"match_score": 75}
        self.assertFalse(crossed_notification_threshold(80, previous, 45))

    def test_no_match_status_email_is_sent_when_enabled(self):
        self.assertTrue(should_send_no_match_status_email([], {"send_no_match_status_email": True}))

    def test_no_match_status_email_is_not_sent_when_disabled(self):
        self.assertFalse(should_send_no_match_status_email([], {"send_no_match_status_email": False}))

    def test_status_email_is_not_sent_when_matches_exist(self):
        self.assertFalse(should_send_no_match_status_email(
            [{"title": "Salesforce Engineer"}],
            {"send_no_match_status_email": True},
        ))

    def test_job_still_below_threshold_does_not_trigger(self):
        previous = {"match_score": 20}
        self.assertFalse(crossed_notification_threshold(39, previous, 45))


if __name__ == "__main__":
    unittest.main()
