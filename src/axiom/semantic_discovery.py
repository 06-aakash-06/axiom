"""End-to-end deterministic entry points for claim-independent economic discovery."""
from datetime import datetime, timezone
import json
from uuid import uuid4

from src.axiom.data import QueryError
from src.axiom.discovery_statistics import (
    MONTHLY_CHANGE_PROFILE, generate_coverage_candidates, run_investigation,
)
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_frontier import search_frontier
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import (
    STORE, append_event, finish_run, latest_projection, save_run,
)


def discover_coverage(query="", *, projection_id=None, pages=2, max_pair_attempts=24,
                      path=STORE, catalogue=None):
    if type(pages) is not int or not 1 <= pages <= 4:
        raise ValueError("Coverage discovery permits one to four frontier pages.")
    if type(max_pair_attempts) is not int or not 1 <= max_pair_attempts <= 24:
        raise ValueError("Coverage discovery permits 1 to 24 native-pair attempts.")
    projection = latest_projection(path)
    projection_id = projection_id or (projection["id"] if projection else None)
    if not projection_id:
        raise QueryError("Build a pinned semantic projection before discovery.")
    run_id = "run:discovery-" + uuid4().hex
    model_config = {"strategy": "coverage_only", "model": None, "inference_calls": 0}
    budget = {
        "max_frontier_pages": pages,
        "max_pair_attempts": max_pair_attempts,
        "max_lag_tests": max_pair_attempts * len(MONTHLY_CHANGE_PROFILE.lags),
        "profile_id": MONTHLY_CHANGE_PROFILE.id,
    }
    save_run(run_id, projection_id, "targeted" if query else "survey",
             model_config, budget, path)
    graph_version_before = NativeSemanticGraph(
        projection_id, catalogue=catalogue, path=path,
    ).graph_version()
    frontier_pages = []
    offset = 0
    for _ in range(pages):
        page = search_frontier(projection_id, query=query, limit=12, offset=offset,
                               path=path, catalogue=catalogue)
        frontier_pages.append(page)
        append_event(run_id, "frontier_page", {
            "query": query, "offset": offset, "next_offset": page["next_offset"],
            "candidate_count": page["candidate_count"],
            "term_ids": [item["term_handle"] for item in page["terms"]],
            "source_counts": page["source_counts"],
            "unvisited_opportunities": page["unvisited_opportunities"],
            "selection_policy": page["selection_policy"],
        }, path)
        if page["next_offset"] is None:
            break
        offset = page["next_offset"]
    try:
        candidates = generate_coverage_candidates(
            projection_id, run_id, tuple(frontier_pages), path=path, catalogue=catalogue,
            max_pair_attempts=max_pair_attempts,
        )
    except Exception as error:
        append_event(run_id, "coverage_screen_failure", {
            "error_type": type(error).__name__, "detail": str(error)[:300],
        }, path)
        finish_run(run_id, "failed", f"coverage screen failed: {type(error).__name__}", path)
        raise
    finish_run(run_id, "complete", (
        f"pages={len(frontier_pages)}; pair_attempts={len(candidates)}; "
        f"eligible={sum(item.status == 'eligible' for item in candidates)}; "
        f"blocked={sum(item.status == 'blocked' for item in candidates)}"
    ), path)
    graph_version_after = NativeSemanticGraph(
        projection_id, catalogue=catalogue, path=path,
    ).graph_version()
    return {
        "run_id": run_id,
        "projection_id": projection_id,
        "query": query,
        "frontier_pages": tuple(frontier_pages),
        "candidates": candidates,
        "unvisited_frontier_terms": frontier_pages[-1]["unvisited_opportunities"]
        if frontier_pages else 0,
        "graph_version_before": graph_version_before,
        "graph_version_after": graph_version_after,
        "semantic_graph_mutated": graph_version_before != graph_version_after,
    }


def investigate_candidate(candidate_id, *, projection_id=None, path=STORE,
                          catalogue=None, verify_sources=True, selected_by="operator",
                          selection_reason=""):
    projection = latest_projection(path)
    projection_id = projection_id or (projection["id"] if projection else None)
    if not projection_id:
        raise QueryError("Build a pinned semantic projection before investigation.")
    graph = NativeSemanticGraph(projection_id, catalogue=catalogue, path=path)
    candidate = next((item for item in graph.investigations()
                      if item.id == candidate_id), None)
    if not candidate:
        raise QueryError("Unknown investigation candidate in this projection.")
    from src.axiom.semantic_store import append_event
    append_event(candidate.run_id, "investigation_selected", {
        "candidate_id": candidate.id,
        "selected_by": selected_by,
        "selection_reason": selection_reason[:500],
        "origin": candidate.origin,
        "semantic_authority": candidate.semantic_authority,
        "claim_id": candidate.claim_id,
        "hypothesis_id": candidate.hypothesis_id,
    }, path)
    if candidate.status != "eligible":
        return {
            "candidate": candidate,
            "plan": {"status": "blocked", "blockers": candidate.blockers},
            "outcome": {"status": "blocked", "blockers": candidate.blockers},
            "replay": {"status": "not_run"},
        }
    plan, outcome, replay = run_investigation(
        candidate, catalogue=catalogue, path=path, verify_sources=verify_sources,
    )
    return {"candidate": candidate, "plan": plan, "outcome": outcome, "replay": replay}


def candidate_summary(candidate):
    return {
        "id": candidate.id,
        "run_id": candidate.run_id,
        "origin": candidate.origin,
        "left": {
            "dataset": candidate.left.dataset,
            "series_id": candidate.left.series_id,
            "capture_id": candidate.left.capture_id,
            "area": candidate.left.selector["area"],
            "code": candidate.left.selector["code"],
            "measure": candidate.left.selector["measure"],
            "unit": candidate.left.selector["unit"],
        },
        "right": {
            "dataset": candidate.right.dataset,
            "series_id": candidate.right.series_id,
            "capture_id": candidate.right.capture_id,
            "area": candidate.right.selector["area"],
            "code": candidate.right.selector["code"],
            "measure": candidate.right.selector["measure"],
            "unit": candidate.right.selector["unit"],
        },
        "profile_id": candidate.profile_id,
        "qualification": candidate.qualification,
        "selection_lineage": candidate.selection_lineage,
        "semantic_authority": candidate.semantic_authority,
        "hypothesis_id": candidate.hypothesis_id,
        "claim_id": candidate.claim_id,
        "status": candidate.status,
        "blockers": candidate.blockers,
    }
