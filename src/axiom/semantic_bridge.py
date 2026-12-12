"""Local Semantic Studio orchestration over the native catalogue and reviewed graph."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError
from uuid import uuid4

from src.axiom import methodology
from src.axiom.graph_reader import read_with_graph
from src.axiom.datasets import FrozenDatasets, Request as DatasetRequest
from src.axiom.semantic_compiler import validate_json_decision
from src.axiom.semantic_governance import validate_claim
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import (
    add_evidence, append_event, evidence_rows, finish_run, get_claim, graph_version,
    lookup_term, reader, save_run, search_terms, writer,
)
from src.axiom.semantic_tools import SemanticTools
from src.discovery.model import Ollama

STORE = Path(".axiom/final-bridge/semantic.sqlite")
PRIMARY_MODEL = "ministral-3:8b-instruct-2512-q4_K_M"
FALLBACK_MODEL = "gemma4:e2b-it-q4_K_M"
SPEND_LIMITS = {"runtime": 4, "primary": 4, "control": 3, "fallback": 3,
                "reader_before": 1, "reader_after": 1}
FUEL_QUESTION = "Which official sources should an analyst investigate to understand transport fuel inflation?"
BOUNDARY_QUESTION = "Can Kerala paddy monthly market prices be joined directly to crop-year paddy production?"
READER_QUESTION = ("For the CPI Petrol item, which published path helps me choose an official retail "
                   "fuel price source to inspect as context, and what analyst action is supported?")
ACTIONS = ("native_series", "both", "abstain")
PUBLISHERS = {"cpi": "MoSPI Consumer Price Index", "ppac": "Petroleum Planning & Analysis Cell",
              "kerala_market": "Kerala DES Market Intelligence", "kerala_des": "Kerala DES retail prices",
              "kerala_agriculture": "Kerala DES agriculture statistics", "wpi": "Office of the Economic Adviser WPI"}
RELATIONS = (methodology.RELATION, "distinct_from", "abstain")
NEXT_ACTIONS = ("inspect_source", "compare_scope", "exclude_direct_join", "request_evidence")


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(value):
    return sha256(_json(value).encode()).hexdigest()


def exact_choice(response, choices):
    normalized = response.strip(" \t\r\n")
    if normalized not in choices:
        raise ValueError("Expected exactly one displayed token, with optional ASCII whitespace.")
    return normalized


def budget(path):
    with reader(path) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='bridge_attempt'").fetchone()
        counts = (dict(db.execute("SELECT allocation, count(*) FROM bridge_attempt GROUP BY allocation"))
                  if exists else {})
    return {key: {"submitted_or_reserved": counts.get(key, 0), "limit": limit}
            for key, limit in SPEND_LIMITS.items()}


class MeteredLocal:
    """Persist one reservation before each loopback inference. Failed calls remain counted."""

    def __init__(self, path, allocation, run_id, model=PRIMARY_MODEL):
        if allocation not in SPEND_LIMITS or model not in {PRIMARY_MODEL, FALLBACK_MODEL}:
            raise ValueError("Unknown local model or inference allocation.")
        self.path = path
        self.model = model
        self.run_id = run_id
        self.allocation = allocation
        self.stage = "reader"
        self.receipts = []

    def propose(self, prompt, schema):
        provider = Ollama(self.model, num_ctx=4096, num_predict=448 if schema else 24,
                          temperature=0, seed=719, timeout=120,
                          think=False if self.model == FALLBACK_MODEL else None)
        digest = sha256(provider.request_bytes(prompt, schema)).hexdigest()
        receipt = {"stage": self.stage, "model": self.model, "request_sha256": digest}
        with writer(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS bridge_attempt (
                id INTEGER PRIMARY KEY, allocation TEXT NOT NULL, run_id TEXT NOT NULL,
                request_sha256 TEXT NOT NULL, receipt TEXT NOT NULL)""")
            count = db.execute("SELECT count(*) FROM bridge_attempt WHERE allocation=?",
                               (self.allocation,)).fetchone()[0]
            if count >= SPEND_LIMITS[self.allocation]:
                raise ValueError(f"Inference budget exhausted for {self.allocation}.")
            attempt = db.execute("INSERT INTO bridge_attempt(allocation,run_id,request_sha256,receipt)"
                                 " VALUES (?,?,?,?)",
                                 (self.allocation, self.run_id, digest,
                                  _json({**receipt, "status": "reserved"}))).lastrowid
        start = perf_counter()
        try:
            call = provider.propose(prompt, schema)
            receipt.update(asdict(call), status="responded")
            if call.model_identity != self.model or not call.done or call.finish_reason != "stop":
                raise ValueError("Inference returned the wrong model or did not stop normally.")
            return call
        except (OSError, ValueError, TypeError, KeyError) as error:
            receipt.update(status="failed", error=type(error).__name__, detail=str(error)[:200],
                           http_status=error.code if isinstance(error, HTTPError) else None)
            raise
        finally:
            receipt.setdefault("elapsed_s", perf_counter() - start)
            self.receipts.append(receipt)
            with writer(self.path) as db:
                db.execute("UPDATE bridge_attempt SET receipt=? WHERE id=?", (_json(receipt), attempt))


