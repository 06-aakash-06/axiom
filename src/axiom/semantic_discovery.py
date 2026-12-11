"""End-to-end deterministic entry points for claim-independent economic discovery."""
from datetime import datetime, timezone
from collections import Counter
from itertools import combinations
import json
import re
from uuid import uuid4

from src.axiom.data import QueryError
from src.axiom.discovery_statistics import (
    CPI_DES_CROSS_SOURCE_PROFILE, CPI_WPI_CROSS_SOURCE_PROFILE,
    MONTHLY_CHANGE_PROFILE, PROFILES, SHORT_INDEX_PROFILE, WPI_INDEX_SHORT_PROFILE,
    create_coverage_candidate, generate_coverage_candidates, qualify_pair, run_investigation,
)
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.economic_model import Geography
from src.axiom.semantic_frontier import search_frontier
from src.axiom.semantic_graph import NativeGraphQuery, NativeSemanticGraph
from src.axiom.semantic_projection import resolve_binding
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


SURVEY_PROFILES = (
    MONTHLY_CHANGE_PROFILE, SHORT_INDEX_PROFILE, WPI_INDEX_SHORT_PROFILE,
    CPI_DES_CROSS_SOURCE_PROFILE, CPI_WPI_CROSS_SOURCE_PROFILE,
)


def _label_key(label):
    value = re.sub(r"\s*\([^()]*\)\s*$", "", label.casefold()).strip()
    return " ".join(re.findall(r"[a-z0-9]+", value))


def _cpi_item_index(series):
    return (series.dataset == "cpi" and series.measure == "index"
            and series.base_year == "2024" and series.population == "Combined"
            and series.native_edition == "Current" and series.category_level == "item"
            and not series.derived and len(series.code.split(".")) >= 5)


def _wpi_item_index(series):
    return (series.dataset == "wpi" and series.measure == "index"
            and series.base_year == "2022-23"
            and series.area.key == ("national", "India")
            and series.category_level == "item" and not series.derived)


def _supported_pair_profile(left, right):
    if left.dataset == right.dataset == "cpi":
        if (_cpi_item_index(left) and _cpi_item_index(right)
                and left.area == right.area and left.base_year == right.base_year):
            return MONTHLY_CHANGE_PROFILE
        return None
    if left.dataset == right.dataset == "wpi":
        if _wpi_item_index(left) and _wpi_item_index(right) and left.area == right.area:
            return WPI_INDEX_SHORT_PROFILE
        return None
    pair = (left, right)
    cpi = next((series for series in pair if series.dataset == "cpi"), None)
    other = next((series for series in pair if series.dataset != "cpi"), None)
    if cpi is not None and other is not None and _label_key(cpi.label) == _label_key(other.label):
        if (other.dataset == "kerala_des" and other.measure == "price"
                and cpi.area == other.area
                and cpi.area.key == ("state_or_ut", "India", "Kerala")
                and _cpi_item_index(cpi)):
            return CPI_DES_CROSS_SOURCE_PROFILE
        if (_wpi_item_index(other) and cpi.area == other.area
                and cpi.area.key == ("national", "India") and _cpi_item_index(cpi)):
            return CPI_WPI_CROSS_SOURCE_PROFILE
    if (left.dataset == right.dataset and left.area == right.area
            and left.measure in {"price", "index"} and right.measure in {"price", "index"}):
        return MONTHLY_CHANGE_PROFILE
    return None


def _source_pair(left, right):
    return tuple(sorted((left.dataset, right.dataset)))


def _native_endpoint_key(series):
    """Identify one exact publisher-native series within the pinned projection."""
    return str(series.dataset), str(series.id)


def _candidate_endpoint_keys(row):
    if "left" not in row or "right" not in row:
        return ()
    return tuple(sorted({
        _native_endpoint_key(row["left"]), _native_endpoint_key(row["right"]),
    }))


