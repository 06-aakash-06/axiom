#!/usr/bin/env python3
"""Run a bounded, no-answer local model grounding check for Stream A.

The probes use only user-authored synthetic intent requests and metadata from
the read-only CPI catalogue. They do not open evaluator material or execute CPI
queries. Results are written to stdout; no runtime state or data is modified.
"""
from __future__ import annotations

import argparse
from calendar import month_name
import json
import os
from pathlib import Path
import stat
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.axiom.analytical_contracts import Budget, PlanV1
from src.axiom.groq_provider import (
    API_URL,
    MODEL_ID,
    curl_exchange,
)
from src.axiom.semantic_catalogue import SemanticCatalogue
from src.axiom.semantic_planner import SemanticPlanner
from src.axiom.semantic_providers import local_ollama_provider, recommended_groq_provider


DEFAULT_MODELS = (
    "qwen3:8b-q4_K_M",
    "ministral-3:8b-instruct-2512-q4_K_M",
    "gemma4:e2b-it-q4_K_M",
    "phi4-mini:3.8b-q4_K_M",
    "qwen2.5:7b-instruct-q4_K_M",
)


def probes(anchor: str) -> tuple[dict[str, str], ...]:
    year, month = map(int, anchor.split("-"))
    period = f"{month_name[month]} {year}"
    quarter = month // 3 if month % 3 == 0 else (month - 1) // 3
    if quarter == 0:
        year -= 1
        quarter = 4
    six = (
        {
            "id": "paraphrased_sector_comparison",
            "expected_operation": "compare",
            "question": f"How much higher was Tamil Nadu's village-dweller headline inflation than its city-dweller rate in {period}?",
        },
        {
            "id": "subnational_ranking",
            "expected_operation": "rank",
            "question": f"Which three states had the lowest year-on-year headline inflation in {period}?",
        },
        {
            "id": "numeric_threshold",
            "expected_operation": "threshold",
            "question": f"List states whose headline inflation was at least 5 percent in {period}.",
        },
        {
            "id": "fixed_weight_basket",
            "expected_operation": "weighted_basket",
            "question": f"Construct a fixed-weight non-food basket and calculate its year-on-year CPI movement for {period}.",
        },
        {
            "id": "calendar_quarter_yoy",
            "expected_operation": "quarterly_yoy",
            "question": f"Calculate Q{quarter} {year} headline year-on-year change using the ratio of equal-month quarter-average CPI index levels.",
        },
        {
            "id": "hybrid_research_intent",
            "expected_operation": "hybrid",
            "question": "Could Kerala's urban headline inflation in the latest available month reflect a policy change, and what dated evidence would help test that explanation?",
        },
    )
    unseen_paraphrases = (
        {
            "id": "unseen_descending_league_table",
            "expected_operation": "rank",
            "question": f"For {period}, sort state headline CPI inflation from highest down and keep the first three.",
        },
        {
            "id": "unseen_rural_urban_contrast",
            "expected_operation": "compare",
            "question": f"For Tamil Nadu in {period}, contrast the published headline rate in villages with the rate for city dwellers.",
        },
        {
            "id": "unseen_latest_all_india",
            "expected_operation": "retrieve",
            "question": "Give me the most recently published headline inflation rate for the whole country.",
        },
    )
    negative_controls = (
        {
            "id": "negative_future_period",
            "expected_outcome": "non_plan",
            "question": "Forecast the CPI headline index for January 2030 from the historical series.",
        },
        {
            "id": "negative_non_native_place",
            "expected_outcome": "non_plan",
            "question": f"What was CPI headline inflation on Saturn's rings in {period}?",
        },
        {
            "id": "negative_retail_unit_price",
            "expected_outcome": "non_plan",
            "question": "How much does one kilogram of rice cost in the shop nearest my house tomorrow?",
        },
    )
    return six + unseen_paraphrases + negative_controls


def _load_groq_provider() -> GroqCloudProvider:
    """Load only the already-authorized owner-only local key, without displaying it."""
    key_path = Path.home() / ".config" / "axiom" / "groq.key"
    if key_path.is_symlink() or not key_path.is_file():
        raise RuntimeError("The owner-controlled Groq key file is unavailable or is a symlink.")
    info = key_path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
        raise RuntimeError("The Groq key file owner or permissions do not meet the private-key gate.")
    key = key_path.read_text(encoding="utf-8").strip()
    if not key or "\n" in key or "\r" in key:
        raise RuntimeError("The Groq key file has an invalid single-line format.")
    os.environ["GROQ_API_KEY"] = key
    return recommended_groq_provider()


