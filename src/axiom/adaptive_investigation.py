"""Bounded inquiry over native bindings, registered statistical tools and verified receipts."""
from dataclasses import asdict
from itertools import combinations
import json
from time import perf_counter
from uuid import uuid4

from src.axiom import methodology
from src.axiom.data import QueryError
from src.axiom.discovery_statistics import (
    CPI_DES_CROSS_SOURCE_PROFILE, CPI_WPI_CROSS_SOURCE_PROFILE, MONTHLY_CHANGE_PROFILE,
    PROFILES, SHORT_INDEX_PROFILE, create_coverage_candidate, qualify_pair, run_investigation,
)
from src.axiom.discovery_verification import replay_analysis
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.economic_model import Geography
from src.axiom.graph_neighborhood import graph_neighborhood
from src.axiom.investigation_runtime import LocalInvestigator
from src.axiom.semantic_bridge import PRIMARY_MODEL, exact_choice
from src.axiom.semantic_contracts import NativeBinding, canonical, digest
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import (
    append_event, finish_run, graph_version, reader, save_run, lookup_term,
)
from src.axiom.semantic_tools import SemanticTools

MAX_ACTIONS = 2
MAX_MODEL_CALLS = 3
EXPLORATORY = "Descriptive evidence from the named captures. No substitution, cause, or forecast is established."


def _scope_code(code):
    dataset, native_code, area = code.split(":", 2)
    geography = Geography("national", ("India",)) if area == "India" else Geography(
        "state_or_ut", ("India", area))
    return dataset, native_code, geography


def _endpoint(graph, code, handle):
    dataset, native_code, area = _scope_code(code)
    with reader(graph.path) as db:
        rows = db.execute("SELECT id FROM source_term WHERE projection_id=? AND dataset=? AND code=?",
                          (graph.projection_id, dataset, native_code)).fetchall()
    if len(rows) != 1:
        raise QueryError(f"The native term is unavailable or ambiguous: {code}")
    term_id = rows[0]["id"]
    items, offset = graph.bindings(
        term_id, area=area, measure="price" if dataset == "kerala_des" else "index",
        population="Combined" if dataset == "cpi" else None,
        native_edition="Current" if dataset == "cpi" else None,
        base_year="2024" if dataset == "cpi" else None, frequency="monthly",
    )
    if len(items) != 1 or offset is not None:
        raise QueryError(f"The scope must resolve one native monthly price or index: {code}")
    binding, series = graph.binding(dataset, items[0].series_id, items[0].capture_id)
    coverage = graph.catalogue.coverage(series, capture=binding.capture_id)
    if not coverage.observed:
        raise QueryError(f"No native observations: {code}")
    return {"handle": handle, "term_id": term_id, "binding": asdict(binding),
            "metadata": {key: getattr(series, key) for key in (
                "label", "measure", "unit", "geography", "frequency", "calendar", "native_edition",
                "population", "base_year", "transaction_stage", "dataset")},
            "observed": len(coverage.observed), "last_period": coverage.observed[-1]}


def _qualification(left, right, catalogue):
    a, b = NativeBinding(**left["binding"]), NativeBinding(**right["binding"])
    if a.dataset == b.dataset == "cpi":
        profile = SHORT_INDEX_PROFILE
    elif (a.dataset, b.dataset) == ("cpi", "kerala_des"):
        profile = CPI_DES_CROSS_SOURCE_PROFILE
    elif (a.dataset, b.dataset) == ("cpi", "wpi"):
        profile = CPI_WPI_CROSS_SOURCE_PROFILE
    else:
        profile = MONTHLY_CHANGE_PROFILE
    _, _, _, qualification = qualify_pair(a, b, profile=profile, catalogue=catalogue)
    if qualification["eligible"] and profile == SHORT_INDEX_PROFILE:
        *_, longer = qualify_pair(a, b, profile=MONTHLY_CHANGE_PROFILE, catalogue=catalogue)
        if longer["eligible"]:
            qualification = longer
    return qualification


