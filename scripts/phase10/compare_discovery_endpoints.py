"""Freeze and compare the Phase 9G.3 and endpoint-balanced discovery policies.

Both phases run only against disposable copies of an isolated semantic store.
The freeze phase reads publisher metadata and coverage only. The execute phase
then applies identical attempt, evaluation and lag-cell budgets to each policy.
"""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from src.axiom.discovery_workflow import DiscoveryCoordinator, WorkflowLimits
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import latest_projection
from src.axiom.survey_selection import (
    DeterministicSurveyComparator, FollowupSelection, FollowupSelectionDecision,
    FollowupSelectionRequest,
)


ROOT = Path(__file__).resolve().parents[2]
QUESTION = "Explore Kerala's economy and identify interesting relationships worth investigating."
SCOPE = "Kerala"
BASE_DATABASE = ROOT / ".axiom" / "phase10" / "semantic.sqlite"
FREEZE_PATH = ROOT / "artifacts" / "phase10" / "discovery_endpoint_evaluation_freeze.json"
RESULT_PATH = ROOT / "artifacts" / "phase10" / "discovery_endpoint_comparison.json"
SURVEY_EVIDENCE = ROOT / "artifacts" / "phase9g3" / "SURVEY_EVIDENCE.json"
BASELINE_ENUMERATION = "legacy_source_round_robin_v1"
TREATMENT_ENUMERATION = "endpoint_balanced_v1"
POLICY_CAPS = {
    "descriptor_attempts": 24,
    "initial_screens": 8,
    "evaluated_pairs": 12,
    "lag_cells": 36,
    "model_calls": 0,
}


def digest_file(path):
    value = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def canonical_digest(value):
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    return sha256(payload).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def public_endpoint(endpoint):
    binding = endpoint["binding"]
    return {
        "dataset": endpoint["dataset"],
        "label": endpoint["label"],
        "series_id": binding["series_id"],
        "area": endpoint["area"],
        "measure": endpoint["measure"],
        "unit": endpoint["unit"],
        "frequency": endpoint["frequency"],
        "base_year": endpoint["base_year"],
        "population": endpoint["population"],
        "native_edition": endpoint["native_edition"],
    }


def normalized_menu(preview):
    rows = []
    for ordinal, candidate in enumerate(preview["candidates"], 1):
        rows.append({
            "ordinal": ordinal,
            "status": candidate["status"],
            "profile_id": candidate["profile_id"],
            "common_period_count": candidate["common_period_count"],
            "common_start": candidate["common_start"],
            "common_end": candidate["common_end"],
            "left": public_endpoint(candidate["left"]),
            "right": public_endpoint(candidate["right"]),
        })
    return rows


def copy_database(source, destination):
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Isolated source database not found: {source}")
    shutil.copy2(source, destination)


def make_comparator(legacy):
    if not legacy:
        return DeterministicSurveyComparator()

    class Phase9G3Comparator:
        """Exact pre-endpoint-load selection ordering retained as a comparator."""

        strategy = "deterministic_comparator"

        def select(self, request: FollowupSelectionRequest):
            if (request.selection_limit < 0 or request.lag_cells_remaining < 0
                    or request.phase not in {
                        "initial", "after_initial_screen", "suggested_followup",
                    }):
                raise ValueError("Invalid bounded survey selection request.")
            candidates = {
                row.candidate_id: row for row in request.candidates
                if row.eligible and row.lag_cell_cost <= request.lag_cells_remaining
            }
            selected = []
            represented = tuple(request.previously_selected)
            remaining = request.lag_cells_remaining

            def dimensions(item):
                return {
                    "source": item.source_pair,
                    "geography": item.geography_pair,
                    "product": item.product_family,
                    "profile": (item.profile_id,),
                }

            while candidates and len(selected) < request.selection_limit:
                chosen, chosen_key, chosen_novel = None, None, ()
                for item in candidates.values():
                    current = dimensions(item)
                    novel = tuple(
                        name for name, value in current.items()
                        if value and not any(dimensions(previous)[name] == value
                                             for previous in represented)
                    )
                    prior_classes = {row.classification for row in represented
                                     if row.classification}
                    prior_stability = {row.stability for row in represented
                                       if row.stability}
                    outcome_novelty = int(bool(
                        item.classification and item.classification not in prior_classes
                    ))
                    outcome_novelty += int(bool(
                        item.stability and item.stability not in prior_stability
                    ))
                    key = (
                        len(novel), outcome_novelty,
                        item.common_period_count,
                        int(item.replay_verified is True),
                        -item.lag_cell_cost,
                        item.stable_native_key or (item.candidate_id,),
                    )
                    if chosen_key is None or key > chosen_key:
                        chosen, chosen_key, chosen_novel = item, key, novel
                if chosen is None:
                    break
                if request.phase == "initial":
                    basis = "pre-outcome coverage support and source/product/geography/profile diversity"
                elif request.phase == "after_initial_screen":
                    basis = "new source/product/geography/profile strata and underrepresented signed or stability outcomes"
                else:
                    basis = "unvisited source/product/geography/profile coverage and compatible analysis support"
                rationale = basis
                if chosen_novel:
                    rationale += "; adds " + ", ".join(chosen_novel) + " stratum"
                rationale += "; coefficient magnitude is not a selection input"
                selected.append(FollowupSelection(chosen.candidate_id, rationale))
                represented += (chosen,)
                del candidates[chosen.candidate_id]
                remaining -= chosen.lag_cell_cost
                candidates = {
                    row.candidate_id: row for row in request.candidates
                    if row.eligible
                    and row.candidate_id not in {item.candidate_id for item in represented}
                    and row.lag_cell_cost <= remaining
                }
            return FollowupSelectionDecision(self.strategy, tuple(selected))

    return Phase9G3Comparator()