def _round_robin_groups(groups, limit, *, catalogue_wide=False,
                        enumeration_policy="endpoint_balanced_v1"):
    if catalogue_wide:
        if enumeration_policy not in {"endpoint_balanced_v1", "legacy_source_round_robin_v1"}:
            raise ValueError("Unknown catalogue enumeration policy.")
        by_source_pair = {}
        for key in groups:
            by_source_pair.setdefault(tuple(key[0]), []).append(key)

        def group_priority(key):
            profile_id = key[-1]
            cross_source_profile = profile_id in {
                CPI_DES_CROSS_SOURCE_PROFILE.id, CPI_WPI_CROSS_SOURCE_PROFILE.id,
            }
            return (0 if cross_source_profile else 1, key[1:])

        for grouped_keys in by_source_pair.values():
            grouped_keys.sort(key=group_priority)
        source_pairs = sorted(by_source_pair, key=lambda pair: (pair[0] == pair[-1], pair))
        if enumeration_policy == "legacy_source_round_robin_v1":
            # Frozen Phase 9G.3 behavior retained for the bounded offline comparison.
            keys = []
            while any(by_source_pair[pair] for pair in source_pairs):
                for pair in source_pairs:
                    if by_source_pair[pair]:
                        keys.append(by_source_pair[pair].pop(0))
            selected = []
            depth = 0
            while len(selected) < limit:
                added = False
                for key in keys:
                    rows = groups[key]
                    if depth < min(4, len(rows)):
                        selected.append(rows[depth])
                        added = True
                        if len(selected) == limit:
                            return selected
                if not added:
                    return selected
                depth += 1
            return selected
        # Keep source-pair interleaving, then choose the least-exposed exact
        # native endpoints within each family. This avoids allowing a popular
        # product such as Brinjal to dominate the bounded qualification frame.
        rows_by_pair = {}
        for pair in source_pairs:
            rows = []
            for group_order, key in enumerate(by_source_pair[pair]):
                rows.extend({**row, "group_order": group_order} for row in groups[key])
            rows_by_pair[pair] = rows
        selected = []
        exposure = {}
        while len(selected) < limit and any(rows_by_pair.values()):
            added = False
            for pair in source_pairs:
                rows = rows_by_pair[pair]
                if not rows:
                    continue
                def endpoint_priority(row):
                    endpoints = _candidate_endpoint_keys(row)
                    loads = tuple(exposure.get(endpoint, 0) for endpoint in endpoints)
                    if endpoints:
                        native_key = tuple(sorted((
                            str(binding.dataset), str(binding.id),
                            str(native_binding.capture_id),
                        ) for binding, native_binding in (
                            (row["left"], row["left_binding"]),
                            (row["right"], row["right_binding"]),
                        )))
                    else:
                        native_key = (str(row.get("pair", "")),)
                    return (
                        max(loads, default=0), sum(loads),
                        -sum(load == 0 for load in loads),
                        row.get("group_order", 0),
                        row.get("retrieval_rank", 0),
                        getattr(row.get("left"), "label", "").casefold(),
                        getattr(row.get("right"), "label", "").casefold(), native_key,
                    )
                best_index = min(range(len(rows)), key=lambda index: endpoint_priority(rows[index]))
                row = rows.pop(best_index)
                endpoints = _candidate_endpoint_keys(row)
                before = {f"{dataset}:{series_id}": exposure.get((dataset, series_id), 0)
                          for dataset, series_id in endpoints}
                for endpoint in endpoints:
                    exposure[endpoint] = exposure.get(endpoint, 0) + 1
                row["endpoint_exposure"] = {
                    "native_endpoints": [
                        {"dataset": dataset, "series_id": series_id}
                        for dataset, series_id in endpoints
                    ],
                    "before": before,
                    "after": {f"{dataset}:{series_id}": exposure[(dataset, series_id)]
                              for dataset, series_id in endpoints},
                }
                selected.append(row)
                added = True
                if len(selected) == limit:
                    return selected
            if not added:
                break
        return selected
    else:
        # Preserve the established topic-scoped candidate order.
        keys = sorted(groups)
    selected = []
    depth = 0
    while len(selected) < limit:
        added = False
        for key in keys:
            rows = groups[key]
            if depth < min(4, len(rows)):
                selected.append(rows[depth])
                added = True
                if len(selected) == limit:
                    return selected
        if not added:
            return selected
        depth += 1
    return selected


