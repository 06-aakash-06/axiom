"""Reusable, bounded coordinator for natural-language economic discovery."""
from dataclasses import asdict, dataclass
from enum import StrEnum
from hashlib import sha256
import json
import re
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from src.axiom.data import QueryError, catalogue as factual_catalogue
from src.axiom.discovery_statistics import run_investigation
from src.axiom.discovery_diagnostics import freeze_mad_plan, execute_mad_plan, replay_mad_plan
from src.axiom.discovery_runtime import append_runtime_record, reserve_runtime_call
from src.axiom.economic_catalogue import CachedMonthlyHistory, EconomicCatalogue
from src.axiom.economic_model import Geography
from src.axiom.semantic_decisions import (
    OUTPUT_BUDGETS, PROMPT_CHARACTER_BUDGET, build_decision_prompt, decision_schema, enforce_mechanism_scope,
    evidence_applicability, parse_decision, validate_source_assertions,
)
from src.axiom.semantic_discovery import discover_survey
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_contracts import digest
from src.axiom.semantic_store import (
    STORE, append_event, finish_run, latest_projection,
    reserve_discovery_execution, save_investigation_hypothesis,
)


class WorkflowStage(StrEnum):
    PREVIEW = "preview"
    NEEDS_CLARIFICATION = "needs_clarification"
    EXECUTING = "executing"
    SCREENED = "screened"
    SELECTED = "selected"
    HYPOTHESIS = "hypothesis_formulated"
    CRITICIZED = "criticized"
    EVIDENCE = "evidence_delivered"
    REFINED = "analyst_reconsidered"
    TERMINAL = "terminal"
    FAILED = "failed"


@dataclass(frozen=True)
class WorkflowLimits:
    pages: int = 2
    descriptor_pairs: int = 24
    initial_full_pairs: int = 8
    max_full_pairs: int = 12
    max_lag_cells: int = 36
    max_model_calls: int = 6
    graph_neighbours: int = 12

    def __post_init__(self):
        if (not 1 <= self.pages <= 2 or not 1 <= self.descriptor_pairs <= 24
                or not 1 <= self.initial_full_pairs <= 10
                or not self.initial_full_pairs <= self.max_full_pairs <= 12
                or not 1 <= self.max_lag_cells <= 36
                or not 0 <= self.max_model_calls <= 6 or not 0 <= self.graph_neighbours <= 12):
            raise QueryError("Discovery limits exceed the approved per-investigation caps.")


_STOP = frozenset((
    "a", "an", "and", "are", "as", "at", "be", "been", "by", "can", "could", "did",
    "do", "does", "explain", "find", "from", "how", "in", "is", "it", "me", "of", "on",
    "or", "show", "the", "this", "to", "what", "when", "where", "which", "with", "would",
    "price", "prices", "index", "indices", "cpi", "wpi", "correlation", "relationship",
    "economic", "monthly", "movement", "move", "moves", "change", "changes", "trend", "trends",
    "current", "combined", "series", "data", "please", "compare", "versus", "between",
    "market", "rural", "urban", "combined", "inflation",
))


def frontier_query(question, *, geography_names=()):
    folded = question.casefold()
    names = set(geography_names) | {"All India", "India", "national", "pan India"}
    for name in sorted(names, key=lambda item: (-len(item), str(item).casefold())):
        folded = re.sub(r"(?<![a-z0-9])" + re.escape(str(name).casefold())
                        + r"(?![a-z0-9])", " ", folded)
    tokens = tuple(dict.fromkeys(re.findall(r"[a-z0-9]+", folded)))
    useful = [token for token in tokens if token not in _STOP and not token.isdigit()]
    return " ".join(useful[:5])


def _shift_month(period, months):
    year, month = map(int, period.split("-"))
    ordinal = year * 12 + month - 1 + months
    return f"{ordinal // 12:04}-{ordinal % 12 + 1:02}"


def scope_key(value):
    if value is None:
        return None
    if isinstance(value, Geography):
        return tuple(value.key)
    if isinstance(value, dict) and set(value) == {"level", "path"}:
        return tuple([value["level"], *value["path"]])
    if isinstance(value, (tuple, list)) and len(value) >= 2:
        return tuple(value)
    if isinstance(value, str) and value.strip():
        cleaned = " ".join(value.split())
        if cleaned.casefold() in {"india", "all india", "national", "pan india"}:
            return ("national", "India")
        return ("state_or_ut", "India", cleaned)
    raise QueryError("Scope must be a native geography handle or a bounded geography name.")


def _area(binding):
    data = binding.selector.get("area", {})
    return tuple([data.get("level"), *data.get("path", ())])


def _scope_options(candidates):
    return tuple(sorted({key for item in candidates for key in (_area(item.left), _area(item.right))
                         if key and None not in key}))


def _scope_mentioned(question, options):
    folded = " ".join(re.findall(r"[a-z0-9]+", question.casefold()))
    matched = []
    for key in options:
        components = [" ".join(re.findall(r"[a-z0-9]+", str(item).casefold()))
                      for item in key[1:] if str(item).casefold() != "india"]
        if any(component and re.search(r"(?:^| )" + re.escape(component) + r"(?:$| )", folded)
               for component in components):
            matched.append(key)
        elif key[0] == "national" and re.search(r"(?:^| )(?:all india|pan india|national)(?:$| )", folded):
            matched.append(key)
    return tuple(matched)


def _series_label(binding, catalogue):
    from src.axiom.semantic_projection import resolve_binding
    series = resolve_binding(binding, catalogue)
    return {
        "binding": asdict(binding), "dataset": series.dataset, "label": series.label,
        "area": series.area.key, "measure": series.measure, "unit": series.unit,
        "native_unit": series.native_unit, "population": series.population,
        "base_year": series.base_year, "native_edition": series.native_edition,
        "frequency": series.frequency, "calendar": series.calendar,
        "transaction_stage": series.transaction_stage,
        "category_path": series.category_path,
    }


def _candidate_handle(index):
    return f"C{index}"


def _candidate_card(candidate, catalogue, index):
    left, right = _series_label(candidate.left, catalogue), _series_label(candidate.right, catalogue)
    return {
        "handle": _candidate_handle(index), "candidate_id": candidate.id,
        "profile_id": candidate.profile_id, "status": candidate.status,
        "blockers": candidate.blockers, "left": left, "right": right,
        "common_period_count": candidate.qualification.get("common_period_count", 0),
        "common_start": candidate.qualification.get("common_start"),
        "common_end": candidate.qualification.get("common_end"),
        "selection_lineage": candidate.selection_lineage,
    }


def _candidate_model_card(candidate, catalogue, handle):
    """Expose exact endpoints while keeping the model packet free of full graph traces."""
    def endpoint(binding):
        series = _series_label(binding, catalogue)
        native = series["binding"]
        return {
            "label": series["label"],
            "transaction_stage": series["transaction_stage"],
            "native_binding": {
                "dataset": native["dataset"], "series_id": native["series_id"],
                "capture_id": native["capture_id"], "selector": native["selector"],
                "descriptor_digest": native["descriptor_digest"],
            },
        }

    lineage = candidate.selection_lineage
    graph_relations = sorted({edge.get("relation")
                              for path in lineage.get("graph_paths", {}).values()
                              for edge in path.get("edges", ()) if edge.get("relation")})
    return {
        "handle": handle, "profile_id": candidate.profile_id,
        "status": candidate.status,
        "left": endpoint(candidate.left), "right": endpoint(candidate.right),
        "common_period_count": candidate.qualification.get("common_period_count", 0),
        "common_start": candidate.qualification.get("common_start"),
        "common_end": candidate.qualification.get("common_end"),
        "selection_lineage": {
            "method": lineage.get("method"),
            "attempt_ordinal": lineage.get("attempt_ordinal"),
            "frontier_rank": lineage.get("frontier_rank"),
            "profile_scope": lineage.get("profile_scope"),
            "numeric_values_read_for_selection": lineage.get("numeric_values_read_for_selection"),
            "graph_relations": graph_relations,
        },
    }


def _pair_identity(candidate):
    return tuple(sorted((
        (candidate.left.dataset, candidate.left.series_id, candidate.left.capture_id,
         candidate.left.descriptor_digest),
        (candidate.right.dataset, candidate.right.series_id, candidate.right.capture_id,
         candidate.right.descriptor_digest),
    ))) + (candidate.profile_id,)


def _rank_metadata(candidate, catalogue):
    return (
        0 if candidate.status == "eligible" else 1,
        -int(candidate.selection_lineage.get("frontier_rank", 0)),
        -int(candidate.qualification.get("common_period_count", 0)),
        -int(candidate.qualification.get("common_period_count", 0) > 0),
        candidate.profile_id,
        _area(candidate.left), _area(candidate.right),
        _pair_identity(candidate),
    )


