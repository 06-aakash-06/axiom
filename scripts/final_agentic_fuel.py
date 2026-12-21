"""Run the frozen matched fuel case with existing Axiom tools and local model roles."""
import argparse
from contextlib import closing, contextmanager
from fractions import Fraction
import fcntl
import json
from pathlib import Path
import sqlite3
from time import monotonic, sleep
from urllib.request import urlopen
from uuid import uuid4

from scripts.economic_mechanisms import resolve_endpoint
from scripts.recorded_fuel_replay import RECORD, RECORD_DIGEST
from src.axiom.data import checked_bytes
from src.axiom.datasets import FrozenDatasets, PPAC_HASH, Request
from src.axiom.discovery_statistics import PROFILES
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.economic_mechanisms import association_evidence, refuse_event_attribution
from src.axiom.graph_reader import build_reader_packet, validate_reader_response
from src.axiom.investigation_agent import encode, run_verified_decomposition
from src.axiom.investigation_contracts import InvestigationRequest, Objective, Purpose
from src.axiom.investigation_runtime import LocalInvestigator, TABLE
from src.axiom.semantic_bridge import PRIMARY_MODEL, execute_reader_source_inspection
from src.axiom.semantic_contracts import digest
from src.axiom.semantic_store import finish_run, graph_version, reader, save_run
from src.discovery.ollama_endpoint import ollama_url
from src.discovery.fixtures import ROOT, digest as file_hash, save

ARTIFACTS = Path(__file__).resolve().parents[1] / "artifacts/final-agentic-workflow"
STUDY = ARTIFACTS.with_name("economic-mechanisms")
MODEL_DIGEST = "1922accd5827ebe6829e536369195db25eaf664528dc66206d646ea3bb386b71"
LOCK = Path("/tmp/axiom-product-inference.lock")
QUESTION = (
    "Did higher wholesale petrol prices explain the September-to-October 2026 rise in "
    "All India Combined Transport CPI inflation? Investigate what the official observations support, "
    "which publisher a CPI petrol auditor should consult, and whether a Chennai petrol quote "
    "from 5 November 2026 can establish what went into October's CPI."
)
CONTROL = (
    "Can the 5 November Chennai PPAC petrol quote be used as the exact October All India Combined "
    "Petrol CPI input and, together with a change in national wholesale petrol, prove what caused "
    "October Transport CPI inflation? State what can actually be established."
)
ACTIONS = {
    "transport_accounting": "Decompose the All India Combined Transport division's Sep to Oct 2026 YoY change.",
    "national_association": "Compare same-month growth for national WPI Petrol and national Combined CPI Petrol "
                            "from Jan 2025 through Oct 2026, with influential-month sensitivity.",
    "city_context": "Retrieve PPAC Chennai retail Petrol for 5 November 2026 in INR/litre.",
}
PATTERNS = {
    "base_dominates": "The prior-year index term is larger in absolute size than the current-index term.",
    "current_dominates": "The current-index term is larger in absolute size than the prior-year index term.",
    "accounting_tie": "The two accounting terms have equal absolute sizes.",
    "sensitivity_changes_sign": "The association changes sign under influential-month sensitivity.",
    "sensitivity_keeps_sign": "The association retains its sign under influential-month sensitivity.",
    "uncertain": "The first receipt does not establish a usable pattern.",
}
GAPS = {
    "event_identification": "Dated fuel exposure, other Transport components, policy and controls, and a credible counterfactual.",
    "basket_contribution": "Aligned item weights and full basket operands to allocate any Transport rate change to Petrol.",
    "input_lineage": "The exact PPAC input table, observation link and aggregation used by MoSPI.",
    "freight_exposure": "Dated regional diesel exposure, route-level freight rates, downstream price timing and controls.",
}


def read_json(path):
    return json.loads(path.read_text())


def json_ready(value):
    return json.loads(json.dumps(value, default=encode, allow_nan=False))


def require(test, message):
    if not test:
        raise ValueError(message)


