"""Execute the one frozen Phase 9D.1 M/L evaluation, with a hard 20-call ledger."""
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.axiom.discovery_statistics import (
    MONTHLY_CHANGE_PROFILE, _candidate_from_pair, qualify_pair,
    create_hypothesis_candidate, execute_analysis_plan, freeze_analysis_plan,
)
from src.axiom.discovery_verification import replay_analysis
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_agent import comparison_schema, parse_response
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_intelligence import (
    CRITIC_STAGE_INSTRUCTION, HYPOTHESIS_STAGE_INSTRUCTION,
    REFINEMENT_STAGE_INSTRUCTION, assessment_prompt, assessment_schema,
    critic_schema, refinement_schema, selection_schema, validate_assessment,
)
from src.axiom.semantic_store import (
    STORE, append_event, finish_run,
    projection_terms, save_investigation_hypothesis, save_investigation_plan, save_run,
)
from src.axiom.semantic_tools import SemanticTools
from src.discovery.model import Ollama


PRIVATE = ROOT / ".axiom" / "phase9d1"
FREEZE_PATH = PRIVATE / "frozen_inputs.json"
RUNTIME_PATH = PRIVATE / "runtime.jsonl"
OUT = ROOT / "artifacts" / "phase9d1"
PUBLIC_MODELS = {"qwen3:8b-q4_K_M", "qwen2.5:7b-instruct-q4_K_M"}
MAX_CALLS = 20
CONFIG = {"num_ctx": 8192, "num_predict": 1024, "temperature": 0,
          "seed": 719, "timeout": 180}


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return sha256(value.encode("utf-8") if isinstance(value, str) else _canonical(value).encode()).hexdigest()


def _append(path, row):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(_canonical(row) + "\n")
        stream.flush()
        import os
        os.fsync(stream.fileno())


def _reservations():
    if not RUNTIME_PATH.exists():
        return 0
    return sum(1 for line in RUNTIME_PATH.read_text(encoding="utf-8").splitlines()
               if json.loads(line).get("event") == "reserved")