def _check_source_availability(endpoints, graph):
    """Verify the bounded native histories before offering numerical actions."""
    verified = set()
    for endpoint in endpoints:
        native = endpoint["binding"]
        _, series = graph.binding(native["dataset"], native["series_id"], native["capture_id"])
        try:
            rows = graph.catalogue.history(series, capture=native["capture_id"], limit=400)
            for row in rows:
                key = row.source.path, row.source.digest
                if key not in verified:
                    if not graph.catalogue.validate_artifact(row):
                        raise QueryError("The capture digest did not match.")
                    verified.add(key)
        except (OSError, ValueError) as error:
            raise QueryError(
                f'Pinned source preflight failed for {endpoint["handle"]} ({series.label}). '
                "Restore the authorized capture before running the inquiry."
            ) from error


def _native_paths(frame, graph):
    """Bind live navigable term-to-series paths in the chosen graph snapshot."""
    receipt = {}
    for endpoint in frame["endpoints"]:
        handle, term_id = endpoint["handle"], endpoint["term_id"]
        binding = endpoint["binding"]
        neighborhood = graph_neighborhood(term_id, projection_id=graph.projection_id,
                                          graph_version_id=frame["graph_version"], depth=1,
                                          node_limit=40, path=graph.path, catalogue=graph.catalogue)
        wanted = (binding["dataset"], binding["series_id"], binding["capture_id"])
        targets = {item["id"] for item in neighborhood["nodes"]
                   if tuple(item.get("native_identity") or ()) == wanted}
        paths = [item for item in neighborhood["paths"] if item["target_id"] in targets]
        if len(paths) != 1:
            raise QueryError("The exact binding lacks one connected path in the bounded graph view.")
        edges = {item["id"]: item for item in neighborhood["edges"]}
        if any(edges[edge]["relation"] != "has_native_series" for edge in paths[0]["edge_ids"]):
            raise QueryError("The path does not authorize exact native lookup.")
        receipt[handle] = paths[0]
    return receipt


def freeze_inquiry(question, selectors, *, path, catalogue=None):
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise QueryError("Supply an economic question up to 500 characters.")
    if not 2 <= len(selectors) <= 5 or len(set(selectors)) != len(selectors):
        raise QueryError("Supply two to five distinct scoped native selectors.")
    version = graph_version(path=path)
    if not version:
        raise QueryError("Project the native catalogue before freezing an investigation.")
    graph = NativeSemanticGraph(graph_id=version["id"], path=path, catalogue=catalogue)
    endpoints = [_endpoint(graph, code, f"E{index}") for index, code in enumerate(sorted(selectors))]
    _check_source_availability(endpoints, graph)
    pairs = []
    for index, (left, right) in enumerate(combinations(endpoints, 2)):
        pairs.append({"handle": f"P{index}", "operands": [left["handle"], right["handle"]],
                      "qualification": _qualification(left, right, graph.catalogue)})
    frame = {"question": question.strip(), "projection_id": version["projection_id"],
             "graph_version": version["id"], "model": PRIMARY_MODEL,
             "max_tools": MAX_ACTIONS, "max_model_calls": MAX_MODEL_CALLS,
             "endpoints": endpoints, "pairs": pairs}
    frame["paths"] = _native_paths(frame, graph)
    return frame | {"sha256": digest(frame)}


def _verify_frame(frame, graph):
    if (frame["sha256"] != digest({key: val for key, val in frame.items() if key != "sha256"})
            or frame["model"] != PRIMARY_MODEL or frame["max_tools"] != MAX_ACTIONS
            or frame["max_model_calls"] != MAX_MODEL_CALLS or frame["projection_id"] != graph.projection_id):
        raise QueryError("The frozen investigation or its runtime bounds changed.")
    endpoints = {item["handle"]: item for item in frame["endpoints"]}
    _check_source_availability(endpoints.values(), graph)
    for endpoint in endpoints.values():
        if not lookup_term(graph.projection_id, endpoint["term_id"], path=graph.path):
            raise QueryError("The projected endpoint no longer resolves.")
    for pair in frame["pairs"]:
        actual = _qualification(*(endpoints[key] for key in pair["operands"]), graph.catalogue)
        if canonical(actual) != canonical(pair["qualification"]):
            raise QueryError("Native comparison qualification changed after the freeze.")
    for handle, actual in _native_paths(frame, graph).items():
        frozen = frame["paths"][handle]
        if any(canonical(actual[k]) != canonical(frozen[k])
               for k in ("path_id", "node_ids", "edge_ids", "edge_directions", "evidence_ids")):
            raise QueryError("The pinned native navigation path changed after the freeze.")


