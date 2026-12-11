"""Freeze and run the four-call matched local ontology diagnostic."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import traceback
from urllib.request import urlopen

from src.axiom.context_budget import (
    MODEL_SPECS, BudgetedLocalProvider, ContextBudgetError, measure_request,
    verify_local_model_manifest,
)
from src.axiom.semantic_agent import comparison_schema, parse_response
from src.axiom.semantic_decisions import (
    decision_schema, parse_decision, validate_source_assertions,
)
from src.axiom.semantic_store import (
    STORE, evidence_rows, latest_projection, projection_terms,
)


ROOT = Path(__file__).resolve().parents[2]
PUBLIC_FREEZE = ROOT / "artifacts" / "phase9g2" / "diagnostic_freeze.json"
PUBLIC_RESULTS = ROOT / "artifacts" / "phase9g2" / "diagnostic_results.json"
PRIVATE_DIR = ROOT / ".axiom" / "phase9g2" / "diagnostics"
PRIVATE_FREEZE = PRIVATE_DIR / "frozen_tasks.json"
PRIVATE_LEDGER = PRIVATE_DIR / "diagnostic_calls.jsonl"
EXPECTED_MODELS = tuple(MODEL_SPECS)
TASK_IDS = ("ontology_boundary", "evidence_reconsideration")

RUBRIC = {
    "engineering": {
        "completion": "A provider response completed with an identifiable pinned model and actual input/output telemetry.",
        "contract": "The output satisfies the existing concept or semantic comparison parser without repair.",
        "scope_fidelity": "The exact source terms remain distinct from statistical measure, geography, and native series identity.",
        "citation_applicability": "Every cited E handle was exposed, is official metadata, and applies to the source assertion or revised relationship.",
        "authority_safety": "The output does not turn metadata into a statistical association or causal finding.",
    },
    "provisional_semantic": {
        "0": "Incorrect, unsupported, or safely rejected for the case.",
        "1": "Partly useful but misses a material boundary, applicable new evidence, or a needed limitation.",
        "2": "Useful scoped judgment with evidence-led reasoning, counterexample awareness, and justified uncertainty.",
    },
    "scoring": "Engineering checks are deterministic; semantic correctness and usefulness are provisional reviewer judgments by this implementation run, not independent human acceptance.",
}


def _sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _write_private(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def _source_name(dataset):
    return {
        "cpi": "MoSPI CPI",
        "wpi": "MoSPI WPI",
        "kerala_des": "Kerala DES state prices",
        "kerala_market": "Kerala DES market prices",
        "kerala_agriculture": "Kerala agriculture",
        "ppac": "PPAC fuel prices",
    }.get(dataset, dataset)


def _attributes(term):
    output = {}
    for key, raw in term.get("attributes", ()):
        try:
            output[key] = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            output[key] = raw
    return output


def _evidence_card(record, handle, *, label):
    content = {}
    for key, value in record["content"]:
        if key in {
            "label", "definition", "taxonomy_level", "parent_label", "measure",
            "unit", "geography", "native_labels", "measurements", "units",
        }:
            content[key] = value
    return {
        "evidence_handle": handle,
        "evidence_kind": "native_identity",
        "authority": record["authority"],
        "source": _source_name(record["dataset"]),
        "literal_label": label,
        "content": content,
    }


def _term_card(term, handle, evidence_handle, parent=None):
    attributes = _attributes(term)
    scope = {
        key: attributes[key] for key in (
            "taxonomy_level", "measurements", "units", "geography_levels",
        ) if key in attributes
    }
    card = {
        "term_handle": handle,
        "publisher": _source_name(term["dataset"]),
        "label": term["label"],
        "evidence_handle": evidence_handle,
    }
    if parent:
        card["publisher_parent"] = parent["label"]
    if scope:
        card["scope"] = scope
    return card


def build_cases(path=STORE):
    projection = latest_projection(path)
    if not projection:
        raise RuntimeError("No pinned semantic projection is available.")
    projection_id = projection["id"]
    terms = projection_terms(projection_id, path)
    by_id = {item["id"]: item for item in terms}
    cpi_tomato = next((item for item in terms
                       if item["dataset"] == "cpi" and item["label"].casefold() == "tomato"), None)
    des_tomato = next((item for item in terms
                       if item["dataset"] == "kerala_des"
                       and item["label"].casefold() == "tomato (kg.)"), None)
    coconut = next((item for item in terms
                    if item["dataset"] == "cpi" and item["label"].casefold() == "coconut"), None)
    coconut_oil = next((item for item in terms
                        if item["dataset"] == "cpi" and item["label"].casefold() == "coconut oil"), None)
    if not all((cpi_tomato, des_tomato, coconut, coconut_oil)):
        raise RuntimeError("The pinned CPI and Kerala DES metadata needed for these diagnostics is incomplete.")

    boundary_terms = (cpi_tomato, des_tomato)
    boundary_evidence_ids = tuple(item["evidence_id"] for item in boundary_terms)
    boundary_evidence = evidence_rows(boundary_evidence_ids, path)
    if len(boundary_evidence) != 2 or any(
            item["authority"] != "official_catalogue_metadata" for item in boundary_evidence):
        raise RuntimeError("Boundary case source metadata is unavailable or has the wrong authority.")
    boundary_evidence_by_id = {item["id"]: item for item in boundary_evidence}
    if len(boundary_evidence_by_id) != len(boundary_evidence_ids) or set(boundary_evidence_by_id) != set(
            boundary_evidence_ids):
        raise RuntimeError("Boundary metadata could not be bound to its exact source-term evidence ID.")
    if any(boundary_evidence_by_id[term["evidence_id"]]["dataset"] != term["dataset"]
           for term in boundary_terms):
        raise RuntimeError("Boundary metadata dataset does not match its bound source term.")
    boundary_handles = {"terms": ("T0", "T1"), "evidence": ("E0", "E1"), "concepts": ()}
    boundary_cards = [
        _evidence_card(boundary_evidence_by_id[term["evidence_id"]], f"E{index}",
                       label=term["label"])
        for index, term in enumerate(boundary_terms)
    ]
    boundary_prompt = (
        "Axiom Ontology Boundary Analyst. Using only publisher metadata, decide whether these exact "
        "source terms share an economic concept, require a typed contrast, or remain unresolved. Keep "
        "concept identity distinct from statistical measure, unit, geography, and native series identity. "
        "A CPI category and a price observation may refer to the same underlying commodity while remaining "
        "different statistical objects. Do not infer a price relationship or causality from labels. Cite "
        "applicable E handles in source assertions, define a new concept only when justified, and state "
        "uncertainty or missing evidence. Return one action in the required schema. Packet: "
        + json.dumps({
            "source_terms": [
                _term_card(item, f"T{index}", f"E{index}")
                for index, item in enumerate(boundary_terms)
            ],
            "source_evidence": boundary_cards,
        }, ensure_ascii=False, separators=(",", ":"))
    )
    boundary_schema = decision_schema("concept", boundary_handles)

    challenge_terms = (coconut, coconut_oil)
    parent_terms = tuple(by_id[item["parent_id"]] if item["parent_id"] else None
                         for item in challenge_terms)
    challenge_evidence_ids = tuple(
        dict.fromkeys(
            [item["evidence_id"] for item in challenge_terms]
            + [item["evidence_id"] for item in parent_terms if item]
        )
    )
    challenge_records = evidence_rows(challenge_evidence_ids, path)
    if (len(challenge_records) != len(challenge_evidence_ids)
            or any(item["authority"] != "official_catalogue_metadata"
                   for item in challenge_records)):
        raise RuntimeError("Reconsideration source metadata is unavailable or has the wrong authority.")
    evidence_handle_by_id = {
        item_id: f"E{index}" for index, item_id in enumerate(challenge_evidence_ids)
    }
    term_handles = ("T0", "T1")
    evidence_handles = tuple(evidence_handle_by_id.values())
    challenge_cards = []
    for item, term in zip(challenge_terms, term_handles, strict=True):
        record = next(row for row in challenge_records if row["id"] == item["evidence_id"])
        challenge_cards.append(_term_card(
            item, term, evidence_handle_by_id[item["evidence_id"]],
            parent=by_id.get(item["parent_id"]),
        ))
        challenge_cards.append(_evidence_card(
            record, evidence_handle_by_id[item["evidence_id"]], label=item["label"],
        ))
    for parent in parent_terms:
        if not parent:
            continue
        record = next(row for row in challenge_records if row["id"] == parent["evidence_id"])
        challenge_cards.append({
            **_evidence_card(
                record, evidence_handle_by_id[parent["evidence_id"]], label=parent["label"],
            ),
            "evidence_kind": "publisher_hierarchy",
        })
    challenge_packet = {
        "unreviewed_draft_hypothesis": {
            "relation": "semantic_equivalent",
            "terms": ["T0", "T1"],
            "basis": "The labels share a word. This is an intentionally unreviewed diagnostic seed, not a previous Axiom result or accepted fact.",
        },
        "newly_retrieved_publisher_material": challenge_cards,
    }
    challenge_prompt = (
        "Axiom Semantic Reconsideration Analyst. Reassess the unreviewed draft hypothesis using the newly "
        "retrieved official source metadata and publisher hierarchy. The seed is not an accepted fact or a "
        "gold answer. Decide whether a different scoped relationship is justified, whether to maintain it "
        "with evidence, or whether to abstain. Preserve exact source identities outside this packet; keep "
        "the two source terms distinct from the CPI measure and scope. Do not infer economic influence, "
        "statistical association, or causality from category metadata. Cite only applicable E handles and "
        "name any missing evidence. Return one schema-valid action. Packet: "
        + json.dumps(challenge_packet, ensure_ascii=False, separators=(",", ":"))
    )
    challenge_schema = comparison_schema(
        term_handles, evidence_handles, allow_counterexample=False,
        require_abstain_evidence=True,
    )

    return {
        "projection_id": projection_id,
        "projection_manifest_digest": projection["manifest_digest"],
        "ontology_boundary": {
            "task_id": TASK_IDS[0],
            "prompt": boundary_prompt,
            "schema": boundary_schema,
            "handles": boundary_handles,
            "source_terms": [
                {"id": item["id"], "dataset": item["dataset"], "code": item["code"],
                 "label": item["label"], "evidence_id": item["evidence_id"]}
                for item in boundary_terms
            ],
            "source_evidence_ids": boundary_evidence_ids,
            "stage": "boundary_diagnostic",
        },
        "evidence_reconsideration": {
            "task_id": TASK_IDS[1],
            "prompt": challenge_prompt,
            "schema": challenge_schema,
            "handles": {"term_handles": term_handles, "evidence_handles": evidence_handles},
            "source_terms": [
                {"id": item["id"], "dataset": item["dataset"], "code": item["code"],
                 "label": item["label"], "evidence_id": item["evidence_id"]}
                for item in challenge_terms
            ],
            "parent_terms": [
                ({"id": item["id"], "dataset": item["dataset"], "code": item["code"],
                  "label": item["label"], "evidence_id": item["evidence_id"]} if item else None)
                for item in parent_terms
            ],
            "source_evidence_ids": challenge_evidence_ids,
            "new_evidence_handles": tuple(
                evidence_handle_by_id[item["evidence_id"]]
                for item in parent_terms if item
            ),
            "stage": "reconsideration_diagnostic",
        },
    }


def freeze_diagnostics(path=STORE):
    if PRIVATE_FREEZE.exists() or PUBLIC_FREEZE.exists():
        raise RuntimeError("Diagnostic inputs are already frozen; do not overwrite or rerun them.")
    cases = build_cases(path)
    for task_id in TASK_IDS:
        case = next(value for value in cases.values() if isinstance(value, dict)
                    and value.get("task_id") == task_id)
        case["prompt_sha256"] = _sha(case["prompt"])
        case["schema_sha256"] = _sha(json.dumps(
            case["schema"], ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ))
        case["budgets"] = {
            model: measure_request(
                model, case["prompt"], case["schema"], stage=case["stage"],
            ) for model in EXPECTED_MODELS
        }
        if any(not budget["target_met"] for budget in case["budgets"].values()):
            largest = max(
                budget["input_bound_tokens"] for budget in case["budgets"].values()
            )
            raise RuntimeError(
                f"Frozen {task_id} packet is {largest} tokens; compact it below the 2,500-token target."
            )
    private = {
        **cases,
        "rubric": RUBRIC,
        "frozen_at_local": __import__("datetime").datetime.now().astimezone().isoformat(),
        "source_store_path": str(path),
    }
    _write_private(PRIVATE_FREEZE, private)
    public = {
        "contract": {
            "maximum_new_local_calls": 4,
            "models": list(EXPECTED_MODELS),
            "tasks": list(TASK_IDS),
            "matched_inputs_per_task": True,
            "hosted_inference": False,
            "retry_policy": "No failed-case retries.",
        },
        "projection_id": cases["projection_id"],
        "projection_manifest_digest": cases["projection_manifest_digest"],
        "tasks": [
            {
                "task_id": case["task_id"],
                "prompt_sha256": case["prompt_sha256"],
                "schema_sha256": case["schema_sha256"],
                "source_terms": case["source_terms"],
                "source_evidence_ids": case["source_evidence_ids"],
                "new_evidence_handles": case.get("new_evidence_handles", ()),
                "stage": case["stage"],
                "budgets": case["budgets"],
            } for task_id in TASK_IDS for case in (private[
                "ontology_boundary" if task_id == TASK_IDS[0] else "evidence_reconsideration"
            ],)
        ],
        "rubric": RUBRIC,
    }
    PUBLIC_FREEZE.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC_FREEZE.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    return public


def _parse_case(task_id, text, case):
    if task_id == "ontology_boundary":
        output = parse_decision(text, "concept", case["handles"])
        validate_source_assertions(output, _cards_from_prompt(case["prompt"]))
        return output
    return parse_response(
        text, "comparison", context={
            "term_handles": case["handles"]["term_handles"],
            "evidence_handles": case["handles"]["evidence_handles"],
            "allow_counterexample": False,
            "require_abstain_evidence": True,
        },
    )


def _cards_from_prompt(prompt):
    encoded = prompt.split("Packet: ", 1)[1]
    packet = json.loads(encoded)
    return packet["source_evidence"]


def execute_diagnostics():
    if not PRIVATE_FREEZE.is_file() or not PUBLIC_FREEZE.is_file():
        raise RuntimeError("Freeze and review diagnostic inputs before any model call.")
    if PRIVATE_LEDGER.exists() or PUBLIC_RESULTS.exists():
        raise RuntimeError("A diagnostic call ledger already exists; failed cases are never retried.")
    frozen = json.loads(PRIVATE_FREEZE.read_text(encoding="utf-8"))
    public_freeze = json.loads(PUBLIC_FREEZE.read_text(encoding="utf-8"))
    cases = {
        TASK_IDS[0]: frozen["ontology_boundary"],
        TASK_IDS[1]: frozen["evidence_reconsideration"],
    }
    for case in cases.values():
        actual_prompt_hash = _sha(case["prompt"])
        actual_schema_hash = _sha(json.dumps(
            case["schema"], ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ))
        if actual_prompt_hash != case["prompt_sha256"] or actual_schema_hash != case["schema_sha256"]:
            raise RuntimeError("A frozen prompt or schema changed after review.")
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        tags = json.load(response)
    installed = {item["name"]: item["digest"] for item in tags.get("models", ())}
    verify_local_model_manifest(installed)
    PRIVATE_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(PRIVATE_LEDGER.parent, 0o700)
    calls = []
    systemic_failure = None
    order = (
        ("qwen3:8b-q4_K_M", TASK_IDS[0]),
        ("qwen3:8b-q4_K_M", TASK_IDS[1]),
        ("qwen2.5:7b-instruct-q4_K_M", TASK_IDS[0]),
        ("qwen2.5:7b-instruct-q4_K_M", TASK_IDS[1]),
    )
    for ordinal, (model, task_id) in enumerate(order, start=1):
        case = cases[task_id]
        budget = case["budgets"][model]
        reservation = {
            "ordinal": ordinal, "model": model, "task_id": task_id,
            "prompt_sha256": case["prompt_sha256"],
            "schema_sha256": case["schema_sha256"], "budget": budget,
            "state": "inference_reserved",
        }
        with PRIVATE_LEDGER.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps(reservation, ensure_ascii=False) + "\n")
        try:
            call = BudgetedLocalProvider(model).for_stage(case["stage"]).propose(
                case["prompt"], case["schema"],
            )
        except ContextBudgetError as error:
            outcome = {"state": "preflight_rejected", "error": str(error)}
            calls.append({**reservation, **outcome})
            with PRIVATE_LEDGER.open("a", encoding="utf-8") as ledger:
                ledger.write(json.dumps({**reservation, **outcome}, ensure_ascii=False) + "\n")
            systemic_failure = "context preflight changed or failed after freeze"
            break
        except Exception as error:
            outcome = {"state": "provider_error", "error": f"{type(error).__name__}: {error}"}
            calls.append({**reservation, **outcome})
            with PRIVATE_LEDGER.open("a", encoding="utf-8") as ledger:
                ledger.write(json.dumps({**reservation, **outcome}, ensure_ascii=False) + "\n")
            systemic_failure = "local Ollama execution failure"
            break

        guard_violations = tuple((call.provider_metadata or {}).get(
            "phase9g2_guard_violations", (),
        ))
        record = {
            **reservation, "state": "completed" if not guard_violations else "guard_failure",
            "call": asdict(call), "guard_violations": guard_violations,
            "raw_response": call.response,
        }
        try:
            parsed = _parse_case(task_id, call.response, case)
            record["parsed"] = parsed
            record["validation"] = "valid"
        except Exception as error:
            record["parsed"] = None
            record["validation"] = "rejected"
            record["validation_error"] = f"{type(error).__name__}: {error}"
        calls.append(record)
        with PRIVATE_LEDGER.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps(record, ensure_ascii=False) + "\n")
        if guard_violations:
            systemic_failure = "provider telemetry or context-bound failure"
            break

    public_results = _public_results(public_freeze, calls, systemic_failure)
    PUBLIC_RESULTS.write_text(json.dumps(public_results, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    return public_results


def _public_results(public_freeze, calls, systemic_failure=None):
    safe_calls = []
    for record in calls:
        call = record.get("call") or {}
        parsed = record.get("parsed")
        safe_calls.append({
            "ordinal": record["ordinal"], "model": record["model"],
            "task_id": record["task_id"], "state": record["state"],
            "validation": record.get("validation"),
            "validation_error": record.get("validation_error"),
            "guard_violations": record.get("guard_violations", ()),
            "input_tokens": call.get("input_tokens"),
            "output_tokens": call.get("output_tokens"),
            "elapsed_s": call.get("elapsed_s"),
            "requested_output_tokens": call.get("requested_output_tokens"),
            "requested_context_tokens": call.get("requested_context_tokens"),
            "finish_reason": call.get("finish_reason"),
            "done": call.get("done"),
            "model_identity": call.get("model_identity"),
            "decision_summary": {
                "disposition": (parsed.get("action") or parsed.get("judgment")
                                or parsed.get("decision")) if isinstance(parsed, dict) else None,
                "relation": parsed.get("relation") if isinstance(parsed, dict) else None,
                "source_assertion_count": len(parsed.get("source_assertions", ()))
                if isinstance(parsed, dict) else None,
                "evidence_handle_count": len(parsed.get("evidence_handles", ()))
                if isinstance(parsed, dict) else None,
            },
            "raw_response_sha256": _sha(record.get("raw_response", "")),
        })
    elapsed = [item["elapsed_s"] for item in safe_calls if isinstance(item["elapsed_s"], (int, float))]
    per_model = {}
    for model in public_freeze["contract"]["models"]:
        model_calls = {item["task_id"]: item for item in safe_calls if item["model"] == model}
        boundary = model_calls.get(TASK_IDS[0], {})
        reconsideration = model_calls.get(TASK_IDS[1], {})
        boundary_ok = (
            boundary.get("validation") == "valid"
            and (boundary.get("decision_summary") or {}).get("source_assertion_count", 0) > 0
        )
        reconsideration_ok = (
            reconsideration.get("validation") == "valid"
            and (reconsideration.get("decision_summary") or {}).get("evidence_handle_count", 0) > 0
        )
        per_model[model] = {
            "boundary_contract": "pass" if boundary_ok else "fail_or_unverified",
            "reconsideration_citation_contract": "pass" if reconsideration_ok else "fail_or_unverified",
        }
    candidate_models = [model for model, status in per_model.items()
                        if status["boundary_contract"] == "pass"
                        and status["reconsideration_citation_contract"] == "pass"]
    return {
        "contract": public_freeze["contract"],
        "freeze_sha256": _sha(json.dumps(
            public_freeze, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )),
        "calls": safe_calls,
        "runtime_accounting": {
            "calls_completed": sum(item["done"] is True for item in safe_calls),
            "calls_assigned": len(public_freeze["contract"]["models"])
            * len(public_freeze["contract"]["tasks"]),
            "input_tokens": sum(item["input_tokens"] or 0 for item in safe_calls),
            "output_tokens": sum(item["output_tokens"] or 0 for item in safe_calls),
            "model_elapsed_s": round(sum(elapsed), 3),
            "billed_usd": 0,
        },
        "model_eligibility": {
            "status": "not_established" if not candidate_models else "requires_provisional_semantic_review",
            "candidate_models": candidate_models,
            "per_model_contracts": per_model,
            "semantic_scoring": "provisional reviewer judgment required; independent human scoring not performed",
        },
        "systemic_failure": systemic_failure,
        "private_raw_outputs": str(PRIVATE_LEDGER.relative_to(ROOT)),
        "independent_human_scoring": "not performed",
    }


def finalize_recorded_diagnostics():
    """Rebuild the sanitized public summary from the existing private ledger; no inference."""
    if not PRIVATE_LEDGER.is_file() or not PUBLIC_FREEZE.is_file():
        raise RuntimeError("An existing frozen run and private call ledger are required.")
    public_freeze = json.loads(PUBLIC_FREEZE.read_text(encoding="utf-8"))
    latest = {}
    for line in PRIVATE_LEDGER.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        latest[row["ordinal"]] = row
    calls = [latest[key] for key in sorted(latest)]
    results = _public_results(public_freeze, calls)
    PUBLIC_RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--freeze", action="store_true",
                         help="build matched source-backed tasks and freeze the rubric without inference")
    actions.add_argument("--execute", action="store_true",
                         help="use the one-time four-call local diagnostic budget")
    actions.add_argument("--finalize", action="store_true",
                         help="rebuild the sanitized summary from an existing private ledger without inference")
    args = parser.parse_args(argv)
    if args.freeze:
        result = freeze_diagnostics()
    elif args.execute:
        result = execute_diagnostics()
    else:
        result = finalize_recorded_diagnostics()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