def _classify_outcome(candidate, outcome, replay, catalogue):
    lag_zero = next((item for item in outcome.get("lag_results", ())
                     if item.get("lag_months") == 0), {})
    correlation = lag_zero.get("pearson")
    count = lag_zero.get("usable_paired_changes", 0)
    if lag_zero.get("status") != "computed" or correlation is None:
        category, stability = "blocked_or_unusable", "unavailable"
    else:
        abs_r = abs(correlation)
        band = "weak" if abs_r < .20 else "moderate" if abs_r < .50 else "strong"
        if candidate.profile_id == "monthly_percent_change_lags_v1":
            halves = outcome.get("half_windows", ())
            signs = [0 if item.get("pearson") in (None, 0)
                     else 1 if item["pearson"] > 0 else -1 for item in halves]
            stable = (len(halves) == 2 and all(sign == (1 if correlation > 0 else -1) for sign in signs)
                      and all(abs(item.get("pearson") or 0) >= .15 for item in halves))
            instability = (len(halves) == 2 and (
                signs[0] * signs[1] < 0
                or abs((halves[0].get("pearson") or 0) - (halves[1].get("pearson") or 0)) >= .35
            ))
            stability = "stable" if stable else "unstable" if instability else "not_stable_or_unstable"
        else:
            sensitivity = outcome.get("sensitivity", {})
            sens_r = sensitivity.get("pearson")
            if sens_r is not None and sens_r * correlation < 0:
                stability = "sensitivity_sign_reversal"
            elif (sens_r is not None
                  and (abs(sens_r) < .15 or abs(sens_r - correlation) >= .35)):
                stability = "sensitivity_magnitude_instability"
            elif sens_r is not None:
                stability = "sensitivity_consistent_short_history"
            else:
                stability = "short_history_stability_unavailable"
        sign = "positive" if correlation > 0 else "negative" if correlation < 0 else "zero"
        category = f"{band}_{sign}"
    verified = bool(replay.get("fully_verified"))
    if candidate.left.dataset != candidate.right.dataset:
        relation_class = "cross_source_typed_contrast"
    elif candidate.left.capture_id == candidate.right.capture_id:
        left_series = _series_label(candidate.left, catalogue)
        right_series = _series_label(candidate.right, catalogue)
        left_codes = tuple(item[0] for item in left_series.get("category_path", ()))
        right_codes = tuple(item[0] for item in right_series.get("category_path", ()))
        aggregate_component = (
            (len(left_codes) < len(right_codes) and right_codes[:len(left_codes)] == left_codes)
            or (len(right_codes) < len(left_codes) and left_codes[:len(right_codes)] == right_codes)
        )
        relation_class = "mechanical_aggregate_component" if aggregate_component else "within_source_shared_capture"
    else:
        relation_class = "same_source_distinct_capture"
    rebased = (candidate.left.selector.get("measure") == candidate.right.selector.get("measure") == "index"
               and candidate.left.selector.get("base_year") != candidate.right.selector.get("base_year"))
    if rebased:
        relation_class = "native_index_base_contrast"
    coverage_fraction = count / max(1, candidate.qualification.get("common_period_count", 1) - 1)
    abs_r = abs(correlation) if correlation is not None else -1
    band_rank = {"weak": 0, "moderate": 1, "strong": 2}.get(category.split("_")[0], -1)
    stability_rank = {"stable": 3, "sensitivity_consistent_short_history": 2,
                      "not_stable_or_unstable": 1, "short_history_stability_unavailable": 0,
                      "unstable": -1, "sensitivity_magnitude_instability": -1,
                      "sensitivity_sign_reversal": -2}.get(stability, -3)
    return {
        "candidate_id": candidate.id, "profile_id": candidate.profile_id,
        "status": outcome.get("status"), "classification": category,
        "relationship_class": relation_class,
        "main_economic_lead": relation_class == "cross_source_typed_contrast",
        "stability": stability, "usable_paired_changes": count,
        "aligned_common_levels": outcome.get("coverage", {}).get("aligned_periods", 0),
        "coverage_fraction": min(1.0, coverage_fraction), "pearson": correlation,
        "sensitivity": outcome.get("sensitivity"), "replay": replay.get("status"),
        "source_integrity": outcome.get("source_verification", {}).get("status"),
        "verified": verified,
        "ranking_key": (-int(verified), -int(relation_class == "cross_source_typed_contrast"),
                        -band_rank, -stability_rank,
                        -coverage_fraction, -count, -abs_r, candidate.id),
        "interpretation_limits": outcome.get("interpretation_limits", ()),
    }


def _summary_for_model(rows):
    return [{key: row.get(key) for key in (
        "candidate_handle", "candidate_id", "profile_id", "status", "classification",
        "stability", "usable_paired_changes", "coverage_fraction", "pearson", "verified",
    )} for row in rows]


