import unittest
from unittest.mock import patch

from scripts.phase10.read_comparison import _case_and_question


class Phase10ReaderComparisonTests(unittest.TestCase):
    def test_symmetric_claim_endpoint_canonicalization_preserves_exact_selected_pair(self):
        selected = {
            "candidate_id": "C0", "left_id": "native-b", "right_id": "native-a",
            "left": {"publisher": "Publisher B", "literal_label": "Term B"},
            "right": {"publisher": "Publisher A", "literal_label": "Term A"},
        }
        case = {"candidate_menu": [selected]}
        result = {
            "case_id": "open", "status": "reviewable_candidate",
            "compiler": {"claim": {
                "claim_id": "claim:test", "subject_id": "native-a", "object_id": "native-b",
            }},
            "decision": {"selection": {"candidate_id": "C0"}},
        }
        with patch("scripts.phase10.read_comparison.build_candidate_frame", return_value=case):
            claim, root, question = _case_and_question(result, "isolated-store")
        self.assertEqual(claim["claim_id"], "claim:test")
        self.assertEqual(root, "native-b")
        self.assertIn("Publisher B: Term B", question)
        self.assertIn("Publisher A: Term A", question)


if __name__ == "__main__":
    unittest.main()