def _term_bindings(graph, term, *, geography_key=None, per_stratum=4):
    filters = {"frequency": "monthly"}
    if geography_key is not None:
        filters["area"] = Geography(geography_key[0], tuple(geography_key[1:]))
    if term["dataset"] == "cpi":
        filters.update(measure="index", population="Combined",
                       native_edition="Current", base_year="2024")
    elif term["dataset"] == "wpi":
        filters.update(measure="index", base_year="2022-23")
    elif term["dataset"] in {"kerala_des", "kerala_market", "ppac"}:
        filters.update(measure="price")
    else:
        return (), None
    bindings, next_offset = graph.bindings(
        term["term_handle"], limit=50, **filters,
    )
    grouped = {}
    for binding in bindings:
        series = resolve_binding(binding, graph.catalogue)
        if geography_key is not None and tuple(series.area.key) != tuple(geography_key):
            continue
        key = (series.dataset, tuple(series.area.key), series.measure,
               series.population, series.native_edition)
        grouped.setdefault(key, []).append((binding, series))
    selected = []
    for key in sorted(grouped):
        rows = sorted(grouped[key], key=lambda row: (
            0 if row[1].measure == "index" else 1,
            0 if row[1].population == "Combined" else 1,
            0 if row[1].native_edition == "Current" else 1,
            row[1].code, row[1].id,
        ))
        selected.extend(binding for binding, _series in rows[:per_stratum])
    return tuple(selected), next_offset