def prepare_variant(database_path, *, enumeration_policy, legacy_selector, projection_id):
    catalogue = EconomicCatalogue()
    coordinator = DiscoveryCoordinator(
        path=database_path, catalogue=catalogue,
        limits=WorkflowLimits(max_model_calls=0),
        survey_selection_hook=make_comparator(legacy_selector),
        catalogue_enumeration_policy=enumeration_policy,
    )
    preview = coordinator.preview(QUESTION, scope=SCOPE, projection_id=projection_id)
    if (preview.get("status") != "preview"
            or preview.get("coverage", {}).get("attempted_pairs") != POLICY_CAPS["descriptor_attempts"]):
        raise RuntimeError("The frozen catalogue frame did not produce its declared 24-pair menu.")
    return coordinator, catalogue, preview


def menu_record(preview):
    rows = normalized_menu(preview)
    return {
        "enumeration_policy": preview["enumeration_policy"],
        "candidate_count": len(rows),
        "opportunity_count": preview["coverage"]["descriptor_pair_opportunities"],
        "eligible_attempts": preview["coverage"]["eligible_pairs"],
        "blocked_attempts": preview["coverage"]["blocked_pairs"],
        "incompatible_combinations": preview["coverage"]["prescreen_exclusions"],
        "menu_sha256": canonical_digest(rows),
        "menu": rows,
    }


def input_fingerprints():
    return {
        relative: digest_file(ROOT / relative)
        for relative in (
            "src/axiom/semantic_discovery.py",
            "src/axiom/discovery_workflow.py",
            "src/axiom/survey_selection.py",
            "scripts/phase10/compare_discovery_endpoints.py",
        )
    }