class DiscoveryCoordinator:
    """Preview, execute and preserve one scoped natural-language investigation."""

    def __init__(self, *, path=STORE, catalogue=None, limits=None, provider=None,
                 documents_factory=None, runtime_ledger=None):
        self.path = path
        self.execution_kind = (
            "live_local_pinned_sources"
            if catalogue is None or isinstance(catalogue, EconomicCatalogue)
            else "fixture_catalogue"
        )
        self.catalogue = catalogue or EconomicCatalogue()
        self.limits = limits or WorkflowLimits()
        self.provider = provider
        self.documents_factory = documents_factory
        self.runtime_ledger = Path(runtime_ledger or (Path(".axiom") / "phase9e" / "runtime.jsonl"))
        self._calls = 0
        self._model_failed = False
        self._hypothesis_ids = {}

    def preview(self, question, *, scope=None, mode="retrospective", projection_id=None):
        if (not isinstance(question, str) or not question.strip() or len(question) > 500
                or mode not in {"focused", "retrospective"}):
            raise QueryError("Enter a bounded question and choose focused or retrospective mode.")
        query = frontier_query(
            question, geography_names=factual_catalogue()["geographies"],
        )
        if not query:
            raise QueryError("The question needs at least one economic product or topic term.")
        resolved_scope = scope_key(scope)
        run_id = "run:discovery-" + uuid4().hex
        survey = discover_survey(
            query, scope_geography=resolved_scope, projection_id=projection_id,
            pages=self.limits.pages, max_pair_attempts=self.limits.descriptor_pairs,
            path=self.path, catalogue=self.catalogue, expand_graph=True,
            run_id=run_id, question=question, mode=mode, finish=False,
        )
        candidates = tuple(survey["candidates"])
        options = _scope_options(candidates)
        mentioned = _scope_mentioned(question, options)
        exact_scope = resolved_scope or (mentioned[0] if len(mentioned) == 1 else
                                        options[0] if len(options) == 1 else None)
        needs_clarification = exact_scope is None and len(options) > 1
        status = WorkflowStage.NEEDS_CLARIFICATION.value if needs_clarification else WorkflowStage.PREVIEW.value
        menu = tuple(_candidate_card(item, self.catalogue, index)
                     for index, item in enumerate(candidates))
        append_event(run_id, "scope_preview", {
            "status": status, "resolved_scope": exact_scope,
            "available_scopes": options, "scope_confirmation_required": True,
            "clarification_required": needs_clarification,
            "candidate_menu_count": len(menu), "question": question,
            "frontier_query": query, "outcome_values_read": False,
            "descriptor_pair_opportunities": survey["candidate_opportunities"],
            "frontier_terms": len(survey["terms"]),
            "unvisited_pair_opportunities": survey["unvisited_pair_opportunities"],
            "strata": survey["strata"],
        }, self.path)
        finish_run(run_id, "needs_clarification" if needs_clarification else "preview_ready",
                   f"metadata preview; candidates={len(menu)}; scopes={len(options)}", self.path)
        return {
            "run_id": run_id, "projection_id": survey["projection_id"],
            "status": status, "stage": status, "question": question,
            "execution_kind": "metadata_preview",
            "frontier_query": query, "mode": mode, "selected_scope": exact_scope,
            "available_scopes": options, "scope_confirmation_required": True,
            "clarification_required": needs_clarification, "candidates": menu,
            "coverage": {
                "frontier_terms": len(survey["terms"]),
                "descriptor_pair_opportunities": survey["candidate_opportunities"],
                "prescreen_exclusions": survey["prescreen_exclusions"],
                "attempted_pairs": len(candidates),
                "eligible_pairs": sum(item.status == "eligible" for item in candidates),
                "blocked_pairs": sum(item.status == "blocked" for item in candidates),
                "unvisited_pair_opportunities": survey["unvisited_pair_opportunities"],
                "unvisited_frontier_terms": survey["unvisited_opportunities"],
                "strata": survey["strata"],
                "graph_expansions": len(survey["graph_paths"]),
                "graph_version_before": survey["graph_version_before"],
                "graph_version_after": survey["graph_version_after"],
                "outside_frontier_coverage": "unknown",
            },
        }

    def execute(self, preview_run_id, *, scope=None, provider=None):
        run = self._run_request(preview_run_id)
        projection_id = run["projection_id"]
        graph = NativeSemanticGraph(projection_id, catalogue=self.catalogue, path=self.path)
        candidates = list(graph.investigations(run_id=preview_run_id))
        options = _scope_options(candidates)
        resolved_scope = scope_key(scope) if scope is not None else self._preview_scope(preview_run_id)
        if resolved_scope is None:
            mentioned = _scope_mentioned(run["question"], options)
            if len(mentioned) == 1:
                resolved_scope = mentioned[0]
            elif len(options) == 1:
                resolved_scope = options[0]
        if resolved_scope is None or (options and resolved_scope not in options):
            append_event(preview_run_id, "clarification_required", {
                "reason": "Choose one exact geographic scope from the preview.",
                "available_scopes": options, "provided_scope": resolved_scope,
            }, self.path)
            finish_run(preview_run_id, "needs_clarification", "exact geography was not confirmed", self.path)
            return {"run_id": preview_run_id, "status": WorkflowStage.NEEDS_CLARIFICATION.value,
                    "execution_kind": "metadata_preview", "available_scopes": options,
                    "scope_confirmation_required": True}
        candidates = [item for item in candidates
                      if _area(item.left) == resolved_scope and _area(item.right) == resolved_scope]
        reserved = reserve_discovery_execution(preview_run_id, resolved_scope, {
            "scope": resolved_scope, "candidate_count_in_scope": len(candidates),
            "mode": run["mode"], "full_pair_limit": self.limits.max_full_pairs,
            "lag_cell_limit": self.limits.max_lag_cells,
            "descriptor_pair_limit": self.limits.descriptor_pairs,
            "model_call_limit": self.limits.max_model_calls,
        }, self.path)
        if not reserved:
            return self._existing_execution_state(preview_run_id)
        if not candidates:
            finish_run(preview_run_id, "blocked", "no descriptor candidates in confirmed scope", self.path)
            return {"run_id": preview_run_id, "status": "blocked",
                    "execution_kind": self.execution_kind, "execution_reused": False,
                    "scope": resolved_scope,
                    "reason": "No profile-qualified descriptor pair was enumerated for this scope."}
        chosen_provider = provider if provider is not None else self.provider
        self._calls = 0
        self._model_failed = False
        self._hypothesis_ids = {}
        try:
            return self._execute_run(
                preview_run_id, projection_id, run, candidates, resolved_scope, chosen_provider,
            )
        except Exception as error:
            append_event(preview_run_id, "workflow_failure", {
                "stage": "coordinator", "error_type": type(error).__name__,
                "detail": str(error)[:240], "terminal": "failed",
            }, self.path)
            finish_run(preview_run_id, "failed", f"workflow failed: {type(error).__name__}", self.path)
            raise

    def _execute_run(self, run_id, projection_id, run, candidates, scope, provider):
        eligible = sorted((item for item in candidates if item.status == "eligible"),
                          key=lambda item: _rank_metadata(item, self.catalogue))
        blocked = [item for item in candidates if item.status != "eligible"]
        candidate_handles = {item.id: _candidate_handle(index)
                             for index, item in enumerate(sorted(candidates, key=lambda c: c.id))}
        base_count = min(self.limits.initial_full_pairs, len(eligible))
        evaluated = []
        executed = {}
        lag_cells = 0
        cache = CachedMonthlyHistory(self.catalogue)
        # Retrospective results are explicitly exposure-labeled. Focused mode obtains
        # its selected candidate and hypothesis before any history is read.
        selected = None
        selected_decision = None
        baseline_hypothesis = None
        concept_decision = None
        exposure = "retrospective_after_screen" if run["mode"] == "retrospective" else "pre_outcome"
        if run["mode"] == "focused":
            selected, selected_decision = self._select_candidate(
                run_id, eligible, candidates, candidate_handles, provider,
                screen_rows=(), exposure="pre_outcome",
            )
            if selected is not None:
                concept_decision = self._concept_decision(
                    run_id, selected, candidate_handles, provider, exposure="pre_outcome",
                )
                baseline_hypothesis = self._hypothesis_decision(
                    run_id, selected, candidate_handles, provider, exposure="pre_outcome",
                    concept=concept_decision, qualified_candidates=eligible,
                )
                selected_bindings = {
                    handle: asdict(binding)
                    for handle, binding in self._binding_handles(selected).items()
                }
                append_event(run_id, "pre_outcome_investigation_frozen", {
                    "candidate_id": selected.id,
                    "selection": selected_decision,
                    "decision": baseline_hypothesis,
                    "outcome_exposed": False,
                    "endpoints": selected_bindings,
                }, self.path)
                # Statistical testing is independently useful when the semantic
                # agent is unavailable, abstains, or reports a blocked mechanism.
                evaluated.append(selected)
                for comparator in eligible:
                    if comparator.id != selected.id:
                        evaluated.append(comparator)
                        break
                base_count = len(evaluated)
            else:
                exposure = "no_frozen_hypothesis"
        else:
            evaluated = eligible[:base_count]
        evaluated = list(dict.fromkeys(item.id for item in evaluated))
        candidate_by_id = {item.id: item for item in eligible}
        for candidate_id in evaluated:
            candidate = candidate_by_id[candidate_id]
            cell_count = len(__import__("src.axiom.discovery_statistics", fromlist=["PROFILES"]).PROFILES[
                candidate.profile_id].lags)
            if len(executed) >= self.limits.max_full_pairs or lag_cells + cell_count > self.limits.max_lag_cells:
                break
            record = self._evaluate(run_id, candidate, cache)
            executed[candidate.id] = record
            lag_cells += cell_count
        base_records = list(executed.values())
        comparator = max(base_records, key=lambda item: (
            item["candidate"].qualification.get("common_period_count", 0),
            item["candidate"].id,
        ), default=None)
        append_event(run_id, "combinatorial_screen", {
            "candidate_attempts": len(candidates), "eligible_opportunities": len(eligible),
            "blocked_opportunities": len(blocked), "full_pair_evaluations": len(executed),
            "lag_cells_used": lag_cells, "lag_cell_limit": self.limits.max_lag_cells,
            "history_cache_loads": cache.loads, "unvisited_eligible_pairs": max(0, len(eligible) - len(executed)),
            "metadata_comparator_id": comparator["candidate"].id if comparator else None,
            "screen_exposure": exposure, "ranking": [item["summary"] for item in base_records],
        }, self.path)
        remaining = [item for item in eligible if item.id not in executed]
        if run["mode"] == "retrospective":
            selected, selected_decision = self._select_candidate(
                run_id, remaining, candidates, candidate_handles, provider,
                screen_rows=base_records, exposure="after_screen",
            )
            if selected is not None and selected.id not in executed:
                if len(executed) < self.limits.max_full_pairs:
                    lag_count = len(__import__("src.axiom.discovery_statistics", fromlist=["PROFILES"]).PROFILES[
                        selected.profile_id].lags)
                    if lag_cells + lag_count <= self.limits.max_lag_cells:
                        record = self._evaluate(run_id, selected, cache)
                        executed[selected.id] = record
                        lag_cells += lag_count
            if selected is not None:
                concept_decision = self._concept_decision(
                    run_id, selected, candidate_handles, provider, exposure="after_screen",
                )
                baseline_hypothesis = self._hypothesis_decision(
                    run_id, selected, candidate_handles, provider, exposure="after_screen",
                    concept=concept_decision,
                    screen_rows=base_records,
                    qualified_candidates=eligible,
                )
                append_event(run_id, "retrospective_hypothesis_frozen", {
                    "candidate_id": selected.id, "decision": baseline_hypothesis,
                    "outcome_exposed": True, "exposure": "post_outcome_screen",
                }, self.path)

        analysis_records = list(executed.values())
        critic, followup_record = self._critic_and_followup(
            run_id, selected, baseline_hypothesis, analysis_records,
            eligible, executed, candidate_handles, cache, lag_cells, provider,
        )
        if followup_record is not None:
            analysis_records.append(followup_record)
            executed[followup_record["candidate"].id] = followup_record
            lag_cells += len(__import__("src.axiom.discovery_statistics", fromlist=["PROFILES"]).PROFILES[
                followup_record["candidate"].profile_id].lags)
        documents = self._retrieve_evidence(
            run_id, selected, critic, baseline_hypothesis, candidate_handles,
        )
        refinement = self._refine(
            run_id, selected, baseline_hypothesis, critic,
            [*documents, *([followup_record] if followup_record else [])],
            candidate_handles, provider,
        )
        final_critic = self._final_critic(run_id, refinement, provider, candidate_handles,
                                          documents, baseline_hypothesis)
        final_disposition = self._terminal_disposition(
            baseline_hypothesis, critic, refinement, documents, followup_record,
        )
        anomaly = self._run_anomaly_diagnostic(
            run_id, selected, eligible, candidate_handles,
        )
        ordered = sorted((_summary_for_record(item) for item in executed.values()),
                         key=lambda row: row["ranking_key"])
        coverage = {
            "frontier_terms": run.get("frontier_terms", 0),
            "descriptor_pair_attempts": len(candidates),
            "eligible_descriptor_pairs": len(eligible),
            "blocked_descriptor_pairs": len(blocked),
            "full_pair_evaluations": len(executed),
            "lag_cells_used": lag_cells,
            "full_pair_limit": self.limits.max_full_pairs,
            "lag_cell_limit": self.limits.max_lag_cells,
            "unvisited_descriptor_pairs": max(0, run.get("descriptor_opportunities", len(candidates)) - len(candidates)),
            "unvisited_eligible_pairs": max(0, len(eligible) - len(executed)),
            "outside_frontier_coverage": "unknown",
            "metadata_comparator_id": comparator["candidate"].id if comparator else None,
            "history_cache_loads": cache.loads,
            "strata": run.get("strata", ()),
        }
        status = "complete" if all(row["verified"] for row in ordered if row["status"] == "computed") else "partial"
        if not ordered or any(row["status"] != "computed" for row in ordered):
            status = "partial"
        if provider is None or baseline_hypothesis is None or self._model_failed:
            status = "partial"
        append_event(run_id, "terminal_disposition", {
            "status": status, "disposition": final_disposition,
            "execution_kind": self.execution_kind,
            "model_calls": self._calls, "analyses": ordered, "coverage": coverage,
            "initial_hypothesis": baseline_hypothesis,
            "critic": critic, "refinement": refinement,
            "final_critic": final_critic,
            "model_provider_configured": self.provider is not None,
            "model_failed": self._model_failed,
            "model_identity": getattr(self.provider, "model", None),
            "semantic_publication": "human_review_required",
            "statistical_causality": False,
        }, self.path)
        finish_run(run_id, status, f"analyses={len(ordered)}; model_calls={self._calls}; {final_disposition}", self.path)
        return {
            "run_id": run_id, "status": status, "stage": WorkflowStage.TERMINAL.value,
            "execution_kind": self.execution_kind, "execution_reused": False,
            "question": run["question"], "scope": scope, "mode": run["mode"],
            "coverage": coverage, "results": ordered,
            "abnormal_movement_diagnostic": anomaly,
            "selected_candidate": selected.id if selected else None,
            "selection_decision": selected_decision,
            "concept_decision": concept_decision,
            "initial_hypothesis": baseline_hypothesis,
            "critic": critic, "delivered_evidence": documents,
            "refinement": refinement, "final_critic": final_critic,
            "final_disposition": final_disposition,
            "model_calls": self._calls,
            "model_provider_configured": self.provider is not None,
            "model_failed": self._model_failed,
            "model_identity": getattr(self.provider, "model", None),
            "application_links": {
                "factual_retrieval": "/?q=" + quote(run["question"]),
                "scoped_cpi_investigation": "/investigation",
            },
        }

    def _evaluate(self, run_id, candidate, cache):
        append_event(run_id, "pair_evaluation_reserved", {
            "candidate_id": candidate.id, "profile_id": candidate.profile_id,
            "descriptor_digest_left": candidate.left.descriptor_digest,
            "descriptor_digest_right": candidate.right.descriptor_digest,
        }, self.path)
        try:
            plan, outcome, replay = run_investigation(
                candidate, catalogue=cache, replay_catalogue=EconomicCatalogue(),
                path=self.path, verify_sources=True,
            )
        except Exception as error:
            row = {"candidate": candidate,
                   "summary": {"candidate_id": candidate.id, "status": "failed",
                               "error": f"{type(error).__name__}: {str(error)[:180]}",
                               "verified": False, "ranking_key": (1, 0, 0, 0, 0, 0, candidate.id)}}
            append_event(run_id, "pair_evaluation_failed", row["summary"], self.path)
            return row
        summary = _classify_outcome(candidate, outcome, replay, self.catalogue)
        summary["operands"] = {
            "left": _series_label(candidate.left, self.catalogue),
            "right": _series_label(candidate.right, self.catalogue),
        }
        summary["plan_id"] = plan.get("id")
        summary["replay_receipt"] = {
            "status": replay.get("status"),
            "replay_verified": replay.get("replay_verified"),
            "source_verified": replay.get("source_verified"),
            "fully_verified": replay.get("fully_verified"),
        }
        append_event(run_id, "pair_evaluation_completed", summary, self.path)
        return {"candidate": candidate, "plan": plan, "outcome": outcome,
                "replay": replay, "summary": summary}

    def _run_anomaly_diagnostic(self, run_id, selected, eligible, candidate_handles):
        candidates = ([selected] if selected else []) + [item for item in eligible if item is not selected]
        target = None
        for candidate in candidates:
            if candidate.left.dataset == "cpi":
                target = candidate.left
                break
            if candidate.right.dataset == "cpi":
                target = candidate.right
                break
        if target is None:
            return {"status": "not_applicable", "reason": "No CPI native operand in the eligible frontier."}
        try:
            from src.axiom.semantic_projection import resolve_binding
            series = resolve_binding(target, self.catalogue)
            coverage = self.catalogue.coverage(series)
            scan_start = _shift_month(coverage.end, -11)
            baseline_end = _shift_month(scan_start, -1)
            plan = freeze_mad_plan(
                target, baseline_start=coverage.start, baseline_end=baseline_end,
                scan_start=scan_start, scan_end=coverage.end, catalogue=self.catalogue,
            )
            outcome = execute_mad_plan(plan, catalogue=self.catalogue)
            replay = replay_mad_plan(plan, outcome, catalogue=EconomicCatalogue())
            diagnostic_verified = replay.get("fully_verified") is True
            append_event(run_id, "diagnostic_execution_receipt", {
                "plan": plan, "outcome": outcome, "replay": replay,
                "authority": "local pinned-capture execution and replay; no predictive authority",
            }, self.path)
            row = {
                "status": outcome.get("status") if diagnostic_verified else "withheld_unverified",
                "profile_id": plan["profile_id"], "plan_id": plan["id"],
                "candidate_id": selected.id if selected else None,
                "series": {"dataset": series.dataset, "label": series.label,
                           "area": series.area.key, "measure": series.measure,
                           "unit": series.unit, "base_year": series.base_year,
                           "population": series.population},
                "baseline": outcome.get("baseline"), "scan": outcome.get("scan"),
                "blockers": outcome.get("blockers", ()),
                "total_flags": outcome.get("total_flags", 0),
                "displayed_flags": outcome.get("displayed_flags", ()) if diagnostic_verified else (),
                "seasonal_sensitivity": outcome.get("seasonal_sensitivity"),
                "interpretation_limit": outcome.get("interpretation_limit",
                    "Insufficient support or qualified retrospective diagnostic."),
                "replay": replay,
                "fully_verified": diagnostic_verified,
            }
            append_event(run_id, "abnormal_movement_diagnostic", row, self.path)
            return row
        except Exception as error:
            failure = {"status": "blocked", "reason": f"{type(error).__name__}: {str(error)[:180]}",
                       "replay": {"status": "not_run"}}
            append_event(run_id, "abnormal_movement_diagnostic_failed", failure, self.path)
            return failure

    def _select_candidate(self, run_id, eligible, candidates, candidate_handles,
                          provider, *, screen_rows, exposure):
        if not eligible:
            append_event(run_id, "agent_selection", {
                "status": "abstained", "reason": "no unvisited eligible candidate",
                "exposure": exposure,
            }, self.path)
            return None, {"choice": "abstain", "reason": "no unvisited qualified pair"}
        ordered = sorted(eligible, key=lambda item: _rank_metadata(item, self.catalogue))
        if provider is None or self._calls >= self.limits.max_model_calls:
            selected = ordered[0]
            decision = {"choice": candidate_handles[selected.id],
                        "reason": "deterministic frontier-relevance and coverage comparator; no model call configured",
                        "test_question": "Check the most relevant unvisited qualified pair."}
            append_event(run_id, "agent_selection", {
                "status": "comparator_fallback", "decision": decision,
                "candidate_id": selected.id, "exposure": exposure,
                "screen_rows": _summary_for_model([row["summary"] for row in screen_rows]),
            }, self.path)
            return selected, decision
        exposed = ordered[:4]
        exposed_handles = tuple(candidate_handles[item.id] for item in exposed)
        handles = {"candidates": exposed_handles, "terms": (),
                   "evidence": (), "bindings": ()}
        packet = {
            "task": "Select one economically meaningful next test from exact native pairs.",
            "question": self._run_request(run_id)["question"],
            "screen_results": _summary_for_model([row["summary"] for row in screen_rows]),
            "unvisited_candidates": [_candidate_model_card(
                item, self.catalogue, candidate_handles[item.id],
            ) for item in exposed],
            "unvisited_eligible_count": len(ordered),
            "selection_menu_limit": len(exposed),
            "scope": self._preview_scope(run_id), "exposure": exposure,
            "limits": ["one selected test", "pairwise association is not causation"],
        }
        decision = self._call_action(run_id, provider, "selection", packet, handles)
        choice = decision.get("choice") if decision else None
        candidate_id = next((item.id for item in ordered
                             if candidate_handles[item.id] == choice), None)
        if candidate_id is None:
            append_event(run_id, "agent_selection", {
                "status": "abstained_or_invalid", "decision": decision,
                "exposure": exposure,
            }, self.path)
            return None, decision
        selected = next(item for item in ordered if item.id == candidate_id)
        append_event(run_id, "agent_selection", {
            "status": "selected", "decision": decision,
            "candidate_id": selected.id, "exposure": exposure,
        }, self.path)
        return selected, decision

    def _selected_context(self, candidate, candidate_handles):
        graph = NativeSemanticGraph(candidate.projection_id, catalogue=self.catalogue,
                                    path=self.path)
        terms = []
        for term_id in candidate.selection_lineage.get("frontier_term_ids", ()):
            try:
                term = graph.source_term(term_id)
            except Exception:
                continue
            terms.append(term)
        bindings = self._binding_handles(candidate)
        source_evidence = tuple(dict.fromkeys(term["evidence_id"] for term in terms if term.get("evidence_id")))
        evidence_handles = tuple(f"E{index}" for index in range(len(source_evidence)))
        evidence_by_id = dict(zip(source_evidence, evidence_handles, strict=True))
        evidence_cards = []
        for term in terms:
            evidence_cards.append({
                "handle": evidence_by_id.get(term.get("evidence_id")),
                "kind": "native_identity", "dataset": term["dataset"],
                "native_code": term["code"], "literal_label": term["label"],
                "source_term_id": term["id"], "authority": "captured_source_term_metadata",
            })
        term_handles = tuple(f"T{index}" for index in range(len(terms)))
        term_cards = [{"handle": term_handles[index], "dataset": term["dataset"],
                       "native_code": term["code"], "literal_label": term["label"],
                       "native_parent": term.get("parent_id"),
                       "evidence_handle": evidence_by_id.get(term.get("evidence_id"))}
                      for index, term in enumerate(terms)]
        left = _series_label(candidate.left, self.catalogue)
        right = _series_label(candidate.right, self.catalogue)
        return {
            "candidate": candidate, "binding_handles": bindings,
            "left": left, "right": right,
            "terms": term_cards, "evidence": evidence_cards,
            "term_handles": term_handles, "evidence_handles": evidence_handles,
            "evidence_id_by_handle": {handle: evidence_id
                                       for evidence_id, handle in evidence_by_id.items()},
            "existing_concepts": self._published_concept_cards(candidate.projection_id, terms),
            "candidate_handles": tuple(candidate_handles.values()),
            "qualification": candidate.qualification,
        }

    def _published_concept_cards(self, projection_id, terms):
        if not terms:
            return ()
        from src.axiom.semantic_store import reader
        wanted = {token for term in terms for token in re.findall(
            r"[a-z0-9]+", term["label"].casefold()) if len(token) > 2}
        with reader(self.path) as db:
            rows = db.execute(
                "SELECT DISTINCT c.id,c.label,c.definition FROM semantic_concept c "
                "JOIN claim cl ON cl.object_id=c.id AND cl.relation='denotes' "
                "WHERE COALESCE((SELECT e.status FROM claim_status_event e "
                "WHERE e.claim_id=cl.id ORDER BY e.sequence DESC LIMIT 1),cl.status) "
                "IN ('reviewed','published') ORDER BY c.id LIMIT 250"
            ).fetchall()
        ranked = []
        for row in rows:
            tokens = set(re.findall(r"[a-z0-9]+", (row["label"] + " " + row["definition"]).casefold()))
            overlap = len(wanted & tokens)
            if overlap:
                ranked.append((-overlap, row["label"].casefold(), row["id"], row["label"], row["definition"]))
        ranked.sort()
        return tuple({"handle": f"X{index}", "label": item[3], "definition": item[4],
                      "published_concept_id": item[2]}
                     for index, item in enumerate(ranked[:8]))

    @staticmethod
    def _binding_handles(candidate):
        return {"B0": candidate.left, "B1": candidate.right}

    def _concept_decision(self, run_id, candidate, candidate_handles, provider, *, exposure):
        context = self._selected_context(candidate, candidate_handles)
        left, right = context["left"], context["right"]
        packet = {
            "task": "Make one semantic judgment about the selected native terms.",
            "candidate_id": candidate.id, "exposure": exposure,
            "terms": context["terms"], "native_series": [left, right],
            "qualification": context["qualification"],
            "required_distinction": "An exact name mapping or typed contrast does not establish semantic equivalence.",
            "evidence": context["evidence"],
        }
        handles = {"candidates": tuple(candidate_handles.values()),
                   "terms": context["term_handles"], "evidence": context["evidence_handles"],
                   "bindings": tuple(context["binding_handles"]),
                   "concepts": tuple(item["handle"] for item in context["existing_concepts"])}
        decision = self._call_action(run_id, provider, "concept", packet, handles)
        if decision:
            try:
                validate_source_assertions(decision, context["evidence"])
            except ValueError:
                decision = None
        proposal = None
        if decision and decision["judgment"] in {"form_concept", "map_existing"}:
            try:
                proposal = self._compile_concept_proposals(run_id, context, decision)
            except Exception as error:
                append_event(run_id, "semantic_proposal_compile_failed", {
                    "error_type": type(error).__name__, "detail": str(error)[:180],
                    "publication": "not_attempted",
                }, self.path)
        append_event(run_id, "semantic_concept_decision", {
            "status": "validated" if decision else "abstained_or_rejected",
            "exposure": exposure, "decision": decision, "compiled_proposals": proposal,
            "authority": "exploratory_model_judgment; human publication required",
        }, self.path)
        return decision

    def _compile_concept_proposals(self, run_id, context, decision):
        from src.axiom.semantic_tools import SemanticTools
        graph = NativeSemanticGraph(context["candidate"].projection_id,
                                    catalogue=self.catalogue, path=self.path)
        tools = SemanticTools(graph, run_id, path=self.path, max_tool_calls=4)
        terms_by_handle = dict(zip(context["term_handles"], context["terms"], strict=True))
        evidence_by_handle = {item["handle"]: item for item in context["evidence"]}
        for handle, term in terms_by_handle.items():
            source_term = graph.source_term(term["source_term_id"])
            tools.register_external_handle("term", handle, source_term["id"])
        for handle, evidence in evidence_by_handle.items():
            tools.register_external_handle(
                "evidence", handle, context["evidence_id_by_handle"][handle], exposed=True,
            )
        if decision["judgment"] == "map_existing":
            existing = next(item for item in context["existing_concepts"]
                            if item["handle"] == decision["existing_concept_handle"])
            if " ".join(decision["label"].casefold().split()) != " ".join(existing["label"].casefold().split()):
                raise QueryError("Mapped concept label differs from the exact exposed published concept.")
            tools.register_external_handle(
                "concept", existing["handle"], existing["published_concept_id"],
            )
            concept_ref = existing["handle"]
            concepts = []
            definition = existing["definition"]
        else:
            concept_ref = "N0"
            concepts = [{"concept_handle": concept_ref, "label": decision["label"],
                         "definition": decision["definition"],
                         "source_terms": list(decision["term_handles"])}]
            definition = decision["definition"]
        proposals = []
        for index, term_handle in enumerate(decision["term_handles"]):
            term = terms_by_handle[term_handle]
            evidence_handle = term.get("evidence_handle")
            citations = [evidence_handle] if evidence_handle in evidence_by_handle else []
            if not citations:
                raise QueryError("A source-term mapping proposal requires its exact source evidence.")
            result = tools.execute("propose", {
                "subject": term_handle, "relation": "denotes", "object": concept_ref,
                "interpretation": f"Exploratory mapping of native term {term['literal_label']} to "
                                  f"the proposed concept {decision['label'] or definition}.",
                "evidence_handles": citations, "supported_obligations": [],
                "distinctions": [decision["distinction"]] if decision["distinction"] else [],
                "alternatives": [decision["domain_prior"]] if decision["domain_prior"] else [],
                "missing_evidence": ["Human semantic adjudication and independent counterexample review."],
                "concepts": concepts if index == 0 else [],
            })
            if "claim_id" not in result:
                raise QueryError("Compact semantic proposal compiler rejected the mapping draft.")
            proposals.append({"term_handle": term_handle, "claim_id": result["claim_id"],
                              "status": result["status"],
                              "missing_obligations": [item["name"] for item in result["obligations"]
                                                      if item["status"] == "missing"]})
        return {"concept_handle": concept_ref, "proposals": proposals,
                "authority": "unpublished draft; human review and revalidation required"}

    def _hypothesis_decision(self, run_id, candidate, candidate_handles, provider, *,
                             exposure, concept=None, screen_rows=(), qualified_candidates=()):
        context = self._selected_context(candidate, candidate_handles)
        eligible_followups = tuple(item for item in qualified_candidates
                                   if item.id != candidate.id and item.status == "eligible")[:4]
        followup_handles = {candidate_handles[item.id] for item in eligible_followups}
        packet = {
            "task": "Form one descriptive statistical hypothesis and a separately scoped economic mechanism hypothesis.",
            "question": self._run_request(run_id)["question"], "exposure": exposure,
            "native_endpoints": [
                {"handle": "B0", "description": context["left"]},
                {"handle": "B1", "description": context["right"]},
            ],
            "profile": candidate.profile_id,
            "qualification": candidate.qualification,
            "concept_decision": concept,
            "prior_screen_results": _summary_for_model(
                [row["summary"] for row in screen_rows[:4]],
            ),
            "prior_screen_results_covered": len(screen_rows),
            "qualified_followups": [_candidate_model_card(
                item, self.catalogue, candidate_handles[item.id],
            ) for item in eligible_followups],
            "required_rule": (
                "B0 and B1 already identify the exact selected endpoints; do not choose or rename them. "
                "For every extra economic quantity used by the mechanism, list one variable: a "
                "qualified_followup with an exposed eligible C handle, or missing with its proposed "
                "measure and grain. Do not imply that an unbound quantity was measured. Keep priors "
                "attributed and distinguish the descriptive association from the mechanism."
            ),
            "limits": ["association is not semantic equivalence or causation",
                       "domain priors must be attributed separately from publisher facts"],
        }
        handles = {"candidates": tuple(sorted(followup_handles)), "terms": context["term_handles"],
                   "evidence": context["evidence_handles"], "bindings": ("B0", "B1")}
        model_decision = self._call_action(run_id, provider, "hypothesis", packet, handles)
        decision = None
        if model_decision:
            try:
                validate_source_assertions(model_decision, context["evidence"])
                decision = self._compile_hypothesis_decision(
                    model_decision, context, candidate_handles, eligible_followups,
                )
                guard = enforce_mechanism_scope(decision, selected_bindings=("B0", "B1"))
                if guard["status"] != "accepted":
                    decision = None
            except (QueryError, ValueError, KeyError):
                decision = None
        append_event(run_id, "semantic_hypothesis_decision", {
            "status": "validated" if decision else "abstained_or_rejected",
            "decision": decision, "model_decision": model_decision, "exposure": exposure,
            "authority": "hypothesis only; no semantic or causal publication",
        }, self.path)
        if decision:
            hypothesis_id = "hypothesis:" + digest((run_id, candidate.id, 1, decision))
            record = {"id": hypothesis_id, **decision, "candidate_id": candidate.id,
                      "exposure": exposure, "model_decision": model_decision,
                      "source_evidence_cards": context["evidence"],
                      "source_assertion_review": "applicability validated; entailment unassessed"}
            save_investigation_hypothesis(
                record, run_id=run_id, projection_id=candidate.projection_id,
                version=1, status=decision["status"], path=self.path,
            )
            self._hypothesis_ids[run_id] = hypothesis_id
        return decision

    def _compile_hypothesis_decision(self, model_decision, context, candidate_handles,
                                    qualified_candidates):
        """Compile model-owned discriminated variables onto coordinator-owned native endpoints."""
        compiled = dict(model_decision)
        compiled["left_binding"], compiled["right_binding"] = "B0", "B1"
        compiled["source_assertion_review"] = "applicability validated; entailment unassessed"
        compiled["domain_prior_attribution"] = (
            "model_attributed_domain_prior" if model_decision.get("domain_prior") else None
        )
        if model_decision["status"] != "proposed":
            compiled["variables"] = []
            return compiled
        qualified_by_handle = {
            candidate_handles[item.id]: item for item in qualified_candidates
            if item.id != context["candidate"].id and item.status == "eligible"
        }
        variables = []
        for item in model_decision["variables"]:
            kind = item["kind"]
            if kind == "selected_operand":
                ref = item["operand_ref"]
                label = context["left"]["label"] if ref == "B0" else context["right"]["label"]
                variables.append({
                    "name": label, "role": "selected_operand", "binding_state": "bound_selected",
                    "binding_handle": ref, "qualified_candidate": None,
                    "economic_role": item["economic_role"],
                })
            elif kind == "qualified_followup":
                handle = item["candidate_ref"]
                followup = qualified_by_handle.get(handle)
                if followup is None:
                    raise QueryError("Follow-up reference does not resolve to an eligible candidate.")
                variables.append({
                    "name": f"{_series_label(followup.left, self.catalogue)['label']} ↔ "
                            f"{_series_label(followup.right, self.catalogue)['label']}",
                    "role": "followup_variable", "binding_state": "separately_qualified",
                    "binding_handle": None, "qualified_candidate": handle,
                    "qualified_candidate_id": followup.id,
                    "economic_role": item["economic_role"],
                })
            else:
                variables.append({
                    "name": item["name"], "role": "mechanism_construct",
                    "binding_state": "unbound", "binding_handle": None,
                    "qualified_candidate": None, "measure": item["measure"],
                    "grain": item["grain"], "economic_role": item["economic_role"],
                })
        compiled["variables"] = variables
        compiled["model_variables"] = list(model_decision["variables"])
        return compiled

    def _critic_and_followup(self, run_id, selected, hypothesis, records, eligible,
                             executed, candidate_handles, cache, lag_cells, provider):
        if (selected is None or hypothesis is None
                or hypothesis.get("status") != "proposed"):
            return None, None
        context = self._selected_context(selected, candidate_handles)
        all_candidates = tuple(item for item in eligible if item.id not in executed)
        exposed_candidates = all_candidates[:4]
        receipt_cards = [
            {"handle": f"R{index}", "candidate_id": row["candidate"].id,
             "summary": row["summary"],
             "replay": row.get("replay", {}).get("status", "unavailable")}
            for index, row in enumerate(records[:6])
        ]
        handles = {"candidates": tuple(candidate_handles[item.id] for item in exposed_candidates),
                   "terms": context["term_handles"],
                   "evidence": context["evidence_handles"], "bindings": ("B0", "B1"),
                   "receipts": tuple(item["handle"] for item in receipt_cards)}
        packet = {
            "task": "Critique the challenged hypothesis and select one bounded next action.",
            "hypothesis": hypothesis,
            "results": [{"handle": item["handle"], **_summary_for_model([item["summary"]])[0]}
                        for item in receipt_cards],
            "comparator_id": self._metadata_comparator(records),
            "scope": self._preview_scope(run_id),
            "native_identity_evidence": context["evidence"],
            "unvisited_candidates": [candidate_handles[item.id] for item in exposed_candidates],
            "unvisited_eligible_count": len(all_candidates),
            "rules": ["statistical association is not causation",
                      "requested evidence is not evidence until a passage is retrieved and applicable"],
        }
        critic = self._call_action(run_id, provider, "critic", packet, handles)
        if critic:
            try:
                validate_source_assertions(critic, context["evidence"])
            except ValueError:
                critic = None
        if critic and records and not critic["receipt_handles"]:
            critic = None
        if critic and critic["requested_action"] == "test_rival" and critic["rival_candidate"] is None:
            critic = None
        if critic and critic["requested_action"] != "test_rival" and critic["rival_candidate"] is not None:
            critic = None
        if critic and critic["requested_action"] == "retrieve_evidence" and not critic["evidence_query"].strip():
            critic = None
        if critic:
            append_event(run_id, "critic_decision", {
                "status": "complete", "decision": critic,
                "challenged_hypothesis": hypothesis,
            }, self.path)
        followup = None
        if (critic and critic.get("requested_action") == "test_rival"
                and critic.get("rival_candidate") is not None
                and len(executed) < self.limits.max_full_pairs):
            rival_id = next((candidate_id for candidate_id, handle in candidate_handles.items()
                             if handle == critic["rival_candidate"]), None)
            rival = next((item for item in all_candidates if item.id == rival_id), None)
            if rival is not None:
                cells = len(__import__("src.axiom.discovery_statistics", fromlist=["PROFILES"]).PROFILES[
                    rival.profile_id].lags)
                if lag_cells + cells <= self.limits.max_lag_cells:
                    followup = self._evaluate(run_id, rival, cache)
                    followup["followup_reason"] = "critic_requested_rival"
        return critic, followup

    @staticmethod
    def _metadata_comparator(records):
        if not records:
            return None
        return max(records, key=lambda row: (
            row["candidate"].qualification.get("common_period_count", 0),
            row["candidate"].id,
        ))["candidate"].id

    def _retrieve_evidence(self, run_id, selected, critic, hypothesis, candidate_handles):
        if (selected is None or critic is None or critic.get("requested_action")
                not in {"retrieve_evidence", "narrow", "unresolved"}):
            return []
        query = critic.get("evidence_query", "")
        if not query:
            return []
        if self.documents_factory is None:
            from src.axiom.semantic_documents import LocalOfficialDocuments
            documents = LocalOfficialDocuments()
        else:
            documents = self.documents_factory()
        result = documents.search(query, limit=4, max_chars=700)
        from src.axiom.semantic_documents import validate_document_match
        context = self._selected_context(selected, candidate_handles)
        product_terms = tuple(dict.fromkeys(
            re.sub(r"\s*\([^()]*\)\s*$", "", label).strip()
            for label in (context["left"]["label"], context["right"]["label"])
        ))
        area = context["left"]["area"]
        scope_terms = (str(area[-1]),) if area else ()
        cards = []
        for index, match in enumerate(result.get("matches", ())):
            match = {**match, "capture_integrity": validate_document_match(match)}
            applicability = evidence_applicability(
                match, required_terms=product_terms, required_scopes=scope_terms,
                role="mechanism_context",
            )
            card = {**match, "handle": f"D{index}", "applicability": applicability}
            cards.append(card)
        if cards:
            append_event(run_id, "evidence_search_completed", {
                "query": query, "status": result["status"],
                "requested_count": len(cards),
                "applicable_count": sum(card["applicability"]["status"] == "applicable" for card in cards),
                "context_only_count": sum(card["applicability"]["status"] == "context_only" for card in cards),
                "cards": [{key: card.get(key) for key in (
                    "handle", "source", "source_sha256", "extraction_sha256", "locator",
                    "capture_integrity", "applicability", "new_document_evidence")}
                    for card in cards],
                "passages_are_private_local_evidence": True,
            }, self.path)
        applicable = [card for card in cards if card["applicability"]["status"] == "applicable"]
        append_event(run_id, "evidence_delivery", {
            "delivered": bool(applicable),
            "evidence_handles": [card["handle"] for card in applicable],
            "applicable_count": len(applicable),
            "irrelevant_or_context_only_count": len(cards) - len(applicable),
            "outcome_verification_role": "not_authorized_for_numeric_results",
        }, self.path)
        return applicable

    def _refine(self, run_id, selected, hypothesis, critic, new_evidence,
                candidate_handles, provider):
        if selected is None or hypothesis is None or critic is None:
            return None
        outcomes = [item for item in new_evidence if isinstance(item, dict) and "candidate" in item]
        documents = [item for item in new_evidence if isinstance(item, dict) and "applicability" in item]
        applicable_docs = [item for item in documents if item["applicability"]["status"] == "applicable"]
        usable_rivals = [item for item in outcomes if item.get("summary", {}).get("verified")]
        if not applicable_docs and not usable_rivals:
            decision = {"disposition": "unresolved", "reason": "No new applicable evidence was delivered.",
                        "status": "not_assessed"}
            append_event(run_id, "analyst_reconsideration", decision, self.path)
            return decision
        context = self._selected_context(selected, candidate_handles)
        new_handles = tuple(item["handle"] for item in applicable_docs)
        rival_packets = [
            {"handle": f"R{index}", "kind": "independently_replayed_rival_result",
             "candidate_id": item["candidate"].id, "summary": item["summary"],
             "replay": item.get("replay", {}).get("status", "unavailable")}
            for index, item in enumerate(usable_rivals[:4])
        ]
        handles = {"candidates": tuple(candidate_handles.values()), "terms": context["term_handles"],
                   "evidence": tuple((*context["evidence_handles"], *new_handles)),
                   "bindings": ("B0", "B1"),
                   "receipts": tuple(item["handle"] for item in rival_packets)}
        new_packets = [{"handle": item["handle"], "source": item["source"],
                        "locator": item["locator"], "excerpt": item["excerpt"],
                        "applicability": item["applicability"]} for item in applicable_docs]
        new_packets.extend(rival_packets)
        packet = {
            "task": "Reconsider the exact challenged decision after receiving this new applicable evidence.",
            "original_hypothesis": hypothesis, "critic": critic,
            "new_evidence": new_packets,
            "native_identity_evidence": context["evidence"],
            "scope": self._preview_scope(run_id),
            "maintain_is_allowed": True,
            "no_new_passage_or_rival_is_not_evidence": True,
        }
        decision = self._call_action(run_id, provider, "refinement", packet, handles)
        if decision:
            try:
                validate_source_assertions(decision, [*context.get("evidence", ()), *applicable_docs])
            except ValueError:
                decision = None
        if decision:
            new_citation_handles = {item["handle"] for item in applicable_docs}
            new_receipt_handles = {item["handle"] for item in rival_packets}
            cited_new = (set(decision["evidence_handles"]) & new_citation_handles
                         or set(decision["receipt_handles"]) & new_receipt_handles)
            if not cited_new:
                decision = None
            if decision and decision["disposition"] == "maintain" and not decision["new_evidence_effect"].strip():
                decision = None
        if decision:
            predecessor = self._hypothesis_ids.get(run_id)
            prior_version = 1 if predecessor else 0
            hypothesis_id = "hypothesis:" + digest((
                run_id, selected.id, prior_version + 1, decision,
            ))
            refined_record = {
                "id": hypothesis_id, "parent_hypothesis": predecessor,
                "candidate_id": selected.id,
                "disposition": decision["disposition"],
                "statement": decision["statement"],
                "mechanism_hypothesis": decision["mechanism_hypothesis"],
                "evidence_handles": decision["evidence_handles"],
                "receipt_handles": decision["receipt_handles"],
                "new_evidence_effect": decision["new_evidence_effect"],
                "reason": decision["reason"],
            }
            save_investigation_hypothesis(
                refined_record, run_id=run_id, projection_id=selected.projection_id,
                version=prior_version + 1, predecessor=predecessor,
                status=decision["disposition"], path=self.path,
            )
            self._hypothesis_ids[run_id] = hypothesis_id
        append_event(run_id, "analyst_reconsideration", {
            "status": "recorded" if decision else "rejected",
            "decision": decision, "parent_hypothesis": hypothesis,
            "new_document_evidence": [item["handle"] for item in applicable_docs],
            "new_rival_receipts": [item["candidate"].id for item in usable_rivals],
            "hypothesis_versions_preserved": True,
        }, self.path)
        return decision

    def _final_critic(self, run_id, refinement, provider, candidate_handles,
                      documents, hypothesis):
        if (refinement is None or refinement.get("status") == "not_assessed"
                or not provider or self._calls >= self.limits.max_model_calls):
            return None
        receipts = tuple(refinement.get("receipt_handles", ()))
        handles = {"candidates": tuple(candidate_handles.values()), "terms": (),
                   "evidence": tuple(item["handle"] for item in documents), "bindings": (),
                   "receipts": receipts}
        packet = {"task": "Check the recorded analyst disposition against exact scope, evidence and authority.",
                  "initial_hypothesis": hypothesis, "refinement": refinement,
                  "evidence_applicability": [item["applicability"] for item in documents],
                  "new_receipts": receipts}
        decision = self._call_action(run_id, provider, "critic", packet, handles)
        if decision:
            try:
                validate_source_assertions(decision, documents)
            except ValueError:
                decision = None
        append_event(run_id, "final_critic", {"decision": decision}, self.path)
        return decision

    def _terminal_disposition(self, hypothesis, critic, refinement, docs, followup):
        if hypothesis is None:
            return "no_validated_model_hypothesis"
        if hypothesis.get("status") == "abstain":
            return "analyst_abstained"
        if hypothesis.get("status") == "blocked":
            return "hypothesis_blocked_on_required_evidence"
        if refinement and refinement.get("disposition") not in {"unresolved", "not_assessed"}:
            return refinement["disposition"]
        if followup:
            return "critic_requested_rival_test; semantic disposition unresolved"
        if docs:
            return "applicable_document_delivered; analyst disposition unresolved"
        return "hypothesis_unresolved_after_criticism"

    def _call_action(self, run_id, provider, action, packet, handles):
        if provider is None or self._model_failed or self._calls >= self.limits.max_model_calls:
            return None
        budget = OUTPUT_BUDGETS[action]
        schema = decision_schema(action, handles)
        prompt = build_decision_prompt(action, packet)
        if len(prompt) > PROMPT_CHARACTER_BUDGET:
            append_event(run_id, "agent_action_failed", {
                "action": action, "failure": "prompt_character_estimate_ceiling",
                "prompt_chars": len(prompt), "prompt_character_limit": PROMPT_CHARACTER_BUDGET,
            }, self.path)
            self._model_failed = True
            return None
        configured = provider.with_output_budget(budget) if hasattr(provider, "with_output_budget") else provider
        model = getattr(configured, "model", type(configured).__name__)
        prompt_digest = sha256(prompt.encode()).hexdigest()
        ordinal, reservation_status = reserve_runtime_call(
            self.runtime_ledger, run_id=run_id, action=action, model=model,
            output_tokens=budget, prompt_sha256=prompt_digest,
        )
        if ordinal is None:
            append_event(run_id, "agent_action_failed", {
                "action": action, "failure": reservation_status,
                "inference_attempted": False,
            }, self.path)
            self._model_failed = True
            return None
        self._calls += 1
        call_number = self._calls
        append_event(run_id, "agent_action_reserved", {
            "call": call_number, "global_ordinal": ordinal, "action": action,
            "output_budget": budget, "prompt_characters": len(prompt),
            "prompt_sha256": prompt_digest,
        }, self.path)
        try:
            call = configured.propose(prompt, schema)
            call_record = asdict(call) if hasattr(call, "__dataclass_fields__") else dict(vars(call))
            envelope = {"event": "response", "run_id": run_id, "call": call_number,
                        "ordinal": ordinal,
                        "action": action, "model": model, "call": call_record,
                        "prompt_sha256": prompt_digest}
            self._append_runtime(envelope)
        except Exception as error:
            envelope = {"event": "provider_error", "run_id": run_id, "call": call_number,
                        "ordinal": ordinal,
                        "action": action, "model": model,
                        "error": f"{type(error).__name__}: {str(error)[:220]}"}
            self._append_runtime(envelope)
            append_event(run_id, "agent_action_failed", envelope, self.path)
            self._model_failed = True
            return None
        raw = call_record.get("response", "")
        input_tokens = call_record.get("input_tokens")
        output_tokens = call_record.get("output_tokens")
        returned_model = call_record.get("model_identity")
        requested_context = call_record.get("requested_context_tokens")
        requested_output = call_record.get("requested_output_tokens")
        telemetry_complete = (
            call_record.get("finish_reason") in {"stop", "end_turn", "completed"}
            and call_record.get("done") is True
            and type(input_tokens) is int and input_tokens > 0
            and type(output_tokens) is int and output_tokens > 0
            and requested_context == 8192 and requested_output == budget
            and isinstance(returned_model, str) and returned_model == model
        )
        if not telemetry_complete:
            append_event(run_id, "agent_action_failed", {
                "call": call_number, "action": action, "failure": "termination_or_token_telemetry_missing",
                "finish_reason": call_record.get("finish_reason"), "done": call_record.get("done"),
                "input_tokens": input_tokens, "output_tokens": output_tokens,
                "returned_model": returned_model, "expected_model": model,
            }, self.path)
            self._model_failed = True
            return None
        if input_tokens > 5500:
            append_event(run_id, "agent_action_failed", {
                "call": call_number, "action": action, "failure": "prompt_token_ceiling_exceeded",
                "input_tokens": input_tokens, "prompt_limit": 5500,
            }, self.path)
            self._model_failed = True
            return None
        if output_tokens > int(budget * .85):
            append_event(run_id, "agent_action_failed", {
                "call": call_number, "action": action, "failure": "output_headroom_below_15_percent",
                "output_tokens": output_tokens, "output_limit": budget,
                "required_headroom_tokens": budget - int(budget * .85),
            }, self.path)
            self._model_failed = True
            return None
        try:
            decision = parse_decision(raw, action, handles)
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            append_event(run_id, "agent_action_failed", {
                "call": call_number, "action": action,
                "failure": "response_validation", "detail": str(error)[:180],
                "output_tokens": call_record.get("output_tokens"),
            }, self.path)
            self._model_failed = True
            return None
        append_event(run_id, "agent_action_completed", {
            "call": call_number, "action": action, "model": model,
            "output_tokens": call_record.get("output_tokens"),
            "input_tokens": call_record.get("input_tokens"),
            "finish_reason": call_record.get("finish_reason"), "done": call_record.get("done"),
            "decision": decision,
        }, self.path)
        return decision

    def _append_runtime(self, value):
        append_runtime_record(self.runtime_ledger, value)

    def _run_request(self, run_id):
        from src.axiom.semantic_store import reader
        with reader(self.path) as db:
            row = db.execute("SELECT projection_id,mode FROM semantic_run WHERE id=?", (run_id,)).fetchone()
            events = db.execute("SELECT payload FROM run_event WHERE run_id=? AND kind='discovery_request' ORDER BY sequence LIMIT 1",
                                (run_id,)).fetchone()
            preview = db.execute("SELECT payload FROM run_event WHERE run_id=? AND kind='scope_preview' ORDER BY sequence DESC LIMIT 1",
                                 (run_id,)).fetchone()
        if not row or not events:
            raise QueryError("Unknown discovery preview run.")
        request = json.loads(events["payload"])
        scope = json.loads(preview["payload"]) if preview else {}
        return {"projection_id": row["projection_id"], "mode": "focused" if row["mode"] == "focused" else "retrospective",
                "question": request["question"], "frontier_query": request["frontier_query"],
                "descriptor_opportunities": scope.get("descriptor_pair_opportunities", 0),
                "frontier_terms": scope.get("frontier_terms", 0),
                "strata": scope.get("strata", ())}

    def _existing_execution_state(self, run_id):
        from src.axiom.semantic_store import reader
        with reader(self.path) as db:
            run = db.execute("SELECT status,summary FROM semantic_run WHERE id=?", (run_id,)).fetchone()
            events = db.execute(
                "SELECT kind,payload FROM run_event WHERE run_id=? ORDER BY sequence", (run_id,),
            ).fetchall()
        if not run:
            raise QueryError("Unknown discovery preview run.")
        latest = {}
        for row in events:
            latest[row["kind"]] = json.loads(row["payload"])
        terminal = latest.get("terminal_disposition")
        if terminal:
            return {
                "run_id": run_id, "status": terminal["status"],
                "stage": WorkflowStage.TERMINAL.value, "execution_reused": True,
                "execution_kind": terminal.get("execution_kind", "unknown_origin"),
                "final_disposition": terminal.get("disposition"),
                "coverage": terminal.get("coverage", {}),
                "results": terminal.get("analyses", ()),
                "initial_hypothesis": terminal.get("initial_hypothesis"),
                "critic": terminal.get("critic"),
                "refinement": terminal.get("refinement"),
                "model_calls": terminal.get("model_calls", 0),
                "semantic_publication": "human_review_required",
            }
        if run["status"] not in {"executing", "preview_ready", "needs_clarification"}:
            return {"run_id": run_id, "status": run["status"], "execution_reused": True,
                    "reason": run["summary"], "stage": next(reversed(latest), None)}
        return {
            "run_id": run_id, "status": "interrupted_or_in_progress",
            "execution_kind": "recorded_interrupted_execution",
            "stage": run["status"], "execution_reused": True,
            "reason": "This preview already reserved execution. Its append-only trace is retained; no action or inference was repeated.",
            "last_recorded_stage": next(reversed(latest), None),
            "workflow_failure": latest.get("workflow_failure"),
            "summary": run["summary"],
            "resumable": False,
        }

    def _preview_scope(self, run_id):
        from src.axiom.semantic_store import reader
        with reader(self.path) as db:
            row = db.execute("SELECT payload FROM run_event WHERE run_id=? AND kind='scope_preview' ORDER BY sequence DESC LIMIT 1",
                             (run_id,)).fetchone()
        return json.loads(row["payload"]).get("resolved_scope") if row else None