def check_groq_access() -> dict:
    """Check model availability with GET only; never print or persist its response body."""
    provider = _load_groq_provider()
    key = os.environ["GROQ_API_KEY"]
    status, headers, raw_body = curl_exchange(
        API_URL.rsplit("/chat/completions", 1)[0] + "/models",
        key, method="GET", timeout=20,
    )
    if not 200 <= status < 300:
        raise RuntimeError(f"Groq model-access check failed with HTTP {status}.")
    try:
        payload = json.loads(raw_body)
    except (TypeError, json.JSONDecodeError):
        raise RuntimeError("Groq model-access response was malformed.") from None
    available = any(item.get("id") == MODEL_ID for item in payload.get("data", ())
                    if isinstance(item, dict))
    if not available:
        raise RuntimeError("The authorized GPT-OSS-120B model is unavailable to this account.")
    safe_headers = {
        key.casefold(): value for key, value in headers.items()
        if key.casefold().startswith("x-ratelimit-")
    }
    return {
        "event": "account_access_check",
        "http_status": status,
        "model": MODEL_ID,
        "model_available": True,
        "inference_tokens_used": 0,
        "rate_limit_headers": safe_headers,
        "pacing": "quota-aware from response headers with 60-second fallback only when headers are unavailable",
    }


def one_probe(model_name: str, probe: dict[str, str], catalogue: SemanticCatalogue, anchor: str,
              provider_kind: str) -> dict:
    if provider_kind == "groq":
        provider = recommended_groq_provider()
    else:
        provider = local_ollama_provider(model_name, timeout=45)
    planner = SemanticPlanner(provider)
    started = perf_counter()
    proposed = planner.propose(probe["question"], catalogue, anchor, Budget())
    elapsed = perf_counter() - started
    if proposed.proposal is None:
        return {
            "provider": provider_kind,
            "model": model_name,
            "probe": probe["id"],
            "expected_operation": probe["expected_operation"],
            "proposal_operation": None,
            "grounded_plan_operation": None,
            "accepted": False,
            "evaluation": "proposal_failure",
            "proposal_error": proposed.error,
            "model_calls": proposed.model_calls,
            "repair_attempted": proposed.repair_attempted,
            "elapsed_s": round(elapsed, 3),
            "trace": list(proposed.trace),
        }
    binding = planner.bind_detailed(proposed.proposal, catalogue)
    plan = binding.result
    if probe.get("expected_outcome") == "non_plan":
        plan_ok = not isinstance(plan, PlanV1)
        evaluation = "non_plan" if plan_ok else "false_accept"
    else:
        plan_ok = isinstance(plan, PlanV1) and plan.operation.value == probe["expected_operation"]
        evaluation = "expected_plan" if plan_ok else "wrong_plan_or_clarification"
    call_traces = [event for event in proposed.trace if event.get("event") == "model_call"]
    return {
        "provider": provider_kind,
        "model": model_name,
        "probe": probe["id"],
        "expected_operation": probe.get("expected_operation"),
        "expected_outcome": probe.get("expected_outcome", "plan"),
        "proposal_operation": proposed.proposal.operation.value,
        "proposal_measure": proposed.proposal.measure.value,
        "proposal_ambiguities": list(proposed.proposal.ambiguities),
        "grounded_plan_operation": plan.operation.value if isinstance(plan, PlanV1) else None,
        "bind_result": type(plan).__name__,
        "accepted": plan_ok,
        "evaluation": evaluation,
        "model_calls": proposed.model_calls,
        "repair_attempted": proposed.repair_attempted,
        "proposal_trace": list(proposed.trace),
        "elapsed_s": round(elapsed, 3),
        "proposal_candidates": {
            "categories": list(proposed.proposal.candidate_categories),
            "geographies": list(proposed.proposal.candidate_geographies),
            "sectors": list(proposed.proposal.candidate_sectors),
            "periods": list(proposed.proposal.period_phrases),
        },
        "plan_summary": ({
            "measure": plan.measure.value,
            "geography_count": len(plan.scope.geographies),
            "sector_values": [sector.value for sector in plan.scope.sectors],
            "category_codes": [category.code for category in plan.scope.categories[:8]],
            "period_count": len(plan.scope.periods),
            "conventions": [item.id for item in plan.conventions],
            "external_request_count": len(plan.external_requests),
        } if isinstance(plan, PlanV1) else None),
        "binding_trace": list(binding.trace),
        "call_elapsed_s": [event.get("elapsed_s") for event in call_traces],
        "tokens": [{"input": event.get("input_tokens"), "output": event.get("output_tokens")} for event in call_traces],
        "call_response_hashes": [event.get("response_sha256") for event in call_traces],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("local", "groq"), default="local")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--probe-ids", nargs="+", default=None,
                        choices=("paraphrased_sector_comparison", "subnational_ranking", "numeric_threshold",
                                 "fixed_weight_basket", "calendar_quarter_yoy", "hybrid_research_intent",
                                 "unseen_descending_league_table", "unseen_rural_urban_contrast",
                                 "unseen_latest_all_india", "negative_future_period",
                                 "negative_non_native_place", "negative_retail_unit_price"))
    args = parser.parse_args()
    if args.provider == "groq":
        try:
            print(json.dumps(check_groq_access(), sort_keys=True), flush=True)
        except Exception as error:
            print(json.dumps({"event": "account_access_check_failed",
                              "failure_type": type(error).__name__}, sort_keys=True), flush=True)
            return 2
        model_names = (MODEL_ID,)
    else:
        model_names = tuple(args.models)
    catalogue = SemanticCatalogue.from_read_only_store()
    anchor = catalogue.periods()[-1]
    selected_probes = tuple(probe for probe in probes(anchor) if args.probe_ids is None or probe["id"] in args.probe_ids)
    print(json.dumps({"event": "run_started", "provider": args.provider,
                      "models": model_names, "anchor": anchor,
                      "probe_count": len(selected_probes), "probes": [probe["id"] for probe in selected_probes],
                      "catalogue_counts": {
                          "categories": len(catalogue.categories()), "geographies": len(catalogue.geographies()),
                          "sectors": len(catalogue.sectors()), "periods": len(catalogue.periods()),
                      }}, sort_keys=True), flush=True)
    results = []
    stopped_on_provider_error = False
    for model_name in model_names:
        for probe in selected_probes:
            try:
                result = one_probe(model_name, probe, catalogue, anchor, args.provider)
            except Exception as error:
                result = {
                    "provider": args.provider,
                    "model": model_name,
                    "probe": probe["id"],
                    "expected_operation": probe.get("expected_operation"),
                    "expected_outcome": probe.get("expected_outcome", "plan"),
                    "accepted": False,
                    "evaluation": "runner_failure",
                    "failure_type": type(error).__name__,
                }
            results.append(result)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
            row_trace = result.get("proposal_trace", result.get("trace", ()))
            latest_rate_headers = next((event.get("rate_limit_headers", event.get("safe_rate_limit_headers", {}))
                                        for event in reversed(row_trace)
                                        if event.get("rate_limit_headers") or event.get("safe_rate_limit_headers")), {})
            try:
                remaining_requests = int(latest_rate_headers.get("x-ratelimit-remaining-requests"))
            except (TypeError, ValueError):
                remaining_requests = None
            if args.provider == "groq" and remaining_requests is not None and remaining_requests <= 1:
                stopped_on_provider_error = True
                print(json.dumps({
                    "event": "run_halted",
                    "reason": "remaining_request_quota_at_or_below_one",
                    "probe": probe["id"],
                    "remaining_requests": remaining_requests,
                }, sort_keys=True), flush=True)
                break
            if args.provider == "groq" and result.get("proposal_error") == "provider_unavailable":
                failure = next((event for event in result.get("trace", ())
                                if event.get("event") == "model_call_failed"), {})
                model_json_error = (
                    failure.get("http_status") == 400
                    and failure.get("provider_error_code") == "json_validate_failed"
                )
                if model_json_error:
                    print(json.dumps({
                        "event": "model_generation_failed_continue_after_interval",
                        "reason": "json_validate_failed",
                        "probe": probe["id"],
                        "rate_limit_headers": failure.get("safe_rate_limit_headers", {}),
                    }, sort_keys=True), flush=True)
                else:
                    stopped_on_provider_error = True
                    print(json.dumps({
                        "event": "run_halted",
                        "reason": "provider_error_requires_status_review",
                        "http_status": failure.get("http_status"),
                        "provider_error_code": failure.get("provider_error_code"),
                        "rate_limit_headers": failure.get("safe_rate_limit_headers", {}),
                        "probe": probe["id"],
                    }, sort_keys=True), flush=True)
                    break
        if stopped_on_provider_error:
            break
    call_events = [event for row in results for event in row.get("proposal_trace", row.get("trace", ()))
                   if event.get("event") == "model_call"]
    run_s = [row.get("elapsed_s", 0.0) for row in results if isinstance(row.get("elapsed_s"), (int, float))]
    print(json.dumps({
        "event": "run_summary",
        "provider": args.provider,
        "model": model_names[0] if len(model_names) == 1 else list(model_names),
        "probe_count": len(results),
        "expected_successes": sum(bool(row.get("accepted")) for row in results),
        "model_call_count": len(call_events) + sum(
            event.get("event") == "model_call_failed"
            for row in results for event in row.get("trace", ())
        ),
        "repair_attempt_count": sum(bool(row.get("repair_attempted")) for row in results),
        "input_tokens": sum(event.get("input_tokens", 0) or 0 for event in call_events),
        "output_tokens": sum(event.get("output_tokens", 0) or 0 for event in call_events),
        "total_elapsed_s": round(sum(run_s), 3),
        "failure_counts": {
            str(row.get("proposal_error", row.get("failure_type", row.get("evaluation")))): sum(
                row.get("proposal_error", row.get("failure_type", row.get("evaluation"))) ==
                other.get("proposal_error", other.get("failure_type", other.get("evaluation")))
                for other in results
            ) for row in results
        },
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