def _call(provider, *, experiment, case_id, condition, model, prompt, schema, ordinal_base):
    ordinal = _reservations() + 1
    if ordinal > MAX_CALLS or ordinal > ordinal_base:
        raise RuntimeError("Phase 9D.1 hard local inference ceiling reached.")
    request = {
        "event": "reserved", "ordinal": ordinal,
        "experiment": experiment, "case_id": case_id, "condition": condition,
        "model": model, "prompt": prompt, "schema": schema,
        "prompt_sha256": _digest(prompt), "schema_sha256": _digest(schema),
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    _append(RUNTIME_PATH, request)
    raw = None
    parsed = None
    metrics = {}
    try:
        result = provider.propose(prompt, schema)
        raw = result.response
        metrics = {key: getattr(result, key, None) for key in (
            "input_tokens", "output_tokens", "elapsed_s", "billed_usd",
        )}
        try:
            parsed = json.loads(raw)
            status, error = "response_received", None
        except Exception as exc:
            status, error = "response_parse_failed", f"{type(exc).__name__}: {str(exc)[:300]}"
    except Exception as exc:  # failed inference consumes the reserved ordinal
        status, error = "provider_call_failed", f"{type(exc).__name__}: {str(exc)[:300]}"
    record = {
        "event": "result", "ordinal": ordinal, "experiment": experiment,
        "case_id": case_id, "condition": condition, "model": model,
        "status": status, "raw_response": raw, "parsed_response": parsed,
        "error": error, "metrics": metrics,
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    _append(RUNTIME_PATH, record)
    return record


def _verify_freeze(frozen):
    public = json.loads((OUT / "experiment_freeze.json").read_text(encoding="utf-8"))
    expected = public.get("freeze_sha256")
    actual = _digest(frozen)
    if not expected or actual != expected:
        raise RuntimeError("Frozen packet digest mismatch; no inference performed.")
    for path, digest in public.get("code_sha256", {}).items():
        if not (ROOT / path).is_file() or sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Frozen implementation changed at {path}; no inference performed.")
    if any(item["model"] not in PUBLIC_MODELS
           for case in frozen["M"]["cases"] for item in case["conditions"].values()):
        raise RuntimeError("Frozen model identity is outside the local approved comparison set.")
    return expected


def _run_m(frozen, providers, records):
    rubric = frozen["M"]["scoring_rubric"]
    rubric_by_case = rubric["case_criteria"]
    for case in frozen["M"]["cases"]:
        for condition in ("qwen3_legacy", "qwen3_redesigned", "qwen25_redesigned"):
            spec = case["conditions"][condition]
            model = spec["model"]
            call = _call(
                providers[model], experiment="M", case_id=case["case_id"],
                condition=condition, model=model, prompt=spec["prompt"],
                schema=spec["schema"], ordinal_base=12,
            )
            parsed = call["parsed_response"]
            valid, reason = False, "call_failed"
            if parsed is not None and condition == "qwen3_legacy":
                try:
                    parsed = parse_response(call["raw_response"], "comparison", context={
                        "term_handles": case["term_handles"],
                        "evidence_handles": case["evidence_handles"],
                        "allow_counterexample": True,
                    })
                    valid, reason = True, "legacy_schema_parse_valid"
                except (ValueError, KeyError, TypeError):
                    valid, reason = False, "legacy_parse_rejected"
            elif parsed is not None:
                valid, reason = validate_assessment(
                    parsed, case["term_handles"], case["evidence_handles"],
                    case["document_handles"], outcome_seen=False,
                )
            record = {
                "experiment": "M", "case_id": case["case_id"], "condition": condition,
                "model": model, "model_digest": frozen["models"]["runtime"]["models"][model]["digest"],
                "ordinal": call["ordinal"], "status": call["status"],
                "error": call.get("error"),
                "parse_valid": bool(valid), "parse_disposition": reason,
                "response": parsed if isinstance(parsed, dict) else call["parsed_response"],
                "metrics": call["metrics"],
                "frozen_packet_sha256": _digest(case),
                "provisional_scoring_case_criterion": rubric_by_case[case["case_id"]],
                "independent_human_score": None,
            }
            records.append(record)


def _term_index(projection_id):
    return {item["id"]: item for item in projection_terms(projection_id, STORE)}


def _term_by_id(index, term_id):
    try:
        return index[term_id]
    except KeyError as error:
        raise RuntimeError("A frozen candidate term no longer exists in the pinned projection.") from error


def _candidate_by_id(projection_id, candidate_id):
    graph = NativeSemanticGraph(projection_id, path=STORE)
    for item in graph.investigations():
        if item.id == candidate_id:
            return item
    raise RuntimeError("Frozen coverage candidate is absent from the local ledger.")


def _selected_candidate_clone(coverage_candidate, *, run_id, projection_id,
                              selected_by, selection_reason, evidence_query,
                              freeze_hash, catalogue, hypothesis=None):
    left, right = coverage_candidate.left, coverage_candidate.right
    _, _, _, qualification = qualify_pair(left, right, catalogue=catalogue)
    lineage = {
        "method": "agent_selected_coverage" if hypothesis is None else "agent_hypothesis",
        "selected_by": selected_by,
        "selection_reason": selection_reason[:320],
        "coverage_candidate_id": coverage_candidate.id,
        "coverage_run_id": coverage_candidate.run_id,
        "evidence_query": evidence_query[:160],
        "frozen_experiment_sha256": freeze_hash,
        "numeric_values_read_for_selection": False,
    }
    if hypothesis is not None:
        return create_hypothesis_candidate(
            projection_id, run_id, left, right, hypothesis, lineage,
            path=STORE, catalogue=catalogue,
        )
    return _candidate_from_pair(
        projection_id, run_id, "coverage_screen", left, right,
        qualification, lineage,
    )


def _compact_analysis(plan, outcome, replay):
    lag_results = []
    for item in outcome.get("lag_results", ()):
        lag_results.append({key: item.get(key) for key in (
            "lag_months", "status", "usable_paired_changes", "pearson",
        )})
    return {
        "plan": {key: plan.get(key) for key in (
            "id", "status", "profile_id", "window", "start", "end", "vintage_policy",
            "lag_convention", "expected_months", "minimum_usable_changes",
        )},
        "outcome": {
            "status": outcome.get("status"), "profile_id": outcome.get("profile_id"),
            "window": outcome.get("window"), "coverage": outcome.get("coverage"),
            "lag_results": lag_results, "half_windows": outcome.get("half_windows", ()),
            "publication_vintage": outcome.get("publication_vintage"),
            "interpretation_limits": outcome.get("interpretation_limits", ()),
        },
        "replay": {key: replay.get(key) for key in (
            "status", "replay_verified", "source_verified", "fully_verified",
            "operand_exact", "transformation_exact", "pearson_max_abs_difference",
            "checks",
        )},
        "raw_operands_shared_with_agent": False,
    }


def _execute_frozen_plan(candidate, plan, *, run_id, topic, role):
    if plan.get("status") == "frozen":
        outcome = execute_analysis_plan(plan, catalogue=EconomicCatalogue(), path=STORE,
                                        verify_sources=True)
        replay = replay_analysis(plan, outcome, catalogue=EconomicCatalogue())
    else:
        outcome = execute_analysis_plan(plan, catalogue=EconomicCatalogue(), path=STORE,
                                        verify_sources=True)
        replay = {"status": "not_run_blocked_plan", "replay_verified": False,
                  "source_verified": False, "fully_verified": False}
    save_investigation_plan(plan["id"], candidate.id, plan, outcome, replay, STORE)
    append_event(run_id, "analysis_result", {
        "candidate_id": candidate.id, "role": role,
        "summary": _compact_analysis(plan, outcome, replay),
    }, STORE)
    return plan, outcome, replay


def _coverage_fallback(run_id, topic_name, candidates):
    candidate = next((item for item in candidates if item.status == "eligible"), None)
    if candidate is None and candidates:
        candidate = candidates[0]
    if candidate is None:
        return None
    plan = freeze_analysis_plan(candidate, catalogue=EconomicCatalogue())
    append_event(run_id, "analysis_plan_frozen", {
        "candidate_id": candidate.id, "role": "coverage_fallback", "plan": plan,
        "plan_precedes_outcome_read": True,
    }, STORE)
    if plan.get("status") == "frozen":
        result = _execute_frozen_plan(candidate, plan, run_id=run_id,
                                      topic=topic_name, role="coverage_fallback")
    else:
        outcome = execute_analysis_plan(plan, catalogue=EconomicCatalogue(), path=STORE,
                                        verify_sources=True)
        replay = {"status": "not_run_blocked_plan", "replay_verified": False,
                  "source_verified": False, "fully_verified": False}
        save_investigation_plan(plan["id"], candidate.id, plan, outcome, replay, STORE)
        result = (plan, outcome, replay)
    compact = _compact_analysis(*result)
    append_event(run_id, "coverage_fallback_result", {
        "candidate_id": candidate.id, "summary": compact,
        "selection_policy": "first eligible in frozen coverage order; otherwise first blocked",
    }, STORE)
    return {"candidate_id": candidate.id, "summary": compact}


def _coverage_candidates_without_recall_pair(candidates, excluded_ids):
    excluded = set(excluded_ids)
    return tuple(item for item in candidates if item.id not in excluded)


def _coverage_comparator(candidates):
    return next((item for item in candidates if item.status == "eligible"),
                candidates[0] if candidates else None)


def _proposal_with_assessment_concepts(proposal, assessment_concepts):
    """Bind relation-level N handles to the assessment's canonical concept definitions."""
    endpoints = (proposal.get("subject"), proposal.get("object"))
    referenced = {value for value in endpoints
                  if isinstance(value, str) and value.startswith("N")}
    if not referenced:
        return dict(proposal)
    concepts = list(assessment_concepts)
    by_handle = {item.get("concept_handle"): item for item in concepts if isinstance(item, dict)}
    if not referenced <= set(by_handle):
        raise ValueError("Relation references a concept absent from the assessment definition set.")
    nested = proposal.get("concepts", ())
    for item in nested:
        handle = item.get("concept_handle") if isinstance(item, dict) else None
        if handle not in by_handle or item != by_handle[handle]:
            raise ValueError("Relation-level concept definition conflicts with its assessment definition.")
    return {**proposal, "concepts": concepts}


def _register_selected_pair(tools, candidate, term_index):
    ids = tuple(candidate.selection_lineage.get("source_term_ids", ()))
    if len(ids) != 2:
        raise RuntimeError("Selected candidate does not preserve two source-term identities.")
    descriptors, term_views = [], []
    ordered = []
    for binding in (candidate.left, candidate.right):
        term_id = next((identity for identity in ids
                        if _term_by_id(term_index, identity)["dataset"] == binding.dataset
                        and _term_by_id(term_index, identity)["code"] == binding.selector.get("code")), None)
        if term_id is None:
            raise RuntimeError("Candidate binding cannot be reattached to its exact source term.")
        ordered.append((term_id, binding))
    for ordinal, (term_id, binding) in enumerate(ordered):
        tools.register_external_handle("term", f"T{ordinal}", term_id)
        tools.register_external_handle(
            "binding", f"B{ordinal}",
            (binding.dataset, binding.series_id, binding.capture_id),
        )
    for ordinal, (term_id, binding) in enumerate(ordered):
        term_handle, binding_handle = f"T{ordinal}", f"B{ordinal}"
        term_view = tools.execute("inspect_term", {"term_handle": term_handle})
        descriptor = tools.execute("inspect_binding", {"binding_handle": binding_handle})
        term_views.append(tools.model_view(term_view))
        descriptors.append(tools.model_view(descriptor))
    return tuple(item[0] for item in ordered), term_views, descriptors


def _compile_proposals(tools, proposals, run_id, assessment_concepts=()):
    results = []
    for proposal in proposals[:2]:
        try:
            compiled = _proposal_with_assessment_concepts(proposal, assessment_concepts)
            result = tools.execute("propose", compiled)
        except (ValueError, KeyError, TypeError) as error:
            result = {"error": type(error).__name__, "detail": str(error)[:240]}
        results.append(result)
        append_event(run_id, "semantic_proposal_disposition", {
            "result": result,
            "publication_authority": "human_only",
            "automatic_graph_mutation": False,
        }, STORE)
    return results


def _run_l_topic(topic, providers, freeze_hash, frozen, term_index, records):
    topic_name = topic["topic"]
    primary = frozen["models"]["primary"]
    coverage_candidates = [_candidate_by_id(frozen["projection_id"], item["candidate_id"])
                           for item in topic["candidates"]]
    excluded_recall_ids = set(topic["excluded_retrieval_recall_pair_candidates"])
    coverage_pool = _coverage_candidates_without_recall_pair(
        coverage_candidates, excluded_recall_ids,
    )
    menu_by_alias = {item["alias"]: item for item in topic["candidates"]}
    run_id = "run:phase9d1-agent-" + topic_name + "-" + uuid.uuid4().hex
    save_run(run_id, frozen["projection_id"], "targeted", {
        "primary_model": primary, "model_digest": frozen["models"]["runtime"]["models"][primary]["digest"],
        "workflow": "bidirectional_semantic_statistical", "frozen_experiment_sha256": freeze_hash,
        "temperature": 0, "seed": 719, "num_ctx": 8192, "num_predict": 1024,
    }, {"max_inference_calls": 4, "max_semantic_tool_calls": 12,
        "max_pair_attempts": 24, "max_lag_tests": 72}, STORE)
    append_event(run_id, "frontier_snapshot", {
        "topic": topic_name, "coverage_run_id": topic["coverage_run_id"],
        "frontier": topic["frontier"], "candidate_aliases": sorted(menu_by_alias),
        "candidate_count": topic["candidate_count"], "coverage_only_graph_mutated": topic["coverage_graph_mutated"],
        "historical_recall_pair_masked_from_model_menu": len(topic["excluded_retrieval_recall_pair_candidates"]),
        "historical_recall_pair_masked_from_coverage_comparator": len(topic["excluded_retrieval_recall_pair_candidates"]),
    }, STORE)
    status = "partial"
    trace = {"topic": topic_name, "run_id": run_id, "model": primary,
             "coverage_run_id": topic["coverage_run_id"], "calls": [], "tool_calls": 0}

    selection_call = _call(
        providers[primary], experiment="L", case_id=topic_name,
        condition="agent_candidate_selection", model=primary,
        prompt=topic["selection_prompt"], schema=topic["selection_schema"], ordinal_base=20,
    )
    selection = selection_call["parsed_response"]
    trace["calls"].append({"ordinal": selection_call["ordinal"], "stage": "selection",
                           "status": selection_call["status"], "error": selection_call.get("error"),
                           "response": selection})
    valid_selection = isinstance(selection, dict) and (
        (selection.get("action") == "select_candidate"
         and selection.get("candidate") in menu_by_alias)
        or (selection.get("action") == "abstain" and selection.get("candidate") == "none")
    )
    if not valid_selection:
        append_event(run_id, "agent_selection_failure", {"reason": "invalid_or_missing_candidate_alias"}, STORE)
        trace["coverage_only_result"] = _coverage_fallback(run_id, topic_name, coverage_pool)
        finish_run(run_id, "partial", "Agent selection failed; no retries.", STORE)
        trace["status"] = "selection_failed"
        trace["tool_calls"] = 0
        records.append(trace)
        return trace
    if selection.get("action") == "abstain":
        append_event(run_id, "agent_abstention", selection, STORE)
        trace["coverage_only_result"] = _coverage_fallback(run_id, topic_name, coverage_pool)
        finish_run(run_id, "complete", "Agent abstained; no candidate investigated.", STORE)
        trace["status"] = "agent_abstained"
        records.append(trace)
        return trace

    chosen_alias = selection["candidate"]
    menu_entry = menu_by_alias[chosen_alias]
    coverage_candidate = next(item for item in coverage_candidates if item.id == menu_entry["candidate_id"])
    append_event(run_id, "agent_candidate_selected", {
        "alias": chosen_alias, "candidate_id": coverage_candidate.id,
        "reason": selection.get("reason", ""),
        "evidence_query": selection.get("evidence_query", ""),
        "unvisited_question": selection.get("unvisited_question", ""),
        "selected_by": "model", "coverage_run_id": topic["coverage_run_id"],
        "frozen_packet_sha256": _digest(topic),
    }, STORE)

    tools = SemanticTools(NativeSemanticGraph(frozen["projection_id"], path=STORE), run_id,
                          path=STORE, max_tool_calls=12)
    term_ids, term_views, binding_views = _register_selected_pair(tools, coverage_candidate, term_index)
    requested = selection.get("evidence_query", "").strip()
    document_packet = {"matches": (), "status": "not_requested"}
    if requested:
        document_packet = tools.execute("search_documents", {"query": requested[:160], "limit": 3})
    document_handles = tuple(item["document_handle"] for item in document_packet.get("matches", ()))
    evidence_handles = tuple(tools.known_handles("evidence"))
    hypothesis_packet = {
        "topic": topic_name,
        "selected_candidate": {"alias": chosen_alias, "candidate_id": coverage_candidate.id,
                               "menu_entry": menu_entry},
        "source_terms": term_views,
        "exact_binding_descriptors": binding_views,
        "requested_official_documents": document_packet,
        "available_citations": {"catalogue_evidence": evidence_handles,
                                 "document_excerpts": document_handles},
        "analysis_profile": asdict(MONTHLY_CHANGE_PROFILE),
        "selection_order": "selection and hypothesis precede any numeric observations",
    }
    assessment = None
    assessment_call = None
    if tools.calls <= 12:
        assessment_schema_value = assessment_schema(
            ("T0", "T1"), evidence_handles, document_handles,
        )
        assessment_call = _call(
            providers[primary], experiment="L", case_id=topic_name,
            condition="pre_outcome_hypothesis", model=primary,
            prompt=HYPOTHESIS_STAGE_INSTRUCTION + _canonical(hypothesis_packet),
            schema=assessment_schema_value, ordinal_base=20,
        )
        assessment = assessment_call["parsed_response"]
        valid, validation = validate_assessment(
            assessment, ("T0", "T1"), evidence_handles,
            document_handles, outcome_seen=False,
        ) if assessment is not None else (False, "call_failed")
        trace["calls"].append({"ordinal": assessment_call["ordinal"], "stage": "pre_outcome_hypothesis",
                               "status": assessment_call["status"], "error": assessment_call.get("error"),
                               "parse_valid": valid,
                               "validation": validation, "response": assessment})
    else:
        valid, validation = False, "tool_budget_exhausted_before_hypothesis"
    trace["tool_calls"] = tools.calls
    trace["selection"] = {key: selection.get(key) for key in (
        "action", "candidate", "reason", "evidence_query", "evidence_reason", "unvisited_question",
    )}
    trace["requested_document_evidence"] = document_packet
    trace["selected_candidate_id"] = coverage_candidate.id
    trace["selected_candidate"] = menu_entry
    trace["excluded_recall_candidate_ids"] = sorted(excluded_recall_ids)
    trace["pre_outcome_hypothesis"] = assessment
    trace["pre_outcome_hypothesis_valid"] = valid

    hypothesis = None
    agent_candidate = None
    if valid and assessment is not None:
        mech, stats = assessment["mechanism"], assessment["statistical_hypothesis"]
        has_hypothesis = mech["status"] in {"proposed", "blocked"} or stats["status"] in {"proposed", "blocked"}
        if has_hypothesis:
            hypothesis = {
                "id": "hypothesis:" + _digest((run_id, topic_name, assessment_call["prompt_sha256"] if "prompt_sha256" in assessment_call else assessment["interpretation"])),
                "status": "proposed" if "proposed" in {mech["status"], stats["status"]} else "blocked",
                "decision_type": assessment["decision_type"],
                "interpretation": assessment["interpretation"],
                "concepts": assessment["concepts"],
                "source_interpretations": assessment["source_interpretations"],
                "domain_priors": assessment["domain_priors"],
                "mechanism": mech,
                "statistical_hypothesis": stats,
                "missing_evidence": assessment["missing_evidence"],
                "evidence_lineage": {"catalogue_handles": evidence_handles,
                                     "document_handles": document_handles,
                                     "requested_query": requested,
                                     "new_document_count": sum(item.get("new_document_evidence", False)
                                                                for item in document_packet.get("matches", ()))},
                "formed_before_outcome": True,
                "provisional_only": True,
            }
            save_investigation_hypothesis(
                hypothesis, run_id=run_id, projection_id=frozen["projection_id"],
                status=hypothesis["status"], path=STORE,
            )
            append_event(run_id, "model_hypothesis", hypothesis, STORE)
            agent_candidate = _selected_candidate_clone(
                coverage_candidate, run_id=run_id, projection_id=frozen["projection_id"],
                selected_by="model", selection_reason=selection.get("reason", ""),
                evidence_query=requested, freeze_hash=freeze_hash,
                catalogue=EconomicCatalogue(), hypothesis=hypothesis,
            )
        if assessment["semantic_proposals"]:
            proposal_results = _compile_proposals(
                tools, assessment["semantic_proposals"], run_id, assessment["concepts"],
            )
            trace["semantic_proposal_results"] = proposal_results
    if agent_candidate is None:
        agent_candidate = _selected_candidate_clone(
            coverage_candidate, run_id=run_id, projection_id=frozen["projection_id"],
            selected_by="model", selection_reason=selection.get("reason", ""),
            evidence_query=requested, freeze_hash=freeze_hash,
            catalogue=EconomicCatalogue(), hypothesis=None,
        )

    append_event(run_id, "candidate_authority_boundary", {
        "candidate_id": agent_candidate.id,
        "origin": agent_candidate.origin,
        "semantic_authority": agent_candidate.semantic_authority,
        "hypothesis_id": agent_candidate.hypothesis_id,
        "claim_id": agent_candidate.claim_id,
        "no_authoritative_graph_mutation": True,
    }, STORE)

    comparator_candidate = _coverage_comparator(coverage_pool)
    if comparator_candidate is not None:
        append_event(run_id, "coverage_comparator_selected", {
            "candidate_id": comparator_candidate.id,
            "origin": comparator_candidate.origin,
            "policy": "first eligible in frozen coverage order after recall-only pair exclusion; otherwise first blocked",
            "selected_by": "deterministic_coverage_comparator",
            "coverage_run_id": topic["coverage_run_id"],
            "excluded_recall_candidate_count": len(excluded_recall_ids),
        }, STORE)
    comparator_menu_entry = next((item for item in topic["candidates"]
                                  if comparator_candidate and item["candidate_id"] == comparator_candidate.id), None)

    plans = {}
    if hypothesis is not None and hypothesis.get("status") == "blocked":
        plans["agent"] = {
            "id": "analysis-plan:" + _digest((agent_candidate.id, "model_hypothesis_blocked")),
            "candidate_id": agent_candidate.id,
            "status": "blocked",
            "profile_id": agent_candidate.profile_id,
            "blockers": tuple(dict.fromkeys(("model_hypothesis_blocked",
                                               *hypothesis.get("missing_evidence", ()),
                                               *hypothesis["mechanism"].get("evidence_gaps", ())))),
        }
    else:
        plans["agent"] = freeze_analysis_plan(agent_candidate, catalogue=EconomicCatalogue())
    if comparator_candidate is not None:
        plans["coverage"] = freeze_analysis_plan(comparator_candidate, catalogue=EconomicCatalogue())
    for role, plan in plans.items():
        append_event(run_id, "analysis_plan_frozen", {
            "candidate_id": plan.get("candidate_id"), "role": role, "plan": plan,
            "plan_precedes_all_outcome_reads": True,
        }, STORE)
    # Freeze the comparator and model-selected plans before either reads numeric values.
    results = {}
    results["agent"] = _execute_frozen_plan(
        agent_candidate, plans["agent"], run_id=run_id, topic=topic_name, role="agent",
    )
    if comparator_candidate is not None:
        results["coverage"] = _execute_frozen_plan(
            comparator_candidate, plans["coverage"], run_id=run_id,
            topic=topic_name, role="coverage",
        )

    agent_summary = _compact_analysis(*results["agent"])
    coverage_summary = _compact_analysis(*results["coverage"]) if "coverage" in results else None
    followup_handles = tuple(dict.fromkeys((*tools.known_handles("evidence"), *document_handles)))
    refinement = None
    refine_call = _call(
        providers[primary], experiment="L", case_id=topic_name,
        condition="post_outcome_refinement", model=primary,
        prompt=REFINEMENT_STAGE_INSTRUCTION + _canonical({
            "topic": topic_name, "selection": trace["selection"],
            "selected_candidate": trace["selected_candidate"],
            "coverage_comparator_candidate": comparator_menu_entry,
            "pre_outcome_hypothesis": assessment,
            "agent_analysis": agent_summary,
            "coverage_comparator_analysis": coverage_summary,
            "hypothesis_id": hypothesis.get("id") if hypothesis else None,
            "outcome_was_not_in_pre_outcome_packet": True,
        }),
        schema=refinement_schema(followup_handles), ordinal_base=20,
    )
    refinement = refine_call["parsed_response"]
    refinement_valid = isinstance(refinement, dict) and set(refinement.get("evidence_handles", ())) <= set(followup_handles)
    trace["calls"].append({"ordinal": refine_call["ordinal"], "stage": "post_outcome_refinement",
                           "status": refine_call["status"], "error": refine_call.get("error"),
                           "parse_valid": refinement_valid,
                           "response": refinement})
    if isinstance(refinement, dict) and refinement.get("evidence_query", "").strip():
        followup_docs = tools.execute("search_documents", {
            "query": refinement["evidence_query"][:160], "limit": 3,
        })
        trace["followup_document_evidence"] = followup_docs
    else:
        followup_docs = {"matches": (), "status": "not_requested"}
    new_doc_handles = tuple(item["document_handle"] for item in followup_docs.get("matches", ()))
    all_citations = tuple(dict.fromkeys((*tools.known_handles("evidence"), *document_handles, *new_doc_handles)))
    critic_call = _call(
        providers[primary], experiment="L", case_id=topic_name,
        condition="independent_critic", model=primary,
        prompt=CRITIC_STAGE_INSTRUCTION + _canonical({
            "topic": topic_name, "selection": trace["selection"],
            "selected_candidate": trace["selected_candidate"],
            "coverage_comparator_candidate": comparator_menu_entry,
            "pre_outcome_hypothesis": assessment,
            "analysis": agent_summary, "coverage_comparator": coverage_summary,
            "post_outcome_refinement": refinement,
            "followup_document_evidence": followup_docs,
            "draft_semantic_proposals": trace.get("semantic_proposal_results", ()),
            "publication_status": "human review required; no graph publication occurred",
        }),
        schema=critic_schema(all_citations), ordinal_base=20,
    )
    critique = critic_call["parsed_response"]
    critic_valid = isinstance(critique, dict) and set(critique.get("source_evidence_handles", ())) <= set(all_citations)
    trace["calls"].append({"ordinal": critic_call["ordinal"], "stage": "critic",
                           "status": critic_call["status"], "error": critic_call.get("error"),
                           "parse_valid": critic_valid,
                           "response": critique})
    trace["agent_analysis"] = agent_summary
    trace["coverage_comparator_analysis"] = coverage_summary
    trace["coverage_comparator_candidate"] = comparator_menu_entry
    trace["post_outcome_refinement"] = refinement
    trace["critique"] = critique
    trace["tool_calls"] = tools.calls
    trace["hypothesis_id"] = hypothesis.get("id") if hypothesis else None
    trace["agent_candidate_id"] = agent_candidate.id
    trace["agent_candidate_origin"] = agent_candidate.origin
    trace["semantic_authority"] = agent_candidate.semantic_authority
    trace["value_of_agency"] = {
        "selected_candidate_differs_from_coverage_order": bool(comparator_candidate and (
            agent_candidate.left != comparator_candidate.left
            or agent_candidate.right != comparator_candidate.right)),
        "agent_requested_new_official_evidence": any(
            item.get("new_document_evidence", False) for item in document_packet.get("matches", ())
        ),
        "agent_used_document_evidence": bool(assessment and any(
            set(statement.get("evidence_handles", ())) & set(document_handles)
            for statement in assessment.get("source_interpretations", ())
        ) or assessment and set(assessment.get("mechanism", {}).get("source_evidence_handles", ()))
        & set(document_handles)),
        "agent_generated_hypothesis": hypothesis is not None,
        "statistics_motivated_nontrivial_refinement": bool(
            isinstance(refinement, dict) and refinement.get("disposition") in {
                "refine_hypothesis", "alternative_hypothesis", "request_evidence",
            } and refinement.get("change_rationale", "").strip()
        ),
    }
    trace["status"] = "workflow_executed" if len(trace["calls"]) == 4 else "partial"
    append_event(run_id, "integrated_workflow_summary", trace, STORE)
    finish_run(run_id, trace["status"],
               f"calls={len(trace['calls'])}; tool_calls={tools.calls}; critic_valid={critic_valid}", STORE)
    records.append(trace)
    return trace


def _write_public(records):
    OUT.mkdir(parents=True, exist_ok=True)
    model_rows = [item for item in records if item.get("experiment") == "M"]
    trace_rows = [item for item in records if item.get("topic")]
    (OUT / "model_comparison.jsonl").write_text(
        "".join(_canonical(item) + "\n" for item in model_rows), encoding="utf-8",
    )
    def sanitize_document_result(result):
        if not isinstance(result, dict):
            return result
        return {
            key: value for key, value in result.items() if key != "matches"
        } | {"matches": [{
            key: item.get(key) for key in (
                "document_handle", "source", "source_sha256", "extraction_sha256",
                "locator", "authority", "new_document_evidence",
            )
        } | {"novelty_vs_packet": {
            "additional_term_count": item.get("novelty_vs_packet", {}).get("additional_term_count"),
            "basis": item.get("novelty_vs_packet", {}).get("basis"),
        }} for item in result.get("matches", ())]}
    public_traces = []
    for item in trace_rows:
        clean = dict(item)
        for key in ("requested_document_evidence", "followup_document_evidence"):
            if key in clean:
                clean[key] = sanitize_document_result(clean[key])
        public_traces.append(clean)
    (OUT / "agent_traces.jsonl").write_text(
        "".join(_canonical(item) + "\n" for item in public_traces), encoding="utf-8",
    )
    summary = {
        "freeze_sha256": json.loads((OUT / "experiment_freeze.json").read_text())["freeze_sha256"],
        "calls_reserved": _reservations(),
        "M_expected_calls": 12, "M_records": len(model_rows),
        "M_parse_valid": sum(item.get("parse_valid", False) for item in model_rows),
        "L_expected_calls": 8, "L_topics_completed": len(trace_rows),
        "L_topic_statuses": {item["topic"]: item.get("status") for item in trace_rows},
        "independent_human_scoring": "not available; responses are provisional developer assessment only",
        "reviewer_selected_hidden_family": "not available; rice is a declared additional family, not a hidden holdout",
        "raw_operands_in_public_trace": False,
        "raw_model_prompts_or_source_packets_in_public_trace": False,
        "private_runtime_ledger": ".axiom/phase9d1/runtime.jsonl",
        "public_trace_paths": ["artifacts/phase9d1/model_comparison.jsonl",
                               "artifacts/phase9d1/agent_traces.jsonl"],
    }
    (OUT / "execution_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

    # A blind scoring packet separates actual responses from their model/condition key.
    by_key = {}
    for item in model_rows:
        case_id, condition = item["case_id"], item["condition"]
        response_id = "R" + _digest((case_id, condition))[:10]
        by_key[response_id] = {"case_id": case_id, "condition": condition, "model": item["model"]}
    packet = [{"response_id": "R" + _digest((item["case_id"], item["condition"]))[:10],
               "case_id": item["case_id"], "parse_valid": item.get("parse_valid"),
               "response": item.get("response")}
              for item in model_rows]
    packet.sort(key=lambda row: _digest(row["response_id"]))
    (OUT / "blind_score_packet.json").write_text(json.dumps({
        "instructions": "Score each response independently against the frozen case rubric. Do not infer model or condition from response style. Human evaluator unavailable during this run.",
        "responses": packet,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    public_rubric = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))["M"]["scoring_rubric"]
    (OUT / "scoring_rubric.json").write_text(json.dumps(public_rubric, ensure_ascii=False, indent=2) + "\n")
    (PRIVATE / "blind_score_key.json").write_text(json.dumps(by_key, indent=2) + "\n")
    return summary


def main():
    if not FREEZE_PATH.is_file() or not (OUT / "experiment_freeze.json").is_file():
        raise SystemExit("Run scripts/phase9d1/freeze_experiments.py and review its zero-call output first.")
    if RUNTIME_PATH.exists():
        raise SystemExit("A runtime ledger already exists; refusing retries or a second inference campaign.")
    frozen = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
    freeze_hash = _verify_freeze(frozen)
    from scripts.phase9d1.freeze_experiments import _runtime_inventory
    actual = _runtime_inventory()
    expected_models = frozen["models"]["runtime"]["models"]
    if any(actual["models"][name]["digest"] != expected_models[name]["digest"]
           for name in expected_models):
        raise SystemExit("The local Ollama model digest changed after freeze; no inference performed.")
    providers = {name: Ollama(name, **CONFIG) for name in PUBLIC_MODELS}
    results = []
    _run_m(frozen, providers, results)
    term_index = _term_index(frozen["projection_id"])
    for topic in frozen["L"]["topics"]:
        _run_l_topic(topic, providers, freeze_hash, frozen, term_index, results)
    if _reservations() > MAX_CALLS:
        raise AssertionError("Local runtime inference limit exceeded.")
    summary = _write_public(results)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
