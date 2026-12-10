import unittest
from unittest.mock import patch
from types import SimpleNamespace

from src.axiom.semantic_documents import LocalOfficialDocuments
from src.axiom.semantic_intelligence import assessment_schema, selection_schema, validate_assessment
from src.axiom.semantic_agent import ACTION_FIELDS, ACTION_PROPERTIES
from src.axiom.semantic_frontier import _diverse_order, search_frontier
from src.axiom.semantic_tools import SemanticTools
from scripts.phase9d1.run_experiments import (
    _call, _coverage_candidates_without_recall_pair, _coverage_comparator,
    _proposal_with_assessment_concepts,
)


class Phase9D1IntelligenceContractTests(unittest.TestCase):
    def test_model_contract_separates_catalogue_and_document_citations(self):
        schema = assessment_schema(("T0", "T1"), ("E0",), ("D0",))
        properties = schema["properties"]
        self.assertEqual(properties["source_interpretations"]["items"]["properties"][
            "evidence_handles"]["items"]["enum"], ["E0", "D0"])
        proposal_evidence = properties["semantic_proposals"]["items"]["properties"][
            "evidence_handles"]["items"]["enum"]
        self.assertEqual(proposal_evidence, ["E0"])

    def test_assessment_keeps_prior_and_outcome_authority_explicit(self):
        response = {
            "decision_type": "mechanism_hypothesis",
            "interpretation": "A proposed pathway requires further testing.",
            "concepts": [],
            "semantic_proposals": [],
            "source_interpretations": [{"statement": "The document defines the collection unit.",
                                         "evidence_handles": ["D0"]}],
            "domain_priors": ["A price transmission pathway is plausible."],
            "mechanism": {
                "status": "proposed", "direction": "positive",
                "rationale_prior": "Cost pass-through may transmit input changes.",
                "rationale_source_interpretation": "The document describes a price series.",
                "source_evidence_handles": ["D0"],
                "proposed_observable": "A change in the downstream price after a cost change.",
                "required_variables": ["input cost", "output price"],
                "rival_explanation": "Common demand or seasonality.",
                "falsifier": "No directional response under a predeclared window.",
                "evidence_gaps": ["Transaction-stage definition"],
            },
            "statistical_hypothesis": {
                "status": "proposed", "profile": "monthly_percent_change_lags_v1",
                "predicted_direction": "positive", "test_window_rationale": "Use contiguous months.",
                "outcome_seen": False, "missing_variables": [],
            },
            "missing_evidence": ["Quantity or transaction-stage records"],
        }
        self.assertEqual(validate_assessment(
            response, ("T0", "T1"), ("E0",), ("D0",), outcome_seen=False,
        ), (True, "valid"))
        malformed = dict(response)
        malformed.pop("mechanism")
        self.assertIn("assessment_schema_invalid", validate_assessment(
            malformed, ("T0", "T1"), ("E0",), ("D0",), outcome_seen=False,
        )[1])
        response["statistical_hypothesis"]["outcome_seen"] = True
        self.assertEqual(validate_assessment(
            response, ("T0", "T1"), ("E0",), ("D0",), outcome_seen=False,
        )[1], "outcome_visibility_mismatch")

    def test_new_tools_are_registered_without_removing_existing_actions(self):
        self.assertTrue(hasattr(SemanticTools, "inspect_binding"))
        self.assertTrue(hasattr(SemanticTools, "search_documents"))
        self.assertTrue(hasattr(SemanticTools, "search_frontier"))
        for action in ("inspect_term", "list_bindings", "inspect_series", "propose", "finish"):
            self.assertIn(action, ACTION_FIELDS)
        self.assertEqual(len(ACTION_FIELDS), 8)
        self.assertNotIn("search_documents", ACTION_PROPERTIES)
        self.assertEqual(selection_schema(("C0",))["properties"]["candidate"]["enum"],
                         ["C0", "none"])

    def test_frontier_continuation_counts_sparse_diverse_pages(self):
        terms = tuple({
            "id": f"term:{index}", "dataset": "wpi", "namespace": "wpi",
            "code": f"code:{index}", "label": f"coconut item {index}",
            "parent_id": None, "attributes": {}, "evidence_id": f"evidence:{index}",
            "rank": 10,
        } for index in range(9))
        opportunities = {item["id"]: {
            "compatible_term_pairs": 0, "longest_common_months": 0,
            "basis": "fixture",
        } for item in terms}
        pages = []
        offset = 0
        with patch("src.axiom.semantic_frontier._term_candidates", return_value=terms), \
                patch("src.axiom.semantic_frontier._projection_captures", return_value={}), \
                patch("src.axiom.semantic_frontier._opportunity_scores", return_value=opportunities):
            while True:
                page = search_frontier(
                    "projection:test", query="coconut", limit=12, offset=offset,
                    source_limit=4, path="unused", catalogue=object(),
                )
                pages.append(page)
                if page["next_offset"] is None:
                    break
                offset = page["next_offset"]
        self.assertEqual([page["returned"] for page in pages], [4, 4, 1])
        self.assertEqual([page["offset"] for page in pages], [0, 4, 8])
        self.assertEqual([page["unvisited_opportunities"] for page in pages], [5, 1, 0])
        self.assertEqual(len({item["term_handle"] for page in pages for item in page["terms"]}), 9)

    def test_relevance_precedes_opportunity_within_frontier_ranking(self):
        terms = (
            {"id": "exact", "dataset": "wpi", "label": "coconut oil", "rank": 12,
             "exact_phrase_match": True, "exact_query_matches": 2},
            {"id": "weak", "dataset": "wpi", "label": "coconut derived item", "rank": 40,
             "exact_phrase_match": False, "exact_query_matches": 1},
        )
        opportunities = {
            "exact": {"compatible_term_pairs": 0, "longest_common_months": 0},
            "weak": {"compatible_term_pairs": 50, "longest_common_months": 47},
        }
        pages = _diverse_order(terms, opportunities, page_size=2, source_limit=2)
        self.assertEqual([item["id"] for item in pages[0]], ["exact", "weak"])

    def test_recall_only_pair_is_excluded_from_agent_and_comparator_pool(self):
        candidates = tuple(SimpleNamespace(id=value, status=status) for value, status in (
            ("recall-only", "eligible"), ("allowed-blocked", "blocked"),
            ("allowed-eligible", "eligible"),
        ))
        selected = _coverage_candidates_without_recall_pair(candidates, {"recall-only"})
        self.assertEqual([item.id for item in selected], ["allowed-blocked", "allowed-eligible"])
        self.assertEqual(_coverage_comparator(selected).id, "allowed-eligible")
        self.assertIsNone(_coverage_comparator(()))

    def test_relation_proposal_uses_canonical_assessment_concepts(self):
        concepts = [
            {"concept_handle": "N0", "label": "Input", "definition": "An input.",
             "source_terms": ["T0"]},
            {"concept_handle": "N1", "label": "Output", "definition": "An output.",
             "source_terms": ["T1"]},
        ]
        proposal = {"subject": "N0", "relation": "potentially_influences",
                    "object": "N1", "concepts": []}
        compiled = _proposal_with_assessment_concepts(proposal, concepts)
        self.assertEqual(compiled["concepts"], concepts)
        self.assertEqual(proposal["concepts"], [])
        with self.assertRaises(ValueError):
            _proposal_with_assessment_concepts(
                {**proposal, "concepts": [{**concepts[0], "definition": "Conflicting."}]},
                concepts,
            )

    def test_parse_failure_keeps_local_model_token_metrics(self):
        result = type("Result", (), {
            "response": '{"incomplete":', "input_tokens": 500,
            "output_tokens": 1024, "elapsed_s": 2.5, "billed_usd": 0.0,
        })()
        provider = type("Provider", (), {"propose": lambda self, prompt, schema: result})()
        with patch("scripts.phase9d1.run_experiments._reservations", return_value=0), \
                patch("scripts.phase9d1.run_experiments._append") as append:
            call = _call(
                provider, experiment="M", case_id="fixture", condition="redesigned",
                model="qwen3:8b-q4_K_M", prompt="frozen", schema={"type": "object"},
                ordinal_base=12,
            )
        self.assertEqual(call["status"], "response_parse_failed")
        self.assertEqual(call["metrics"]["output_tokens"], 1024)
        self.assertEqual(call["raw_response"], '{"incomplete":')
        self.assertEqual([item.args[1]["event"] for item in append.call_args_list],
                         ["reserved", "result"])

    def test_local_document_search_returns_bounded_hash_linked_evidence(self):
        search = LocalOfficialDocuments()
        first = search.search("Coconut production crop year", limit=1, max_chars=400)
        self.assertEqual(first["status"], "matches")
        evidence = first["matches"][0]
        self.assertEqual(len(evidence["source_sha256"]), 64)
        self.assertTrue(evidence["locator"].startswith("page:") or evidence["locator"] == "document:text")
        self.assertLessEqual(len(evidence["excerpt"]), 400)
        self.assertTrue(evidence["new_document_evidence"])
        second = search.search("Coconut production crop year", limit=1, max_chars=400)
        self.assertFalse(second["matches"][0]["new_document_evidence"])
        self.assertIn("basis", evidence["novelty_vs_packet"])


if __name__ == "__main__":
    unittest.main()