def _summary_for_record(record):
    return {**record["summary"], "candidate_id": record["candidate"].id,
            "ranking_key": record["summary"].get("ranking_key")}


def attach_verified_receipt(run_id, *, receipt_id, kind, summary, verified, provenance, path=STORE):
    """Attach a compact receipt from the existing factual/scoped-investigation routes."""
    if (not isinstance(receipt_id, str) or not receipt_id.strip() or len(receipt_id) > 180
            or kind not in {"factual_retrieval", "scoped_cpi_investigation", "cpi_decomposition"}
            or not isinstance(summary, str) or len(summary) > 500
            or not isinstance(provenance, dict)):
        raise QueryError("Existing-route receipt is malformed or over its bound.")
    from src.axiom.semantic_store import reader
    with reader(path) as db:
        rows = db.execute(
            "SELECT payload FROM run_event WHERE run_id=? AND kind='existing_route_receipt'",
            (run_id,),
        )
        for row in rows:
            existing = json.loads(row["payload"])
            if existing.get("receipt_id") == receipt_id and existing.get("kind") == kind:
                return existing
    status = "attached_verified" if verified is True else "attached_unverified_or_partial"
    payload = {"receipt_id": receipt_id, "kind": kind, "summary": summary,
               "verified": verified is True, "status": status,
               "provenance": provenance, "authority": "inherited_existing_route_contract"}
    append_event(run_id, "existing_route_receipt", payload, path)
    return payload
