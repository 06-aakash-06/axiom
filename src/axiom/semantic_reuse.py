"""Frozen before/after independent reading and deterministic scope replay."""
from dataclasses import asdict
from fractions import Fraction
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.axiom.datasets import FrozenDatasets, Request
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.economic_sources import des_rows
from src.axiom.graph_reader import read_with_graph
from src.axiom.semantic_bridge import PRIMARY_MODEL, PUBLISHERS, MeteredLocal, _fingerprint, saved_result
from src.axiom.semantic_governance import validate_claim
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import evidence_rows, get_claim, graph_version, reader
from src.discovery.fixtures import ROOT


def study_directory(path, run_id):
    if not run_id.startswith("bridge:") or len(run_id) > 90:
        raise ValueError("An exact recorded Semantic Studio run ID is required.")
    return path.parent / (path.stem + "-reader") / _fingerprint(run_id)[:24]


def _save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.flush()
        os.link(file.name, path)


def _read(path):
    return json.loads(path.read_text()) if path.is_file() else None


def read_study(path, run_id):
    directory = study_directory(path, run_id)
    return {stage: _read(directory / f"{stage}.json") for stage in ("plan", "before", "after")}


def freeze_study(path, run_id):
    result = saved_result(run_id, path)
    if not result or result.get("disposition") != "reviewable_candidate":
        raise ValueError("A new exact-scope proposal is required to freeze an independent study.")
    version = graph_version(path=path)
    claim = get_claim(result["claim"]["claim_id"], path)
    if (version["id"] != result["graph_version"] or
            dict(json.loads(claim["scope"])).get("authority_scope") != "exact native measurement distinction"):
        raise ValueError("Freeze the reader against the original active graph and a native scope claim.")
    validate, reason = validate_claim(claim["id"], version["projection_id"], path=path)
    if not validate:
        raise ValueError(reason)
    left, right = result["native_endpoints"]
    names = [f'{PUBLISHERS[term["dataset"]]} {term["label"]}' for term in (left, right)]
    question = (f"Can I substitute {names[0]} for {names[1]}? "
                "Which next analyst action can I substantiate with the graph?")
    public_context = []
    # Both readers see the same primary-source scope metadata. The records contain no
    # judgment, hidden expected answer, trace, draft rationale or comparator output.
    for item in result["evidence"]:
        card = dict(item["content"])
        if item["authority"] == "economic_catalogue_series":
            series = json.loads(card["descriptor"])
            card = {key: series[key] for key in ("label", "measure", "unit", "area", "frequency",
                                                "population", "base_year", "transaction_stage")}
        elif item["authority"] == "official_publisher_methodology":
            card = {key: card[key] for key in ("publication", "excerpt", "document_scope", "limit")}
        else:
            continue
        public_context.append({"source": PUBLISHERS[item["dataset"]], **card})
    config = {"question": question, "root": left["id"], "projection_id": version["projection_id"],
              "evidence_budget": 6, "depth": 1, "node_limit": 14, "public_context": public_context}
    plan = {"run_id": run_id, "claim_id": claim["id"], "graph_before": version["id"],
            "review_digest": result["review_digest"], "model": PRIMARY_MODEL, "config": config}
    plan["sha256"] = _fingerprint(plan)
    _save(study_directory(path, run_id) / "plan.json", plan)
    return plan


