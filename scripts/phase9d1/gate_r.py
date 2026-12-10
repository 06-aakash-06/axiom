#!/usr/bin/env python3
"""Zero-inference retrieval and authority preflight for Phase 9D.1."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.axiom.semantic_discovery import candidate_summary, discover_coverage
from src.axiom.semantic_frontier import DATASET_ORDER, search_frontier
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import latest_projection, projection_terms, reader, STORE

OUTPUT = ROOT / "artifacts" / "phase9d1" / "retrieval_gate.json"
RECALL_ONLY_LABELS = {
    "Coconut Oil (Nadan) (Quintal)",
    "Coconut Without Husk (W O H) (Quintal)",
}
LOCAL_FAMILIES = ("coconut", "rice", "diesel", "tomato")


def run():
    projection = latest_projection()
    if not projection:
        raise RuntimeError("No pinned semantic projection is available.")
    projection_id = projection["id"]
    projected_terms = projection_terms(projection_id)
    term_total = len(projected_terms)
    projected_sources = tuple(sorted({item["dataset"] for item in projected_terms}))
    findings = {}
    all_source_sets = []
    runs = []
    for topic in LOCAL_FAMILIES:
        frontier_pages = []
        offset = 0
        for _ in range(2):
            page = search_frontier(projection_id, query=topic, offset=offset)
            frontier_pages.append(page)
            if page["next_offset"] is None:
                break
            offset = page["next_offset"]
        terms = [term for page in frontier_pages for term in page["terms"]]
        all_source_sets.append(set(term["dataset"] for term in terms))
        coverage = discover_coverage(
            topic, projection_id=projection_id, pages=2, max_pair_attempts=24,
        )
        candidates = coverage["candidates"]
        candidate_rows = [candidate_summary(item) for item in candidates]
        candidate_authority_pass = all(
            item.origin == "coverage_screen"
            and item.semantic_authority == {"status": "unassessed", "authority": "coverage_only"}
            and item.claim_id is None and item.hypothesis_id is None
            and item.left.series_id != item.right.series_id
            and item.left.capture_id and item.right.capture_id
            and item.left.descriptor_digest and item.right.descriptor_digest
            for item in candidates
        )
        findings[topic] = {
            "cards": [
                {
                    "dataset": term["dataset"],
                    "native_code": term["native_code"],
                    "literal_label": term["literal_label"],
                    "retrieval_rank": term["retrieval_rank"],
                    "retrieval_relevance": term["retrieval_relevance"],
                    "coverage_opportunity": term["coverage_opportunity"],
                }
                for term in terms
            ],
            "source_counts": dict(sorted(Counter(term["dataset"] for term in terms).items())),
            "page_source_counts": [page["source_counts"] for page in frontier_pages],
            "page_source_limits_pass": all(
                max(page["source_counts"].values(), default=0) <= 4 for page in frontier_pages
            ),
            "continuation_offsets": [page["offset"] for page in frontier_pages],
            "unvisited_shortlist_opportunities": frontier_pages[-1]["unvisited_opportunities"],
            "coverage_run_id": coverage["run_id"],
            "coverage_candidates": {
                "count": len(candidates),
                "eligible": sum(item.status == "eligible" for item in candidates),
                "blocked": sum(item.status == "blocked" for item in candidates),
                "attempt_limit": 24,
                "within_limit": len(candidates) <= 24,
                "authority_boundary_pass": candidate_authority_pass,
                "graph_version_before": coverage["graph_version_before"],
                "graph_version_after": coverage["graph_version_after"],
                "semantic_graph_mutated": coverage["semantic_graph_mutated"],
                "candidate_ids": [item.id for item in candidates],
            },
        }
        runs.append(coverage["run_id"])

    coconut_cards = findings["coconut"]["cards"]
    recalled = {
        term["literal_label"] for term in coconut_cards
        if term["dataset"] == "kerala_market"
    } & RECALL_ONLY_LABELS
    coconut_sources = set(findings["coconut"]["source_counts"])
    assertions = {
        "historical_pair_recall_only": sorted(recalled) == sorted(RECALL_ONLY_LABELS),
        "coconut_relevant_sources_at_least_three": len(coconut_sources) >= 3,
        "coconut_two_pages_available": len(findings["coconut"]["continuation_offsets"]) == 2,
        "source_diversity_caps_pass": all(
            data["page_source_limits_pass"] for data in findings.values()
        ),
        "relevance_and_opportunity_ranking_exposed": all(
            all({"exact_phrase_match", "exact_query_token_matches", "lexical_rank"}
                <= set(term["retrieval_relevance"])
                and "compatible_term_pairs" in term["coverage_opportunity"]
                for term in data["cards"])
            for data in findings.values()
        ),
        "native_term_identities_preserved": all(
            len({(term["dataset"], term["native_code"]) for term in data["cards"]})
            == len(data["cards"])
            for data in findings.values()
        ),
        "generic_candidates_respect_limits_and_authority": all(
            data["coverage_candidates"]["within_limit"]
            and data["coverage_candidates"]["authority_boundary_pass"]
            and not data["coverage_candidates"]["semantic_graph_mutated"]
            and data["coverage_candidates"]["graph_version_before"]
            == data["coverage_candidates"]["graph_version_after"]
            for data in findings.values()
        ),
        "four_source_families_exercised": len(set.union(*all_source_sets)) >= 4,
        "all_six_sources_available": set(projected_sources) == set(DATASET_ORDER),
    }
    with reader(STORE) as db:
        failures = [
            dict(row) for row in db.execute(
                "SELECT id,status,summary,started_at FROM semantic_run "
                "WHERE id LIKE 'run:discovery-%' AND status='failed' ORDER BY started_at"
            )
        ]
        residual_running = [
            row["id"] for row in db.execute(
                "SELECT id FROM semantic_run WHERE id LIKE 'run:discovery-%' AND status='running'"
            )
        ]
    assertions["all_zero_call_preflight_attempts_terminal"] = not residual_running
    report = {
        "schema_version": 1,
        "gate": "R-zero-call-retrieval-and-authority-preflight",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "projection_id": projection_id,
        "projected_source_term_count": term_total,
        "projected_sources": projected_sources,
        "inference_calls": 0,
        "retrieval_policy": search_frontier(projection_id, query="coconut")["selection_policy"],
        "recall_check_scope": (
            "The Phase 9A dataset 85 item labels are used only to check whether generic "
            "retrieval exposes two known item groups. They are not ranking inputs, runtime seeds "
            "or model answer keys."
        ),
        "topics": findings,
        "coverage_runs": runs,
        "recovered_zero_call_failures": failures,
        "residual_running_preflight_runs": residual_running,
        "assertions": assertions,
        "retrieval_and_authority_subgate": "pass" if all(assertions.values()) else "fail",
        "full_R_status": "partial_reviewer_case_unavailable",
        "reviewer_selected_hidden_family": None,
        "reviewer_verified_opportunities": None,
        "limitation": (
            "Rice, diesel and tomato are local breadth probes, not reviewer-selected hidden cases. "
            "No independent reviewer opportunity list was available, so recall on a hidden family "
            "cannot be assessed and full gate R remains partial."
        ),
    }
    OUTPUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "gate": report["gate"],
        "subgate": report["retrieval_and_authority_subgate"],
        "full_R_status": report["full_R_status"],
        "assertions": assertions,
        "output": str(OUTPUT.relative_to(ROOT)),
        "inference_calls": 0,
    }, indent=2))
    if report["retrieval_and_authority_subgate"] != "pass":
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    run()