def freeze(database=BASE_DATABASE):
    source_before = digest_file(database)
    projection = latest_projection(database)
    if not projection:
        raise RuntimeError("No pinned projection is available in the isolated store.")
    variants = {}
    with tempfile.TemporaryDirectory(prefix="axiom-phase10-freeze-") as temporary:
        for name, enumeration, selector in (
            ("legacy", BASELINE_ENUMERATION, True),
            ("endpoint_balanced", TREATMENT_ENUMERATION, False),
        ):
            isolated = Path(temporary) / f"{name}.sqlite"
            copy_database(database, isolated)
            _coordinator, _catalogue, preview = prepare_variant(
                isolated, enumeration_policy=enumeration,
                legacy_selector=selector, projection_id=projection["id"],
            )
            variants[name] = menu_record(preview)
    if digest_file(database) != source_before:
        raise RuntimeError("The isolated source database changed during metadata freeze.")
    prior = json.loads(SURVEY_EVIDENCE.read_text(encoding="utf-8"))
    freeze_record = {
        "schema_version": 1,
        "status": "frozen_before_new_outcome_evaluation",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "question": QUESTION,
        "scope": ["state_or_ut", "India", "Kerala"],
        "projection_id": projection["id"],
        "prior_graph_version_id": prior["pinned_graph"]["graph_version_id"],
        "historical_frame_evidence_sha256": digest_file(SURVEY_EVIDENCE),
        "catalogue_frame": {
            "sampling_method": "projection_seeded_round_robin_v1",
            "sampled_term_count": prior["catalogue_survey"]["candidate_frame_term_count"],
            "source_counts": prior["catalogue_survey"]["candidate_frame_counts_by_source"],
            "profile_qualified_opportunity_count": 112,
            "same_capture_and_profile_constraints": True,
            "numeric_observations_read_during_freeze": False,
        },
        "caps": POLICY_CAPS,
        "predeclared_metrics": [
            "attempted and unattempted opportunities",
            "eligible and incompatible combinations",
            "unique exact native endpoints and maximum endpoint exposure during enumeration",
            "evaluated pairs, unique endpoints and maximum endpoint pair exposure",
            "source-pair families and cross-source coverage",
            "positive, negative, weak, unstable and sensitivity-reversal dispositions",
            "independent source replay success",
        ],
        "predeclared_worthwhile_improvement_gate": {
            "maximum_selected_endpoint_exposure_reduced_by_at_least": 1,
            "unique_selected_endpoints_increase_by_at_least": 2,
            "source_pair_families_not_reduced": True,
            "all_displayed_results_replay_verified": True,
            "coefficient_magnitude_is_not_an_objective": True,
        },
        "variants": variants,
        "implementation_sha256": input_fingerprints(),
        "source_database_sha256_before_and_after": source_before,
        "inference_calls": 0,
    }
    freeze_record["freeze_sha256"] = canonical_digest(freeze_record)
    write_json(FREEZE_PATH, freeze_record)
    print(json.dumps({
        "status": freeze_record["status"],
        "freeze_path": str(FREEZE_PATH.relative_to(ROOT)),
        "freeze_sha256": freeze_record["freeze_sha256"],
        "opportunities": 112,
        "attempt_menus": {name: row["menu_sha256"] for name, row in variants.items()},
        "model_calls": 0,
    }, indent=2))


def summarize_execution(result, *, graph_version_unchanged):
    coverage = result["coverage"]
    result_rows = result["results"]
    source_pairs = Counter()
    for row in result_rows:
        native = row.get("native_bindings", {})
        datasets = tuple(sorted((native.get("left", {}).get("dataset", ""),
                                 native.get("right", {}).get("dataset", ""))))
        source_pairs[" × ".join(datasets)] += 1
    classifications = Counter(row.get("classification", "unknown") for row in result_rows)
    stabilities = Counter(row.get("stability", "unknown") for row in result_rows)
    return {
        "status": result["status"],
        "attempted_pairs": coverage["descriptor_pair_attempts"],
        "eligible_attempts": coverage["eligible_descriptor_pairs"],
        "blocked_attempts": coverage["blocked_descriptor_pairs"],
        "unattempted_opportunities": coverage["unvisited_enumerated_pair_opportunities"],
        "incompatible_combinations": coverage["prescreen_exclusions"],
        "evaluated_pairs": coverage["full_pair_evaluations"],
        "lag_cells_used": coverage["lag_cells_used"],
        "unique_attempted_endpoints": coverage["enumeration_endpoint_exposure"]["unique_native_endpoints"],
        "max_attempts_per_endpoint": coverage["enumeration_endpoint_exposure"]["maximum_attempt_exposure"],
        "unique_evaluated_endpoints": coverage["selection_endpoint_exposure"]["unique_native_endpoints"],
        "max_evaluated_pairs_per_endpoint": coverage["selection_endpoint_exposure"]["maximum_pair_exposure"],
        "evaluated_source_pair_families": dict(sorted(source_pairs.items())),
        "cross_source_evaluations": sum(count for family, count in source_pairs.items()
                                         if len(family.split(" × ")) == 2
                                         and family.split(" × ")[0] != family.split(" × ")[1]),
        "classification_counts": dict(sorted(classifications.items())),
        "stability_counts": dict(sorted(stabilities.items())),
        "replay_verified": sum(
            row.get("replay_receipt", {}).get("fully_verified") is True for row in result_rows
        ),
        "displayed_results": len(result_rows),
        "semantic_graph_version_unchanged": graph_version_unchanged,
    }


