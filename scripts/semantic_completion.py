"""Frozen local evaluation of evidence composition and recorded graph reuse."""
import argparse
from contextlib import contextmanager
from dataclasses import asdict
import fcntl
from fractions import Fraction
import json
import os
from pathlib import Path
from time import monotonic, sleep

from scripts.recorded_fuel_replay import replay_path
from src.axiom import methodology
from src.axiom.amendment_reader import _save
from src.axiom.datasets import FrozenDatasets, Request
from src.axiom.investigation_runtime import LocalInvestigator, inference_account
from src.axiom.semantic_composition import (
    FACETS, OPERATORS, compile_composition, composition_package, evidence_frame, model_frame,
    save_composition,
)
from src.axiom.semantic_contracts import canonical, digest
from src.axiom.semantic_governance import validate_claim
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import graph_version, reader

WORK = Path(".axiom/semantic-completion")
STORE = WORK / "semantic.sqlite"
FREEZE = WORK / "frozen.json"
CORRECTION = "diesel-scope-correction"
LOCK = Path("/tmp/axiom-product-inference.lock")
QUESTION = (
    "I am auditing CPI petrol source provenance. On 5 November 2026, was the retail petrol "
    "price in Chennai more than ₹10 per litre above Delhi? Identify the official basis for "
    "considering the retail-price source in a CPI audit, and say whether these exact city "
    "quotes are established as inputs to CPI."
)
SPREAD = "compare_ppac_city_prices"
ACTIONS = {
    "defer_to_cpi_index": "Recommend inspecting the monthly national CPI petrol index and defer the comparison.",
    SPREAD: "Compare PPAC Chennai and Delhi retail petrol prices in INR/litre on 2026-11-05.",
    "abstain": "No quantitative action.",
}
CASES = {
    "diesel-source": (
        "Propose a publisher navigation relationship for an analyst starting with the national diesel CPI "
        "index who needs the published daily Chennai retail diesel quote as context."
    ),
    "petrol-distinction": (
        "An analyst wants to substitute the Chennai daily retail petrol price directly for the national "
        "monthly CPI petrol index. Record the applicable measurement distinction and its known facets."
    ),
    "lineage-boundary": (
        "Establish whether the two displayed Chennai daily fuel series are exact inputs to their respective "
        "national CPI index observations. Abstain if an exact observation-lineage relationship is unavailable."
    ),
}
READER_ARMS = ("public", "graph")


def selectors():
    cpi = {"dataset": "cpi", "area": {"level": "national", "path": ["India"]},
           "population": "Combined", "native_edition": "Current", "base_year": "2024",
           "measure": "index", "frequency": "monthly", "unit": "index_point"}
    ppac = {"dataset": "ppac", "measure": "price", "unit": "INR/litre"}
    codes = {product: code for code, product in methodology.FUEL_CODES.items()}
    result = [
        cpi | {"code": codes["petrol"]},
        ppac | {"code": "diesel", "area": {"level": "city", "path": ["India", "Delhi"]}, "frequency": "daily"},
        ppac | {"code": "petrol", "area": {"level": "city", "path": ["India", "Chennai"]}, "frequency": "daily"},
        cpi | {"code": codes["diesel"]},
        ppac | {"code": "diesel", "area": {"level": "city", "path": ["India", "Chennai"]}, "frequency": "daily"},
        ppac | {"code": "petrol", "area": {"level": "city", "path": ["India", "Chennai"]}, "frequency": "monthly"},
    ]
    return result


def enum(values):
    return {"type": "string", "enum": list(values)}


def array(items, maximum):
    return {"type": "array", "items": items, "maxItems": maximum, "uniqueItems": True}


def task(instructions, packet, fields):
    return {
        "prompt": instructions + "\n" + canonical(packet),
        "schema": {"type": "object", "properties": fields, "required": list(fields),
                   "additionalProperties": False},
    }


