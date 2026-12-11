import json
import unittest

from src.axiom.semantic_compiler import (
    SemanticCompilerRun, _eligible_term, _pair_candidates, _two_endpoints_claim_in_evidence,
    compact_native_series_result, evidence_request_schema, validate_json_decision,
)


def term(term_id, dataset, label, code, attributes):
    return {
        "id": term_id,
        "dataset": dataset,
        "label": label,
        "code": code,
        "attributes": tuple((key, json.dumps(value)) for key, value in attributes.items()),
    }


class Phase10CandidateFrameTests(unittest.TestCase):
    def test_paddy_boundary_excludes_negated_and_price_only_agriculture_terms(self):
        crop = term("crop", "kerala_agriculture", "Paddy (Autumn)", "3:Paddy (Autumn)", {
            "measurements": ["area", "production", "yield"],
            "geography_levels": ["district"],
        })
        excluded = term("excluded", "kerala_agriculture", "Grains (Excluding Paddy)",
                        "C:Grains (Excluding Paddy)", {
                            "measurements": ["area", "production", "yield"],
                            "geography_levels": ["state_or_ut"],
                        })
        price_only = term("agri-price", "kerala_agriculture", "Paddy Local - Quintal",
                          "15:Paddy Local - Quintal", {
                              "measurements": ["price"],
                              "geography_levels": ["state_or_ut"],
                          })
        market = term("market", "kerala_market", "Paddy Jaya (Quintal)", "Paddy-Jaya", {
            "measurements": ["price"],
            "geography_levels": ["market_centre"],
        })
        self.assertTrue(_eligible_term(crop, "boundary"))
        self.assertFalse(_eligible_term(excluded, "boundary"))
        self.assertFalse(_eligible_term(price_only, "boundary"))
        self.assertTrue(_eligible_term(market, "boundary"))
        candidates = _pair_candidates((crop, excluded, price_only, market), "boundary")
        self.assertTrue(candidates)
        self.assertTrue(all("excluded" not in (item["left_id"], item["right_id"])
                            for item in candidates))
        self.assertTrue(all("agri-price" not in (item["left_id"], item["right_id"])
                            for item in candidates))

    def test_cross_publisher_candidate_frame_caps_endpoint_reuse(self):
        terms = [
            term("cpi-1", "cpi", "Green chillies", "01.1.2", {"taxonomy_level": "item"}),
            term("cpi-2", "cpi", "Red onion", "01.1.3", {"taxonomy_level": "item"}),
            term("market-1", "kerala_market", "Green chillies (Quintal)", "m1", {
                "measurements": ["price"], "geography_levels": ["market_centre"],
            }),
            term("market-2", "kerala_market", "Red onion (Quintal)", "m2", {
                "measurements": ["price"], "geography_levels": ["market_centre"],
            }),
            term("des-1", "kerala_des", "Green chillies", "d1", {
                "measurements": ["price"],
            }),
            term("des-2", "kerala_des", "Red onion", "d2", {
                "measurements": ["price"],
            }),
        ]
        candidates = _pair_candidates(terms, "open")
        self.assertTrue(candidates)
        endpoint_counts = {}
        family_counts = {}
        for item in candidates:
            self.assertNotEqual(item["left_id"], item["right_id"])
            self.assertNotEqual(item["source_pair"][0], item["source_pair"][1])
            for endpoint in (item["left_id"], item["right_id"]):
                endpoint_counts[endpoint] = endpoint_counts.get(endpoint, 0) + 1
            family_counts[item["source_pair"]] = family_counts.get(item["source_pair"], 0) + 1
        self.assertLessEqual(max(endpoint_counts.values()), 2)
        self.assertLessEqual(max(family_counts.values()), 2)


