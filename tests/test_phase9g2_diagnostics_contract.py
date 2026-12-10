import unittest

from src.axiom.semantic_agent import comparison_schema, parse_response
from src.axiom.semantic_decisions import validate_source_assertions


class EvidenceLedDiagnosticContractTests(unittest.TestCase):
    terms = ("T0", "T1")
    evidence = ("E0", "E1", "E2", "E3")

    def test_evidence_led_abstention_requires_applicable_handles(self):
        comparison_schema(
            self.terms, self.evidence, allow_counterexample=False,
            require_abstain_evidence=True,
        )
        context = {
            "term_handles": self.terms, "evidence_handles": self.evidence,
            "allow_counterexample": False, "require_abstain_evidence": True,
        }
        with self.assertRaisesRegex(ValueError, "requires reason, missing evidence"):
            parse_response('{"action":"abstain","reason":"No match.","missing_evidence":[]}',
                           "comparison", context=context)
        with self.assertRaisesRegex(ValueError, "needs applicable exposed evidence"):
            parse_response(
                '{"action":"abstain","reason":"No match.","missing_evidence":[],'
                '"evidence_handles":[]}', "comparison", context=context,
            )
        valid = parse_response(
            '{"action":"abstain","reason":"The publisher parents differ.",'
            '"missing_evidence":["Product processing evidence"],"evidence_handles":["E2","E3"]}',
            "comparison", context=context,
        )
        self.assertEqual(valid["evidence_handles"], ["E2", "E3"])

    def test_native_evidence_handle_name_matches_compact_source_card(self):
        validate_source_assertions(
            {"source_assertions": [{
                "claim": "The source term is Tomato.",
                "evidence_handle": "E0", "support_type": "native_identity",
            }]},
            [{"evidence_handle": "E0", "evidence_kind": "native_identity",
              "authority": "official_catalogue_metadata", "literal_label": "Tomato"}],
        )


if __name__ == "__main__":
    unittest.main()