def _profiled_candidates(projection_id, run_id, terms, *, path, catalogue,
                         max_pair_attempts=24, scope_geography=None, binding_limit=4,
                         graph_paths=None, catalogue_wide=False,
                         enumeration_policy="endpoint_balanced_v1"):
    graph = NativeSemanticGraph(projection_id, catalogue=catalogue, path=path)
    binding_rows = {}
    truncations = []
    for term in terms:
        bindings, next_offset = _term_bindings(
            graph, term, geography_key=scope_geography, per_stratum=binding_limit,
        )
        binding_rows[term["term_handle"]] = bindings
        if next_offset is not None:
            truncations.append({"term_handle": term["term_handle"], "next_offset": next_offset})

    grouped = {}
    considered = set()
    prescreen_excluded = 0
    for left_term, right_term in combinations(terms, 2):
        for left_binding in binding_rows[left_term["term_handle"]]:
            left = resolve_binding(left_binding, catalogue)
            for right_binding in binding_rows[right_term["term_handle"]]:
                right = resolve_binding(right_binding, catalogue)
                identity = tuple(sorted((
                    (left_binding.dataset, left_binding.series_id, left_binding.capture_id),
                    (right_binding.dataset, right_binding.series_id, right_binding.capture_id),
                )))
                if identity in considered:
                    continue
                considered.add(identity)
                profile = _supported_pair_profile(left, right)
                if profile is None:
                    prescreen_excluded += 1
                    continue
                geography_pair = tuple(sorted((tuple(left.area.key), tuple(right.area.key))))
                product_family = tuple(sorted({_label_key(left.label), _label_key(right.label)}))
                key = (_source_pair(left, right), geography_pair, product_family, profile.id)
                grouped.setdefault(key, []).append({
                    "left_binding": left_binding, "right_binding": right_binding,
                    "left": left, "right": right, "profile": profile,
                    "term_ids": (left_term["term_handle"], right_term["term_handle"]),
                    "retrieval_rank": max(left_term.get("retrieval_rank", 0),
                                          right_term.get("retrieval_rank", 0)),
                    "stratum_key": key,
                })
    for rows in grouped.values():
        rows.sort(key=lambda row: (
            0 if row["profile"].scope in {"cpi_des", "cpi_wpi"} else 1,
            row["retrieval_rank"], row["left"].label.casefold(), row["right"].label.casefold(),
            row["left"].series_id if hasattr(row["left"], "series_id") else row["left"].id,
            row["right"].id,
        ))
    attempts = _round_robin_groups(
        grouped, max_pair_attempts, catalogue_wide=catalogue_wide,
        enumeration_policy=enumeration_policy,
    )
    output = []
    for ordinal, item in enumerate(attempts, start=1):
        profile = item["profile"]
        _, _, periods, qualification = qualify_pair(
            item["left_binding"], item["right_binding"],
            profile=profile, catalogue=catalogue,
        )
        if (profile.id == MONTHLY_CHANGE_PROFILE.id
                and item["left"].dataset == item["right"].dataset == "cpi"
                and qualification["blockers"] == ("fewer_than_25_common_monthly_levels",)):
            profile = SHORT_INDEX_PROFILE
            _, _, periods, qualification = qualify_pair(
                item["left_binding"], item["right_binding"],
                profile=profile, catalogue=catalogue,
            )
        lineage = {
            "method": "bounded_stratified_survey",
            "attempt_ordinal": ordinal,
            "frontier_term_ids": item["term_ids"],
            "frontier_rank": item["retrieval_rank"],
            "profile_scope": profile.scope,
            "numeric_values_read_for_selection": False,
            "pair_attempt_limit": max_pair_attempts,
            "binding_limit_per_term": binding_limit,
            "stratum_key": item["stratum_key"],
            "endpoint_exposure": item.get("endpoint_exposure"),
            "graph_paths": {
                term_id: (graph_paths or {}).get(term_id)
                for term_id in item["term_ids"] if term_id in (graph_paths or {})
            },
        }
        candidate = create_coverage_candidate(
            projection_id, run_id, item["left_binding"], item["right_binding"],
            lineage, profile=profile, path=path, catalogue=catalogue,
            qualification=qualification,
        )
        output.append(candidate)
    profile_pair_count = sum(len(rows) for rows in grouped.values())
    strata = []
    for key in sorted(grouped):
        attempted = [row for row in output if tuple(row.selection_lineage.get("stratum_key", ())) == key]
        strata.append({
            "source_pair": key[0], "geography_pair": key[1],
            "product_family": key[2], "profile_id": key[3],
            "descriptor_pair_opportunities": len(grouped[key]),
            "attempted": len(attempted),
            "eligible": sum(row.status == "eligible" for row in attempted),
            "blocked": sum(row.status == "blocked" for row in attempted),
            "unvisited_opportunities": len(grouped[key]) - len(attempted),
        })
    append_event(run_id, "stratified_coverage_screen", {
            "profile_ids": [profile.id for profile in SURVEY_PROFILES],
        "descriptor_pair_opportunities": profile_pair_count,
        "descriptor_prescreen_exclusions": prescreen_excluded,
        "attempted_pairs": len(output),
        "attempt_limit": max_pair_attempts,
        "eligible_pairs": sum(candidate.status == "eligible" for candidate in output),
        "blocked_pairs": sum(candidate.status == "blocked" for candidate in output),
        "unvisited_opportunities": max(0, profile_pair_count - len(output)),
        "binding_enumeration_truncations": truncations,
        "strata": strata,
        "endpoint_exposure": {
            "unique_native_endpoints": len({
                endpoint for item in attempts for endpoint in _candidate_endpoint_keys(item)
            }),
            "maximum_attempt_exposure": max((
                count for count in Counter(
                    endpoint for item in attempts for endpoint in _candidate_endpoint_keys(item)
                ).values()
            ), default=0),
            "by_native_endpoint": [
                {"dataset": endpoint[0], "series_id": endpoint[1], "attempts": count}
                for endpoint, count in sorted(Counter(
                    endpoint for item in attempts for endpoint in _candidate_endpoint_keys(item)
                ).items())
            ],
            "selection_traces": [item.get("endpoint_exposure") for item in attempts],
        },
        "numeric_values_read": False,
    }, path)
    return tuple(output), profile_pair_count, prescreen_excluded, tuple(strata)


def _expand_graph_terms(projection_id, terms, *, path, catalogue, limit=12):
    graph = NativeSemanticGraph(projection_id, catalogue=catalogue, path=path)
    discovered = {term["term_handle"]: term for term in terms}
    paths = {}
    query_edges = ("classified_under", "denotes", "is_a", "related_to",
                   "variant_of", "distinct_from")
    for term in terms[:2]:
        result = graph.query_native(NativeGraphQuery(
            term["term_handle"], max_depth=2, limit=limit + 1,
            relation_types=query_edges, include_drafts=False,
        ))
        edges = tuple(edge for edge in result.edges if edge.status.value == "accepted")
        for node in result.nodes:
            if node.kind.value != "source_term" or node.id in discovered or len(paths) >= limit:
                continue
            try:
                native = graph.source_term(node.id)
            except Exception:
                continue
            discovered[node.id] = {
                "term_handle": native["id"], "dataset": native["dataset"],
                "native_code": native["code"], "literal_label": native["label"],
                "retrieval_rank": 0, "graph_expansion": True,
            }
            paths[node.id] = {
                "seed_term": term["term_handle"],
                "edges": tuple({"id": edge.id, "relation": edge.relation.value,
                                "status": edge.status.value, "subject": edge.subject,
                                "object": edge.object} for edge in edges
                               if node.id in {edge.subject, edge.object}),
            }
    return tuple(discovered.values()), paths