def model_frame(frame):
    return {
        "question": frame["question"],
        "graph_relations": ["has_native_series"],
        "series": {item["handle"]: item["metadata"] for item in frame["endpoints"]},
        "pairs": {pair["handle"]: {
            "series": pair["operands"], "can_associate": pair["qualification"]["eligible"],
            "blockers": list(pair["qualification"]["blockers"])[:3],
            "common_levels": pair["qualification"]["common_period_count"],
        } for pair in frame["pairs"]},
    }


def _applicable_methodology(item):
    dataset = item["metadata"]["dataset"]
    code = item["binding"]["selector"]["code"]
    applicable = {
        "cpi": "cpi-fuel-source" if code in methodology.FUEL_CODES else None,
        "ppac": "ppac-metro-table" if code in methodology.FUEL_CODES.values() else None,
        "kerala_des": "kerala-retail-analysis",
    }.get(dataset)
    return [passage for passage in methodology.passages() if passage["key"] == applicable]


def action_menu(frame, previous=None):
    """Offer only executable operations. Follow-up choices depend on verified receipt type."""
    options = {}

    def add(tool, target, purpose):
        options[f"A{len(options)}"] = {"tool": tool, "target": target, "purpose": purpose}

    prior = previous or {}
    used = prior.get("action", {})
    finding = prior.get("finding") or {}
    prior_pair = next((pair for pair in frame["pairs"] if pair["handle"] == used.get("target")), None)
    for pair in frame["pairs"]:
        handle = pair["handle"]
        related_followup = (prior.get("verified") and prior_pair is not None
                            and set(pair["operands"]) & set(prior_pair["operands"])
                            and (used["tool"] == "scope" or used["target"] != handle))
        if pair["qualification"]["eligible"] and (not previous or related_followup):
            add("association", handle, "test same-month percentage-change co-movement")
        if not previous:
            add("scope", handle, "verify comparability and identify measurement boundaries")
        elif (used["tool"] == "scope" and finding.get("blockers") and related_followup
              and used["target"] != handle and pair["qualification"]["eligible"]):
            add("scope", handle, "inspect a compatible alternative without treating it as a proxy")
    if not previous:
        for item in frame["endpoints"]:
            add("observations", item["handle"], "check the two latest native observations")
    elif prior.get("verified"):
        if used["tool"] == "association":
            if finding.get("sensitivity_available"):
                add("sensitivity", used["target"], "check whether one influential month drives the result")
            if finding.get("lags_available"):
                add("lag", used["target"], "inspect verified neighbouring-month associations")
            add("matched_observations", used["target"], "inspect native readings in the last aligned months")
        elif used["tool"] == "scope":
            pair = next(pair for pair in frame["pairs"] if pair["handle"] == used["target"])
            for handle in pair["operands"]:
                add("observations", handle, "inspect a native series independently of the other scope")
                endpoint = next(item for item in frame["endpoints"] if item["handle"] == handle)
                if _applicable_methodology(endpoint):
                    add("methodology", handle, "inspect the publisher's applicable collection context")
        elif used["tool"] == "observations":
            for pair in frame["pairs"]:
                if used["target"] in pair["operands"]:
                    if pair["qualification"]["eligible"]:
                        add("association", pair["handle"], "test whether the movement persists across matched months")
                    else:
                        add("scope", pair["handle"], "check scope before drawing an inference from the readings")
    add("abstain", None, "stop because the available evidence or actions do not answer the question")
    return options


def _compact_option(menu):
    return [f'{key}: {item["tool"]} {item["target"] or ""} ({item["purpose"]})'
            for key, item in menu.items()]