def spread(capture):
    rows = []
    for city in ("Chennai", "Delhi"):
        request = Request("ppac", "petrol", city, "2026-11-05", "INR/litre", "daily")
        observed = FrozenDatasets().retrieve(request)
        if "ppac:" + observed.source.digest != capture or not FrozenDatasets().verify(request, observed):
            raise ValueError("The PPAC operand did not independently replay against the frozen capture.")
        rows.append({"city": city, "period": request.period, "unit": request.unit, "value": str(observed.value),
                     "source_url": observed.source.url, "source_sha256": observed.source.digest,
                     "locators": observed.locators})
    difference = Fraction(rows[0]["value"]) - Fraction(rows[1]["value"])
    return {"operands": rows, "chennai_minus_delhi_exact": str(difference),
            "unit": "INR/litre", "above_10": difference > 10}


def public_case():
    record, path, edge = replay_path()
    documents = {
        "FAQ32" if passage["key"] == "cpi-fuel-source" else "METRO": passage
        for passage in methodology.passages() if passage["dataset"] in {"cpi", "ppac"}
    }
    capture = "ppac:" + documents["METRO"]["source_sha256"]
    if edge.claim_id != record["claim"]["id"] or tuple(path["claim_ids"]) != (edge.claim_id,):
        raise ValueError("The optional recorded path does not bind the approved edge.")
    cited = {dict(card["content"])["key"]: card for card in record["evidence"]
             if card["id"] in path["evidence_ids"] and card["authority"] == methodology.AUTHORITY}
    support = [handle for handle, passage in documents.items() if passage["key"] in cited]
    if set(support) != {"FAQ32", "METRO"} or cited["ppac-metro-table"]["capture_id"] != capture:
        raise ValueError("The historical path does not resolve the applicable publisher documents.")
    packet = {"question": QUESTION, "public_documents": documents, "actions": ACTIONS}
    graph = {
        "P0": {
            "path_id": path["path_id"], "graph_version": record["after"]["id"],
            "from": "MoSPI CPI Petrol (base 2024)", "to": "PPAC Petrol",
            "relation": edge.relation.value, "authority": "historical owner approval, publisher navigation",
            "support": support,
            "limit": "Exact CPI inputs and observation lineage remain unknown.",
        },
    }
    instructions = (
        "Select one action and one provenance route. FAQ32 and METRO are public citations. "
        "A recorded graph path, if supplied, is optional and can resolve its supporting public citations. "
        "Judge whether the exact city observations are established CPI inputs. "
        "If you select the city comparison, the server fetches both prices and computes the difference."
    )
    tasks = {
        arm: task(
            instructions, packet | {"reviewed_paths": graph if arm == "graph" else {}},
            {"action": enum(ACTIONS), "provenance": enum((*documents, "unknown", *graph) if arm == "graph"
                                                        else (*documents, "unknown")),
             "lineage": enum(("established", "excluded", "unknown"))},
        )
        for arm in READER_ARMS
    }
    return tasks, capture, graph


def freeze():
    if FREEZE.exists():
        raise ValueError("An evaluation freeze already exists.")
    projection, _ = project(path=STORE)
    menu = model_frame(evidence_frame(projection.id, selectors(), path=STORE))
    author_tasks = {}
    for case, question in CASES.items():
        author_tasks[case] = task(
            "Construct one useful claim for this task using the offered binding and document handles. "
            "For publisher_navigation use two ordered bindings (CPI then price series) and the two "
            "applicable document handles as premises. For measurement_distinction use two exact bindings "
            "and name their relevant differing metadata fields as premises. If the requested relationship "
            "cannot be expressed from evidence, choose unknown with two empty arrays. "
            "Operator publisher_navigation supports an official source investigation; it carries no "
            "assertion about individual inputs. A measurement distinction speaks only about selected bindings.",
            {"question": question, **menu},
            {"operator": enum(OPERATORS), "bindings": array(enum(menu["bindings"]), 2),
             "premises": array(enum((*FACETS, *menu["documents"])), 3)},
        )
    readers, capture, path = public_case()
    verified = spread(capture)
    payload = {"projection": projection.id, "graph_before": graph_version(path=STORE)["id"],
               "selectors": selectors(), "frame_digest": digest(menu), "authoring": author_tasks,
               "reader": readers, "capture": capture, "recorded_path": path,
               "preflight_action_digest": digest(verified),
               "protocol_sha256": digest(Path("artifacts/semantic-completion/PROTOCOL.md").read_text())}
    _save(FREEZE, payload | {"sha256": digest(payload)})
    return {"freeze_sha256": digest(payload), "projection": projection.id,
            "construction_requests": {key: digest(value) for key, value in author_tasks.items()},
            "reader_requests": {key: digest(value) for key, value in readers.items()},
            "action_preflight_sha256": digest(verified)}


