"""Replay the frozen national petrol mechanism study in a fresh local store."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from uuid import uuid4

from src.axiom.data import QueryError
from src.axiom.datasets import Request
from src.axiom.discovery_diagnostics import freeze_mad_plan
from src.axiom.discovery_statistics import PROFILES, qualify_pair
from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter
from src.axiom.economic_mechanisms import (
    EdgeAuthority, MechanismEdge, abnormal_evidence, association_evidence,
    investigate_paths, refuse_event_attribution,
)
from src.axiom.economic_model import Geography
from src.axiom.investigation_agent import encode, run_verified_decomposition
from src.axiom.investigation_contracts import InvestigationRequest, Objective, Purpose
from src.axiom.semantic_contracts import digest
from src.axiom.semantic_projection import bind_series, project, resolve_stored_binding, SOURCE_NAMESPACES
from src.axiom.semantic_contracts import SourceTerm
from src.axiom.semantic_store import (
    append_event, create_graph_version, finish_run, graph_version, list_claims, save_run,
)
from src.discovery.fixtures import ROOT, digest as file_digest

STUDY = ROOT / "artifacts/economic-mechanisms"


def resolve_endpoint(spec, captures, catalogue, projection_id, store):
    fields = dict(spec)
    area = tuple(fields.pop("area"))
    geography = Geography("national" if len(area) == 1 else "state_or_ut", area)
    capture = captures[spec["dataset"]]
    series = catalogue.resolve(
        SeriesFilter(**fields, area=geography, measure="index", frequency="monthly"),
        capture=capture,
    )
    binding = bind_series(series, capture)
    term_id = SourceTerm.create(
        series.dataset, SOURCE_NAMESPACES[series.dataset], series.code, series.label,
    ).id
    resolve_stored_binding(projection_id, term_id, binding, catalogue, path=store)
    return series, binding


def study(store, protocol, pathway, catalogue):
    pins = protocol["captures"]
    if catalogue.cpi_capture != pins["cpi"] or file_digest(catalogue.path) != pins["economic_sqlite_sha256"]:
        raise QueryError("The captured databases differ from the frozen study.")
    projection, _ = project(catalogue, path=store)
    graph_id = create_graph_version(projection.id, path=store)
    run_id = f"economic-mechanism:{uuid4().hex}"
    save_run(run_id, projection.id, "economic_mechanism", {"provider": None},
             {"local_inference_submissions": 0}, store)
    try:
        receipt = execute_study(protocol, pathway, catalogue, projection.id, run_id, store)
        after = graph_version(path=store)
        if after["id"] != graph_id or list_claims(projection.id, path=store):
            raise QueryError("An investigative receipt changed the authoritative graph.")
        receipt["governance"] = {
            "projection": projection.id, "graph_before": graph_id, "graph_after": after["id"],
            "authoritative_publications": 0, "review_status": pathway["review_status"],
            "review_packet_sha256": digest(pathway),
        }
        append_event(run_id, "mechanism_evaluation", receipt, store)
    except Exception as error:
        append_event(run_id, "mechanism_failure", {"message": str(error)}, store)
        finish_run(run_id, "failed", str(error), store)
        raise
    finish_run(run_id, receipt["status"], "Completed model-free replay and comparator.", store)
    return receipt | {"run_id": run_id}


def verify_overlay(accounting, pathway, petrol, right):
    native_codes = [code for _, code in reversed(pathway["cpi_hierarchy"])]
    observed_path = [code for code, _ in petrol.category_path]
    if (native_codes[-1] != petrol.code or native_codes[-2] != accounting["code"]
            or [code for code in observed_path if code in native_codes] != native_codes
            or (accounting["geography"], accounting["population"]) != (petrol.geography, petrol.population)):
        raise QueryError("The pathway's arithmetic inclusion does not match the captured CPI hierarchy and scope.")

    edges = tuple(MechanismEdge(**{**edge, "authority": EdgeAuthority(edge["authority"]),
                                  "evidence": tuple(edge["evidence"]), "missing": tuple(edge["missing"])})
                  for edge in pathway["edges"])
    overlay = investigate_paths(edges, pathway["documents"], start=pathway["start"], end=pathway["end"])
    overlay["native_hierarchy_evidence"] = {
        "binding": asdict(right), "category_path": petrol.category_path,
    }
    return overlay


def execute_study(protocol, pathway, catalogue, projection_id, run_id, store):
    pins = protocol["captures"]
    pair = protocol["association"]
    profile = PROFILES[pair["profile"]]
    wholesale, left = resolve_endpoint(pair["left"], pins, catalogue, projection_id, store)
    petrol, right = resolve_endpoint(pair["right"], pins, catalogue, projection_id, store)
    kerala, negative = resolve_endpoint(pair["blocked_right"], pins, catalogue, projection_id, store)
    association = association_evidence(
        left, right, profile=profile, start=pair["start"], end=pair["end"],
        projection_id=projection_id, run_id=run_id, catalogue=catalogue, path=store,
    )
    *_, control = qualify_pair(left, negative, profile=profile, catalogue=catalogue)
    if control["eligible"] or "exact_all_india_scope_required" not in control["blockers"]:
        raise QueryError("The national-to-state negative control was not refused on scope.")
    refusal = refuse_event_attribution(
        "The WPI petrol association proves wholesale petrol caused October's Transport CPI inflation."
    )
    scope_check = {
        "assertion": "Use all-India wholesale petrol as Kerala retail Petrol CPI.",
        "status": "incompatible_comparison_refused", "qualification": control,
        "comparison_executed": False,
    }
    accounting = protocol["accounting"]
    overlay = verify_overlay(accounting, pathway, petrol, right)
    source, target = pathway["follow_up"]["gap_edge"]
    gap = next((edge for path in overlay["paths"] for edge in path
                if (edge["source"], edge["target"]) == (source, target)), None)
    if gap is None or not gap["missing"]:
        raise QueryError("The follow-up must resolve a gap on a traversed pathway.")
    request = InvestigationRequest(
        Request("cpi", accounting["code"], accounting["geography"], accounting["reference"],
                "percent_yoy", population=accounting["population"]),
        accounting["baseline"], Objective.MOVEMENT, Purpose.NATIVE,
    )
    decomposition = run_verified_decomposition(request)
    accounting_receipt = {
        "status": decomposition["status"], "termination": decomposition["termination"],
        "authority": "within_division_arithmetic",
        "scope": accounting,
    }
    if decomposition["status"] == "complete":
        accounting_receipt.update(
            replay=decomposition["completeness"], findings=decomposition["findings"]["mathematical"],
            sources=decomposition["sources"],
        )

    settings = protocol["abnormal"]
    _, history = resolve_endpoint(settings["series"], pins, catalogue, projection_id, store)
    mad_plan = freeze_mad_plan(
        history, catalogue=catalogue, baseline_start=settings["baseline_start"],
        baseline_end=settings["baseline_end"], scan_start=settings["scan_start"],
        scan_end=settings["scan_end"],
    )
    abnormal = abnormal_evidence(mad_plan, catalogue=catalogue)
    excluded_month = association.get("sensitivity", {}).get("excluded_month")
    comparator = {
        "policy": "deterministic_qualified_pair_and_sensitivity",
        "association_plan_id": association["plan_id"],
        "shared_checks": ["exact capture and scope", "coefficient and sensitivity replay",
                          "incompatible scope rejection", "causal abstention"],
        "follow_up": (f"Inspect the exact observations behind the influential {excluded_month} change."
                      if excluded_month else "Review source coverage before interpreting an association."),
    }
    complete = (association["status"] == abnormal["status"] == "computed"
                and accounting_receipt["status"] == "complete")
    return json.loads(json.dumps({
        "study": protocol["id"], "protocol_sha256": digest(protocol), "question": protocol["question"],
        "status": "complete" if complete else "partial",
        "series": {"left": asdict(wholesale), "right": asdict(petrol), "blocked_right": asdict(kerala)},
        "association": association, "mechanism_paths": overlay, "accounting": accounting_receipt,
        "alternatives": pathway["alternatives"], "abnormal_movement": abnormal,
        "controls": [scope_check, refusal], "comparator": comparator,
        "follow_up": {"requires": gap["missing"], "edge_id": gap["id"], "action": pathway["follow_up"]["action"]},
        "conclusion": "The matched series can describe wholesale and retail co-movement. "
                      "Transport CPI accounting can explain the role of the current level and comparison base. "
                      "The indirect freight pathway remains unmeasured, and the event effect is unidentified.",
        "inference": {"local_submissions": 0, "hosted_submissions": 0, "paid_spend_inr": 0},
    }, default=encode))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, required=True, help="new isolated SQLite graph and run ledger")
    args = parser.parse_args()
    try:
        protocol = json.loads((STUDY / "protocol.json").read_text())
        pathway = json.loads((STUDY / "fuel-pathway.json").read_text())
        args.store.parent.mkdir(parents=True, exist_ok=True)
        args.store.touch(mode=0o600, exist_ok=False)
        receipt = study(args.store, protocol, pathway, EconomicCatalogue())
    except (QueryError, OSError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False))
    return int(receipt["status"] != "complete")


if __name__ == "__main__":
    raise SystemExit(main())