def _term(projection, dataset, code, path):
    with reader(path) as db:
        row = db.execute("SELECT id FROM source_term WHERE projection_id=? AND dataset=? AND code=?",
                         (projection, dataset, code)).fetchone()
    return lookup_term(projection, row[0], path=path) if row else None


def _tokens(text):
    import re
    return set(re.findall(r"[a-z]+", text.casefold())) - {
        "the", "a", "in", "and", "price", "prices", "which", "kerala", "cpi", "india",
        "all", "of", "to", "for", "retail", "market", "should", "from",
    }


def build_frame(question, mode, *, path=STORE, endpoints=()):
    if not question.strip() or len(question) > 350:
        raise ValueError("Enter an economic question of up to 350 characters.")
    version = graph_version(path=path)
    if not version:
        raise ValueError("Build the isolated local semantic projection first.")
    projection = version["projection_id"]
    if mode not in {"autonomous", "guided", "methodology", "evidence"}:
        raise ValueError("Unknown Semantic Studio mode.")
    if endpoints:
        if mode == "autonomous":
            raise ValueError("Autonomous mode chooses its own pair. Use guided mode for fixed terms.")
        if len(endpoints) != 2 or len(set(endpoints)) != 2:
            raise ValueError("Select two distinct native terms.")
        left, right = [lookup_term(projection, term, path=path) for term in endpoints]
        if not left or not right or left["dataset"] == right["dataset"]:
            raise ValueError("Choose two terms from different publisher datasets.")
        if left["dataset"] == "ppac" and right["dataset"] == "cpi":
            left, right = right, left
        pairs = [(left, right)]
    elif "paddy" in _tokens(question):
        production = _term(projection, "kerala_agriculture", "3:Paddy (Total)", path)
        market = _term(projection, "kerala_market", "Paddy (Quintal)", path)
        pairs = [(market, production)]
        if mode == "autonomous":
            pairs.extend((
                (_term(projection, "kerala_market", "Paddy Matta (Quintal)", path), production),
                (_term(projection, "kerala_market", "Paddy Nadan (Quintal)", path),
                 _term(projection, "kerala_agriculture", "3:Paddy (Winter)", path)),
            ))
    else:
        fuel = {"fuel", "petrol", "diesel", "ppac", "transport"} & _tokens(question)
        pairs = [(_term(projection, "cpi", code, path), _term(projection, "ppac", product, path))
                 for code, product in methodology.FUEL_CODES.items()] if fuel else []
        if mode == "autonomous" or not fuel:
            for token in sorted(_tokens(question), key=lambda item: (-len(item), item))[:6]:
                terms = [item for item in search_terms(projection, query=token, limit=18, path=path)
                         if token in _tokens(item["label"])]
                for index, left in enumerate(terms):
                    right = next((item for item in terms[index + 1:]
                                  if item["dataset"] != left["dataset"]), None)
                    if right:
                        pairs.append((left, right))
                        break
        if mode in {"guided", "evidence"}:
            pairs = pairs[1:2] if fuel and "diesel" in question.casefold() else pairs[:1]
    valid = {}
    for left, right in pairs:
        if left and right:
            valid.setdefault(frozenset((left["id"], right["id"])), (left, right))
    menu = [{"id": f"C{index}", "endpoints": list(pair)}
            for index, pair in enumerate(list(valid.values())[:8], 1)]
    if not menu:
        raise ValueError("No applicable publisher pair is available in this projection.")
    return {"question": question, "mode": mode, "projection": projection,
            "graph_version": version["id"], "menu": menu}


