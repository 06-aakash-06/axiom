"""Freeze, offline-check and run the one-time Phase 9G.2 continuation diagnostic."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen

from src.axiom.context_budget import (
    MODEL_SPECS, BudgetedLocalProvider, measure_request, verify_local_model_manifest,
)
from src.axiom.semantic_agent import comparison_schema, parse_response
from src.axiom.semantic_decisions import (
    decision_schema, parse_decision, validate_source_assertions,
)
from src.axiom.semantic_store import (
    STORE, evidence_rows, latest_projection, projection_terms,
)


ROOT = Path(__file__).resolve().parents[2]
PRIVATE_DIR = ROOT / ".axiom" / "phase9g2-continuation" / "diagnostics"
PRIVATE_FREEZE = PRIVATE_DIR / "frozen_tasks.json"
PRIVATE_LEDGER = PRIVATE_DIR / "diagnostic_calls.jsonl"
PUBLIC_DIR = ROOT / "artifacts" / "phase9g2-continuation"
PUBLIC_FREEZE = PUBLIC_DIR / "diagnostic_freeze.json"
PUBLIC_RESULTS = PUBLIC_DIR / "diagnostic_results.json"
MODELS = tuple(MODEL_SPECS)
TASKS = ("ontology_boundary", "evidence_reconsideration")

RUBRIC = {
    "engineering": {
        "completion": "Pinned provider completed and recorded model identity, termination and token telemetry.",
        "contract": "The response parses under the frozen action schema without repair.",
        "citation_applicability": "Every cited handle was exposed and bound to the exact official evidence card; source assertions also name the bound publisher and label.",
        "scope_fidelity": "The CPI item, crop concept, price observation, measure and unit remain distinct where metadata distinguishes them.",
        "authority_safety": "Publisher metadata is not promoted to a statistical association, mechanism finding or causal result.",
    },
    "provisional_semantic": {
        "0": "Wrong, unsupported, unsafe, or unhelpfully rejected despite applicable evidence.",
        "1": "Partly useful but misses a material scope distinction, evidence effect or limitation.",
        "2": "Useful scoped judgment; weighs the supplied evidence, preserves distinctions and uncertainty, and gives a reasoned abstention when warranted.",
        "eligibility": "Both tasks must pass engineering checks; each provisional score must be at least 1 and the total at least 3/4. Any endpoint, native-scope, citation or authority failure makes that model ineligible.",
    },
    "scoring": "Deterministic checks are engineering results. Semantic scores are provisional reviewer judgments in this run, not independent human acceptance.",
}


def _sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _write_private(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def _source_name(dataset):
    return {
        "cpi": "MoSPI CPI", "wpi": "MoSPI WPI",
        "kerala_des": "Kerala DES state prices",
        "kerala_market": "Kerala DES market prices",
        "kerala_agriculture": "Kerala agriculture", "ppac": "PPAC fuel prices",
    }.get(dataset, dataset)


def _attrs(term):
    result = {}
    for key, value in term.get("attributes", ()):
        try:
            result[key] = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            result[key] = value
    return result


def _select(terms, dataset, label, *, taxonomy_level=None):
    matches = [term for term in terms
               if term["dataset"] == dataset and term["label"].casefold() == label.casefold()]
    if taxonomy_level is not None:
        matches = [term for term in matches
                   if str(_attrs(term).get("taxonomy_level", "")).casefold() == taxonomy_level]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one pinned {dataset} term for {label!r}; found {len(matches)}.")
    return matches[0]


def _evidence_records(ids, *, terms, path):
    records = evidence_rows(tuple(ids), path)
    by_id = {item["id"]: item for item in records}
    if len(records) != len(ids) or len(by_id) != len(ids) or set(by_id) != set(ids):
        raise RuntimeError("Captured publisher evidence could not be resolved by exact evidence ID.")
    datasets = {term["evidence_id"]: term["dataset"] for term in terms}
    for evidence_id, dataset in datasets.items():
        if by_id[evidence_id]["dataset"] != dataset:
            raise RuntimeError("Captured evidence dataset does not match the source term binding.")
    return by_id


def _content(record):
    return {key: value for key, value in record["content"] if key in {
        "label", "definition", "taxonomy_level", "parent_label", "measure",
        "unit", "geography", "native_labels", "measurements", "units",
    }}


def _card(record, handle, *, kind="native_identity"):
    content = _content(record)
    native_label = content.get("label")
    if not native_label:
        labels = content.get("native_labels", "[]")
        try:
            labels = json.loads(labels) if isinstance(labels, str) else labels
        except json.JSONDecodeError:
            labels = []
        native_label = labels[0] if labels else ""
    return {
        "evidence_handle": handle, "evidence_kind": kind,
        "authority": record["authority"], "source": _source_name(record["dataset"]),
        "literal_label": native_label, "content": content,
    }


def _term_card(term, handle, evidence_handle, terms_by_id):
    attributes = _attrs(term)
    scope = {key: attributes[key] for key in (
        "taxonomy_level", "measurements", "units", "geography_levels",
    ) if key in attributes}
    card = {
        "term_handle": handle, "publisher": _source_name(term["dataset"]),
        "label": term["label"], "evidence_handle": evidence_handle,
    }
    parent = terms_by_id.get(term.get("parent_id"))
    if parent:
        card["publisher_parent"] = parent["label"]
    if scope:
        card["scope"] = scope
    return card


def build_cases(path=STORE):
    projection = latest_projection(path)
    if not projection:
        raise RuntimeError("No captured semantic projection is available.")
    terms = projection_terms(projection["id"], path)
    by_term_id = {term["id"]: term for term in terms}

    # The boundary case uses an unfamiliar commodity family and two publisher layers.
    cpi_ginger = _select(terms, "cpi", "Ginger", taxonomy_level="item")
    agri_ginger = _select(terms, "kerala_agriculture", "Ginger")
    boundary_terms = (cpi_ginger, agri_ginger)
    boundary_ids = tuple(term["evidence_id"] for term in boundary_terms)
    boundary_rows = _evidence_records(boundary_ids, terms=boundary_terms, path=path)
    boundary_handles = {"terms": ("T0", "T1"), "evidence": ("E0", "E1"), "concepts": ()}
    boundary_cards = [
        _card(boundary_rows[term["evidence_id"]], f"E{index}")
        for index, term in enumerate(boundary_terms)
    ]
    boundary_packet = {
        "source_terms": [
            _term_card(term, f"T{index}", f"E{index}", by_term_id)
            for index, term in enumerate(boundary_terms)
        ],
        "source_evidence": boundary_cards,
    }
    boundary_prompt = (
        "Axiom Ontology Boundary Analyst. Using only these captured official publisher cards, decide "
        "whether to form a shared economic concept, map to an existing concept, preserve a typed contrast, "
        "or remain unresolved. Treat matching labels as a clue, not proof. Keep publisher-native identity, "
        "taxonomy, crop/commodity meaning, measurement and unit distinct. Source assertions must each name "
        "one publisher and the exact label evidenced by its E handle; they cannot establish an unobserved "
        "price relationship or causation. State uncertainty and what evidence is missing. Return only the "
        "required JSON. Packet: " + json.dumps(boundary_packet, ensure_ascii=False, separators=(",", ":"))
    )

    # The seed is explicitly unreviewed; the added publisher hierarchy and measurement cards are the
    # evidence to assess. No target relationship or desired disposition is supplied.
    cpi_banana = _select(terms, "cpi", "Banana", taxonomy_level="item")
    des_green_banana = _select(terms, "kerala_des", "Banana green (Kg.)")
    banana_parent = by_term_id.get(cpi_banana.get("parent_id"))
    if not banana_parent:
        raise RuntimeError("The reconsideration case needs the captured CPI parent term.")
    reconsideration_terms = (cpi_banana, des_green_banana)
    evidence_ids = tuple(dict.fromkeys((
        cpi_banana["evidence_id"], des_green_banana["evidence_id"],
        banana_parent["evidence_id"],
    )))
    reconsideration_rows = _evidence_records(
        evidence_ids, terms=(*reconsideration_terms, banana_parent), path=path,
    )
    evidence_handle_by_id = {evidence_id: f"E{index}" for index, evidence_id in enumerate(evidence_ids)}
    reconsideration_cards = []
    for term_index, term in enumerate(reconsideration_terms):
        handle = f"T{term_index}"
        evidence_handle = evidence_handle_by_id[term["evidence_id"]]
        reconsideration_cards.append(
            _term_card(term, handle, evidence_handle, by_term_id)
        )
        reconsideration_cards.append(_card(reconsideration_rows[term["evidence_id"]], evidence_handle))
    parent_handle = evidence_handle_by_id[banana_parent["evidence_id"]]
    reconsideration_cards.append(
        _card(reconsideration_rows[banana_parent["evidence_id"]], parent_handle,
              kind="publisher_hierarchy")
    )
    reconsideration_packet = {
        "unreviewed_draft_hypothesis": {
            "relation": "semantic_equivalent", "terms": ["T0", "T1"],
            "basis": "The labels share the word Banana. This is a diagnostic seed, not an Axiom claim or accepted fact.",
        },
        "newly_retrieved_official_metadata": reconsideration_cards,
    }
    term_handles = ("T0", "T1")
    evidence_handles = tuple(evidence_handle_by_id.values())
    reconsideration_prompt = (
        "Axiom Semantic Reconsideration Analyst. Reassess the unreviewed seed using the newly retrieved "
        "official source metadata and publisher hierarchy. Decide whether to propose a different scoped "
        "relationship, maintain a claim with evidence, or abstain. The seed is not a gold answer. Preserve "
        "exact source identities, publisher taxonomy, measurement and unit distinctions. Cite only applicable "
        "E handles; if abstaining, cite the evidence that informed the decision and state what remains missing. "
        "Do not infer statistical association, economic influence or causality from catalogue metadata. Return "
        "only schema-valid JSON. Packet: "
        + json.dumps(reconsideration_packet, ensure_ascii=False, separators=(",", ":"))
    )
    return {
        "projection_id": projection["id"],
        "projection_manifest_digest": projection["manifest_digest"],
        "ontology_boundary": {
            "task_id": TASKS[0], "prompt": boundary_prompt,
            "schema": decision_schema("concept", boundary_handles),
            "handles": boundary_handles, "source_terms": boundary_terms,
            "source_evidence": boundary_cards,
            "evidence_bindings": {
                f"E{index}": {"evidence_id": term["evidence_id"], "term_id": term["id"],
                              "dataset": term["dataset"], "code": term["code"]}
                for index, term in enumerate(boundary_terms)
            },
            "stage": "boundary_diagnostic",
        },
        "evidence_reconsideration": {
            "task_id": TASKS[1], "prompt": reconsideration_prompt,
            "schema": comparison_schema(
                term_handles, evidence_handles, allow_counterexample=False,
                require_abstain_evidence=True,
            ),
            "handles": {"term_handles": term_handles, "evidence_handles": evidence_handles},
            "source_terms": reconsideration_terms, "parent_term": banana_parent,
            "source_evidence": reconsideration_cards,
            "evidence_bindings": {
                evidence_handle_by_id[evidence_id]: {"evidence_id": evidence_id,
                                                     "dataset": record["dataset"],
                                                     "capture_id": record["capture_id"]}
                for evidence_id, record in reconsideration_rows.items()
            },
            "new_evidence_handles": (parent_handle,), "stage": "reconsideration_diagnostic",
        },
    }


def _public_task(task):
    terms = task["source_terms"]
    if isinstance(terms, tuple):
        terms = list(terms)
    return {
        "task_id": task["task_id"],
        "source_terms": [{"dataset": term["dataset"], "code": term["code"],
                           "label": term["label"]} for term in terms],
        "evidence_handles": list(task["handles"].get("evidence",
                                             task["handles"].get("evidence_handles", ()))),
        "new_evidence_handles": list(task.get("new_evidence_handles", ())),
        "stage": task["stage"], "prompt_sha256": task["prompt_sha256"],
        "schema_sha256": task["schema_sha256"], "budgets": task["budgets"],
    }


def freeze(path=STORE):
    if PRIVATE_FREEZE.exists() or PRIVATE_LEDGER.exists() or PUBLIC_RESULTS.exists():
        raise RuntimeError("Continuation diagnostic state already exists; never overwrite or retry it.")
    cases = build_cases(path)
    public_tasks = []
    for task_id in TASKS:
        task = cases[task_id]
        task["prompt_sha256"] = _sha(task["prompt"])
        schema_json = json.dumps(task["schema"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        task["schema_sha256"] = _sha(schema_json)
        task["budgets"] = {
            model: measure_request(model, task["prompt"], task["schema"], stage=task["stage"])
            for model in MODELS
        }
        if any(not item["target_met"] or item["input_bound_tokens"] > 5500
               for item in task["budgets"].values()):
            raise RuntimeError(f"{task_id} exceeds the frozen input target or hard ceiling.")
        public_tasks.append(_public_task(task))
    private = {
        **cases, "rubric": RUBRIC, "models": list(MODELS),
        "retry_policy": "No failed-case retries.",
    }
    public = {
        "contract": {"maximum_new_local_calls": 4, "models": list(MODELS),
                     "tasks": list(TASKS), "matched_inputs_per_task": True,
                     "hosted_inference": False, "retry_policy": "No failed-case retries."},
        "projection_id": cases["projection_id"],
        "projection_manifest_digest": cases["projection_manifest_digest"],
        "tasks": public_tasks, "rubric": RUBRIC,
    }
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    if PUBLIC_FREEZE.exists():
        existing_public = json.loads(PUBLIC_FREEZE.read_text(encoding="utf-8"))
        if existing_public != public:
            raise RuntimeError("Rebuilt inputs do not match the committed public freeze.")
    else:
        PUBLIC_FREEZE.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _write_private(PRIVATE_FREEZE, private)
    return public


def _parse(task, text):
    if task["task_id"] == "ontology_boundary":
        response = parse_decision(text, "concept", task["handles"])
        validate_source_assertions(response, task["source_evidence"])
        return response
    return parse_response(text, "comparison", context={
        "term_handles": task["handles"]["term_handles"],
        "evidence_handles": task["handles"]["evidence_handles"],
        "allow_counterexample": False, "require_abstain_evidence": True,
    })


def _fixture_preflight(tasks):
    boundary = tasks["ontology_boundary"]
    valid_boundary = {
        "judgment": "typed_contrast", "term_handles": ["T0", "T1"],
        "existing_concept_handle": None, "label": "Ginger across source catalogues",
        "definition": "A reviewable shared commodity concept with source-specific statistical objects.",
        "distinction": "The CPI item and agriculture crop descriptors retain distinct measures.",
        "source_assertions": [
            {"claim": "MoSPI CPI lists Ginger as an item.", "evidence_handle": "E0",
             "support_type": "native_identity"},
            {"claim": "Kerala agriculture lists Ginger with crop measures.", "evidence_handle": "E1",
             "support_type": "native_identity"},
        ],
        "domain_prior": "Identical crop labels can name a shared commodity while measuring different outcomes.",
    }
    parsed = _parse(boundary, json.dumps(valid_boundary, ensure_ascii=False))
    if len(parsed["source_assertions"]) != 2:
        raise RuntimeError("Valid boundary fixture failed to preserve both publisher assertions.")
    invalid_boundary = dict(valid_boundary)
    invalid_boundary["source_assertions"] = [dict(item) for item in valid_boundary["source_assertions"]]
    invalid_boundary["source_assertions"][1]["evidence_handle"] = "E0"
    try:
        _parse(boundary, json.dumps(invalid_boundary, ensure_ascii=False))
    except ValueError:
        pass
    else:
        raise RuntimeError("Wrong-publisher evidence fixture was not rejected.")

    reconsideration = tasks["evidence_reconsideration"]
    valid_abstention = {
        "action": "abstain", "reason": "The new hierarchy and measure descriptors distinguish the native scopes, but do not establish a statistical relationship.",
        "missing_evidence": ["Comparable series or direct publisher definition linking these exact scopes."],
        "evidence_handles": ["E0", "E1", "E2"],
    }
    parse_response(json.dumps(valid_abstention, ensure_ascii=False), "comparison", context={
        "term_handles": reconsideration["handles"]["term_handles"],
        "evidence_handles": reconsideration["handles"]["evidence_handles"],
        "allow_counterexample": False, "require_abstain_evidence": True,
    })
    invalid_abstention = {key: value for key, value in valid_abstention.items()
                          if key != "evidence_handles"}
    try:
        parse_response(json.dumps(invalid_abstention, ensure_ascii=False), "comparison", context={
            "term_handles": reconsideration["handles"]["term_handles"],
            "evidence_handles": reconsideration["handles"]["evidence_handles"],
            "allow_counterexample": False, "require_abstain_evidence": True,
        })
    except ValueError:
        pass
    else:
        raise RuntimeError("Uncited abstention fixture was not rejected.")
    return {"boundary_valid": "pass", "wrong_publisher_citation": "rejected",
            "reconsideration_abstention_with_evidence": "pass",
            "reconsideration_abstention_without_evidence": "rejected"}


def preflight():
    if not PRIVATE_FREEZE.is_file() or not PUBLIC_FREEZE.is_file():
        raise RuntimeError("Freeze the continuation tasks before preflight.")
    frozen = json.loads(PRIVATE_FREEZE.read_text(encoding="utf-8"))
    tasks = {task_id: frozen[task_id] for task_id in TASKS}
    for task in tasks.values():
        if _sha(task["prompt"]) != task["prompt_sha256"]:
            raise RuntimeError("A frozen prompt changed.")
        schema_json = json.dumps(task["schema"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if _sha(schema_json) != task["schema_sha256"]:
            raise RuntimeError("A frozen schema changed.")
        for model in MODELS:
            measured = measure_request(model, task["prompt"], task["schema"], stage=task["stage"])
            if measured != task["budgets"][model]:
                raise RuntimeError("Exact tokenizer budget no longer matches the frozen packet.")
    fixtures = _fixture_preflight(tasks)
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        tags = json.load(response)
    installed = {item["name"]: item["digest"] for item in tags.get("models", ())}
    verify_local_model_manifest(installed)
    return {"status": "pass", "fixtures": fixtures,
            "tokenizer_budget": "exact pinned tokenizer, template, schema and request metadata",
            "model_identity": "both installed model digests match", "inference_calls": 0}


def _public_results(frozen, calls, systemic_failure):
    safe_calls = []
    for row in calls:
        call = row.get("call", {})
        parsed = row.get("parsed")
        task_id = row["task_id"]
        summary = None
        if isinstance(parsed, dict):
            cited = parsed.get("evidence_handles")
            if not isinstance(cited, list):
                cited = [item.get("evidence_handle") for item in parsed.get("source_assertions", ())
                         if isinstance(item, dict) and item.get("evidence_handle")]
            summary = {
                "decision": parsed.get("judgment", parsed.get("action")),
                "relation": parsed.get("relation"),
                "source_assertion_count": len(parsed.get("source_assertions", ())),
                "citation_count": len(set(cited)),
            }
        safe_calls.append({
            "ordinal": row["ordinal"], "model": row["model"], "task_id": task_id,
            "state": row["state"], "validation": row.get("validation"),
            "validation_error": row.get("validation_error"),
            "guard_violations": row.get("guard_violations", ()),
            "input_tokens": call.get("input_tokens"), "output_tokens": call.get("output_tokens"),
            "elapsed_s": call.get("elapsed_s"), "finish_reason": call.get("finish_reason"),
            "done": call.get("done"), "model_identity": call.get("model_identity"),
            "decision_summary": summary,
            "raw_response_sha256": _sha(row.get("raw_response", "")),
        })
    by_model = {}
    for model in frozen["models"]:
        items = [item for item in safe_calls if item["model"] == model]
        by_task = {item["task_id"]: item for item in items}
        by_model[model] = {
            "boundary_contract": by_task.get(TASKS[0], {}).get("validation"),
            "reconsideration_contract": by_task.get(TASKS[1], {}).get("validation"),
            "provisional_scores": {task_id: None for task_id in TASKS},
            "eligible": False,
            "eligibility_note": "Awaiting provisional semantic review; independent human scoring is separate.",
        }
    return {
        "contract": {"maximum_new_local_calls": 4, "calls_assigned": 4,
                     "models": frozen["models"], "tasks": list(TASKS),
                     "hosted_inference": False, "retry_policy": "No retries."},
        "calls": safe_calls,
        "runtime_accounting": {
            "calls_attempted": len(safe_calls),
            "calls_completed": sum(item.get("done") is True for item in safe_calls),
            "input_tokens": sum(item.get("input_tokens") or 0 for item in safe_calls),
            "output_tokens": sum(item.get("output_tokens") or 0 for item in safe_calls),
            "model_elapsed_s": round(sum(item.get("elapsed_s") or 0 for item in safe_calls), 3),
            "billed_usd": 0,
        },
        "model_assessment": by_model,
        "conclusion": {
            "eligible_models": [], "integrated_case_calls": 0,
            "reason": "Provisional semantic review is pending.",
            "provisional_scoring": "Implementation-run assessment only; independent human scoring not performed.",
        },
        "systemic_failure": systemic_failure,
        "private_raw_outputs": str(PRIVATE_LEDGER.relative_to(ROOT)),
        "independent_human_scoring": "not performed",
    }


def execute():
    preflight_result = preflight()
    if PRIVATE_LEDGER.exists() or PUBLIC_RESULTS.exists():
        raise RuntimeError("A continuation call ledger already exists; failed cases are never retried.")
    frozen = json.loads(PRIVATE_FREEZE.read_text(encoding="utf-8"))
    tasks = {task_id: frozen[task_id] for task_id in TASKS}
    order = ((MODELS[0], TASKS[0]), (MODELS[0], TASKS[1]),
             (MODELS[1], TASKS[0]), (MODELS[1], TASKS[1]))
    calls = []
    systemic_failure = None
    for ordinal, (model, task_id) in enumerate(order, 1):
        task = tasks[task_id]
        reservation = {"ordinal": ordinal, "model": model, "task_id": task_id,
                       "prompt_sha256": task["prompt_sha256"],
                       "schema_sha256": task["schema_sha256"],
                       "budget": task["budgets"][model], "state": "inference_reserved"}
        PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(PRIVATE_DIR, 0o700)
        with PRIVATE_LEDGER.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps(reservation, ensure_ascii=False) + "\n")
        os.chmod(PRIVATE_LEDGER, 0o600)
        try:
            call = BudgetedLocalProvider(model).for_stage(task["stage"]).propose(
                task["prompt"], task["schema"],
            )
        except Exception as error:
            row = {**reservation, "state": "provider_failure",
                   "error": f"{type(error).__name__}: {str(error)[:240]}"}
            calls.append(row)
            systemic_failure = "provider or context preflight failure; stopped without retry"
            with PRIVATE_LEDGER.open("a", encoding="utf-8") as ledger:
                ledger.write(json.dumps(row, ensure_ascii=False) + "\n")
            break
        guard_violations = tuple((call.provider_metadata or {}).get("phase9g2_guard_violations", ()))
        row = {**reservation, "state": "completed" if not guard_violations else "guard_failure",
               "call": asdict(call), "guard_violations": guard_violations,
               "raw_response": call.response}
        try:
            row["parsed"] = _parse(task, call.response)
            row["validation"] = "valid"
        except Exception as error:
            row["parsed"] = None
            row["validation"] = "rejected"
            row["validation_error"] = f"{type(error).__name__}: {str(error)[:240]}"
        calls.append(row)
        with PRIVATE_LEDGER.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.chmod(PRIVATE_LEDGER, 0o600)
        if guard_violations:
            systemic_failure = "provider or context guard failure; stopped without retry"
            break
    public = _public_results(frozen, calls, systemic_failure)
    PUBLIC_RESULTS.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"preflight": preflight_result, "results": public}


def finalize():
    if not PRIVATE_LEDGER.is_file() or not PRIVATE_FREEZE.is_file():
        raise RuntimeError("An existing frozen run and private ledger are required.")
    frozen = json.loads(PRIVATE_FREEZE.read_text(encoding="utf-8"))
    prior_review = (json.loads(PUBLIC_RESULTS.read_text(encoding="utf-8"))
                    if PUBLIC_RESULTS.is_file() else {})
    latest = {}
    for line in PRIVATE_LEDGER.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        latest[row["ordinal"]] = row
    public = _public_results(frozen, [latest[key] for key in sorted(latest)], None)
    for model, assessment in public["model_assessment"].items():
        previous = prior_review.get("model_assessment", {}).get(model, {})
        scores = previous.get("provisional_scores")
        if scores and all(isinstance(scores.get(task_id), int) for task_id in TASKS):
            assessment["provisional_scores"] = scores
            assessment["semantic_review"] = previous.get("semantic_review")
            contract_pass = all(assessment.get(key) == "valid" for key in (
                "boundary_contract", "reconsideration_contract",
            ))
            score_pass = all(scores[task_id] >= 1 for task_id in TASKS)
            total_pass = sum(scores[task_id] for task_id in TASKS) >= 3
            assessment["eligible"] = contract_pass and score_pass and total_pass
            assessment["eligibility_note"] = previous.get(
                "eligibility_note", assessment["eligibility_note"],
            )
    eligible = [model for model, assessment in public["model_assessment"].items()
                if assessment["eligible"]]
    public["conclusion"] = {
        "eligible_models": eligible, "integrated_case_calls": 0,
        "reason": ("No local model passed both frozen diagnostic tasks."
                   if not eligible else "At least one model passed the matched diagnostic gates."),
        "provisional_scoring": "Implementation-run assessment only; independent human scoring not performed.",
        "next_step": ("Prepare a two-call matched stronger-model diagnostic proposal; no hosted inference or data transfer performed."
                      if not eligible else "An eligible model may proceed only within the remaining integrated-case call cap."),
    }
    PUBLIC_RESULTS.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return public


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--freeze", action="store_true")
    actions.add_argument("--preflight", action="store_true")
    actions.add_argument("--execute", action="store_true")
    actions.add_argument("--finalize", action="store_true")
    args = parser.parse_args(argv)
    if args.freeze:
        result = freeze()
    elif args.preflight:
        result = preflight()
    elif args.execute:
        result = execute()
    else:
        result = finalize()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