def discover_survey(query="", *, scope_geography=None, projection_id=None, pages=2,
                    max_pair_attempts=24, path=STORE, catalogue=None, expand_graph=True,
                    run_id=None, question=None, mode="retrospective", finish=True,
                    catalogue_wide=False,
                    enumeration_policy="endpoint_balanced_v1"):
    """Build a bounded multi-profile candidate survey without reading numeric values."""
    catalogue_wide = bool(catalogue_wide or not query.strip())
    if not 1 <= pages <= 2 or not 1 <= max_pair_attempts <= 24:
        raise ValueError("Survey permits one or two frontier pages and at most 24 pair attempts.")
    if catalogue_wide and query.strip():
        raise ValueError("A catalogue-wide survey cannot include a lexical product query.")
    if enumeration_policy not in {"endpoint_balanced_v1", "legacy_source_round_robin_v1"}:
        raise ValueError("Unknown catalogue enumeration policy.")
    page_count = 1 if catalogue_wide else pages
    projection = latest_projection(path)
    projection_id = projection_id or (projection["id"] if projection else None)
    if not projection_id:
        raise QueryError("Build a pinned semantic projection before discovery.")
    catalogue = catalogue or EconomicCatalogue()
    run_id = run_id or "run:survey-" + uuid4().hex
    budget = {"frontier_pages": page_count,
              "catalogue_seeds": 12 if catalogue_wide else 24,
              "graph_neighbours": 12,
              "descriptor_pair_attempts": max_pair_attempts,
              "full_pair_evaluations": 12, "lag_cells": 36,
              "initial_screens": 8,
              "profile_ids": tuple(profile.id for profile in SURVEY_PROFILES)}
    save_run(run_id, projection_id, mode, {
        "strategy": "bounded_stratified_catalogue" if catalogue_wide else "bounded_stratified",
        "selection_strategy": "deterministic_comparator" if catalogue_wide else "coordinator",
        "model_calls": 0,
    }, budget, path)
    append_event(run_id, "discovery_request", {
        "question": (question or query)[:500], "frontier_query": query[:160],
        "scope_geography": scope_geography, "analytical_mode": mode,
        "survey_kind": "catalogue_wide" if catalogue_wide else "topic_scoped",
        "selection_strategy": "deterministic_comparator" if catalogue_wide else "coordinator",
        "enumeration_policy": enumeration_policy if catalogue_wide else "topic_scoped_existing_order",
        "outcome_exposed_at_request": False,
    }, path)
    graph = NativeSemanticGraph(projection_id, catalogue=catalogue, path=path)
    graph_before = graph.graph_version()
    frontier = []
    offset = 0
    for _ in range(page_count):
        page = search_frontier(projection_id, query=query, limit=12, offset=offset,
                               source_limit=2 if catalogue_wide else 4,
                               product_limit=1 if catalogue_wide else None,
                               include_catalogue_candidate_frame=catalogue_wide,
                               path=path, catalogue=catalogue)
        frontier.append(page)
        append_event(run_id, "frontier_page", {
            "query": query, "offset": page["offset"], "next_offset": page["next_offset"],
            "candidate_count": page["candidate_count"], "source_counts": page["source_counts"],
            "term_ids": [term["term_handle"] for term in page["terms"]],
            "unvisited_opportunities": page["unvisited_opportunities"],
            "selection_policy": page["selection_policy"],
            "catalogue_frame": page.get("catalogue_frame"),
            "catalogue_frame_unvisited": page.get("catalogue_frame_unvisited"),
        }, path)
        if page["next_offset"] is None:
            break
        offset = page["next_offset"]
    terms = tuple(term for page in frontier for term in page["terms"])
    candidate_frame_terms = tuple(
        term for page in frontier for term in page.get("catalogue_candidate_frame_terms", ())
    )
    if catalogue_wide and candidate_frame_terms:
        frame_source_counts = {}
        for term in candidate_frame_terms:
            frame_source_counts[term["dataset"]] = frame_source_counts.get(term["dataset"], 0) + 1
        append_event(run_id, "catalogue_candidate_frame", {
            "method": "bounded_projection_stratified_frame",
            "term_count": len(candidate_frame_terms),
            "source_counts": dict(sorted(frame_source_counts.items())),
            "term_ids": [term["term_handle"] for term in candidate_frame_terms],
            "numeric_values_read": False,
            "semantic_equivalence_claimed": False,
        }, path)
    graph_paths = {}
    if expand_graph and terms:
        terms, graph_paths = _expand_graph_terms(
            projection_id, terms, path=path, catalogue=catalogue,
        )
        append_event(run_id, "graph_frontier_expansion", {
            "seed_count": min(12, sum(len(page["terms"]) for page in frontier)),
            "neighbour_count": len(graph_paths), "graph_paths": graph_paths,
            "max_depth": 2, "neighbour_limit": 12,
            "selection_strategy": "deterministic_comparator" if catalogue_wide else "coordinator",
        }, path)
    candidate_terms = terms
    if catalogue_wide and candidate_frame_terms:
        distinct_terms = {term["term_handle"]: term for term in candidate_frame_terms}
        for term in terms:
            distinct_terms.setdefault(term["term_handle"], term)
        candidate_terms = tuple(distinct_terms.values())
    try:
        candidates, candidate_opportunities, prescreen_exclusions, strata = _profiled_candidates(
            projection_id, run_id, candidate_terms, path=path, catalogue=catalogue,
            max_pair_attempts=max_pair_attempts, scope_geography=scope_geography,
            graph_paths=graph_paths, catalogue_wide=catalogue_wide,
            enumeration_policy=enumeration_policy,
        ) if candidate_terms else ((), 0, 0, ())
    except Exception as error:
        append_event(run_id, "survey_failure", {
            "error_type": type(error).__name__, "detail": str(error)[:240],
        }, path)
        finish_run(run_id, "failed", f"survey failed: {type(error).__name__}", path)
        raise
    graph_after = NativeSemanticGraph(projection_id, catalogue=catalogue, path=path).graph_version()
    status = "complete" if terms else "needs_clarification"
    if finish:
        finish_run(run_id, status, f"terms={len(terms)}; attempts={len(candidates)}", path)
    return {
        "run_id": run_id, "projection_id": projection_id, "query": query,
        "survey_kind": "catalogue_wide" if catalogue_wide else "topic_scoped",
        "selection_strategy": "deterministic_comparator" if catalogue_wide else "coordinator",
        "enumeration_policy": enumeration_policy if catalogue_wide else "topic_scoped_existing_order",
        "frontier_pages": tuple(frontier), "terms": terms, "graph_paths": graph_paths,
        "catalogue_candidate_frame_terms": candidate_frame_terms,
        "candidate_frame_term_count": len(candidate_frame_terms),
        "candidates": candidates,
        "unvisited_opportunities": sum(page["unvisited_opportunities"] for page in frontier),
        "candidate_opportunities": candidate_opportunities,
        "prescreen_exclusions": prescreen_exclusions,
        "strata": strata,
        "unvisited_pair_opportunities": max(0, candidate_opportunities - len(candidates)),
        "graph_version_before": graph_before, "graph_version_after": graph_after,
        "semantic_graph_mutated": graph_before != graph_after,
        "catalogue_term_count": max(((page.get("catalogue_frame") or {}).get("catalogue_term_count", 0)
                                      for page in frontier), default=0),
        "seed_frame_term_count": max(((page.get("catalogue_frame") or {}).get("frame_term_count", 0)
                                       for page in frontier), default=0),
        "unvisited_catalogue_terms": max(((page.get("catalogue_frame") or {}).get("unvisited_outside_frame", 0)
                                          for page in frontier), default=0),
        "seed_count": sum(len(page["terms"]) for page in frontier),
        "additional_graph_neighbours": len(graph_paths),
    }