def run_study(path, run_id, stage):
    if stage not in {"before", "after"}:
        raise ValueError("Choose the frozen before or after reader stage.")
    study = read_study(path, run_id)
    plan = study["plan"]
    if (not plan or _fingerprint({key: value for key, value in plan.items() if key != "sha256"})
            != plan["sha256"] or plan["model"] != PRIMARY_MODEL):
        raise ValueError("Freeze an intact reader question and model before submitting inference.")
    version = graph_version(path=path)
    if stage == "before" and version["id"] != plan["graph_before"]:
        raise ValueError("The baseline must use the frozen pre-publication graph.")
    if stage == "after":
        with reader(path) as db:
            decision = db.execute(
                "SELECT claim_id,decision FROM decision WHERE sequence=?", (version["decision_sequence"],)
            ).fetchone()
        if (not study["before"] or version["parent_id"] != plan["graph_before"]
                or dict(version["edges_json"]).get(plan["claim_id"]) != "published"
                or not decision or tuple(decision) != (plan["claim_id"], "human_publish")):
            raise ValueError("Run the frozen baseline and obtain an actual publication of this claim first.")
    directory = study_directory(path, run_id)
    _save(directory / f"{stage}-started.json", {"plan_sha256": plan["sha256"], "graph": version["id"]})
    provider = MeteredLocal(path, "reader_" + stage, run_id + ":" + stage)
    output = {"plan_sha256": plan["sha256"], "graph_version": version["id"], "model": plan["model"]}
    try:
        output["result"] = read_with_graph(provider=provider, graph_version_id=version["id"],
                                           path=path, **plan["config"])
        if stage == "after":
            output["downstream"] = execute_scope_action(output["result"], plan["claim_id"], path)
            baseline = study["before"].get("result") or {}
            actions = {item["next_action"] for item in baseline.get("decisions", ())}
            selected = output["downstream"].get("action")
            output["changed_action"] = (
                selected not in actions if selected and "result" in study["before"] else None)
    except (OSError, ValueError, KeyError, TypeError) as error:
        output["failure"] = str(error)[:360]
    output["receipts"] = provider.receipts
    _save(directory / f"{stage}.json", output)
    return output


def _replay_value(series, period, capture, catalogue):
    observed = catalogue.retrieve(series, period, capture=capture)
    if series.dataset == "cpi":
        request = Request("cpi", series.code, series.geography, period, series.unit,
                          population=series.population)
        source = FrozenDatasets().retrieve(request)
        valid = (source.value, source.source.digest, source.locators) == (
            observed.value, observed.source.digest, observed.locators)
    else:
        valid = catalogue.validate_artifact(observed) and any(
            row.locator in observed.locators and row.series == series and row.period == period and
            row.value is not None and Fraction(row.value) == observed.value
            for row in des_rows((ROOT / observed.source.path).read_bytes(), series.dataset))
    if not valid:
        raise ValueError("An observation failed native source replay.")
    return {"label": series.label, "dataset": series.dataset, "period": period,
            "value": str(observed.value), "unit": series.unit, "geography": series.area.key,
            "status": observed.publication_status, "source": observed.source.url,
            "source_sha256": observed.source.digest, "locators": observed.locators}


def execute_scope_action(result, claim_id, path):
    graph = graph_version(path=path)
    if (result["graph_version_id"] != graph["id"] or
            dict(graph["edges_json"]).get(claim_id) != "published"):
        raise ValueError("The validated reader result and reviewed distinction must be current.")
    claim = get_claim(claim_id, path)
    scope = dict(json.loads(claim["scope"]))
    if scope.get("authority_scope") != "exact native measurement distinction":
        raise ValueError("A reviewed native distinction is required for this action.")
    refs = next(item["evidence_ids"] for item in json.loads(claim["obligations"])
                if item["name"] == "distinguishing_feature")
    for decision in result.get("decisions", ()):
        action = decision["next_action"]
        if action not in {"compare_scope_metadata", "exclude_direct_join"}:
            continue
        selected = result["server_bindings"]["paths"][decision["path_handle"]]
        if claim_id not in selected["claim_ids"] or not set(refs) <= set(selected["evidence_ids"]):
            continue
        catalogue = EconomicCatalogue()
        native = NativeSemanticGraph(graph["projection_id"], path=path, catalogue=catalogue)
        rows = evidence_rows(refs, path)
        series = [native.binding(row["dataset"], row["locator"], row["capture_id"])[1] for row in rows]
        captures = [row["capture_id"] for row in rows]
        intersection = catalogue.intersection(*series, left_capture=captures[0], right_capture=captures[1])
        values = []
        if intersection.periods and all(item.dataset in {"cpi", "kerala_des", "kerala_market"}
                                        for item in series):
            values = [_replay_value(item, intersection.periods[-1], capture, catalogue)
                      for item, capture in zip(series, captures)]
        return {"status": "verified", "action": action, "claim_id": claim_id, "scope": scope,
                "path_handle": decision["path_handle"], "graph_version": graph["id"],
                "series": [asdict(item) for item in series], "readings": values,
                "common_periods": len(intersection.periods), "direct_substitution": "unsupported"}
    return {"status": "no_action_on_reviewed_path"}
