"""Phase 9C.2 source projection, native graph, review and agent-loop contracts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
import json
import sqlite3
import unittest
from dataclasses import replace

from src.discovery.model import ModelCall
from src.axiom.semantic_agent import (
    PAIRWISE_RELATIONS, RELATION_OBLIGATIONS, SemanticAgents, comparison_schema,
    explorer_schema, pairwise_explorer_schema, parse_response,
)
from src.axiom.semantic_graph import NativeGraphQuery, NativeSemanticGraph
from src.axiom.semantic_governance import review_claim, validate_claim
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import current_graph, projection_terms, search_terms
from src.discovery.fixtures import STORE as CPI_STORE
from src.axiom.economic_store import STORE as ECONOMIC_STORE
from src.axiom.semantic_tools import SemanticTools


class ScriptedProvider:
    def __init__(self, responses, name="fixture-model"):
        self.responses = list(responses)
        self.model = name
        self.calls = 0

    def propose(self, prompt, schema):
        response = self.responses.pop(0)
        if callable(response):
            response = response(prompt, schema)
        self.calls += 1
        return ModelCall(response, 800, 90, 0.01, 0.0)


@unittest.skipUnless(CPI_STORE.is_file() and ECONOMIC_STORE.is_file(),
                     "Pinned local economic catalogues are unavailable.")
class SemanticInductionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "semantic.sqlite"
        self.receipt, self.coverage = project(path=self.path)
        self.terms = projection_terms(self.receipt.id, self.path)
        self.tomato = next(item for item in self.terms
                           if item["dataset"] == "kerala_des" and item["label"] == "Tomato (Kg.)")
        self.potato = next(item for item in self.terms
                           if item["dataset"] == "kerala_des" and item["label"] == "Potato (Kg.)")

    def _evidence_ids(self):
        return (self.tomato["evidence_id"], self.potato["evidence_id"])

    def _expose(self, run_id, *terms):
        tools = SemanticTools(NativeSemanticGraph(self.receipt.id, path=self.path),
                              run_id, path=self.path)
        for term in terms:
            tools.execute("inspect_term", {"term_id": term["id"]})

    def _claim_payload(self):
        citations = self._evidence_ids()
        obligation = {"name": "distinguishing_feature", "status": "satisfied",
                      "evidence_ids": list(citations), "note": "Publisher preserves distinct native labels."}
        return {
            "subject_id": self.tomato["id"], "relation": "distinct_from",
            "object_id": self.potato["id"],
            "rationale": "The publisher exposes two distinct native product labels.",
            "obligations": [obligation], "evidence_ids": list(citations),
        }

    def test_projection_covers_sources_and_pins_exact_series_bindings(self):
        self.assertEqual(self.receipt.term_count, 2161)
        self.assertEqual(self.receipt.edge_count, 1801)
        self.assertEqual(set(self.coverage), {
            "cpi", "wpi", "kerala_market", "kerala_des", "kerala_agriculture", "ppac",
        })
        self.assertEqual(self.coverage["cpi"]["series"], 137614)
        graph = NativeSemanticGraph(self.receipt.id, path=self.path)
        page, next_offset = graph.bindings(self.tomato["id"], limit=2)
        self.assertEqual(len(page), 1)
        self.assertIsNone(next_offset)
        binding, series = graph.binding(page[0].dataset, page[0].series_id, page[0].capture_id)
        self.assertEqual(series.id, binding.series_id)
        self.assertEqual(series.area.path, ("India", "Kerala"))
        result = graph.query_native(NativeGraphQuery(self.tomato["id"], limit=10))
        self.assertTrue(any(item.native_identity == (
            binding.dataset, binding.series_id, binding.capture_id,
        ) for item in result.nodes))

    def test_phase9d_binding_inspection_exposes_descriptor_without_observations(self):
        from src.axiom.semantic_store import save_run

        run_id = "run:test-phase9d-binding-inspection"
        save_run(run_id, self.receipt.id, "targeted", {"model": None},
                 {"max_model_calls": 0}, self.path)
        graph = NativeSemanticGraph(self.receipt.id, path=self.path)
        bindings, next_offset = graph.bindings(self.tomato["id"], limit=1)
        self.assertIsNone(next_offset)
        binding = bindings[0]
        tools = SemanticTools(graph, run_id, path=self.path)
        descriptor = tools.execute("inspect_binding", {
            "dataset": binding.dataset, "series_id": binding.series_id,
            "capture_id": binding.capture_id,
        })
        self.assertEqual(descriptor["series_id"], binding.series_id)
        self.assertEqual(descriptor["capture_id"], binding.capture_id)
        self.assertEqual(descriptor["descriptor_digest"], binding.descriptor_digest)
        self.assertTrue(descriptor["evidence_id"])
        self.assertNotIn("observations", descriptor)
        self.assertNotIn("value", descriptor)

    def test_publication_and_versioned_native_graph_query(self):
        run_id = "run:test-review"
        from src.axiom.semantic_store import save_run, save_claim
        from src.axiom.semantic_contracts import Claim, Obligation
        graph = NativeSemanticGraph(self.receipt.id, path=self.path)
        save_run(run_id, self.receipt.id, "targeted", {"explorer_model": "test",
                 "adjudicator_model": "test"}, {"max_model_calls": 1}, self.path)
        self._expose(run_id, self.tomato, self.potato)
        citations = self._evidence_ids()
        claim = Claim.create(
            run_id, self.tomato["id"], "distinct_from", self.potato["id"],
            rationale="Two different publisher labels.", evidence_ids=citations,
            obligations=(Obligation("distinguishing_feature", "satisfied", citations,
                                     "The official native labels differ."),),
        )
        save_claim(claim, self.path)
        save_claim(claim, self.path)
        graph = NativeSemanticGraph(self.receipt.id, path=self.path)
        version = review_claim(
            claim.id, "publish", "Source descriptors establish distinct native products.",
            graph.graph_version(), path=self.path,
        )
        reviewed = NativeSemanticGraph(graph_id=version, path=self.path)
        result = reviewed.query_native(NativeGraphQuery(self.tomato["id"], limit=10))
        self.assertIn(claim.id, {edge.claim_id for edge in result.edges})
        self.assertEqual(reviewed.claim(claim.id)["current_status"], "published")
        evidence = reviewed.evidence(claim.id)
        self.assertEqual({item["id"] for item in evidence}, set(citations))
        prior = NativeSemanticGraph(self.receipt.id, path=self.path)
        self.assertEqual(prior.claim(claim.id)["current_status"], "published")

    def test_phase9d_candidate_export_binds_series_and_keeps_qualification_independent(self):
        from src.axiom.semantic_contracts import Claim, Obligation
        from src.axiom.semantic_store import save_claim, save_concept, save_run

        run_id = "run:test-candidate-export"
        save_run(run_id, self.receipt.id, "targeted", {"explorer_model": "fixture"},
                 {"max_model_calls": 1}, self.path)
        claim = Claim.create(
            run_id, self.tomato["id"], "related_to", self.potato["id"],
            rationale="A scoped relationship proposal retained for later evaluation.",
            obligations=(
                Obligation("relationship_basis", "missing"),
                Obligation("non_equivalence_check", "missing"),
            ),
        )
        save_claim(claim, self.path)
        save_claim(claim, self.path)
        save_concept("concept:candidate-self", run_id, "Tomato concept",
                     "A test concept grounded in the tomato source term.", (self.tomato["id"],),
                     self.path)
        self_denotation = Claim.create(
            run_id, self.tomato["id"], "denotes", "concept:candidate-self",
            rationale="This one-to-one concept mapping must not create a self-series candidate.",
            obligations=(Obligation("definition_match", "missing"),
                         Obligation("native_identity", "missing"),
                         Obligation("counterexample_search", "missing")),
        )
        save_claim(self_denotation, self.path)
        graph = NativeSemanticGraph(self.receipt.id, path=self.path)
        candidates = graph.candidates(run_id=run_id, statuses=("draft",), max_bindings=1)
        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate.claim_id, claim.id)
        self.assertEqual(candidate.run_id, run_id)
        self.assertEqual(candidate.projection_id, self.receipt.id)
        self.assertEqual({candidate.left.dataset, candidate.right.dataset}, {"kerala_des"})
        self.assertEqual({candidate.left.capture_id, candidate.right.capture_id}, {
            self.coverage["kerala_des"]["capture_id"],
        })
        self.assertEqual(candidate.evidence_gaps,
                         ("relationship_basis", "non_equivalence_check"))
        self.assertEqual(set(candidate.qualification), {
            "semantic_identity", "raw_level_comparability", "temporal_overlap",
            "descriptive_eligibility", "mechanism_plausibility", "causal_evidence",
        })
        self.assertEqual(candidate.qualification["semantic_identity"]["status"],
                         "draft_semantic_proposal")
        self.assertTrue(candidate.qualification["descriptive_eligibility"])

        from src.axiom.semantic_store import revalidate_dependencies, set_claim_status
        set_claim_status(claim.id, "rejected", "Fixture rejection", self.receipt.id, self.path)
        self.assertEqual(graph.candidates(statuses=("rejected",), max_bindings=1), ())
        stale = Claim.create(
            run_id, self.tomato["id"], "related_to", self.potato["id"],
            rationale="A second draft used to check stale-source exclusion.",
            obligations=(Obligation("relationship_basis", "missing"),
                         Obligation("non_equivalence_check", "missing")),
        )
        save_claim(stale, self.path)
        revalidate_dependencies(self.receipt.id, changed=(self.tomato["id"],), path=self.path)
        self.assertEqual(graph.candidates(statuses=("unresolved",), max_bindings=1), ())

    def test_refresh_revalidates_only_affected_claims_and_preserves_history(self):
        from src.axiom.semantic_contracts import Claim, Obligation, SourceTerm
        from src.axiom.semantic_store import (
            current_graph, revalidate_dependencies, save_claim, save_concept, save_run,
        )
        from src.axiom.semantic_projection import refresh_diff

        cpi_coconut = next(item for item in self.terms
                           if item["dataset"] == "cpi" and item["label"] == "Coconut")
        cpi_coconut_oil = next(item for item in self.terms
                               if item["dataset"] == "cpi" and item["label"] == "Coconut oil")
        wpi_tomato = next(item for item in self.terms
                          if item["dataset"] == "wpi" and item["label"] == "Tomato")
        wpi_potato = next(item for item in self.terms
                          if item["dataset"] == "wpi" and item["label"] == "Potato")
        save_run("run:refresh", self.receipt.id, "targeted", {"explorer_model": "fixture"},
                 {"max_model_calls": 1}, self.path)

        def publish(left, right, run_id):
            self._expose(run_id, left, right)
            evidence_ids = (left["evidence_id"], right["evidence_id"])
            claim = Claim.create(
                run_id, left["id"], "distinct_from", right["id"],
                rationale="The publisher assigns distinct native category codes.",
                evidence_ids=evidence_ids,
                obligations=(Obligation("distinguishing_feature", "satisfied", evidence_ids,
                                        "Different source codes remain separate."),),
            )
            save_claim(claim, self.path)
            active = current_graph(self.path)
            return claim, review_claim(
                claim.id, "publish", "Source-backed descriptor distinction.", active,
                path=self.path,
            )

        affected, _ = publish(self.tomato, self.potato, "run:refresh")
        unaffected, _ = publish(cpi_coconut, cpi_coconut_oil, "run:refresh")
        rejected_evidence = (wpi_tomato["evidence_id"], wpi_potato["evidence_id"])
        rejected = Claim.create(
            "run:refresh", wpi_tomato["id"], "distinct_from", wpi_potato["id"],
            rationale="A rejected fixture claim.", evidence_ids=rejected_evidence,
            obligations=(Obligation("distinguishing_feature", "satisfied", rejected_evidence,
                                    "Recorded for the refresh governance check."),),
        )
        save_claim(rejected, self.path)
        current_version = current_graph(self.path)
        review_claim(rejected.id, "reject", "The evidence does not support this assertion.",
                     current_version, path=self.path)
        save_concept("concept:refresh-tomato", "run:refresh", "Tomato concept",
                     "Derived only from the Kerala tomato source term.", (self.tomato["id"],),
                     self.path)
        save_concept("concept:refresh-potato", "run:refresh", "Potato concept",
                     "Derived only from the Kerala potato source term.", (self.potato["id"],),
                     self.path)
        concept_claim = Claim.create(
            "run:refresh", "concept:refresh-tomato", "related_to", "concept:refresh-potato",
            rationale="A concept-level claim must retain its source-term dependencies.",
            obligations=(Obligation("relationship_basis", "missing"),
                         Obligation("non_equivalence_check", "missing")),
        )
        save_claim(concept_claim, self.path)
        historical_version = current_graph(self.path)

        # A capture with additional observations but unchanged publisher terms does not stale
        # semantic identity claims; observation coverage belongs to analysis qualification.
        source_terms = tuple(SourceTerm(
            item["id"], item["dataset"], item["namespace"], item["code"], item["label"],
            item["parent_id"], tuple(map(tuple, item["attributes"])), item["evidence_id"],
        ) for item in self.terms)
        same_terms = refresh_diff(self.terms, source_terms)
        self.assertEqual((same_terms["added"], same_terms["changed"], same_terms["removed"]),
                         ((), (), ()))
        available_captures = {
            dataset: (row["capture_id"],) for dataset, row in self.coverage.items()
        }
        available_captures["kerala_des"] += ("capture:test-new-observation",)
        self.assertEqual(revalidate_dependencies(
            self.receipt.id, changed=(), missing_datasets=(),
            available_captures=available_captures, path=self.path,
        ), ())
        current = NativeSemanticGraph(self.receipt.id, path=self.path)
        self.assertEqual(current.claim(affected.id)["current_status"], "published")
        self.assertEqual(current.claim(unaffected.id)["current_status"], "published")

        changed_term = replace(
            next(item for item in source_terms if item.id == self.tomato["id"]),
            label="Tomato, revised publisher interpretation",
        )
        added_term = replace(
            changed_term, id="term:test-added", code="test-added", label="New native term",
        )
        removed_term_id = wpi_tomato["id"]
        delta = refresh_diff(
            self.terms,
            [changed_term, added_term, *(item for item in source_terms if item.id not in {
                changed_term.id, removed_term_id,
            })],
        )
        self.assertEqual(delta["added"], ("term:test-added",))
        self.assertEqual(delta["changed"], (self.tomato["id"],))
        self.assertEqual(delta["removed"], (removed_term_id,))
        revalidated = revalidate_dependencies(
            self.receipt.id,
            changed=(*delta["changed"], *delta["removed"]), path=self.path,
        )
        self.assertEqual({item[0] for item in revalidated}, {affected.id, concept_claim.id})
        current = NativeSemanticGraph(self.receipt.id, path=self.path)
        self.assertEqual(current.claim(affected.id)["current_status"], "unresolved")
        self.assertEqual(current.claim(concept_claim.id)["current_status"], "unresolved")
        self.assertEqual(current.claim(unaffected.id)["current_status"], "published")
        self.assertEqual(current.claim(rejected.id)["current_status"], "rejected")

        missing_capture = dict(available_captures)
        missing_capture["kerala_des"] = ()
        unavailable = revalidate_dependencies(
            self.receipt.id, changed=(), missing_datasets=(),
            available_captures=missing_capture, path=self.path,
        )
        self.assertEqual({item[0] for item in unavailable}, {affected.id})

        # Losing a cited item is a separate invalidation path. Repeated revalidation under
        # the same projection/reason is idempotent.
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DELETE FROM evidence WHERE id=?", (cpi_coconut_oil["evidence_id"],))
            db.commit()
        revalidated_missing = revalidate_dependencies(
            self.receipt.id, changed=(), path=self.path,
        )
        self.assertEqual({item[0] for item in revalidated_missing}, {unaffected.id})
        self.assertEqual(revalidate_dependencies(
            self.receipt.id, changed=(), path=self.path,
        ), ())
        historical = NativeSemanticGraph(graph_id=historical_version, path=self.path)
        historical_query = historical.query_native(NativeGraphQuery(self.tomato["id"], limit=20))
        self.assertIn(affected.id, {edge.claim_id for edge in historical_query.edges})
        self.assertTrue(historical.claim(affected.id)["visible_at_graph_version"])
        self.assertEqual(historical.claim(affected.id)["status_at_graph_version"], "published")

    def test_explorer_and_adjudicator_choose_counterexample_then_revise(self):
        preview = SemanticTools(NativeSemanticGraph(self.receipt.id, path=self.path),
                                "run:handle-preview", path=self.path)
        initial = preview.search_terms("tomato", limit=12)
        initial_view = preview.model_view(initial)
        tomato_card = next(item for item in initial_view["terms"]
                           if item["label"] == "Tomato (Kg.)")
        tomato_id = preview.resolve_term_handle(tomato_card["term_handle"])
        counterexamples = preview.find_counterexample(tomato_id, "meaning", 6)
        preview.model_view(counterexamples)
        potato_results = preview.search_terms("potato", dataset="kerala_des", limit=4)
        potato_view = preview.model_view(potato_results)
        potato_card = next(item for item in potato_view["terms"]
                           if item["label"] == "Potato (Kg.)")
        potato_id = preview.resolve_term_handle(potato_card["term_handle"])
        citations = [tomato_card["evidence_handle"], potato_card["evidence_handle"]]
        tomato_handle, potato_handle = tomato_card["term_handle"], potato_card["term_handle"]
        explorer_responses = [
            json.dumps({"action": "find_counterexample", "term_handle": tomato_handle,
                        "facet": "meaning", "limit": 6}),
            json.dumps({"action": "search_terms", "query": "potato", "dataset": "kerala_des",
                        "limit": 4}),
            json.dumps({
                "action": "propose", "subject": tomato_handle, "relation": "distinct_from",
                "object": potato_handle,
                "interpretation": "The publisher exposes distinct native product terms.",
                "evidence_handles": citations,
                "supported_obligations": [{"name": "distinguishing_feature",
                                            "evidence_handles": citations}],
                "distinctions": ["Native product labels differ."], "alternatives": [],
                "missing_evidence": [], "concepts": [],
            }),
        ]
        revision = {
            "subject": tomato_handle, "relation": "distinct_from", "object": potato_handle,
            "interpretation": "The source labels retain different native product identities.",
            "evidence_handles": citations,
            "supported_obligations": [{"name": "distinguishing_feature",
                                        "evidence_handles": citations}],
            "distinctions": ["Native product labels differ."], "alternatives": [],
            "missing_evidence": [], "concepts": [],
        }
        adjudicator_responses = [
            json.dumps({"decision": "request_counterexample", "term_handle": tomato_handle,
                        "facet": "meaning", "reason": "Check a sibling product label."}),
            json.dumps({"decision": "revise", "reason": "The comparison remains a product distinction.",
                        "revision": revision}),
        ]
        explorer = ScriptedProvider(explorer_responses, "explorer-fixture")
        critic = ScriptedProvider(adjudicator_responses, "adjudicator-fixture")
        result = SemanticAgents(explorer, critic, path=self.path).run(
            self.receipt.id, mode="targeted", query="tomato", max_calls=5, max_tools=10,
            batches=1, stop_after_first_claim=True,
        )
        import sqlite3
        with closing(sqlite3.connect(self.path)) as db:
            tool_events = [json.loads(row[0]) for row in db.execute(
                "SELECT payload FROM run_event WHERE run_id=? AND kind='tool' ORDER BY sequence",
                (result.run_id,),
            )]
        initial_view = tool_events[0]["model_result"]["terms"][0]
        self.assertTrue(initial_view["term_handle"].startswith("T"))
        self.assertTrue(initial_view["evidence_handle"].startswith("E"))
        self.assertNotIn("term:", json.dumps(tool_events[0]["model_result"]))
        self.assertNotIn("evidence:", json.dumps(tool_events[0]["model_result"]))
        self.assertNotIn("digest", json.dumps(tool_events[0]["model_result"]))
        self.assertEqual((explorer.calls, critic.calls), (3, 2),
                         (result.failures, result.claims, tool_events))
        self.assertEqual(tool_events[1]["arguments"], {
            "term_handle": tomato_handle, "facet": "meaning", "limit": 6,
        })
        self.assertEqual(tool_events[1]["resolved_arguments"]["term_id"], tomato_id)
        self.assertEqual(result.model_calls, 5)
        self.assertEqual(result.status, "complete")
        stored = NativeSemanticGraph(self.receipt.id, path=self.path).claim(result.claims[0]["id"])
        self.assertEqual(stored["obligations"][0]["status"], "model_asserted")
        run_claims = [item for item in result.claims if item["run_id"] == result.run_id]
        self.assertEqual(len(run_claims), 2)
        self.assertEqual({item["current_status"] for item in run_claims}, {"unresolved"})
        import sqlite3
        with closing(sqlite3.connect(self.path)) as db:
            actions = [json.loads(row[0])["action"] for row in db.execute(
                "SELECT payload FROM run_event WHERE run_id=? AND kind='tool' ORDER BY sequence",
                (result.run_id,),
            )]
        self.assertIn("find_counterexample", actions)

    def test_agent_prompts_name_required_typed_action_fields(self):
        agent = SemanticAgents(ScriptedProvider([], "prompt-contract"), path=self.path)
        explorer_prompt = agent._explorer_prompt("targeted", "coconut", (), 0, 0)
        adjudicator_prompt = agent._adjudicator_prompt("{}")
        self.assertIn("short handles only: T# source term, E# evidence, B# exact series binding",
                      explorer_prompt)
        self.assertIn("supported_obligations", explorer_prompt)
        self.assertIn("request one counterexample using its T# handle", adjudicator_prompt)
        self.assertEqual(len(explorer_schema()["anyOf"]), 8)
        propose_schema = next(item for item in explorer_schema()["anyOf"]
                              if item["properties"]["action"]["enum"] == ["propose"])
        self.assertTrue(set(("subject", "relation", "object", "interpretation", "evidence_handles",
                             "supported_obligations", "distinctions", "alternatives", "missing_evidence",
                             "concepts")) <= set(propose_schema["required"]))
        with self.assertRaises(ValueError):
            parse_response('{"action":"propose","subject":"T0"}', "explorer")
        bad_endpoint = {
            "action": "propose", "subject": "T0", "relation": "denotes", "object": "E0",
            "interpretation": "A deliberately ill-typed endpoint fixture.", "evidence_handles": [],
            "supported_obligations": [], "distinctions": [], "alternatives": [],
            "missing_evidence": [], "concepts": [],
        }
        with self.assertRaises(ValueError):
            parse_response(json.dumps(bad_endpoint), "explorer")
        from src.axiom.data import QueryError
        endpoint_tools = SemanticTools(
            NativeSemanticGraph(self.receipt.id, path=self.path), "run:endpoint-type-guard",
            path=self.path,
        )
        with self.assertRaises(QueryError):
            endpoint_tools.propose_compact(
                "T0", "denotes", "E0", "A deliberately ill-typed endpoint fixture.",
                ["E0"], [], [], [], [], [],
            )

    def test_pairwise_contract_scopes_endpoints_and_evidence_to_selected_pair(self):
        selection = pairwise_explorer_schema(("T0", "T1", "T2"))
        self.assertEqual(len(selection["anyOf"]), 2)
        action = selection["anyOf"][0]
        self.assertEqual(action["properties"]["left_term_handle"]["enum"], ["T0", "T1", "T2"])
        self.assertNotIn("concept_handle", json.dumps(selection))
        self.assertNotIn("binding_handle", json.dumps(selection))

        schema = comparison_schema(("T0", "T1"), ("E4", "E7"))
        proposal_schema = schema["anyOf"][0]
        self.assertEqual(proposal_schema["properties"]["subject"]["enum"], ["T0", "T1"])
        self.assertEqual(proposal_schema["properties"]["evidence_handles"]["items"]["enum"],
                         ["E4", "E7"])
        payload = {
            "action": "propose", "subject": "T0", "relation": "related_to", "object": "T1",
            "interpretation": "A source-grounded relation requiring further review.",
            "evidence_handles": ["E4"],
            "supported_obligations": [{"name": RELATION_OBLIGATIONS["related_to"][0],
                                        "evidence_handles": ["E4"]}],
            "distinctions": [], "alternatives": [], "missing_evidence": [],
        }
        self.assertEqual(parse_response(json.dumps(payload), "comparison", context={
            "term_handles": ("T0", "T1"), "evidence_handles": ("E4", "E7"),
        }), payload)
        payload["object"] = "T2"
        with self.assertRaises(ValueError):
            parse_response(json.dumps(payload), "comparison", context={
                "term_handles": ("T0", "T1"), "evidence_handles": ("E4", "E7"),
            })

    def test_compare_terms_retrieves_exact_selected_metadata(self):
        from src.axiom.semantic_store import save_run

        run_id = "run:pairwise-compare-tool"
        save_run(run_id, self.receipt.id, "targeted", {"explorer_model": "fixture"},
                 {"max_model_calls": 2}, self.path)
        tools = SemanticTools(NativeSemanticGraph(self.receipt.id, path=self.path),
                              run_id, path=self.path)
        page = tools.model_view(tools.search_terms("tomato", limit=12))
        handles = tools.known_handles("term")
        self.assertGreaterEqual(len(handles), 2)
        result = tools.execute("compare_terms", {
            "left_term_handle": handles[0], "right_term_handle": handles[1],
        })
        self.assertEqual(result["left"]["term"]["term_id"], tools.resolve_term_handle(handles[0]))
        self.assertEqual(result["right"]["term"]["term_id"], tools.resolve_term_handle(handles[1]))
        model_packet = tools.model_view(result)
        evidence = SemanticAgents._packet_handles(model_packet, "evidence_handle")
        self.assertTrue(evidence)
        self.assertTrue(set(evidence) <= set(tools.known_handles("evidence")))
        self.assertIn("terms", page)

    def test_geography_counterexample_retrieves_different_native_levels(self):
        tools = SemanticTools(NativeSemanticGraph(self.receipt.id, path=self.path),
                              "run:geography-counterexample", path=self.path)
        page = tools.model_view(tools.search_terms("coconut", limit=12))
        state_handle, district_handle = (item["term_handle"] for item in page["terms"][:2])
        state_id = tools.resolve_term_handle(state_handle)
        district_id = tools.resolve_term_handle(district_handle)
        result = tools.find_counterexample(state_id, "geography", 6)
        self.assertTrue(any(
            item["term"]["term_id"] == district_id
            and "geography_levels" in item["differences"]
            for item in result["counterexamples"]
        ))
        repeated_request = json.dumps({
            "action": "request_counterexample", "term_handle": state_handle,
            "facet": "geography", "reason": "One more geography search.",
        })
        with self.assertRaises(ValueError):
            parse_response(repeated_request, "comparison", context={
                "term_handles": (state_handle, district_handle),
                "allow_counterexample": False,
            })

    def test_pairwise_orchestration_compiles_claim_and_runs_adjudicator(self):
        from src.axiom.semantic_graph import NativeSemanticGraph

        def choose_pair(prompt, schema):
            handles = schema["anyOf"][0]["properties"]["left_term_handle"]["enum"]
            return json.dumps({"action": "compare_terms", "left_term_handle": handles[0],
                               "right_term_handle": handles[1]})

        def assess_pair(prompt, schema):
            proposal = schema["anyOf"][0]
            terms = proposal["properties"]["subject"]["enum"]
            evidence = proposal["properties"]["evidence_handles"]["items"]["enum"]
            return json.dumps({
                "action": "propose", "subject": terms[0], "relation": "related_to",
                "object": terms[1], "interpretation": "The two selected publisher terms are related; "
                "the claim remains exploratory pending semantic review.",
                "evidence_handles": [evidence[0]],
                "supported_obligations": [{"name": RELATION_OBLIGATIONS["related_to"][0],
                                            "evidence_handles": [evidence[0]]}],
                "distinctions": ["The native publisher labels remain separate."],
                "alternatives": ["The apparent link may reflect cataloguing rather than an economic relation."],
                "missing_evidence": ["A fuller source definition is needed."],
            })

        explorer = ScriptedProvider([choose_pair, assess_pair], "pairwise-fixture")
        adjudicator = ScriptedProvider([json.dumps({
            "decision": "unresolved", "reason": "This fixture claim needs stronger semantic evidence.",
        })], "pairwise-adjudicator-fixture")
        result = SemanticAgents(explorer, adjudicator, path=self.path).run(
            self.receipt.id, mode="targeted", query="tomato", max_calls=6,
            max_tools=8, batches=1, strategy="pairwise", stop_after_first_claim=True,
        )
        self.assertEqual(result.model_calls, 3)
        self.assertEqual(explorer.calls, 2)
        self.assertEqual(adjudicator.calls, 1)
        self.assertEqual(len(result.claims), 1)
        self.assertEqual(result.claims[0]["status"], "draft")
        self.assertEqual(result.claims[0]["run_id"], result.run_id)
        graph = NativeSemanticGraph(self.receipt.id, path=self.path)
        self.assertEqual(graph.claims(run_id=result.run_id), result.claims)
        self.assertEqual(result.claims[0]["current_status"], "unresolved")
        edge = next(item for item in graph.ontology.edges
                    if item.claim_id == result.claims[0]["id"])
        self.assertEqual(edge.limitations, (
            "The apparent link may reflect cataloguing rather than an economic relation.",
        ))

    def test_run_results_and_claim_evidence_are_origin_scoped(self):
        from src.axiom.semantic_contracts import Claim, Obligation
        from src.axiom.semantic_store import save_claim, save_run

        older_run = "run:older-result-scope"
        save_run(older_run, self.receipt.id, "targeted", {"explorer_model": "fixture"},
                 {"max_model_calls": 1}, self.path)
        historical = Claim.create(
            older_run, self.tomato["id"], "related_to", self.potato["id"],
            rationale="A historical claim from another run.",
            obligations=(Obligation("relationship_basis", "missing"),
                         Obligation("non_equivalence_check", "missing")),
        )
        save_claim(historical, self.path)
        provider = ScriptedProvider([json.dumps({"action": "finish"})], "run-scope-fixture")
        result = SemanticAgents(provider, path=self.path).run(
            self.receipt.id, mode="targeted", query="tomato", max_calls=3,
            max_tools=4, batches=1,
        )
        self.assertEqual(result.model_calls, 1)
        self.assertEqual(result.claims, ())
        self.assertEqual(len(NativeSemanticGraph(self.receipt.id, path=self.path).claims(
            run_id=older_run)), 1)

        run_a, run_b = "run:evidence-scope-a", "run:evidence-scope-b"
        for run_id in (run_a, run_b):
            save_run(run_id, self.receipt.id, "targeted", {"explorer_model": "fixture"},
                     {"max_model_calls": 1}, self.path)
        self._expose(run_a, self.tomato)
        self._expose(run_b, self.potato)
        citations = self._evidence_ids()
        claim = Claim.create(
            run_a, self.tomato["id"], "distinct_from", self.potato["id"],
            rationale="A claim cannot cite evidence exposed only by another run.",
            evidence_ids=citations,
            obligations=(Obligation("distinguishing_feature", "satisfied", citations),),
        )
        save_claim(claim, self.path)
        valid, reason = validate_claim(claim.id, self.receipt.id, path=self.path)
        self.assertFalse(valid)
        self.assertIn("not exposed by tools in its authoring run", reason)
        valid, reason = validate_claim(claim.id, "projection:another-run", path=self.path)
        self.assertFalse(valid)
        self.assertIn("originating projection", reason)
