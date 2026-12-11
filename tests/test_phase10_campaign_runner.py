import unittest

from scripts.phase10.run_campaign import _failed_closed


class Phase10CampaignGateTests(unittest.TestCase):
    def test_failed_closed_result_stops_remaining_hosted_inference(self):
        self.assertTrue(_failed_closed({"status": "failed_closed", "failure_stage": "compiler_verdict"}))

    def test_reviewable_and_supported_abstention_results_do_not_trip_failure_gate(self):
        for status in ("reviewable_candidate", "complete_abstention", "abstained"):
            with self.subTest(status=status):
                self.assertFalse(_failed_closed({"status": status}))


if __name__ == "__main__":
    unittest.main()