def _observation_rows(graph, endpoints, periods):
    rows = []
    for item in endpoints:
        native = item["binding"]
        _, series = graph.binding(native["dataset"], native["series_id"], native["capture_id"])
        for period in periods[item["handle"]]:
            observation = graph.catalogue.retrieve(series, period, capture=native["capture_id"])
            if not graph.catalogue.validate_artifact(observation):
                raise QueryError("The source observation artifact failed its captured digest.")
            rows.append({"series": item["handle"], "period": period, "value": str(observation.value),
                         "decimal": round(float(observation.value), 8), "unit": series.unit,
                         "edition": observation.edition, "vintage": observation.vintage,
                         "publication_status": observation.publication_status,
                         "source_url": observation.source.url, "source_sha256": observation.source.digest,
                         "locator": observation.locators, "capture": native["capture_id"]})
    return rows


def _execute(action, frame, graph, tools, saved):
    name, target = action["tool"], action["target"]
    endpoints = {item["handle"]: item for item in frame["endpoints"]}
    pairs = {item["handle"]: item for item in frame["pairs"]}
    if name in {"scope", "association", "matched_observations", "sensitivity", "lag"}:
        pair = pairs[target]
        operands = [endpoints[key] for key in pair["operands"]]
        qualification = pair["qualification"]
        if name != "scope" and not qualification["eligible"]:
            raise QueryError("No numerical pair tool is authorized for these measurements.")
    else:
        operands = [endpoints[target]]
    paths = {item["handle"]: frame["paths"][item["handle"]] for item in operands}
    authority = "native source fact"
    replay = None
    if name == "scope":
        cards = [tools.execute("inspect_binding", {key: item["binding"][key] for key in
                               ("dataset", "series_id", "capture_id")}) for item in operands]
        if any("error" in card or not card.get("evidence_id") for card in cards):
            raise QueryError("Exact metadata inspection failed.")
        finding = {"scopes": cards, "blockers": qualification["blockers"],
                   "association_eligible": qualification["eligible"],
                   "common_levels": qualification["common_period_count"]}
        authority = "native measurement boundaries"
    elif name == "association":
        candidate = create_coverage_candidate(
            graph.projection_id, tools.run_id, *(NativeBinding(**item["binding"]) for item in operands),
            selection_lineage={"method": "bounded_inquiry", "graph_paths": paths},
            profile=PROFILES[qualification["profile_id"]], qualification=qualification,
            path=graph.path, catalogue=graph.catalogue,
        )
        plan, outcome, replay = run_investigation(candidate, catalogue=graph.catalogue,
                                                 replay_catalogue=EconomicCatalogue(path=graph.catalogue.path),
                                                 path=graph.path, verify_sources=True)
        lag_zero = next((row for row in outcome.get("lag_results", ()) if row["lag_months"] == 0), {})
        if not replay.get("fully_verified") or lag_zero.get("pearson") is None:
            raise QueryError(f"Association unavailable: computation={outcome['status']}, "
                             f"verification={replay['status']}")
        saved[target] = (plan, outcome)
        finding = {"pearson": lag_zero["pearson"], "n": lag_zero["usable_paired_changes"],
                   "window": outcome["window"], "profile": plan["profile_id"], "plan_id": plan["id"],
                   "sensitivity_available": outcome.get("sensitivity", {}).get("pearson") is not None,
                   "lags_available": len(outcome["lag_results"]) > 1}
        authority = "verified descriptive association"
    elif name in {"sensitivity", "lag", "matched_observations"}:
        plan, outcome = saved[target]
        if name == "matched_observations":
            periods = [plan["end"]]
            finding = {"observations": _observation_rows(
                graph, operands, {item["handle"]: periods for item in operands}), "plan_id": plan["id"]}
        else:
            replay = replay_analysis(plan, outcome, catalogue=EconomicCatalogue(path=graph.catalogue.path))
            if not replay.get("fully_verified"):
                raise QueryError("The selected diagnostic failed independent numerical replay.")
            if name == "sensitivity":
                finding = {"full_pearson": next(r["pearson"] for r in outcome["lag_results"]
                                               if r["lag_months"] == 0),
                           **outcome["sensitivity"], "plan_id": plan["id"]}
            else:
                finding = {"lags": [{k: r[k] for k in ("lag_months", "pearson", "usable_paired_changes", "status")}
                                    for r in outcome["lag_results"]], "convention": outcome["lag_convention"],
                           "plan_id": plan["id"]}
            authority = "verified descriptive diagnostic"
    elif name == "observations":
        item = operands[0]
        native = item["binding"]
        _, series = graph.binding(native["dataset"], native["series_id"], native["capture_id"])
        coverage = graph.catalogue.coverage(series, capture=native["capture_id"])
        finding = {"observations": _observation_rows(
            graph, operands, {target: coverage.observed[-2:]})}
    elif name == "methodology":
        native = operands[0]["binding"]
        cards = [
            asdict(methodology.evidence_for(item, native["capture_id"])) | {"url": item["url"]}
            for item in _applicable_methodology(operands[0])
        ]
        if not cards:
            raise QueryError("No publisher methodology is available in the frozen corpus.")
        finding = {"publisher_context": cards}
        authority = "pinned official publisher methodology; publisher-wide context"
    else:
        raise QueryError("Unsupported investigation action.")
    return {"action": action, "verified": True, "authority": authority, "finding": finding,
            "navigation": paths, "replay": replay}