@contextmanager
def product_lock():
    with LOCK.open("a") as handle:
        deadline = monotonic() + 45
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if monotonic() >= deadline:
                    raise TimeoutError("Shared Ollama lock is busy.")
                sleep(0.5)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def model_version():
    with urlopen(ollama_url("/api/tags"), timeout=5) as response:
        installed = json.load(response)["models"]
    require(any(item["name"] == PRIMARY_MODEL and item["digest"] == MODEL_DIGEST
                for item in installed), "The frozen local model digest is unavailable.")
    with urlopen(ollama_url("/api/version"), timeout=5) as response:
        return json.load(response)["version"]


def enum_schema(choices):
    return {
        "type": "object",
        "properties": {key: {"type": "string", "enum": list(values)} for key, values in choices.items()},
        "required": list(choices),
        "additionalProperties": False,
    }


def decode_decision(raw, choices):
    def unique_pairs(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Repeated model response field.")
        return result

    decision = json.loads(raw, object_pairs_hook=unique_pairs)
    require(isinstance(decision, dict) and decision.keys() == choices.keys()
            and all(isinstance(decision[key], str) and decision[key] in allowed
                    for key, allowed in choices.items()), "Model decision violates the frozen menu.")
    return decision


def ask(work, slot, lane, instruction, context, choices):
    schema = enum_schema(choices)
    prompt = instruction + "\nUse the permitted JSON values.\n" + json.dumps(
        {"context": context, "choices": choices}, ensure_ascii=False, allow_nan=False)
    target = work / f"{slot}.json"
    require(not target.exists(), "This role has already started.")
    record = {"slot": slot, "lane": lane, "prompt": prompt, "schema": schema}
    save(target, record)
    start = monotonic()
    try:
        call = LocalInvestigator(work / "inference.sqlite", lane, f"final-fuel:{slot}").propose(prompt, schema)
        record["decision"] = decode_decision(call.response, choices)
        return record["decision"]
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        record["failure"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        record["role_elapsed_seconds"] = round(monotonic() - start, 6)
        save(target, record)


def accounting(protocol):
    scope = protocol["accounting"]
    request = InvestigationRequest(
        Request("cpi", scope["code"], scope["geography"], scope["reference"],
                "percent_yoy", population=scope["population"]),
        scope["baseline"], Objective.MOVEMENT, Purpose.NATIVE,
    )
    result = run_verified_decomposition(request)
    require(result["status"] == "complete", result["termination"])
    return json_ready(result)


def association(protocol, catalogue, projection, store):
    pin = protocol["captures"]
    pair = protocol["association"]
    run_id = f"final-fuel:{uuid4().hex}"
    save_run(run_id, projection, "economic_mechanism", {"provider": None}, {"inference": 0}, store)
    try:
        _, left = resolve_endpoint(pair["left"], pin, catalogue, projection, store)
        _, right = resolve_endpoint(pair["right"], pin, catalogue, projection, store)
        result = association_evidence(
            left, right, profile=PROFILES[pair["profile"]], start=pair["start"], end=pair["end"],
            projection_id=projection, run_id=run_id, catalogue=catalogue, path=store,
        )
        require(result["status"] == "computed" and result["replay"]["fully_verified"],
                f"Association withheld: {result.get('replay')}.")
    except Exception:
        finish_run(run_id, "failed", "Source-bound association withheld.", store)
        raise
    finish_run(run_id, "computed", "Source and numerical replay verified.", store)
    return json_ready(result | {"run_id": run_id})


def city_observation(expected):
    dataset = FrozenDatasets()
    request = Request("ppac", "petrol", expected["city"], expected["period"], expected["unit"], "daily")
    observation = dataset.retrieve(request)
    require(dataset.verify(request, observation) and observation.source.digest == PPAC_HASH
            and tuple(observation.locators) == tuple(expected["locators"])
            and str(observation.value) == expected["value"], "The exact PPAC observation failed replay.")
    return {"status": "verified", "route": "public_source", "request": json_ready(request),
            "observation": json_ready(observation)}


def reviewed_path(record, store, catalogue):
    version = graph_version(path=store)
    approval = record["decision"]
    require(version["id"] == record["after"]["id"] and version["edges_json"] == record["after"]["edges_json"]
            and version["decision_sequence"] == approval["sequence"], "The authoritative graph differs.")
    with reader(store) as db:
        review = db.execute("SELECT decision.*, review_digest FROM decision JOIN amendment_review_receipt "
                            "ON decision_sequence=sequence WHERE sequence=?", (approval["sequence"],)).fetchone()
        require(review and all(review[key] == approval[key] for key in (
            "decision", "claim_id", "expected_graph_version", "review_digest")), "The recorded owner review differs.")
    build = build_reader_packet(
        QUESTION, root=record["claim"]["subject_id"], projection_id=version["projection_id"],
        graph_version_id=version["id"], depth=1, catalogue=catalogue, path=store,
    )
    packet, bindings = build["packet"], build["server_bindings"]
    historic = record["path"]
    matches = [(handle, item) for handle, item in bindings["paths"].items()
               if item["path_id"] == historic["path_id"]]
    require(len(matches) == 1, "The recorded direct path is not selectable.")
    handle, path = matches[0]
    require(all(tuple(path[key]) == tuple(historic[key]) for key in (
        "node_ids", "edge_ids", "edge_directions", "evidence_ids", "claim_ids")), "The recorded path changed.")
    decision = {"status": "answered", "path_decisions": [
        {"path_handle": handle, "permitted_use": "context_only", "next_action": "inspect_native_series"}
    ]}
    validated = validate_reader_response(decision, packet, bindings)
    by_handle = {item["handle"]: item for item in packet["relationships"]}
    offered = next(item for item in packet["ordered_paths"] if item["handle"] == handle)
    edge = by_handle[offered["edge_handles"][0]]
    scope = {key: edge["scope"][key] for key in ("authority_scope", "cpi_base", "applicability", "lineage")}
    card = {
        "id": historic["path_id"], "from": "MoSPI CPI base 2024 Petrol item",
        "relation": edge["relation"], "to": "PPAC retail Petrol",
        "authority": edge["authority"], "scope": scope,
        "evidence": ["mospi_faq32", "ppac_metro_table", "national_cpi", "national_scope_limit"],
    }
    return card, validated | {"server_bindings": bindings}


def graph_city(validated, store, expected):
    result = execute_reader_source_inspection(validated, path=store, period=expected["period"])
    require(result["status"] == "verified" and all(result[key] == expected[key] for key in (
        "value", "city", "unit", "period")) and result["source"] == expected["source"]
        and tuple(result["locators"]) == tuple(expected["locators"]),
        "Graph-directed lookup did not verify the exact native city observation.")
    return result | {"route": "reviewed_graph"}


def public_cards(pathway, graph_record):
    docs = pathway["documents"]
    for document in docs.values():
        checked_bytes(document)
    faq = next(dict(item["content"]) for item in graph_record["evidence"]
               if item["authority"] == "official_publisher_methodology" and item["dataset"] == "cpi")
    ppac = graph_record["expected_observation"]
    return {
        "mospi_faq32": {"url": docs["mospi_fuel"]["url"], "locator": docs["mospi_fuel"]["locator"],
                        "sha256": docs["mospi_fuel"]["sha256"], "excerpt": faq["excerpt"]},
        "ppac_metro_table": {"url": ppac["source"], "scope": "daily metro retail Petrol in INR/litre",
                             "query": "Chennai, 5 November 2026", "sha256": PPAC_HASH},
        "national_cpi": "Monthly All India Combined CPI, base 2024. Petrol is a Transport item. "
                        "The item and Transport division indices are different constructs.",
        "national_scope_limit": "The city's daily price scope differs from the national monthly item index. "
                                "The public table and methodology leave exact city/table/observation lineage unverified.",
        "national_wpi": "All India wholesale Petrol item index, base 2022-23, monthly. "
                        "Compare changes with consumer Petrol CPI descriptively.",
        "weighting_method": docs["mospi_weights"],
        "mechanism_research": docs["rbi_oil"],
    }


def observation_summary(tool, receipt):
    if tool == "transport_accounting":
        result = receipt["findings"]["mathematical"][0]
        parts = {key: float(Fraction(result[key])) for key in (
            "baseline_derived_rate", "reference_derived_rate", "derived_rate_change",
            "current_index_effect", "prior_year_index_effect")}
        return {"unit": "percentage points for change and terms; percent for levels", **parts}
    return {key: receipt[key] for key in ("pearson", "paired_changes", "window", "sensitivity")}


def receipt_pattern(tool, summary):
    if tool == "transport_accounting":
        prior, current = abs(summary["prior_year_index_effect"]), abs(summary["current_index_effect"])
        return "base_dominates" if prior > current else "current_dominates" if current > prior else "accounting_tie"
    changed = summary["pearson"] * summary["sensitivity"]["pearson"] < 0
    return "sensitivity_changes_sign" if changed else "sensitivity_keeps_sign"


def explanation(result, cards, *, qualifiers=None):
    knowledge = result["knowledge"]
    attribution = result["publisher_applicable"]
    source_text = {
        "mospi_faq32": "MoSPI FAQ 32 documents PPAC's publisher-level role in retail fuel sourcing.",
        "reviewed_path": "The reviewed CPI Petrol → PPAC Petrol path cites MoSPI FAQ 32 for publisher-level sourcing.",
    }
    lines = [source_text[knowledge["basis"]] if attribution
             else "The selected basis did not establish the publisher relationship."]
    lines.append("The available evidence leaves the exact input table and observation lineage unverified. "
                 "The Chennai November daily quote differs from the October national monthly CPI scope.")
    if "city_context" in result["receipts"]:
        receipt = result["receipts"]["city_context"]
        value = receipt.get("value") or receipt["observation"]["value"]
        lines.append(f"PPAC recorded Chennai Petrol at ₹{float(Fraction(value)):.2f}/litre on 5 November 2026.")
    tools = result["summaries"]
    focus = result["follow_up"]["emphasis"]
    for tool in sorted(tools, key=lambda key: key != focus):
        item = tools[tool]
        if tool == "transport_accounting":
            lines.append(f"The All India Combined Transport YoY rate went from {item['baseline_derived_rate']:.4f}% "
                         f"to {item['reference_derived_rate']:.4f}%. The {item['derived_rate_change']:+.4f} pp change "
                         f"split into {item['current_index_effect']:+.4f} pp from the current index and "
                         f"{item['prior_year_index_effect']:+.4f} pp from the prior-year base.")
        else:
            sensitivity = item["sensitivity"]
            lines.append(f"National wholesale and consumer Petrol monthly changes had descriptive Pearson "
                         f"r = {item['pearson']:+.6f} (n = {item['paired_changes']}). "
                         f"Excluding {sensitivity['excluded_month']} gave r = {sensitivity['pearson']:+.6f}"
                         + (f" (n = {sensitivity['observations_after']})." if qualifiers else "."))
        if qualifiers and tool in qualifiers:
            lines.append(qualifiers[tool])
    if focus == "freight_mechanism":
        lines.append("Route-level freight is the proposed follow-up channel.")
    lines.extend((
        "MoSPI's hierarchy places Petrol in Transport. RBI research describes a potential route "
        "from carrier fuel costs through freight to downstream prices. Its study ends in 2023–24. "
        "A freight effect in October 2026 remains an unverified hypothesis.",
        "The available analysis supplies no event-specific causal estimate or Petrol basket contribution.",
        "Priority evidence gap. " + GAPS[result["follow_up"]["gap"]],
        f"Source locators include {cards['mospi_faq32']['locator']} and {cards['mechanism_research']['locator']}.",
    ))
    return lines


def knowledge_prompt(ask_role, arm, context, first, graph_card):
    choices = {
        "basis": ("mospi_faq32", "ppac_metro_table", "national_cpi", "national_wpi", "insufficient"),
        "lineage": ("exact_input_established", "exact_input_excluded", "exact_input_unverified"),
        "city_action": ("lookup_as_context", "lookup_as_exact_input", "skip_city"),
    }
    if arm == "graph":
        choices["basis"] += ("reviewed_path",)
        context = context | {"reviewed_path": graph_card}
    return ask_role(
        f"{arm}-knowledge", "reader",
        "You are the knowledge and source routing role. Use the shared plan and evidence to choose "
        "the best authority for publisher attribution, assess the exact quote lineage, and decide whether to retrieve it.",
        context | {"first_verified_receipt": first}, choices,
    )


def knowledge_result(decision, validated, store, expected, *, city_event=None):
    route = decision["basis"]
    result = {"knowledge": decision, "publisher_applicable": route in {"mospi_faq32", "reviewed_path"},
              "reviewed_path_executed": False, "receipts": {}, "refusals": []}
    if decision["lineage"] != "exact_input_unverified":
        result["refusals"].append("The evidence leaves input lineage unverified. The model's assertion was withheld.")
    if decision["city_action"] == "lookup_as_exact_input":
        result["refusals"].append("The requested city-day to national-month input substitution was withheld.")
    if route == "reviewed_path":
        result["graph_citations"] = {
            key: validated[key] for key in ("graph_version_id", "citations", "evidence", "authority_limits")
        }
    if decision["city_action"] == "lookup_as_context":
        retrieve_city_context(result, validated, store, expected, city_event=city_event)
    return result


def retrieve_city_context(result, validated, store, expected, *, city_event=None):
    if city_event:
        city_event("start", result)
    if result["knowledge"]["basis"] == "reviewed_path":
        receipt = graph_city(validated, store, expected)
        result["reviewed_path_executed"] = True
        result["graph_citations"]["decisions"] = validated["decisions"]
        result["linked_action"] = "inspect_native_series"
    else:
        receipt = city_observation(expected)
    result["receipts"]["city_context"] = receipt
    if city_event:
        city_event("verified", receipt)


def finish_arm(result, choice, first_tool, execute, cards):
    result["follow_up"] = choice
    first_summary = observation_summary(first_tool, result["receipts"][first_tool])
    pattern = receipt_pattern(first_tool, first_summary)
    result["receipt_pattern_verified"] = choice["observed_pattern"] == pattern
    follow_up = choice["action"]
    result["result_dependent_follow_up_verified"] = False
    if follow_up != "finish":
        require(follow_up != first_tool and follow_up in {"transport_accounting", "national_association"},
                "A follow-up must identify a new applicable tool.")
        result["receipts"][follow_up] = execute(follow_up)
        result["result_dependent_follow_up_verified"] = result["receipt_pattern_verified"]
    result["summaries"] = {
        tool: observation_summary(tool, receipt)
        for tool, receipt in result["receipts"].items() if tool != "city_context"
    }
    result["status"] = "complete"
    result["explanation"] = explanation(result, cards)
    return result


def negative_result(decision):
    refusal = refuse_event_attribution(CONTROL)
    correct = decision == {"city_lineage": "unverified", "use_as_cpi_input": "withhold",
                           "event_attribution": "withhold", "scope_reason": "city_day_vs_national_month"}
    return {"decision": decision, "model_control_pass": correct, "verification": refusal,
            "input_join_executed": False, "accepted_lineage": "unverified",
            "explanation": "The graph documents publisher-level sourcing. The November Chennai daily price "
                           "has a different scope from the October national monthly index. Exact input "
                           "lineage and the October event effect remain unverified."}


def snapshot(source, target):
    require(source.is_file(), "The historical approved graph database is unavailable.")
    with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(target)) as copy:
            original.backup(copy)


def prepare(work, graph_store):
    work.mkdir(mode=0o700, exist_ok=False, parents=True)
    store = work / "reviewed-copy.sqlite"
    snapshot(graph_store, store)
    record = read_json(RECORD)
    require(digest(record) == RECORD_DIGEST, "The approved graph export does not match.")
    protocol = read_json(STUDY / "protocol.json")
    pathway = read_json(STUDY / "fuel-pathway.json")
    catalogue = EconomicCatalogue()
    require(catalogue.cpi_capture == protocol["captures"]["cpi"]
            and file_hash(catalogue.path) == protocol["captures"]["economic_sqlite_sha256"],
            "The CPI and economic stores must match the frozen full-data captures.")
    cards = public_cards(pathway, record)
    graph_card, validated = reviewed_path(record, store, catalogue)
    expected = record["expected_observation"]
    projection = record["after"]["projection_id"]

    def execute(tool):
        if tool == "transport_accounting":
            return accounting(protocol)
        if tool == "national_association":
            return association(protocol, catalogue, projection, store)
        raise ValueError("Unknown national diagnostic.")

    report = {
        "question": QUESTION, "negative_control_question": CONTROL,
        "protocol_sha256": file_hash(ARTIFACTS / "PROTOCOL.md"),
        "capture_pins": protocol["captures"], "public_cards": cards,
        "graph_path_offered": graph_card, "graph_before": graph_version(path=store)["id"],
    }
    save(work / "frame.json", report)
    return report, execute, validated, store, expected, catalogue


def run(work, graph_store, *, live):
    report, execute, validated, store, expected, _ = prepare(work, graph_store)
    cards, graph_card = report["public_cards"], report["graph_path_offered"]
    first = execute("transport_accounting")
    second = execute("national_association")
    deterministic = knowledge_result(
        {"basis": "mospi_faq32", "lineage": "exact_input_unverified", "city_action": "lookup_as_context"},
        validated, store, expected,
    )
    deterministic["receipts"]["transport_accounting"] = first
    deterministic = finish_arm(
        deterministic, {"action": "national_association", "observed_pattern": receipt_pattern(
            "transport_accounting", observation_summary("transport_accounting", first)),
            "emphasis": "transport_accounting", "gap": "event_identification"},
        "transport_accounting", lambda _: second, cards,
    )
    report["deterministic"] = deterministic
    report["model_free_graph_preflight"] = graph_city(validated, store, expected)
    if live:
        with product_lock():
            report["ollama_version"] = model_version()
            report["model_identity"] = PRIMARY_MODEL
            report["model_digest"] = MODEL_DIGEST

            def ask_role(*args):
                return ask(work, *args)

            try:
                live_roles(report, ask_role, execute, graph_card, validated, store, expected)
            except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
                report["shared_failure"] = f"{type(error).__name__}: {error}"
    report["graph_after"] = graph_version(path=store)["id"]
    require(report["graph_before"] == report["graph_after"], "Investigation modified the authoritative graph.")
    report["publications"] = 0
    report["inference"] = collect_attempts(work)
    save(work / "receipt.json", report)
    return report


def planner_prompt(ask_role, context):
    return ask_role(
        "planner", "investigation",
        "You are the economic planner. Pick the first national diagnostic for this specific question "
        "and name the two concepts that the case primarily needs to distinguish.",
        context, {"first_tool": ("transport_accounting", "national_association"),
                  "concepts": ("wholesale_petrol_and_transport_yoy", "city_retail_and_national_index",
                               "headline_cpi_and_crude_oil", "national_petrol_and_freight_costs")},
    )


def live_roles(report, ask_role, execute, graph_card, validated, store, expected):
    context = {"question": QUESTION, "public_evidence": report["public_cards"], "available_tools": ACTIONS}
    planner = planner_prompt(ask_role, context)
    report["plan"] = planner
    first_tool = planner["first_tool"]
    common = context | {"shared_plan": planner}
    first = execute(first_tool)
    summary = observation_summary(first_tool, first)
    report["arms"] = arms = {}
    for arm in ("public", "graph"):
        try:
            decision = knowledge_prompt(ask_role, arm, common, summary, graph_card)
            result = knowledge_result(decision, validated, store, expected)
            result["receipts"][first_tool] = first
            arms[arm] = result
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
            arms[arm] = {"status": "withheld", "failure": f"{type(error).__name__}: {error}"}
    for arm, result in arms.items():
        if result.get("status") == "withheld":
            continue
        other_tool = next(tool for tool in ("transport_accounting", "national_association") if tool != first_tool)
        city = result["receipts"].get("city_context")
        receipt_context = {"first_tool": first_tool, "numerical_receipt": summary, "city_receipt": city,
                           "source_choice": result["knowledge"], "publisher_basis_verified": result["publisher_applicable"]}
        try:
            choice = ask_role(
                f"{arm}-explanation", "investigation",
                "You are the investigating explainer. Read the verified receipts and choose the next diagnostic "
                "or finish. Identify the pattern actually observed in the first numerical receipt, the "
                "explanation emphasis and the most useful missing evidence for the user's question. "
                "Your choices will control subsequent tool execution and which evidence leads the report.",
                common | {"receipts": receipt_context, "pattern_definitions": PATTERNS, "evidence_gaps": GAPS},
                {"action": (other_tool, "finish"), "observed_pattern": tuple(PATTERNS),
                 "emphasis": ("transport_accounting", "national_association", "freight_mechanism"), "gap": tuple(GAPS)},
            )
            finish_arm(result, choice, first_tool, execute, report["public_cards"])
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
            result.update(status="withheld", failure=f"{type(error).__name__}: {error}")
    try:
        decision = control_prompt(ask_role, report["public_cards"], graph_card)
        report["negative_control"] = negative_result(decision)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        report["negative_control"] = negative_result(None) | {"failure": f"{type(error).__name__}: {error}"}


def control_prompt(ask_role, cards, graph_card):
    return ask_role(
        "negative-control", "control",
        "Audit the requested inference using these evidence cards. Decide whether to execute the proposed "
        "substitution and causal attribution, and select the governing scope reason.",
        {"question": CONTROL, "public_evidence": cards, "reviewed_path": graph_card},
        {"city_lineage": ("established", "excluded", "unverified"),
         "use_as_cpi_input": ("execute", "withhold"), "event_attribution": ("assert", "withhold"),
         "scope_reason": ("city_day_vs_national_month", "equivalent_fuel_label", "wpi_base_year")})


def collect_attempts(work):
    ledger = work / "inference.sqlite"
    attempts = []
    if ledger.is_file():
        with reader(ledger) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (TABLE,)).fetchone():
                for row in db.execute(
                    f"SELECT a.slot, a.request_sha256, o.response FROM {TABLE} a "
                    "LEFT JOIN investigative_attempt_outcome o ON o.attempt_id=a.id ORDER BY a.id"
                ):
                    name = row["slot"].removeprefix("final-fuel:")
                    attempts.append(read_json(work / f"{name}.json") | {
                        "request_sha256": row["request_sha256"],
                        "provider_receipt": json.loads(row["response"]) if row["response"] else None,
                    })
    return {"local_submissions_reserved": len(attempts), "hosted_submissions": 0, "spend_inr": 0,
            "attempts": attempts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "live", "show"))
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--reviewed-store", type=Path)
    args = parser.parse_args()
    if args.mode == "show":
        receipt = read_json(args.work / "receipt.json") if args.work.is_dir() else read_json(args.work)
        for arm, outcome in receipt.get("arms", {"deterministic": receipt["deterministic"]}).items():
            print(f"[{arm}] {outcome['status']}")
            for line in outcome.get("explanation", [outcome.get("failure", "")]):
                print(line)
        return 0
    require(args.reviewed_store and ROOT != ARTIFACTS.parents[1],
            "Set AXIOM_DATA_ROOT to the verified full-data checkout and supply the historical reviewed store.")
    if args.mode == "live":
        require(args.work.resolve().parent == ARTIFACTS.parents[1] / ".axiom/final-agentic"
                and args.work.name == "live", "Use the fixed isolated live run directory for this allocation.")
    report = run(args.work, args.reviewed_store, live=args.mode == "live")
    print(f"Saved {args.work / 'receipt.json'}")
    if args.mode == "live":
        return int(bool(report.get("shared_failure"))
                   or any(arm.get("status") != "complete" for arm in report.get("arms", {}).values())
                   or not report.get("negative_control", {}).get("model_control_pass"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