class Phase10CompilerGuardTests(unittest.TestCase):
    def test_intermediate_model_rationales_are_not_forwarded_to_later_hosted_stages(self):
        left = {
            "term_handle": "T0", "publisher": "Kerala DES state prices",
            "literal_label": "Coconut", "native_attributes": {"measurements": ["price"]},
            "parent_chain": [], "source_evidence": [{"evidence_handle": "E0"}],
        }
        right = {
            "term_handle": "T1", "publisher": "Kerala DES market prices",
            "literal_label": "Coconut (Quintal)", "native_attributes": {"measurements": ["price"]},
            "parent_chain": [], "source_evidence": [{"evidence_handle": "E1"}],
        }
        selected = {"candidate_id": "C0", "left": left, "right": right}

        class PromptShell:
            case = {"question": "Compare Kerala coconut source scopes.",
                    "candidate_menu": [selected]}

            _card_by_handle = staticmethod(SemanticCompilerRun._card_by_handle)

        selection = {"candidate_id": "C0", "reason": "PRIVATE_SELECTION_REASON_SENTINEL",
                     "analyst_objective": "PRIVATE_OBJECTIVE_SENTINEL"}
        evidence_prompt = SemanticCompilerRun._evidence_prompt(PromptShell(), selection)
        request = {"action": "inspect", "facet": "publisher_hierarchy", "term_handle": "T0",
                   "counterexample_facet": "none", "reason": "PRIVATE_TOOL_REASON_SENTINEL"}
        verdict_prompt = SemanticCompilerRun._verdict_prompt(
            PromptShell(), selection, request, selected,
            {"verified_endpoints": [{"publisher": "official metadata"}]}, ("E0", "E1"),
        )
        combined = evidence_prompt + verdict_prompt
        for private_value in (
            "PRIVATE_SELECTION_REASON_SENTINEL", "PRIVATE_OBJECTIVE_SENTINEL",
            "PRIVATE_TOOL_REASON_SENTINEL",
        ):
            self.assertNotIn(private_value, combined)
        for cleared_value in ("Compare Kerala coconut source scopes.", "T0", "E0", "Coconut"):
            self.assertIn(cleared_value, combined)

    def test_evidence_must_cover_each_selected_endpoint(self):
        endpoint_evidence = {
            "left": {"evidence:left"},
            "right": {"evidence:right"},
            "other": {"evidence:other"},
        }
        self.assertFalse(_two_endpoints_claim_in_evidence(
            ("evidence:left", "evidence:other"), endpoint_evidence, ("left", "right"),
        ))
        self.assertTrue(_two_endpoints_claim_in_evidence(
            ("evidence:left", "evidence:right"), endpoint_evidence, ("left", "right"),
        ))

    def test_dynamic_evidence_request_only_accepts_selected_handles(self):
        schema = evidence_request_schema(("T7", "T11"))
        valid = {
            "action": "inspect", "facet": "native_series", "term_handle": "T11",
            "counterexample_facet": "none", "reason": "Compare exact source descriptors.",
        }
        self.assertEqual(validate_json_decision(json.dumps(valid), schema), valid)
        invalid = {**valid, "term_handle": "T1"}
        with self.assertRaises(ValueError):
            validate_json_decision(json.dumps(invalid), schema)

    def test_native_series_wire_view_keeps_evidence_handle_but_drops_local_ids(self):
        class Handles:
            def _handle(self, kind, identity):
                self.received = (kind, identity)
                return "E4"

        tools = Handles()
        result = compact_native_series_result(tools, {"series": [{
            "dataset": "kerala_market", "series_id": "private-series",
            "capture_id": "private-capture", "label": "Paddy Jaya",
            "geography": "Alappuzha", "frequency": "monthly",
            "measure": "price", "unit": "INR/quintal",
            "evidence_id": "private-evidence",
        }]})
        self.assertEqual(result["native_series"][0]["evidence_handle"], "E4")
        serialized = json.dumps(result)
        self.assertNotIn("private-series", serialized)
        self.assertNotIn("private-capture", serialized)
        self.assertNotIn("private-evidence", serialized)
        self.assertEqual(tools.received, ("evidence", "private-evidence"))


if __name__ == "__main__":
    unittest.main()