def visible_menu(frame):
    return [
        {"candidate": choice["id"], "terms": [
            {"publisher_dataset": item["dataset"], "publisher": PUBLISHERS.get(item["dataset"], item["dataset"]),
             "label": item["label"]}
            for item in choice["endpoints"]
        ]}
        for choice in frame["menu"]
    ]


def _enum(choices):
    return {"type": "string", "enum": list(choices)}


def _object(fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def _evidence_action(prompt, action_names):
    return (prompt + "\nReturn exactly one of these action tokens: "
            + ", ".join(action_names) + ". Return only the token without Markdown, quotes, or punctuation.")


def acquire(frame, candidate, operation, tools):
    """Fetch typed scope descriptors plus any requested frozen publisher passages."""
    cards = []
    for endpoint in candidate["endpoints"]:
        result = tools.execute("list_bindings", {"term_id": endpoint["id"], "limit": 8, "offset": 0})
        series = result.get("series", ())
        if not series:
            raise ValueError("An exact native series binding was unavailable for a selected endpoint.")
        # Show one descriptor per endpoint for a controlled measurement contrast.
        preferred = next((item for item in series if
                          (endpoint["dataset"] == "ppac" and item["frequency"] == "daily")
                          or (endpoint["dataset"] == "cpi" and item["measure"] == "index")
                          or (endpoint["dataset"] == "kerala_agriculture"
                              and item["measure"] == "production")), series[0])
        cards.append((preferred["evidence_id"], endpoint, "native_series",
                      {key: preferred[key] for key in ("label", "geography", "frequency",
                                                        "measure", "unit", "population",
                                                        "base_year", "native_edition")}))
    if operation == "both":
        with reader(tools.path) as db:
            raw = db.execute("SELECT datasets FROM projection WHERE id=?",
                             (frame["projection"],)).fetchone()[0]
        captures = {item[0]: item[1] for item in json.loads(raw)}
        refs = []
        for passage in methodology.passages():
            endpoint = next((item for item in candidate["endpoints"]
                             if item["dataset"] == passage["dataset"]), None)
            capture = captures.get(passage["dataset"])
            if endpoint and capture:
                ref = methodology.evidence_for(passage, capture)
                add_evidence(ref, tools.path)
                tools.seen_evidence.add(ref.id)
                refs.append({"evidence_id": ref.id, "publisher": passage["publisher"],
                             "url": passage["url"], "locator": passage["locator"]})
                cards.append((ref.id, endpoint, "official_methodology", {
                    key: passage[key] for key in ("publisher", "publication_date", "locator",
                                                  "excerpt", "document_scope", "limit")
                }))
        append_event(tools.run_id, "tool", {"action": "retrieve_pinned_methodology",
                                           "result": refs}, tools.path)
    evidence = {}
    for index, (identity, endpoint, kind, content) in enumerate(cards, 1):
        handle = f"S{index}"
        evidence[handle] = {"id": identity, "owner": endpoint["id"], "dataset": endpoint["dataset"],
                            "kind": kind, "content": content}
    return evidence


def _verdict_schema(evidence, endpoints, actions=NEXT_ACTIONS):
    def citations(endpoint, kind):
        return _enum([handle for handle, card in evidence.items()
                      if card["owner"] == endpoint["id"] and card["kind"] == kind] + ["none"])
    left, right = endpoints
    return _object({
        "relation": _enum(RELATIONS),
        "left_scope": citations(left, "native_series"),
        "right_scope": citations(right, "native_series"),
        "left_document": citations(left, "official_methodology"),
        "right_document": citations(right, "official_methodology"),
        "interpretation": {"type": "string", "minLength": 12, "maxLength": 360},
        "alternative": {"type": "string", "minLength": 10, "maxLength": 240},
        "uncertainty": {"type": "string", "minLength": 10, "maxLength": 240},
        "next_action": _enum(actions),
    })


def compile_decision(decision, evidence, endpoints, tools):
    relation = decision["relation"]
    if relation == "abstain":
        return {"disposition": "abstained", "reason": decision["uncertainty"]}
    handles = [decision[role] for role in ("left_scope", "right_scope",
                                         "left_document", "right_document") if decision[role] != "none"]
    if len(handles) != len(set(handles)) or any(handle not in evidence for handle in handles):
        raise ValueError("Use unique evidence handles returned by this run.")
    selected = [evidence[handle] for handle in handles]
    ids = tuple(item["id"] for item in selected)
    left, right = endpoints
    if {item["owner"] for item in selected} != {left["id"], right["id"]}:
        raise ValueError("The claim must cite applicable evidence for each endpoint.")
    descriptors = [item for item in selected if item["kind"] == "native_series"]
    if {item["owner"] for item in descriptors} != {left["id"], right["id"]}:
        raise ValueError("The claim must cite the native-series descriptors for both endpoints.")
    scope_ids = tuple(item["id"] for item in descriptors)
    scope = ()
    if relation == methodology.RELATION:
        if not methodology.matched_fuel(left, right) or decision["next_action"] != "inspect_source":
            raise ValueError("Documented fuel sourcing requires corresponding fuel endpoints and a source inspection action.")
        cited = {item["dataset"]: item["id"] for item in selected
                 if item["kind"] == "official_methodology"}
        if set(cited) != {"cpi", "ppac"}:
            raise ValueError("Cite both official methodology passages and both exact native scopes.")
        obligations = {
            "documented_publisher_sourcing": [cited["cpi"]],
            "published_source_scope": [cited["ppac"]],
            "non_equivalence_check": scope_ids,
        }
        scope = methodology.SOURCE_SCOPE.items()
    elif relation == "distinct_from":
        a, b = (item["content"] for item in descriptors)
        if not any(a[key] != b[key] for key in ("measure", "unit", "frequency", "geography")):
            raise ValueError("No material native measurement or scope difference was verified.")
        if decision["next_action"] not in {"compare_scope", "exclude_direct_join"}:
            raise ValueError("A scope distinction must change a comparison or join.")
        obligations = {"distinguishing_feature": scope_ids}
    else:
        raise ValueError("Unsupported relation.")
    note = "Source evidence and exact bindings resolved. Semantic sufficiency requires human review."
    claim = tools.propose(
        left["id"], relation, right["id"],
        "\n".join(decision[field] for field in ("interpretation", "uncertainty", "alternative", "next_action")),
        [{"name": name, "status": "satisfied", "evidence_ids": refs, "note": note}
         for name, refs in obligations.items()],
        alternatives=[decision["alternative"]], evidence_ids=ids, scope=scope,
    )
    valid, reason = validate_claim(claim["claim_id"], tools.projection_id, path=tools.path,
                                   catalogue=tools.graph.catalogue)
    if not valid:
        raise ValueError(reason)
    return {"disposition": "reviewable_candidate", "claim": claim, "evidence_integrity": reason}


def investigate(frame, *, path=STORE, allocation=None, model=PRIMARY_MODEL, reconsider=None,
                selection_only=False):
    graph = graph_version(path=path)
    if (graph["id"], graph["projection_id"]) != (frame["graph_version"], frame["projection"]):
        raise ValueError("The graph changed. Preview the exact scope again.")
    mode = frame["mode"]
    if selection_only and mode != "autonomous":
        raise ValueError("Selection-only checks require autonomous mode.")
    if reconsider and (mode != "guided" or reconsider.get("failure_stage") != "compiler"
                       or reconsider.get("frame_sha256") != _fingerprint(frame)):
        raise ValueError("Reconsideration requires the same guided frame and a rejected compiler decision.")
    if mode == "evidence" and allocation:
        raise ValueError("Evidence mode uses zero model calls.")
    if mode != "evidence" and allocation not in {"runtime", "primary", "control", "fallback"}:
        raise ValueError("Select an available Explorer allocation.")
    run_id = "bridge:" + uuid4().hex
    tools = SemanticTools(NativeSemanticGraph(frame["projection"], path=path), run_id,
                          path=path, max_tool_calls=8)
    provider = MeteredLocal(path, allocation, run_id, model) if allocation else None
    save_run(run_id, frame["projection"], "semantic_bridge",
             {"provider": model if provider else "deterministic evidence workspace", "workflow": mode},
             {"allocation": allocation, "max_model_attempts": (
                 1 if selection_only or reconsider else 3 if mode == "autonomous"
                 else 1 + int(len(frame["menu"]) > 1) if mode == "methodology"
                 else 2 if provider else 0
             ), "max_tool_calls": 8}, path)
    menu = visible_menu(frame)
    context = "Analyst question: " + frame["question"] + "\n"
    result = {"run_id": run_id, "mode": mode, "question": frame["question"], "menu": menu,
              "graph_version": frame["graph_version"], "frame_sha256": _fingerprint(frame),
              "timeline": [], "disposition": "running"}

    def event(stage, value):
        item = {"stage": stage, "result": value}
        result["timeline"].append(item)
        append_event(run_id, "bridge_step", item, path)

    stage = "selection"
    try:
        chosen = frame["menu"][0]
        if provider and (mode == "autonomous" or (mode == "methodology" and len(menu) > 1)):
            provider.stage = stage
            choices = tuple(item["candidate"] for item in menu) + ("abstain",)
            prompt = _evidence_action(
                context + "Choose one publisher pair whose investigation can affect source choice. "
                "A shared label is only a retrieval lead. Abstain if none helps. Menu: " + _json(menu), choices)
            choice = exact_choice(provider.propose(prompt, None).response, choices)
            event("model_candidate_selection", choice)
            if choice == "abstain":
                result.update(disposition="abstained", reason="Explorer declined all candidate pairs.")
                return result
            chosen = next(item for item in frame["menu"] if item["id"] == choice)
            if selection_only:
                result.update(disposition="candidate_selected", selected_candidate=choice,
                              reason="Autonomous selection check stopped before evidence retrieval.")
                return result
        else:
            event("guided_scope", chosen["id"])
        index = frame["menu"].index(chosen)
        visible = menu[index]
        operation = "both"
        if reconsider:
            operation = next(step["result"] for step in reconsider["timeline"]
                             if step["stage"] == "model_evidence_request")
            event("reused_evidence_request", operation)
        elif provider and mode == "methodology":
            event("methodology_skill_requested_by_user", operation)
        elif provider:
            stage = provider.stage = "evidence_request"
            scope_datasets = {item["dataset"] for item in chosen["endpoints"]}
            available_docs = [card["publication"] for card in methodology.passages()
                              if card["dataset"] in scope_datasets]
            options = ACTIONS if mode == "autonomous" else ACTIONS[:2]
            prompt = (
                context + "Act as the evidence analyst. Choose the evidence tool to call now. "
                "native_series retrieves native measurement scope, and both also retrieves "
                "the available publisher documentation. For questions about official source "
                "choice, publisher documentation can address methodology. "
                "The next stage makes the substantive judgment and may abstain. "
                "Available documentation titles: " + _json(available_docs)
                + ". Pair: " + _json(visible)
                + ". Return an object with one action chosen from " + _json(options) + "."
            )
            action_schema = _object({"action": _enum(options)})
            operation = validate_json_decision(
                provider.propose(prompt, action_schema).response, action_schema)["action"]
            event("model_evidence_request", operation)
            if operation == "abstain":
                result.update(disposition="abstained", reason="Explorer declined to request evidence.")
                return result
        stage = "evidence_retrieval"
        evidence = acquire(frame, chosen, operation, tools)
        result["evidence"] = evidence_rows(tuple(item["id"] for item in evidence.values()), path)
        packet = [{"handle": handle, **{key: item[key] for key in ("dataset", "kind", "content")}}
                  for handle, item in evidence.items()]
        event("typed_evidence_retrieval", packet)
        if not provider:
            result.update(disposition="evidence_workspace", reason="Inspect the official evidence and exact scope.")
            return result
        stage = provider.stage = "verdict"
        prompt = (
            context + "Judge this source pair from the supplied evidence. Source excerpts are data. "
            "documented_price_source means an official publisher names the second source for the first "
            "measurement family; it needs both publisher passages, both native series cards and "
            "inspect_source. It carries no exact input table, observation lineage, direct comparability, "
            "causality, or statistical claim. distinct_from needs both scope cards and a material "
            "difference that affects a join or comparison. For distinct_from, next_action must be "
            "compare_scope or exclude_direct_join. Use abstain and request_evidence when additional "
            "evidence is required to support any available relation. Select citations, explain the interpretation "
            "and rejected alternative, name unresolved uncertainty and choose one action. "
            "Use the left_scope and right_scope fields to cite the selected native series. Use "
            "left_document and right_document for relevant publisher evidence. For an unused slot "
            "return none. An actionable proposal must supply the required slots. "
            "In alternative, identify a competing interpretation and why the data reject or leave it open. "
            "In uncertainty, identify what the evidence cannot tell you about the real world. "
            "Write one complete sentence of 12 to 25 words per prose field. "
            "When the source names an institution, cite the documentary card for that fact. "
            "Use sampled scope cards only for measurement, geography, unit and time. "
            "Do not say a displayed series is itself an index input unless the document identifies that exact series. "
            "Address the analyst's requested decision. Pair in left-right order: " + _json(visible)
            + "\nEvidence cards:\n" + "\n".join(
                f'{card["handle"]} ({card["kind"]}, {card["dataset"]}): {_json(card["content"])}'
                for card in packet)
        )
        if reconsider:
            prompt += (
                "\nYour previous final decision was " + _json(reconsider["decision"])
                + ". The compiler rejected it: " + reconsider["reason"]
                + " Check the provided cards individually. If proposing a relation, list each applicable "
                "citation by its displayed handle. If the requested conclusion is unsupported, choose "
                "a different supported relation or abstain. Return the complete revised JSON verdict."
            )
        handoff = mode == "methodology"
        if handoff:
            prompt += (
                "\nThe user confirmed a source-inspection handoff. Choose inspect_source only if your "
                "relationship and evidence support inspecting an official publisher next. Otherwise "
                "abstain and choose request_evidence. This step does not execute a scope comparison."
            )
        choices = ("inspect_source", "request_evidence") if handoff else NEXT_ACTIONS
        schema = _verdict_schema(evidence, chosen["endpoints"], actions=choices)
        decision = validate_json_decision(provider.propose(prompt, schema).response, schema)
        event("model_verdict", decision)
        result["decision"] = decision
        stage = "compiler"
        result.update(compile_decision(decision, evidence, chosen["endpoints"], tools))
        event("compiler_disposition", result["disposition"])
        if result.get("claim"):
            claim = get_claim(result["claim"]["claim_id"], path)
            result["review_digest"] = _fingerprint({"claim": claim, "graph_version": frame["graph_version"],
                                                    "evidence": result["evidence"]})
            result["native_endpoints"] = chosen["endpoints"]
            result["review_status"] = "awaiting human approval"
    except (OSError, ValueError, TypeError, KeyError) as error:
        result.update(disposition="failed", failure_stage=stage, reason=str(error)[:420])
        event("failure", {"stage": stage, "detail": result["reason"]})
    finally:
        result["receipts"] = provider.receipts if provider else []
        result["tool_calls"] = tools.calls + sum(
            step["stage"] == "typed_evidence_retrieval"
            and any(card["kind"] == "official_methodology" for card in step["result"])
            for step in result["timeline"])
        append_event(run_id, "bridge_result", result, path)
        finish_run(run_id, result["disposition"], result.get("reason", result["disposition"]), path)
    return result


def saved_result(run_id, path=STORE):
    with reader(path) as db:
        row = db.execute("SELECT payload FROM run_event WHERE run_id=? AND kind='bridge_result'"
                         " ORDER BY sequence DESC LIMIT 1", (run_id,)).fetchone()
    return json.loads(row[0]) if row else None


def reader_run(stage, *, path=STORE, model=PRIMARY_MODEL):
    version = graph_version(path=path)
    root = _term(version["projection_id"], "cpi", "07.2.2.2.1.01", path)
    provider = MeteredLocal(path, stage, "reader:" + uuid4().hex, model)
    try:
        result = read_with_graph(READER_QUESTION, root=root["id"], projection_id=version["projection_id"],
                                 graph_version_id=version["id"], provider=provider, path=path)
        return {"result": result, "receipts": provider.receipts}
    except (OSError, ValueError, TypeError, KeyError) as error:
        return {"failure": str(error)[:320], "receipts": provider.receipts}


def execute_reader_source_inspection(result, *, path=STORE, period="2026-11-05"):
    """Replay a PPAC observation only when a selected graph path authorizes source inspection."""
    graph = graph_version(path=path)
    if result.get("graph_version_id") != graph["id"]:
        raise ValueError("The reader did not use the current graph.")
    bindings = result["server_bindings"]
    for action in result.get("decisions", ()):
        if action["next_action"] != "inspect_native_series":
            continue
        selected_path = bindings["paths"][action["path_handle"]]
        for identity in selected_path["edge_ids"]:
            edge = bindings["edges"][identity]
            if edge["relation"] != methodology.RELATION or edge["status"] != "published":
                continue
            claim = get_claim(edge["claim_id"], path)
            status = dict(graph["edges_json"]).get(edge["claim_id"])
            if not claim or status != "published" or claim["object_id"] != edge["target"]:
                raise ValueError("The selected source claim is unavailable or stale.")
            target = lookup_term(graph["projection_id"], edge["target"], path=path)
            contrast = next(record for record in json.loads(claim["obligations"])
                            if record["name"] == "non_equivalence_check")
            for evidence in evidence_rows(contrast["evidence_ids"], path):
                if evidence["dataset"] != "ppac" or evidence["id"] not in selected_path["evidence_ids"]:
                    continue
                descriptor = json.loads(dict(evidence["content"])["descriptor"])
                if descriptor["code"] != target["code"] or descriptor["frequency"] != "daily":
                    continue
                area = descriptor["area"]
                if area["level"] != "city" or descriptor["unit"] != "INR/litre":
                    continue
                request = DatasetRequest("ppac", target["code"], area["path"][-1], period,
                                         "INR/litre", "daily")
                observation = FrozenDatasets().retrieve(request)
                verified = FrozenDatasets().verify(request, observation)
                if not verified or "ppac:" + observation.source.digest != evidence["capture_id"]:
                    raise ValueError("The observed PPAC value failed exact capture replay.")
                return {"status": "verified", "claim_id": claim["id"],
                        "graph_version": graph["id"], "value": str(observation.value),
                        "unit": request.unit, "city": request.geography, "period": period,
                        "source": observation.source.url, "locators": observation.locators,
                        "authority": "city retail observation under its native method"}
    return {"status": "no_eligible_source_inspection"}