def evidence_for_decision(record):
    if not record.get("verified"):
        return {"failure": record["failure"]}
    finding = record["finding"]
    if record["action"]["tool"] == "scope":
        finding = {**finding, "scopes": [{key: card[key] for key in
                   ("label", "geography", "frequency", "measure", "unit", "base_year",
                    "transaction_stage")} for card in finding["scopes"]]}
    return {"action": record["action"], "verified_result": finding, "authority": record["authority"]}


def conclusion_menu(records):
    options = {"C0": {"status": "unresolved", "message": "The available verified evidence is insufficient."}}
    for index, record in enumerate(records, start=1):
        if record.get("verified"):
            options[f"C{index}"] = {
                "status": "bounded_finding", "evidence_index": index,
                "authority": record["authority"], "tool": record["action"]["tool"],
                "message": "Report this finding within its evidence scope. " + EXPLORATORY,
            }
    return options


def _select_model(frame, stage, menu, records, provider):
    initial = ("Choose the investigation with the highest economic relevance to this question. "
               "An association action tests a possible co-movement, never a cause. "
               "Do not compare raw levels across index bases, stages, or units. ")
    followup = ("Use the actual first verified result to choose a useful next action. "
                "If the first result is weak or implausible, prefer a robustness or targeted scope check. "
                "Abstain when the tools cannot support a useful next step. ")
    terminal = ("Choose the evidence that most directly answers the question within its authority, "
                "or C0 if it remains unresolved. ")
    choices = (_compact_option(menu) if stage != "conclusion" else menu)
    prompt = (
        {"initial": initial, "followup": followup, "conclusion": terminal}[stage]
        + "Return only one displayed choice token with no punctuation or explanation. "
        + canonical({"inquiry": model_frame(frame), "verified_findings": [
            evidence_for_decision(row) for row in records], "choices": choices})
    )
    response = provider.propose(prompt, None).response
    try:
        return exact_choice(response, menu)
    except ValueError as error:
        raise QueryError("The model returned an unsupported decision token.") from error


def _baseline(frame, stage, menu, records):
    """Question lexical relevance, then the same evidence-conditioned action constraints."""
    import re
    packet = model_frame(frame)
    words = set(re.findall(r"[a-z]+", packet["question"].casefold()))
    boundary = bool(words & {"proxy", "substitute", "interchangeable", "join"})
    if stage == "conclusion":
        def terminal_rank(action):
            choice = menu[action]
            index = choice.get("evidence_index", 0)
            blockers = records[index - 1]["finding"].get("blockers") if index else ()
            return (int(boundary and bool(blockers)), int(choice.get("tool") in {"sensitivity", "lag"}), index)
        return max(menu, key=terminal_rank)
    priorities = {
        "initial": {"scope": 5 if boundary else 2, "association": 4, "observations": 1},
        "followup": {"scope": 5 if boundary else 2, "sensitivity": 5, "lag": 4, "methodology": 4,
                     "matched_observations": 3, "association": 2, "observations": 3},
    }[stage]
    if stage == "followup" and records[-1].get("verified"):
        result = records[-1]["finding"]
        if records[-1]["action"]["tool"] == "scope" and result["blockers"]:
            priorities.update({"scope": 7, "methodology": 6, "observations": 5})
        if records[-1]["action"]["tool"] == "association" and abs(result["pearson"]) < .2:
            priorities.update({"sensitivity": 7, "matched_observations": 4})

    def rank(key):
        action = menu[key]
        pair = packet["pairs"].get(action["target"])
        scopes = [packet["series"][item] for item in pair["series"]] if pair else (
            [packet["series"][action["target"]]] if action["target"] else [])
        overlap = sum(len(words & set(re.findall(r"[a-z]+", (
            " ".join((series["label"], series["geography"], series["transaction_stage"],
                      {"cpi": "CPI household consumer", "wpi": "WPI wholesale national",
                       "kerala_des": "DES retail"}.get(series["dataset"], series["dataset"])))
        ).casefold()))) for series in scopes)
        contrast = bool(pair and pair["blockers"])
        return (priorities.get(action["tool"], 0), overlap, int(boundary and contrast),
                pair["common_levels"] if pair else 0)
    return max(menu, key=rank)