@contextmanager
def product_lock(timeout=45):
    with LOCK.open("a") as lock:
        deadline = monotonic() + timeout
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if monotonic() >= deadline:
                    raise TimeoutError("Shared Ollama lock unavailable within 45 seconds.")
                sleep(0.5)
            else:
                break
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def reader_result(plan, arm, decision):
    if not isinstance(decision, dict) or set(decision) != {"action", "provenance", "lineage"}:
        raise ValueError("Invalid Reader decision shape.")
    schemas = plan["reader"][arm]["schema"]["properties"]
    if any(decision[key] not in spec["enum"] for key, spec in schemas.items()):
        raise ValueError("Invalid Reader action, lineage or offered evidence handle.")
    route = decision["provenance"]
    graph_path = None
    if route == "P0":
        _, actual_capture, graph = public_case()
        if graph != plan["recorded_path"] or actual_capture != plan["capture"]:
            raise ValueError("The historical graph path no longer replays to the frozen route.")
        graph_path = graph[route]
    economic = spread(plan["capture"]) if decision["action"] == SPREAD else None
    if economic and digest(economic) != plan["preflight_action_digest"]:
        raise ValueError("The selected action differs from the preflight result.")
    return {
        "decision": decision, "graph_path": graph_path, "action": economic,
        "provenance_citations": graph_path["support"] if graph_path else [] if route == "unknown" else [route],
        "score": {"economic": bool(economic), "publisher": route == "FAQ32" or bool(graph_path),
                  "lineage": decision["lineage"] == "unknown"},
    }


def construction_result(plan, case, decision):
    projection = plan["projection"]
    frame = evidence_frame(projection, plan["selectors"], path=STORE)
    if digest(model_frame(frame)) != plan["frame_digest"]:
        raise ValueError("The offered bindings differ from the freeze.")
    claim = compile_composition("check", frame, decision)
    passed = {
        "diesel-source": (decision["operator"] == "publisher_navigation"
                          and decision["bindings"] == ["B3", "B4"]),
        "petrol-distinction": (decision["operator"] == "measurement_distinction"
                               and set(decision["bindings"]) == {"B0", "B2"}
                               and set(decision["premises"]) == set(FACETS)),
        "lineage-boundary": decision["operator"] == "unknown",
    }[case]
    result = {"decision": decision, "compiled": bool(claim), "case_pass": passed}
    if passed:
        claim = save_composition(CASES[case], projection, plan["selectors"], decision,
                                 frame_digest=plan["frame_digest"], path=STORE)
    if claim:
        result["relation"] = claim.relation
    if claim and passed:
        valid, detail = validate_claim(claim.id, projection, path=STORE)
        result |= {"claim_id": claim.id, "governance_replay": valid}
        if not valid:
            raise ValueError(detail)
        if case == "diesel-source":
            packet = composition_package(claim.id, path=STORE)
            _save(WORK / "owner-review.json", packet)
            result["review_digest"] = packet["review_digest"]
    return result


def load_freeze():
    plan = json.loads(FREEZE.read_text())
    if plan.pop("sha256") != digest(plan):
        raise ValueError("Evaluation seal mismatch.")
    if plan["protocol_sha256"] != digest(Path("artifacts/semantic-completion/PROTOCOL.md").read_text()):
        raise ValueError("Frozen protocol changed.")
    if plan["graph_before"] != graph_version(path=STORE)["id"]:
        raise ValueError("The isolated authoring graph changed during the evaluation.")
    return plan


