import unittest

from scripts.phase9g2.diagnostics import _cards_from_prompt, build_cases
from src.axiom.semantic_agent import comparison_schema, parse_response
from src.axiom.semantic_decisions import validate_source_assertions
from src.axiom.semantic_store import STORE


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

    def test_native_identity_rejects_display_label_crossed_from_another_source(self):
        with self.assertRaisesRegex(ValueError, "disagrees with captured publisher metadata"):
            validate_source_assertions(
                {"source_assertions": [{
                    "claim": "The CPI term Tomato is a source item.",
                    "evidence_handle": "E0", "support_type": "native_identity",
                }]},
                [{"evidence_handle": "E0", "evidence_kind": "native_identity",
                  "authority": "official_catalogue_metadata", "literal_label": "Tomato",
                  "content": {"label": "Tomato (Kg.)"}}],
            )


@unittest.skipUnless(STORE.is_file(), "Captured semantic projection is unavailable.")
class DiagnosticEvidenceBindingTests(unittest.TestCase):
    def test_boundary_cards_follow_evidence_ids_not_query_return_order(self):
        case = build_cases()["ontology_boundary"]
        cards = _cards_from_prompt(case["prompt"])
        terms = case["source_terms"]
        self.assertEqual([item["dataset"] for item in terms], ["cpi", "kerala_des"])
        self.assertEqual([item["source"] for item in cards], ["MoSPI CPI", "Kerala DES state prices"])
        self.assertEqual([item["content"]["label"] for item in cards],
                         [item["label"] for item in terms])


if __name__ == "__main__":
    unittest.main()
