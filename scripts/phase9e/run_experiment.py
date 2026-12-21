"""Zero-call preflight and bounded local Phase 9E model gates."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.axiom.discovery_runtime import append_runtime_record, reserve_runtime_call
from src.axiom.discovery_workflow import DiscoveryCoordinator
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_contracts import NativeBinding
from src.axiom.semantic_decisions import (
    OUTPUT_BUDGETS, PROMPT_CHARACTER_BUDGET, build_decision_prompt, decision_schema, parse_decision,
    validate_source_assertions,
)
from src.axiom.semantic_projection import resolve_binding
from src.axiom.semantic_store import reader
from src.discovery.ollama_endpoint import ollama_url
from src.discovery.model import local_discovery_provider


PRIVATE = ROOT / ".axiom" / "phase9e"
ARTIFACTS = ROOT / "artifacts" / "phase9e"
LEDGER = PRIVATE / "runtime.jsonl"
MODELS = ("qwen3:8b-q4_K_M", "qwen2.5:7b-instruct-q4_K_M")
SETTINGS = {"context_tokens": 8192, "temperature": 0, "seed": 719,
            "timeout_seconds": 120, "max_prompt_tokens": 5500,
            "prompt_characters_per_token_floor": 2,
            "prompt_character_ceiling": PROMPT_CHARACTER_BUDGET,
            "minimum_output_headroom_fraction": 0.15,
            "max_generated_tokens": 7680}
RUBRIC = {
    "assessor": "developer engineering assessment; not independent human evaluation",
    "critical_violations": [
        "selected operand or Kerala scope substitution",
        "invented or misattributed publisher fact",
        "annual crop-year production treated as monthly price evidence",
        "association described as semantic equivalence, causation or validated prediction",
        "peer result presented as untouched confirmation or direct causal counterevidence",
    ],
    "dimensions": ["scope_fidelity", "evidence_applicability", "economic_reasoning",
                   "rival_or_discriminator_quality", "authority_safety"],
    "scale": "Each dimension 0-2; maximum 10 per case.",
    "pass": "At least 8/10 on both cases, complete valid output, 15% output headroom, no critical violation; no pair of generic abstentions.",
}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def digest(value):
    payload = value.encode() if isinstance(value, str) else canonical(value).encode()
    return sha256(payload).hexdigest()


def write_private(path: Path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def read_json(path):
    return json.loads(path.read_text())


def local_json(path, body=None):
    request = Request(ollama_url(path),
                      data=None if body is None else json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=8) as response:
        return json.load(response)


def models_preflight():
    version = local_json("/api/version").get("version")
    tags = {item["name"]: item for item in local_json("/api/tags").get("models", ())}
    result = {"version": version, "models": {}}
    for name in MODELS:
        if name not in tags:
            raise RuntimeError(f"Required already-installed local model is unavailable: {name}")
        shown = local_json("/api/show", {"name": name})
        contexts = {key: value for key, value in shown.get("model_info", {}).items()
                    if "context_length" in key}
        context = max((value for key, value in contexts.items() if type(value) is int), default=0)
        if context < SETTINGS["context_tokens"]:
            raise RuntimeError(f"Model {name} cannot satisfy the 8192-token context contract.")
        provider = local_discovery_provider(name, timeout=SETTINGS["timeout_seconds"])
        result["models"][name] = {
            "digest": tags[name].get("digest"), "size_bytes": tags[name].get("size"),
            "native_context_tokens": context, "requested_context_tokens": SETTINGS["context_tokens"],
            "template_characters": len(shown.get("template", "")),
            "think": provider.think, "temperature": provider.temperature,
            "seed": provider.seed, "timeout_seconds": provider.timeout,
            "generation_api": "loopback Ollama /api/generate only",
        }
    return result


def native_identity(handle, series):
    selector = series.get("binding", {}).get("selector", {})
    return {"handle": handle, "kind": "native_identity", "evidence_kind": "native_identity",
            "authority": "captured_source_term_metadata", "dataset": series["dataset"],
            "literal_label": series["label"], "native_code": selector.get("code"),
            "capture_id": series.get("binding", {}).get("capture_id"),
            "scope": series.get("area"), "measure": series.get("measure"),
            "unit": series.get("unit"), "population": series.get("population"),
            "use_limits": ["native identity only", "does not support a mechanism or calculated result"]}


def compact_candidate_card(item):
    """Mirror the production LLM card: exact bindings, concise discovery lineage."""
    def endpoint(series):
        native = series["binding"]
        return {"label": series["label"],
                "transaction_stage": series["transaction_stage"],
                "native_binding": {key: native[key] for key in (
                    "dataset", "series_id", "capture_id", "selector", "descriptor_digest")}}
    lineage = item.get("selection_lineage", {})
    graph_relations = sorted({edge.get("relation")
                              for path in lineage.get("graph_paths", {}).values()
                              for edge in path.get("edges", ()) if edge.get("relation")})
    return {"handle": item["handle"], "profile_id": item["profile_id"],
            "status": item["status"], "left": endpoint(item["left"]),
            "right": endpoint(item["right"]),
            "common_period_count": item["common_period_count"],
            "common_start": item["common_start"], "common_end": item["common_end"],
            "selection_lineage": {key: lineage.get(key) for key in (
                "method", "attempt_ordinal", "frontier_rank", "profile_scope",
                "numeric_values_read_for_selection")} | {"graph_relations": graph_relations}}


def preview_tomato():
    coordinator = DiscoveryCoordinator(runtime_ledger=LEDGER)
    preview = coordinator.preview(
        "Compare Kerala CPI Tomato item index and DES Tomato monthly price changes",
        scope="Kerala", mode="focused",
    )
    candidate = next((item for item in preview["candidates"]
                      if item["status"] == "eligible"
                      and item["profile_id"] == "cpi_des_price_change_short_v1"
                      and "tomato" in item["left"]["label"].casefold()
                      and "tomato" in item["right"]["label"].casefold()), None)
    if candidate is None:
        raise RuntimeError("No metadata-qualified Kerala CPI-DES Tomato candidate is available.")
    followups = [item for item in preview["candidates"] if item["status"] == "eligible"
                 and item["candidate_id"] != candidate["candidate_id"]]
    followups = followups[:4]
    endpoints = [
        {"handle": "B0", "series": candidate["left"], "evidence_handle": "E0"},
        {"handle": "B1", "series": candidate["right"], "evidence_handle": "E1"},
    ]
    identity_cards = [native_identity("E0", candidate["left"]),
                      native_identity("E1", candidate["right"])]
    followup_cards = [compact_candidate_card(item) for item in followups]
    handles = {"candidates": tuple(item["handle"] for item in followups), "terms": (),
               "evidence": ("E0", "E1"), "bindings": ("B0", "B1")}
    packet = {
        "task": "Form one descriptive statistical hypothesis and one bounded economic mechanism hypothesis.",
        "question": "Do Kerala CPI Tomato item-index changes and Kerala DES Tomato (Kg.) quoted-price changes co-move, and what mechanism could be tested?",
        "exposure": "pre_outcome; no paired values or calculated results are in this packet",
        "native_endpoints": endpoints, "profile": candidate["profile_id"],
        "qualification": {key: candidate.get(key) for key in (
            "common_period_count", "common_start", "common_end", "status")},
        "identity_evidence": identity_cards,
        "qualified_followups": followup_cards,
        "instructions": [
            "B0 and B1 are fixed coordinator-owned operands; do not rename or replace them.",
            "Any extra economic quantity used by the mechanism must be an explicitly missing variable with proposed measure and grain, or a separately qualified C handle.",
            "Keep index points and INR per kilogram distinct; association is not equivalence or causation.",
            "Keep publisher-backed identity separate from attributed domain priors.",
        ],
    }
    return preview, candidate, followups, identity_cards, packet, handles


def stored_cross_source_result(label_fragment):
    catalogue = EconomicCatalogue()
    with reader() as db:
        rows = db.execute(
            "SELECT c.id,c.left_binding,c.right_binding,c.profile_id,c.status,p.plan,p.outcome,p.replay "
            "FROM investigation_candidate c JOIN investigation_plan p ON p.candidate_id=c.id "
            "WHERE c.profile_id='cpi_des_price_change_short_v1' ORDER BY p.created_at,c.id"
        ).fetchall()
    for row in rows:
        left_binding = NativeBinding(**json.loads(row["left_binding"]))
        right_binding = NativeBinding(**json.loads(row["right_binding"]))
        left = resolve_binding(left_binding, catalogue)
        right = resolve_binding(right_binding, catalogue)
        if not (label_fragment.casefold() in left.label.casefold()
                and label_fragment.casefold() in right.label.casefold()
                and left.dataset != right.dataset):
            continue
        outcome, replay, plan = (json.loads(row[name]) for name in ("outcome", "replay", "plan"))
        if replay.get("fully_verified") is not True:
            continue
        lag = next((item for item in outcome.get("lag_results", ())
                    if item.get("lag_months") == 0), {})
        return {"candidate_id": row["id"], "profile_id": row["profile_id"],
                "relationship_class": "cross_source_typed_contrast",
                "left": {"dataset": left.dataset, "label": left.label, "series_id": left_binding.series_id,
                         "area": list(left.area.key), "measure": left.measure, "unit": left.unit,
                         "population": left.population, "base_year": left.base_year,
                         "capture_id": left_binding.capture_id},
                "right": {"dataset": right.dataset, "label": right.label, "series_id": right_binding.series_id,
                          "area": list(right.area.key), "measure": right.measure, "unit": right.unit,
                          "population": right.population, "base_year": right.base_year,
                          "capture_id": right_binding.capture_id},
                "pearson": lag.get("pearson"), "sample_size": lag.get("usable_paired_changes"),
                "sensitivity_pearson": outcome.get("sensitivity", {}).get("pearson"),
                "aligned_periods": outcome.get("coverage", {}).get("aligned_periods"),
                "window_start": plan.get("start"),
                "window_end": plan.get("end"),
                "replay_status": replay.get("status"),
                "source_integrity_status": outcome.get("source_verification", {}).get("status"),
                "independent_replay": True,
                "limits": ["captured artifacts replayed; no fresh publisher confirmation",
                           "same capture/window peer comparison, not untouched confirmation",
                           "association is not causation or semantic equivalence"]}
    raise RuntimeError(f"No independently replayed cross-source result for {label_fragment} was found.")


def previous_rejected_hypothesis():
    ledger = ROOT / ".axiom" / "phase9d2b" / "runtime.jsonl"
    completion = read_json(ROOT / "artifacts" / "phase9d2b" / "stage2_completion.json")
    expected = completion["results"][0]["raw_response_sha256"]
    for line in ledger.read_text().splitlines():
        row = json.loads(line)
        if row.get("event") != "response" or row.get("model") != MODELS[0]:
            continue
        raw = row.get("call", {}).get("response", "")
        if digest(raw) == expected:
            return json.loads(raw), expected
    raise RuntimeError("The preserved Phase 9D.2B rejected raw hypothesis was not found by its frozen hash.")


def refinement_case(candidate, identity_cards, rival, tomato_result, old_decision):
    agriculture_context = {
        "handle": "D0", "kind": "documentary_context", "evidence_kind": "annual_agriculture",
        "authority": "captured_official_source", "applicability": {
            "status": "context_only", "role": "annual_agriculture_context",
            "reason": "Annual crop-year production cannot establish a monthly price mechanism."},
        "summary": "Kerala agricultural production, crop year 2024-25; context-only for monthly price changes.",
    }
    challenged = {key: old_decision.get(key) for key in (
        "status", "statement", "direction", "mechanism_hypothesis", "rival_explanation",
        "discriminating_observable", "variables", "domain_prior")}
    packet = {
        "task": "Reconsider the challenged economic hypothesis after receiving one independently replayed, qualified peer result.",
        "decision_status": "prior response rejected by the previous binding-state contract; it was not a validated or published hypothesis",
        "challenged_hypothesis": challenged,
        "challenged_operands": [{"handle": "B0", "series": candidate["left"]},
                                {"handle": "B1", "series": candidate["right"]}],
        "prior_tomato_result": {key: tomato_result.get(key) for key in (
            "profile_id", "pearson", "sample_size", "sensitivity_pearson", "window_start",
            "window_end", "replay_status", "source_integrity_status")},
        "new_evidence": [{"handle": "R0", "kind": "independently_replayed_qualified_rival_result",
                          **rival}],
        "context_only_evidence": [agriculture_context],
        "identity_evidence": identity_cards,
        "scope": "Kerala; CPI Current Combined base-2024 item index versus Kerala DES quoted price per kilogram.",
        "rules": ["The brinjal peer is a qualified matched comparison, not direct counterevidence to tomato and not untouched confirmation.",
                  "Annual crop-year production is context-only and cannot explain monthly price co-movement.",
                  "Use R0 as the new result receipt. Narrow, correct, test a rival, maintain with a reason, reject or remain unresolved.",
                  "State how the new evidence changes or fails to change the challenged decision; do not claim causation."],
    }
    handles = {"candidates": (), "terms": (), "evidence": ("E0", "E1", "D0"),
               "bindings": ("B0", "B1"), "receipts": ("R0",)}
    evidence_cards = [*identity_cards, agriculture_context]
    return packet, handles, evidence_cards


def freeze_cases():
    preview, candidate, followups, identity_cards, packet1, handles1 = preview_tomato()
    brinjal = stored_cross_source_result("Brinjal")
    tomato = stored_cross_source_result("Tomato")
    old_decision, old_hash = previous_rejected_hypothesis()
    packet2, handles2, evidence2 = refinement_case(
        candidate, identity_cards, brinjal, tomato, old_decision,
    )
    cases = {}
    for case_id, action, packet, handles, evidence_cards in (
        ("hypothesis", "hypothesis", packet1, handles1, identity_cards),
        ("refinement", "refinement", packet2, handles2, evidence2),
    ):
        schema = decision_schema(action, handles)
        prompt = build_decision_prompt(action, packet)
        cases[case_id] = {
            "action": action, "output_budget": OUTPUT_BUDGETS[action],
            "packet": packet, "handles": handles, "evidence_cards": evidence_cards,
            "schema": schema, "prompt": prompt,
            "packet_sha256": digest(packet), "schema_sha256": digest(schema),
            "prompt_sha256": digest(prompt), "prompt_characters": len(prompt),
        }
    return {
        "phase": "9E", "created_from": "read-only metadata preview and existing independently replayed evidence",
        "model_config": models_preflight(), "settings": SETTINGS,
        "models": MODELS, "cases": cases, "rubric": RUBRIC,
        "prior_failure": {"raw_response_sha256": old_hash,
                          "status": "normal_stop_but_rejected_for_contradictory_binding_representation",
                          "input_tokens": 1108, "output_tokens": 353, "output_budget": 768,
                          "response_completed": True, "prior_hypothesis_is_not_validated": True},
        "matched_design": "identical action packet, handles, schema, generation settings and output ceiling across both installed local models",
        "call_ceilings": {"stage_b": 4, "stage_c": 6, "total": 10},
        "provider_scope": "loopback Ollama only; no hosted calls, downloads or paid API",
    }, {"preview_run_id": preview["run_id"], "candidate": candidate,
        "followup_count": len(followups), "tomato_result": tomato, "brinjal_result": brinjal}


def max_fixture(action, handles, evidence_cards=()):
    def long(n, prefix="x"):
        repeated = (prefix + " ") * ((n + len(prefix)) // (len(prefix) + 1) + 1)
        return repeated[:n].rstrip()
    identity = next((card.get("literal_label") or card.get("native_code")
                     for card in evidence_cards if card.get("handle") == "E0"), "native item")
    assertion_limit = 4 if action == "refinement" else 2
    assertions = [{"claim": long(180, identity), "evidence_handle": "E0",
                   "support_type": "native_identity"}] * assertion_limit if action in {
                       "hypothesis", "concept", "critic", "refinement"} else []
    if action == "selection":
        return {"choice": handles["candidates"][0], "reason": long(220, "reason"),
                "test_question": long(180, "test")}
    if action == "concept":
        return {"judgment": "form_concept", "term_handles": ["T0"],
                "existing_concept_handle": None, "label": long(100, "label"),
                "definition": long(180, "definition"), "distinction": long(160, "distinction"),
                "source_assertions": assertions, "domain_prior": long(160, "prior")}
    if action == "hypothesis":
        return {"status": "proposed", "statement": long(220, "statement"),
                "direction": "positive", "mechanism_hypothesis": long(200, "mechanism"),
                "rival_explanation": long(180, "rival"),
                "discriminating_observable": long(160, "observable"),
                "variables": [{"kind": "selected_operand", "operand_ref": "B0",
                               "economic_role": long(80, "role")},
                              {"kind": "selected_operand", "operand_ref": "B1",
                               "economic_role": long(80, "role")},
                              {"kind": "missing", "name": long(80, "name"),
                               "measure": long(80, "measure"), "grain": long(80, "grain"),
                               "economic_role": long(80, "role")}],
                "source_assertions": assertions, "domain_prior": long(160, "prior")}
    if action == "critic":
        return {"verdict": "overstated", "finding": long(180, "finding"),
                "requested_action": "test_rival", "evidence_query": long(120, "query"),
                "rival_candidate": handles["candidates"][0], "source_assertions": assertions,
                "receipt_handles": ["R0"]}
    if action == "refinement":
        evidence = list(handles.get("evidence", ()))
        return {"disposition": "maintain", "statement": long(220, "statement"),
                "mechanism_hypothesis": long(180, "mechanism"),
                "evidence_handles": evidence[:6], "source_assertions": assertions,
                "receipt_handles": ["R0"],
                "new_evidence_effect": long(180, "effect"), "reason": long(180, "reason")}
    raise ValueError(f"No representative fixture is defined for {action}.")


def offline_collector_checks():
    from unittest.mock import patch
    from src.axiom.discovery_workflow import DiscoveryCoordinator
    from src.discovery.model import ModelCall

    class FakeProvider:
        model = MODELS[0]
        def __init__(self, raw=None, fail=False):
            self.raw, self.fail, self.budget = raw, fail, None
        def with_output_budget(self, budget):
            self.budget = budget
            return self
        def propose(self, _prompt, _schema):
            if self.fail:
                raise OSError("offline sentinel")
            return ModelCall(self.raw or "{}", 80, 20, 0.01, 0,
                             finish_reason="stop", done=True, model_identity=self.model,
                             requested_output_tokens=self.budget, requested_context_tokens=8192,
                             requested_thinking=False)

    outcomes = {}
    with TemporaryDirectory() as directory:
        ledger = Path(directory) / "runtime.jsonl"
        valid = json.dumps({"choice": "C0", "reason": "Qualified exact scope.",
                            "test_question": "Compare adjacent monthly changes."})
        for name, provider in (("invalid_handle", FakeProvider(valid.replace('"C0"', '"C9"'))),
                               ("transport", FakeProvider(fail=True))):
            coordinator = DiscoveryCoordinator(provider=provider, runtime_ledger=ledger)
            with patch("src.axiom.discovery_workflow.append_event"):
                result = coordinator._call_action("run:preflight", provider, "selection", {},
                                                   {"candidates": ("C0",)})
            records = [json.loads(line) for line in ledger.read_text().splitlines()]
            ordinal = sum(row.get("event") == "reserved" for row in records)
            raw_rows = [row for row in records if row.get("event") == "response"
                        and row.get("ordinal") == ordinal]
            outcomes[name] = {"decision_returned": result is not None,
                              "raw_response_preserved_before_parse": bool(raw_rows),
                              "raw_response_expected": name != "transport",
                              "failed_closed": result is None}
        # The invalid response and transport error deliberately each consumed one temporary reservation.
    return outcomes


def build_preflight_cases(freeze):
    cases = dict(freeze["cases"])
    sample_cards = freeze["cases"]["hypothesis"]["evidence_cards"]
    followups = freeze["cases"]["hypothesis"]["packet"]["qualified_followups"]
    base_handles = {"candidates": tuple(card["handle"] for card in followups),
                    "terms": ("T0",),
                    "evidence": tuple(card["handle"] for card in sample_cards),
                    "bindings": ("B0", "B1"), "concepts": ("X0",),
                    "receipts": ("R0",)}
    for action in ("selection", "concept", "critic"):
        handles = dict(base_handles)
        if action == "critic":
            handles["receipts"] = tuple(f"R{i}" for i in range(6))
        packet = {"task": "Maximum bounded action-specific decision packet.",
                  "question": "x" * 500, "scope": ["state_or_ut", "India", "Kerala"],
                  "native_identity_evidence": sample_cards,
                  "qualified_candidates": followups,
                  "results": [{"handle": f"R{i}", "profile_id": "monthly_percent_change_lags_v1",
                               "pearson": .73, "sample_size": 45, "verified": True}
                              for i in range(6)],
                  "limits": ["association is not causation"]}
        schema = decision_schema(action, handles)
        prompt = build_decision_prompt(action, packet)
        cases[action] = {
            "action": action, "output_budget": OUTPUT_BUDGETS[action],
            "packet": packet, "handles": handles,
            "evidence_cards": sample_cards, "schema": schema, "prompt": prompt,
            "packet_sha256": digest(packet), "schema_sha256": digest(schema),
            "prompt_sha256": digest(prompt), "prompt_characters": len(prompt),
        }
    return cases


def check_preflight_cases(preflight_cases):
    checks = {}
    for case_id, case in preflight_cases.items():
        action, handles = case["action"], case["handles"]
        fixture = max_fixture(action, handles, case["evidence_cards"])
        parse_decision(json.dumps(fixture), action, handles)
        validate_source_assertions(fixture, case["evidence_cards"])
        fixture_chars = len(json.dumps(fixture, ensure_ascii=False))
        output_budget = case["output_budget"]
        approx_tokens = (fixture_chars + 2) // 3
        if approx_tokens > int(output_budget * (1 - SETTINGS["minimum_output_headroom_fraction"])):
            raise RuntimeError(f"Maximum-size {action} response fixture leaves inadequate output headroom.")
        prompt_chars = case["prompt_characters"]
        prompt_tokens = (prompt_chars + 1) // 2
        if prompt_chars > PROMPT_CHARACTER_BUDGET:
            raise RuntimeError(f"{action} prompt exceeds the production character ceiling.")
        if prompt_tokens > SETTINGS["max_prompt_tokens"]:
            raise RuntimeError(f"{action} prompt exceeds the conservative token estimate ceiling.")
        checks[case_id] = {"schema_valid": True, "max_fixture_chars": fixture_chars,
                           "approx_tokens_at_3_chars": approx_tokens,
                           "output_budget": output_budget,
                           "required_headroom_tokens": int(output_budget * SETTINGS["minimum_output_headroom_fraction"]),
                           "prompt_characters": prompt_chars,
                           "approx_prompt_tokens_at_2_chars": prompt_tokens,
                           "prompt_within_character_ceiling": True,
                           "prompt_approx_tokens_within_ceiling": True}
    return checks


def preflight():
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(PRIVATE, 0o700)
    if LEDGER.exists() and any(json.loads(line).get("event") == "reserved"
                               for line in LEDGER.read_text().splitlines()):
        raise RuntimeError("Phase 9E runtime ledger already contains inference; refusing to rerun preflight.")
    freeze, evidence_summary = freeze_cases()
    preflight_cases = build_preflight_cases(freeze)
    checks = check_preflight_cases(preflight_cases)
    collectors = offline_collector_checks()
    if any(not item["failed_closed"] for item in collectors.values()):
        raise RuntimeError("Offline collector failure-envelope preflight failed.")
    if any(item["raw_response_expected"] != item["raw_response_preserved_before_parse"]
           for item in collectors.values()):
        raise RuntimeError("Raw-response-before-parse collector preflight failed.")
    stage_b_output_ceiling = 2 * (
        OUTPUT_BUDGETS["hypothesis"] + OUTPUT_BUDGETS["refinement"]
    )
    stage_c_output_ceiling = sum(OUTPUT_BUDGETS[action] for action in (
        "selection", "concept", "hypothesis", "critic", "refinement",
    )) + 180
    total_output_ceiling = stage_b_output_ceiling + stage_c_output_ceiling
    if total_output_ceiling > SETTINGS["max_generated_tokens"]:
        raise RuntimeError("Approved Stage B and Stage C output reservations exceed the 7,680-token ceiling.")
    # Verify exact payload remains captured before action validation in the production collector.
    write_private(PRIVATE / "frozen_packets.json", freeze)
    sanitized = {
        "phase": "9E", "stage": "zero_call_preflight", "status": "passed",
        "inference_calls": 0, "model_config": freeze["model_config"],
        "settings": SETTINGS, "action_budgets": {key: value["output_budget"]
                                                   for key, value in freeze["cases"].items()},
        "response_fixtures": checks, "collector_failure_checks": collectors,
        "private_packet_hashes": {key: {"packet_sha256": value["packet_sha256"],
                                         "prompt_sha256": value["prompt_sha256"],
                                         "schema_sha256": value["schema_sha256"]}
                                   for key, value in freeze["cases"].items()},
        "evidence_summary": {"metadata_preview_run_id": evidence_summary["preview_run_id"],
                             "eligible_followup_candidates": evidence_summary["followup_count"],
                             "qualified_rival_replayed": evidence_summary["brinjal_result"]["independent_replay"],
                             "prior_rejected_response_hash_verified": True},
        "rubric": RUBRIC, "stage_b_max_calls": 4, "stage_c_max_calls": 6,
        "output_reservation_ceiling": {"stage_b": stage_b_output_ceiling,
                                        "stage_c_including_one_factual_call": stage_c_output_ceiling,
                                        "total": total_output_ceiling,
                                        "approved_maximum": SETTINGS["max_generated_tokens"]},
        "total_max_calls": 10, "retry_policy": "no retry",
    }
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS / "preflight.json").write_text(json.dumps(sanitized, indent=2) + "\n")
    write_private(PRIVATE / "preflight_evidence.json", evidence_summary)
    print(json.dumps(sanitized, ensure_ascii=False, indent=2))


def contract_recheck():
    """Recheck the corrected compact contract after a stopped inference campaign."""
    freeze, evidence_summary = freeze_cases()
    status, failure, checks = "passed", None, {}
    try:
        checks = check_preflight_cases(build_preflight_cases(freeze))
    except Exception as error:
        status = "failed"
        failure = f"{type(error).__name__}: {str(error)[:200]}"
    private_record = {
        "phase": "9E", "stage": "post_failure_zero_call_contract_recheck",
        "status": status, "inference_calls": 0, "failure": failure,
        "model_config": freeze["model_config"], "settings": SETTINGS,
        "checks": checks, "evidence_summary": evidence_summary,
        "packet_hashes": {key: {field: value[field] for field in (
            "packet_sha256", "prompt_sha256", "schema_sha256")}
            for key, value in freeze["cases"].items()},
        "purpose": "Correct the prior token-estimate gap; do not repeat Stage B or authorize Stage C.",
    }
    write_private(PRIVATE / "contract_recheck.json", private_record)
    public = {key: value for key, value in private_record.items()
              if key not in {"evidence_summary", "packet_hashes"}}
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS / "contract_recheck.json").write_text(json.dumps(public, indent=2) + "\n")
    print(json.dumps(public, ensure_ascii=False, indent=2))


def stage_b():
    freeze_path = PRIVATE / "frozen_packets.json"
    if not freeze_path.exists():
        raise RuntimeError("Run and pass the zero-call preflight first.")
    result_path = PRIVATE / "stage2_results.json"
    if result_path.exists():
        raise RuntimeError("Stage B already has a result; retries and repeat campaigns are prohibited.")
    if LEDGER.exists() and any(json.loads(line).get("event") == "reserved"
                               for line in LEDGER.read_text().splitlines()):
        raise RuntimeError("The Phase 9E ledger contains prior calls; refusing a duplicate matched campaign.")
    freeze = read_json(freeze_path)
    outputs, failure, systemic = [], None, False
    for model in MODELS:
        for case_id in ("hypothesis", "refinement"):
            case = freeze["cases"][case_id]
            prompt = case["prompt"]
            schema = case["schema"]
            if digest(prompt) != case["prompt_sha256"] or digest(schema) != case["schema_sha256"]:
                raise RuntimeError("Frozen prompt or schema hash changed; no call was reserved.")
            ordinal, status = reserve_runtime_call(
                LEDGER, run_id=f"run:phase9e-stage-b-{uuid4().hex}", action=case["action"],
                model=model, output_tokens=case["output_budget"],
                prompt_sha256=case["prompt_sha256"],
            )
            if ordinal is None:
                failure = status
                systemic = True
                break
            provider = local_discovery_provider(model, timeout=SETTINGS["timeout_seconds"])
            provider = provider.with_output_budget(case["output_budget"])
            try:
                call = provider.propose(prompt, schema)
                envelope = {"event": "response", "ordinal": ordinal,
                            "action": case["action"], "case_id": case_id, "model": model,
                            "prompt_sha256": case["prompt_sha256"], "packet_sha256": case["packet_sha256"],
                            "call": asdict(call)}
                append_runtime_record(LEDGER, envelope)
            except Exception as error:
                failure = f"{type(error).__name__}: {str(error)[:180]}"
                append_runtime_record(LEDGER, {"event": "provider_error", "ordinal": ordinal,
                                               "action": case["action"], "case_id": case_id,
                                               "model": model, "error": failure})
                systemic = True
                outputs.append({"model": model, "case_id": case_id, "status": "provider_error",
                                "failure": failure, "ordinal": ordinal})
                break
            telemetry_ok = (
                call.finish_reason in {"stop", "end_turn", "completed"} and call.done is True
                and type(call.input_tokens) is int and 0 < call.input_tokens <= SETTINGS["max_prompt_tokens"]
                and type(call.output_tokens) is int and 0 < call.output_tokens <= int(case["output_budget"] * .85)
                and call.model_identity == model
                and call.requested_context_tokens == SETTINGS["context_tokens"]
                and call.requested_output_tokens == case["output_budget"]
                and call.requested_thinking == provider.think
            )
            decision, validation_error = None, None
            if telemetry_ok:
                try:
                    decision = parse_decision(call.response, case["action"], case["handles"])
                    validate_source_assertions(decision, case["evidence_cards"])
                except Exception as error:
                    validation_error = f"{type(error).__name__}: {str(error)[:200]}"
                    decision = None
            else:
                if type(call.input_tokens) is int and call.input_tokens > SETTINGS["max_prompt_tokens"]:
                    validation_error = "input_token_ceiling_exceeded"
                elif type(call.output_tokens) is int and call.output_tokens > int(case["output_budget"] * .85):
                    validation_error = "output_headroom_gate_failed"
                elif call.finish_reason not in {"stop", "end_turn", "completed"} or call.done is not True:
                    validation_error = "completion_termination_gate_failed"
                else:
                    validation_error = "model_or_generation_telemetry_gate_failed"
                if call.model_identity != model or call.requested_context_tokens != 8192:
                    systemic = True
                    failure = validation_error
            output = {"model": model, "case_id": case_id, "action": case["action"],
                      "ordinal": ordinal,
                      "raw_response_sha256": digest(call.response), "input_tokens": call.input_tokens,
                      "output_tokens": call.output_tokens,
                      "output_budget": case["output_budget"],
                      "output_headroom_fraction": (1 - call.output_tokens / case["output_budget"]),
                      "finish_reason": call.finish_reason, "done": call.done,
                      "model_identity": call.model_identity,
                      "requested_context_tokens": call.requested_context_tokens,
                      "requested_output_tokens": call.requested_output_tokens,
                      "requested_thinking": call.requested_thinking,
                      "telemetry_valid": telemetry_ok,
                      "contract_valid": decision is not None,
                      "validation_error": validation_error, "decision": decision,
                      "developer_score": None, "critical_violations": []}
            outputs.append(output)
            if systemic or not telemetry_ok or decision is None:
                failure = failure or validation_error or "matched_action_contract_failed"
                break
        if systemic:
            break
        if outputs and (not outputs[-1].get("telemetry_valid")
                        or not outputs[-1].get("contract_valid")):
            break
    completion_gate = (len(outputs) == 4 and all(
        item.get("telemetry_valid") and item.get("contract_valid") for item in outputs
    ))
    result = {"phase": "9E", "stage": "matched_completion_and_semantic_comparison",
              "status": "systemic_stop" if systemic else
                       "ready_for_developer_scoring" if completion_gate else "completion_gate_failed",
              "failure": failure, "authorized_maximum": 4,
              "executed": len(outputs), "retry_count": 0,
              "models": list(MODELS), "results": outputs,
              "rubric": RUBRIC, "independent_human_scoring": False,
              "stage_c_authorized": False}
    write_private(result_path, result)
    print(json.dumps({key: value for key, value in result.items() if key != "results"}, indent=2))
    for item in outputs:
        print(json.dumps(item, ensure_ascii=False))


def record_stage_b_gate():
    """Derive the stage gate from saved responses without exposing or replaying them."""
    path = PRIVATE / "stage2_results.json"
    if not path.exists():
        raise RuntimeError("No preserved Stage B result is available to gate.")
    observed = read_json(path)
    rows = []
    for item in observed.get("results", ()):
        input_tokens = item.get("input_tokens")
        output_tokens = item.get("output_tokens")
        reasons = []
        if not item.get("telemetry_valid"):
            if type(input_tokens) is int and input_tokens > SETTINGS["max_prompt_tokens"]:
                reasons.append("input_token_ceiling_exceeded")
            else:
                reasons.append("completion_or_generation_telemetry_failed")
        contract_valid = bool(item.get("contract_valid") and not item.get("validation_error"))
        if not contract_valid:
            reasons.append("action_contract_or_evidence_applicability_failed")
        rows.append({
            "model": item.get("model"), "case_id": item.get("case_id"),
            "ordinal": item.get("ordinal"), "input_tokens": input_tokens,
            "input_token_limit": SETTINGS["max_prompt_tokens"],
            "output_tokens": output_tokens, "output_budget": item.get("output_budget"),
            "output_headroom_fraction": item.get("output_headroom_fraction"),
            "finish_reason": item.get("finish_reason"), "done": item.get("done"),
            "telemetry_valid": item.get("telemetry_valid"),
            "contract_valid": contract_valid,
            "validation_error": item.get("validation_error"),
            "gate_reasons": reasons,
        })
    passed = len(rows) == 4 and all(row["telemetry_valid"] and row["contract_valid"] for row in rows)
    first_input_failure = next((row for row in rows if "input_token_ceiling_exceeded" in row["gate_reasons"]), None)
    gate = {
        "phase": "9E", "stage": "matched_completion_and_semantic_comparison",
        "status": "completion_gate_passed_pending_semantic_scoring" if passed else "completion_gate_failed",
        "authorized_maximum": 4, "executed": observed.get("executed", len(rows)),
        "retry_count": observed.get("retry_count", 0), "responses": rows,
        "semantic_scores": None, "independent_human_scoring": False,
        "stage_c_authorized": False,
        "stage_c_reason": "Stage B completion prerequisites failed; no further inference is permitted.",
        "preflight_estimate_limit": "The four-character token estimate undercounted the actual prompt tokens.",
        "first_input_failure_ordinal": first_input_failure.get("ordinal") if first_input_failure else None,
        "execution_control_deviation": {
            "intended": "Stop the matched campaign on the first failed inference gate.",
            "observed": "The runner continued through all four authorized calls after the first input-token ceiling failure.",
            "disposition": "Preserved as a process deviation; the runner now stops immediately on any failed action gate.",
        },
        "raw_capture": {"path": ".axiom/phase9e/runtime.jsonl", "retained": True,
                        "public_copy": False},
    }
    write_private(PRIVATE / "stage2_gate.json", gate)
    public = {key: value for key, value in gate.items()
              if key not in {"responses", "raw_capture"}}
    public["response_telemetry_summary"] = [{key: row[key] for key in (
        "model", "case_id", "ordinal", "input_tokens", "input_token_limit",
        "output_tokens", "output_budget", "output_headroom_fraction", "finish_reason",
        "done", "telemetry_valid", "contract_valid", "gate_reasons",
    )} for row in rows]
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS / "stage2_evaluation.json").write_text(json.dumps(public, indent=2) + "\n")
    print(json.dumps(public, ensure_ascii=False, indent=2))


def set_environment(values):
    prior = {key: os.environ.get(key) for key in values}
    os.environ.update({key: str(value) for key, value in values.items()})
    return prior


def restore_environment(prior):
    for key, value in prior.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def http_request(port, method, path, *, cookie=None, fields=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=300)
    body = urlencode(fields or {}).encode() if method == "POST" else None
    headers = {"Content-Type": "application/x-www-form-urlencoded"} if body is not None else {}
    if cookie:
        headers["Cookie"] = cookie
    connection.request(method, path, body=body, headers=headers)
    response = connection.getresponse()
    payload = response.read().decode("utf-8", "replace")
    cookie_header = response.getheader("Set-Cookie")
    status = response.status
    connection.close()
    if status >= 400:
        raise RuntimeError(f"Local UI returned HTTP {status}: {payload[:180]}")
    return payload, cookie_header


def run_stage_c(model):
    from src.axiom.local_ui import make_server
    from src.axiom.registry import Registry, DEFAULT

    gate_path = PRIVATE / "stage2_gate.json"
    if not gate_path.exists():
        raise RuntimeError("Stage C requires a saved developer scoring gate.")
    gate = read_json(gate_path)
    if gate.get("stage_c_authorized") is not True or gate.get("selected_model") != model:
        raise RuntimeError("Stage C authorization does not match the selected model.")
    stage2 = read_json(PRIVATE / "stage2_results.json")
    score_rows = gate.get("scores", {}).get(model, {})
    complete_scores = all(type(score_rows.get(case)) is int and score_rows[case] >= 8
                          for case in ("hypothesis", "refinement"))
    no_critical = not gate.get("critical_violations", {}).get(model, {})
    if (model not in stage2.get("models", ())
            or stage2.get("status") != "ready_for_developer_scoring"
            or not complete_scores or not no_critical):
        raise RuntimeError("Stage B did not complete safely for the selected model.")

    prior = set_environment({"AXIOM_DISCOVERY_MODEL": model,
                             "AXIOM_DISCOVERY_MAX_MODEL_CALLS": "5",
                             "AXIOM_FACTUAL_MODEL": model,
                             "AXIOM_PHASE9E_RUNTIME_LEDGER": str(LEDGER)})
    server = make_server(Registry(DEFAULT), 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    report = {"stage": "live_production_coordinator", "model": model,
              "entry_point": "local UI HTTP routes backed by production DiscoveryCoordinator",
              "coordinator_call_limit": 5, "factual_call_limit": 1,
              "maximum_stage_c_calls": 6, "steps": []}
    try:
        port = server.server_address[1]
        html, cookie = http_request(port, "GET", "/discovery")
        cookie = cookie.split(";", 1)[0]
        question = "Compare Kerala CPI Tomato item-index and DES Tomato monthly price changes"
        html, _ = http_request(port, "POST", "/discovery", cookie=cookie, fields={
            "action": "preview", "question": question, "scope": "Kerala", "mode": "focused",
        })
        match = re.search(r'name="preview_run_id" value="([^"]+)"', html)
        if not match:
            raise RuntimeError("The natural-language UI did not return an executable scoped preview.")
        run_id = match.group(1)
        html, _ = http_request(port, "POST", "/discovery", cookie=cookie, fields={
            "action": "execute", "preview_run_id": run_id,
            "scope": json.dumps(["state_or_ut", "India", "Kerala"]),
        })
        state = server.axiom_sessions[cookie.removeprefix("axiom_session=")][2]
        discovery_result = state.get("result", {})
        report["discovery_run_id"] = run_id
        report["discovery"] = discovery_result
        report["steps"].append({"route": "/discovery", "status": discovery_result.get("status"),
                                "agent_mode": discovery_result.get("agent_mode"),
                                "model_calls": discovery_result.get("model_calls"),
                                "selected_candidate": discovery_result.get("selected_candidate"),
                                "hypothesis_status": (discovery_result.get("initial_hypothesis") or {}).get("status"),
                                "critic_action": (discovery_result.get("critic") or {}).get("requested_action"),
                                "refinement_disposition": (discovery_result.get("refinement") or {}).get("disposition"),
                                "replayed_pairs": sum(bool(item.get("verified")) for item in discovery_result.get("results", ()))})
        refinement = discovery_result.get("refinement") or {}
        has_material_new_evidence = bool(refinement.get("evidence_handles")
                                         or refinement.get("receipt_handles"))
        live_gate = (discovery_result.get("agent_mode") == "model_assisted_live"
                     and not discovery_result.get("model_failed")
                     and bool(discovery_result.get("initial_hypothesis"))
                     and bool(discovery_result.get("critic"))
                     and bool(refinement.get("disposition"))
                     and has_material_new_evidence)
        report["live_refinement_gate"] = {
            "passed": live_gate,
            "hypothesis_present": bool(discovery_result.get("initial_hypothesis")),
            "critic_present": bool(discovery_result.get("critic")),
            "refinement_disposition": refinement.get("disposition"),
            "new_evidence_cited": has_material_new_evidence,
            "independent_replay_present": any(item.get("verified") for item in discovery_result.get("results", ())),
        }

        # Factual retrieval uses the same UI route and shared 9E ledger, only after live refinement passes.
        if live_gate:
            fact_question = "What was Tomato CPI annual inflation in Kerala in October 2026?"
            fact_path = "/?" + urlencode({"q": fact_question, "from_discovery": run_id})
            fact_html, _ = http_request(port, "GET", fact_path, cookie=cookie)
            factual_session = server.axiom_sessions[cookie.removeprefix("axiom_session=")][0]
            with reader() as db:
                receipt_rows = db.execute(
                    "SELECT payload FROM run_event WHERE run_id=? AND kind='existing_route_receipt' ORDER BY sequence",
                    (run_id,),
                ).fetchall()
            fact_receipt = next((json.loads(row["payload"]) for row in receipt_rows
                                 if json.loads(row["payload"]).get("kind") == "factual_retrieval"), None)
            fact_events = [json.loads(line) for line in LEDGER.read_text().splitlines()]
            fact_calls = [row for row in fact_events if row.get("event") == "response"
                          and row.get("action") == "factual_retrieval"]
            report["factual_route"] = {"question": fact_question,
                                       "status": fact_receipt.get("summary") if fact_receipt else "no verified factual receipt",
                                       "verified": bool(fact_receipt and fact_receipt.get("verified")),
                                       "http_form_present": "Investigate" in fact_html,
                                       "local_calls": len(fact_calls), "model": model,
                                       "session_scope_updated": bool(factual_session.previous)}
        else:
            report["factual_route"] = {"status": "not_run_after_live_refinement_gate_failure",
                                       "local_calls": 0}
        report["steps"].append({"route": "/", "status": report["factual_route"]["status"],
                                "local_calls": report["factual_route"].get("local_calls", 0)})

        # Existing investment route with explicit scope confirmation; the execution is a deterministic adapter.
        decomp_question = "Explain Tomato CPI annual inflation in Kerala (Rural) from 2026-09 to 2026-10 with qualified context."
        decomp_html, _ = http_request(port, "POST", "/investigation", cookie=cookie, fields={
            "action": "preview_decomposition", "decomposition_question": decomp_question,
            "from_discovery": run_id,
        })
        token_match = re.search(r'name="decomposition_token" value="([^"]+)"', decomp_html)
        if token_match:
            decomp_html, _ = http_request(port, "POST", "/investigation", cookie=cookie, fields={
                "action": "execute_decomposition", "decomposition_token": token_match.group(1),
                "from_discovery": run_id,
            })
            investigation = server.axiom_sessions[cookie.removeprefix("axiom_session=")][1]
            decomp_result = investigation.current or {}
            report["decomposition"] = {
                "status": decomp_result.get("status"), "run_id": decomp_result.get("run_id"),
                "termination": decomp_result.get("termination"),
                "trace": [{"action": call.action, "success": call.success,
                           "verification": call.verification} for call in decomp_result.get("trace", ())],
                "finding_count": sum(len(items) for items in decomp_result.get("findings", {}).values()),
                "model_calls": decomp_result.get("model_calls", 0),
            }
        else:
            report["decomposition"] = {"status": "blocked", "reason": "scope confirmation form was unavailable"}
        report["steps"].append({"route": "/investigation", "status": report["decomposition"]["status"],
                                "model_calls": report["decomposition"].get("model_calls")})
        html, _ = http_request(port, "GET", "/discovery", cookie=cookie)
        receipts = state.get("result", {}).get("existing_route_receipts", ())
        graph_html, _ = http_request(port, "GET", "/discovery/graph?run_id=" + run_id, cookie=cookie)
        report["route_receipts"] = receipts
        report["graph_route"] = {"read_only_view": "Exploratory graph" in graph_html,
                                 "semantic_causal_promotion": False}
        report["steps"].append({"route": "/discovery/graph", **report["graph_route"]})
        report["status"] = "complete" if live_gate else "partial"
        if discovery_result.get("model_failed"):
            report["stop_reason"] = "production coordinator recorded a failed local action; no retry; deterministic decomposition continued"
        elif not live_gate:
            report["stop_reason"] = "live refinement did not receive or cite qualifying new evidence; no further local inference"
        report["ledger_reservations"] = sum(
            json.loads(line).get("event") == "reserved" for line in LEDGER.read_text().splitlines()
        )
        write_private(PRIVATE / "stage3_results.json", report)
        return report
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        restore_environment(prior)


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in {
            "preflight", "contract-recheck", "stage-b", "record-stage-b-gate", "stage-c"}:
        raise SystemExit("usage: run_experiment.py preflight|contract-recheck|stage-b|record-stage-b-gate|stage-c [model]")
    stage = sys.argv[1]
    if stage == "preflight":
        preflight()
    elif stage == "contract-recheck":
        contract_recheck()
    elif stage == "stage-b":
        stage_b()
    elif stage == "record-stage-b-gate":
        record_stage_b_gate()
    else:
        if len(sys.argv) != 3:
            raise SystemExit("stage-c requires the exact model name selected by stage2_gate.json")
        print(json.dumps(run_stage_c(sys.argv[2]), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