def execute(database=BASE_DATABASE):
    if not FREEZE_PATH.is_file():
        raise RuntimeError("Create and inspect the metadata-only freeze before evaluating outcomes.")
    frozen = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
    claimed = frozen.pop("freeze_sha256", None)
    if claimed != canonical_digest(frozen):
        raise RuntimeError("The predeclared freeze digest does not match its contents.")
    frozen["freeze_sha256"] = claimed
    if input_fingerprints() != frozen["implementation_sha256"]:
        raise RuntimeError("Implementation changed after the candidate frame was frozen.")
    source_before = digest_file(database)
    if source_before != frozen["source_database_sha256_before_and_after"]:
        raise RuntimeError("The isolated source database changed after the metadata freeze.")
    projection = latest_projection(database)
    if not projection or projection["id"] != frozen["projection_id"]:
        raise RuntimeError("The pinned projection changed after the metadata freeze.")
    comparison = {}
    with tempfile.TemporaryDirectory(prefix="axiom-phase10-compare-") as temporary:
        for name, enumeration, selector in (
            ("legacy", BASELINE_ENUMERATION, True),
            ("endpoint_balanced", TREATMENT_ENUMERATION, False),
        ):
            isolated = Path(temporary) / f"{name}.sqlite"
            copy_database(database, isolated)
            coordinator, _catalogue, preview = prepare_variant(
                isolated, enumeration_policy=enumeration,
                legacy_selector=selector, projection_id=projection["id"],
            )
            actual_menu = menu_record(preview)
            if actual_menu["menu_sha256"] != frozen["variants"][name]["menu_sha256"]:
                raise RuntimeError(f"The {name} candidate menu changed after freeze; no outcomes run.")
            graph_before = NativeSemanticGraph(
                preview["projection_id"], catalogue=_catalogue, path=isolated,
            ).graph_version()
            result = coordinator.execute(preview["run_id"], scope=SCOPE)
            graph_after = NativeSemanticGraph(
                preview["projection_id"], catalogue=_catalogue, path=isolated,
            ).graph_version()
            comparison[name] = {
                "frozen_menu_sha256": actual_menu["menu_sha256"],
                "metrics": summarize_execution(
                    result, graph_version_unchanged=graph_before == graph_after,
                ),
            }
    if digest_file(database) != source_before:
        raise RuntimeError("The isolated source database changed during paired execution.")
    old = comparison["legacy"]["metrics"]
    new = comparison["endpoint_balanced"]["metrics"]
    gate = frozen["predeclared_worthwhile_improvement_gate"]
    gate_passed = (
        old["max_evaluated_pairs_per_endpoint"] - new["max_evaluated_pairs_per_endpoint"]
        >= gate["maximum_selected_endpoint_exposure_reduced_by_at_least"]
        and new["unique_evaluated_endpoints"] - old["unique_evaluated_endpoints"]
        >= gate["unique_selected_endpoints_increase_by_at_least"]
        and len(new["evaluated_source_pair_families"]) >= len(old["evaluated_source_pair_families"])
        and new["replay_verified"] == new["displayed_results"]
        and old["replay_verified"] == old["displayed_results"]
    )
    output = {
        "schema_version": 1,
        "status": "completed_matched_offline_comparison",
        "freeze_sha256": claimed,
        "projection_id": projection["id"],
        "question": QUESTION,
        "scope": ["state_or_ut", "India", "Kerala"],
        "caps": POLICY_CAPS,
        "same_sampled_frame_and_opportunity_universe": True,
        "variant_menus_may_differ_after_policy_limited_enumeration": True,
        "variants": comparison,
        "predeclared_improvement_gate": {
            "passed": gate_passed,
            "criteria": gate,
        },
        "interpretation": (
            "Retrospective descriptive selector comparison on one predeclared captured frame. "
            "This is not an unseen-frame generalization result, model-agency evaluation, "
            "semantic relationship test, causal test, or catalogue-wide coverage estimate."
        ),
        "source_database_sha256_before_and_after": source_before,
        "inference_calls": 0,
    }
    write_json(RESULT_PATH, output)
    print(json.dumps({
        "status": output["status"],
        "result_path": str(RESULT_PATH.relative_to(ROOT)),
        "improvement_gate_passed": gate_passed,
        "legacy": old,
        "endpoint_balanced": new,
        "model_calls": 0,
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "execute"))
    parser.add_argument("--database", type=Path, default=BASE_DATABASE)
    args = parser.parse_args()
    if args.phase == "freeze":
        freeze(args.database)
    else:
        execute(args.database)


if __name__ == "__main__":
    main()