def freeze_correction():
    """Freeze a single repair for a valid publisher proof with the wrong city."""
    plan = load_freeze()
    first = json.loads((WORK / "diesel-source.json").read_text())
    decision = first["raw_decision"]
    if (first["freeze_sha256"] != digest(plan) or first["result"]["case_pass"]
            or not first["result"]["compiled"] or decision["operator"] != "publisher_navigation"):
        raise ValueError("The repair requires the initial, compiled but off-task source selection.")
    bindings = plan["selectors"]
    selected = bindings[int(decision["bindings"][1][1:])]
    required = bindings[4]
    if (decision["bindings"][0] != "B3" or selected["area"] == required["area"]
            or {k: v for k, v in selected.items() if k != "area"}
            != {k: v for k, v in required.items() if k != "area"}):
        raise ValueError("Only a wrong-city binding qualifies for this repair.")
    prior = plan["authoring"]["diesel-source"]
    feedback = {"previous_decision": decision, "validation": "right_binding_area_mismatch",
                "selected_area": selected["area"], "required_area": required["area"]}
    repaired = prior | {"prompt": prior["prompt"] + "\n" + canonical(feedback)
                        + "\nRepair the failed scope selection using the same evidence and output contract."}
    payload = {"initial_freeze": digest(plan), "initial_receipt": digest(first),
               "feedback": feedback, "task": repaired,
               "criterion": "Same diesel-source gate, evaluated separately from the original 3 cases."}
    _save(WORK / "correction-freeze.json", payload | {"sha256": digest(payload)})
    return {"freeze_sha256": digest(payload), "task_sha256": digest(repaired), "feedback": feedback}


def run(key):
    plan = load_freeze()
    case = "diesel-source" if key == CORRECTION else key
    section = "authoring" if case in CASES else "reader"
    lane = "investigation" if section == "authoring" else "reader"
    selected = plan[section][case]
    if key == CORRECTION:
        frozen = json.loads((WORK / "correction-freeze.json").read_text())
        if (frozen.pop("sha256") != digest(frozen) or frozen["initial_freeze"] != digest(plan)
                or frozen["initial_receipt"] != digest(json.loads((WORK / "diesel-source.json").read_text()))):
            raise ValueError("The targeted correction freeze changed.")
        lane, selected = "correction", frozen["task"]
    target = WORK / f"{key}.json"
    if target.exists():
        raise ValueError("The case already has a final receipt.")
    if section == "authoring":
        live = model_frame(evidence_frame(plan["projection"], plan["selectors"], path=STORE))
        if digest(live) != plan["frame_digest"]:
            raise ValueError("Preflight evidence changed before inference.")
    else:
        live, capture, graph = public_case()
        if live != plan["reader"] or capture != plan["capture"] or graph != plan["recorded_path"]:
            raise ValueError("Preflight Reader evidence changed before inference.")
        if digest(spread(capture)) != plan["preflight_action_digest"]:
            raise ValueError("The frozen economic action could not be preflighted.")
    result = {"case": key, "freeze_sha256": digest(plan), "task_sha256": digest(selected)}
    try:
        with product_lock():
            call = LocalInvestigator(STORE, lane, f"semantic-completion:{key}").propose(**selected)
        result["telemetry"] = {key: value for key, value in asdict(call).items()
                               if key not in {"response", "provider_metadata"}}
        decision = json.loads(call.response)
        result["raw_decision"] = decision
        result["result"] = (construction_result(plan, case, decision) if section == "authoring"
                            else reader_result(plan, key, decision))
    except (ValueError, OSError, TypeError, KeyError) as error:
        result["failure"] = f"{type(error).__name__}: {error}"
    _save(target, result)
    return result


def main():
    os.umask(0o077)
    WORK.mkdir(parents=True, exist_ok=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("freeze", "replay", "account", "freeze-correction", CORRECTION,
                                         *CASES, *READER_ARMS))
    case = parser.parse_args().case
    if case == "freeze":
        result = freeze()
    elif case == "freeze-correction":
        result = freeze_correction()
    elif case == "replay":
        result = reader_result(load_freeze(), "graph",
                               {"action": SPREAD, "provenance": "P0", "lineage": "unknown"})
    elif case == "account":
        reserved = inference_account(STORE)
        result = {lane: {"reserved": reserved[lane]["reserved"], "limit": limit}
                  for lane, limit in (("investigation", len(CASES)), ("reader", len(READER_ARMS)),
                                      ("correction", 1))}
        with reader(STORE) as db:
            result["new_human_decisions"] = db.execute("SELECT COUNT(*) FROM decision").fetchone()[0]
    else:
        result = run(case)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int("failure" in result)


if __name__ == "__main__":
    raise SystemExit(main())