def investigate(frame, *, path, policy, provider_factory=None):
    if policy not in {"model", "deterministic"}:
        raise QueryError("Unknown investigative policy.")
    graph = NativeSemanticGraph(graph_id=frame["graph_version"], path=path)
    _verify_frame(frame, graph)
    run_id = "inquiry:" + uuid4().hex
    save_run(run_id, graph.projection_id, "adaptive_inquiry",
             {"policy": policy, "frame_sha256": frame["sha256"], "graph_version": frame["graph_version"]},
             {"tools": MAX_ACTIONS, "model_calls": MAX_MODEL_CALLS if policy == "model" else 0}, path)
    append_event(run_id, "frozen_inquiry", frame, path)
    tools = SemanticTools(graph, run_id, path=path)
    records, decisions, saved = [], [], {}
    status = "complete"
    failure = None
    started = perf_counter()
    for stage in ("initial", "followup", "conclusion"):
        menu = (conclusion_menu(records) if stage == "conclusion" else
                action_menu(frame, records[-1] if records else None))
        append_event(run_id, "decision_input", {"stage": stage, "choices": menu, "findings": [
            evidence_for_decision(row) for row in records]}, path)
        try:
            if policy == "deterministic":
                token = _baseline(frame, stage, menu, records)
            else:
                slot = f'{frame["sha256"]}:{stage}'
                provider = (provider_factory(stage) if provider_factory else
                            LocalInvestigator(path, "investigation", slot))
                token = _select_model(frame, stage, menu, records, provider)
        except (OSError, ValueError, TypeError, KeyError) as error:
            status, failure = "decision_failed", {"stage": stage, "detail": str(error),
                                                    "type": type(error).__name__}
            break
        action = menu[token]
        decision = {"stage": stage, "token": token, "choice": action,
                    "based_on": [row["receipt_id"] for row in records]}
        decisions.append(decision)
        append_event(run_id, "selected_decision", decision, path)
        if stage == "conclusion" or action["tool"] == "abstain":
            break
        try:
            receipt = _execute(action, frame, graph, tools, saved)
        except (OSError, ValueError, TypeError, KeyError) as error:
            receipt = {"action": action, "verified": False,
                       "failure": {"type": type(error).__name__, "detail": str(error)}}
        receipt["receipt_id"] = "inquiry-receipt:" + digest((run_id, stage, receipt))
        records.append(receipt)
        append_event(run_id, "inquiry_receipt", receipt, path)
    conclusion = {"status": "unresolved", "message": "The investigation ended without a supported conclusion."}
    if decisions and decisions[-1]["stage"] == "conclusion":
        conclusion = decisions[-1]["choice"]
        if conclusion.get("evidence_index"):
            conclusion = conclusion | {"receipt_id": records[conclusion["evidence_index"] - 1]["receipt_id"]}
    summary = {"status": status, "run_id": run_id, "policy": policy, "decisions": decisions,
               "receipts": records, "conclusion": conclusion, "failure": failure,
               "graph_version": frame["graph_version"], "frame_sha256": frame["sha256"],
               "tools_executed": len(records), "elapsed_seconds": round(perf_counter() - started, 3)}
    append_event(run_id, "inquiry_summary", summary, path)
    finish_run(run_id, status, conclusion["status"], path)
    return summary
