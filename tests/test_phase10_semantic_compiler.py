import json
import unittest

from src.axiom.semantic_compiler import (
    SemanticCompilerRun, _eligible_term, _pair_candidates, _two_endpoints_claim_in_evidence,
    compact_native_series_result, compile_claim, evidence_request_schema, selection_schema,
    verdict_schema, validate_json_decision,
)
from src.axiom.groq_provider import build_request_body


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
    def test_selection_packet_displays_compact_publisher_facets_without_native_identity_handles(self):
        selected = {
            "candidate_id": "C0",
            "left": {
                "term_handle": "T0", "publisher": "MoSPI Consumer Price Index",
                "literal_label": "Coconut", "native_attributes": {
                    "taxonomy_level": "item", "measurements": ["index"],
                    "units": ["index_point"], "geography_levels": ["state"],
                    "frequency": "monthly",
                }, "known_uncertainty": "not_recorded_in_source_metadata",
                "sampled_native_binding_facets": {
                    "measure": "index", "unit": "index_point",
                    "geography": {"level": "state", "path": ["Kerala"]},
                    "time_grain": "monthly", "population": "Combined",
                },
                "parent_chain": [{"label": "Oils and fats", "attributes": {}}],
            },
            "right": {
                "term_handle": "T1", "publisher": "Kerala DES state prices",
                "literal_label": "Coconut (Kg.)", "native_attributes": {
                    "measurements": ["price"], "units": ["INR/kg"],
                    "geography_levels": ["state_or_ut"], "frequency": "monthly",
                }, "known_uncertainty": "not_recorded_in_source_metadata",
                "sampled_native_binding_facets": {
                    "measure": "price", "unit": "INR/kg",
                    "geography": {"level": "state_or_ut", "path": ["Kerala"]},
                    "time_grain": "monthly",
                },
                "parent_chain": [],
            },
        }

        class PromptShell:
            case = {"question": "Find a useful source comparison.", "candidate_menu": [selected]}

        prompt = SemanticCompilerRun._selection_prompt(PromptShell())
        packet = json.loads(prompt.rsplit("Packet: ", 1)[1])
        left_index, right_index = packet["pairs"][0][1:]
        left, right = packet["endpoints"][left_index], packet["endpoints"][right_index]
        self.assertEqual(len(left), 6)
        self.assertEqual(packet["publishers"][left[0]],
                         "MoSPI Consumer Price Index")
        self.assertEqual(left[1], "Coconut")
        self.assertEqual(left[2], ["Oils and fats"])
        self.assertEqual(left[3], "item")
        self.assertEqual(left[4], "not recorded")
        self.assertEqual(left[5],
                         ["index", "index_point", ["state", "Kerala"], "monthly",
                          "Combined", None, None])
        self.assertEqual(right[5][1], "INR/kg")
        self.assertNotIn('"T0"', prompt)
        self.assertNotIn('"T1"', prompt)
        for identity_field in ("series_id", "capture_id", "descriptor_digest", "term_id"):
            self.assertNotIn(identity_field, prompt)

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

        selection = {"candidate_id": "C0"}
        evidence_prompt = SemanticCompilerRun._evidence_prompt(PromptShell(), selection)
        request = {"request": "inspect_publisher_hierarchy"}
        verdict_prompt = SemanticCompilerRun._verdict_prompt(
            PromptShell(), selection, request, selected,
            {"verified_endpoints": [{"publisher": "official metadata"}]}, ("E0", "E1"),
        )
        combined = evidence_prompt + verdict_prompt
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
        valid = {"request": "inspect_native_series"}
        self.assertEqual(validate_json_decision(json.dumps(valid), schema), valid)
        invalid = {"request": "inspect_native_series", "term_handle": "T1"}
        with self.assertRaises(ValueError):
            validate_json_decision(json.dumps(invalid), schema)

    def test_selection_contract_has_only_displayed_candidate_handle_or_abstention(self):
        schema = selection_schema(("C0", "C3"))
        self.assertEqual(validate_json_decision('{"candidate_id":"C3"}', schema),
                         {"candidate_id": "C3"})
        with self.assertRaisesRegex(ValueError, r"validation_path=\$\.candidate_id; constraint=value_in_displayed_enum"):
            validate_json_decision('{"candidate_id":"C9"}', schema)

    def test_candidate_selection_request_uses_provider_enforced_closed_schema(self):
        body, budget, report = build_request_body(
            "Select one displayed candidate.", selection_schema(("C0", "C1")),
            stage="compiler_selection", response_mode="strict_schema",
        )
        response_format = body["response_format"]
        self.assertEqual(response_format["type"], "json_schema")
        self.assertTrue(response_format["json_schema"]["strict"])
        self.assertFalse(response_format["json_schema"]["schema"]["additionalProperties"])
        self.assertLess(budget["total_reserved_tokens"], 8_000)
        self.assertFalse(report["root_schema_enveloped"])

    def test_precise_action_contract_diagnostics_cover_malformed_overlength_and_shape_errors(self):
        schema = selection_schema(("C0",))
        cases = (
            ("{bad", r"validation_path=\$; constraint=valid_json_object"),
            ("x" * 32_001, r"validation_path=\$; constraint=response_bytes<=32000"),
            ("{}", r"validation_path=\$\.candidate_id; constraint=required_field_present"),
            ('{"candidate_id":"C0","action":"select"}',
             r"validation_path=\$\.action; constraint=no_undeclared_fields"),
            ('{"candidate_id":"abstain","reason":"extra"}',
             r"validation_path=\$\.reason; constraint=no_undeclared_fields"),
        )
        for response, expected in cases:
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                validate_json_decision(response, schema)

    def test_evidence_contract_rejects_foreign_handle_and_unsupported_relation_tokens(self):
        schema = evidence_request_schema(("T0", "T1"))
        fixtures = (
            ('{"request":"inspect_native_series","term_handle":"T99"}',
             r"validation_path=\$\.term_handle; constraint=no_undeclared_fields"),
            ('{"request":"related_to"}',
             r"validation_path=\$\.request; constraint=value_in_displayed_enum"),
        )
        for response, expected in fixtures:
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                validate_json_decision(response, schema)

    def test_verdict_rejects_unsupported_relation_and_preserves_semantic_fields(self):
        schema = verdict_schema(("E0", "E1"))
        self.assertEqual(set(schema["required"]), {
            "decision", "selection_rationale", "interpretation",
            "basis_evidence_handles", "contrast_evidence_handles",
            "uncertainty", "alternative_explanation", "downstream_action",
        })
        response = {
            "decision": "causes", "selection_rationale": "Test only",
            "interpretation": "not supported",
            "basis_evidence_handles": ["E0"], "contrast_evidence_handles": ["E1"],
            "uncertainty": "unclear", "alternative_explanation": "another scope",
            "downstream_action": "none",
        }
        with self.assertRaisesRegex(ValueError, r"validation_path=\$\.decision; constraint=value_in_displayed_enum"):
            validate_json_decision(json.dumps(response), schema)

    def test_compiler_rejects_inconsistent_actions_and_duplicate_evidence_instead_of_repairing(self):
        base = {
            "decision": "distinct_from", "selection_rationale": "Useful comparison boundary.",
            "interpretation": "Different measure.", "basis_evidence_handles": [],
            "contrast_evidence_handles": ["E0", "E0"], "uncertainty": "Limited metadata.",
            "alternative_explanation": "Labels may refer to comparable products.",
            "downstream_action": "request_more_evidence",
        }
        with self.assertRaisesRegex(ValueError, r"validation_path=\$\.downstream_action"):
            compile_claim(object(), base, (), {}, path=":memory:")
        with self.assertRaisesRegex(ValueError, r"validation_path=\$\.contrast_evidence_handles; constraint=unique_evidence_handles"):
            compile_claim(object(), {**base, "downstream_action": "exclude_as_direct_comparison"},
                          (), {}, path=":memory:")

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
