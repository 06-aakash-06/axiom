"""Bounded model decisions compiled into reviewable, run-scoped graph claims."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from itertools import combinations
import json
import math
import re
from pathlib import Path
import uuid

from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_governance import REQUIRED_OBLIGATIONS, validate_claim
from src.axiom.semantic_store import (
    STORE, append_event, evidence_rows, finish_run, latest_projection, lookup_term,
    projection_terms, save_run, reader,
)
from src.axiom.semantic_tools import SemanticTools


CASE_QUESTIONS = {
    "open": (
        "I want to investigate how Kerala household food prices and local market quotes "
        "relate. Which records are worth examining, and what apparent connection could "
        "lead an analyst to compare the wrong things?"
    ),
    "boundary": (
        "Can a monthly Kerala paddy market quote be compared directly with the available "
        "paddy crop statistics? Choose the records that make the decision worth examining."
    ),
}

CASE_DATASETS = {
    "open": {"cpi", "wpi", "kerala_market", "kerala_des", "kerala_agriculture"},
    "boundary": {"kerala_market", "kerala_agriculture"},
}

STOP_WORDS = frozenset({
    "all", "and", "area", "beverages", "cereals", "consumer", "daily", "district",
    "excluding", "family", "food", "fresh", "general", "goods", "india", "index",
    "item", "items", "kerala", "local", "market", "monthly", "other", "per",
    "price", "prices", "product", "products", "quintal", "rural", "state", "total",
    "unit", "urban", "with", "without", "yield", "kg", "nos", "rs", "tonne",
})

MAX_MENU_CANDIDATES = 12
MAX_CANDIDATE_WORD_FREQUENCY = 50
MAX_TOOL_CALLS = 12
MAX_PRIMARY_CALLS_PER_CASE = 3
ALLOWED_EVIDENCE_AUTHORITIES = frozenset({
    "official_catalogue_metadata", "economic_catalogue_series",
})


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def _decoded_attributes(term):
    result = {}
    for name, value in term.get("attributes", ()):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                pass
        result[name] = value
    return result


def _tokens(label):
    return {
        token for token in re.findall(r"[a-z0-9]+", label.casefold())
        if len(token) >= 4 and token not in STOP_WORDS
    }


def _eligible_term(term, case_id):
    dataset = term["dataset"]
    if dataset not in CASE_DATASETS[case_id]:
        return False
    if case_id == "boundary":
        attributes = _decoded_attributes(term)
        if "paddy" not in _tokens(term["label"]):
            return False
        if re.search(r"\b(excluding|except|without)\s+(?:the\s+)?paddy\b",
                     term["label"], flags=re.IGNORECASE):
            return False
        if dataset == "kerala_market":
            return ("price" in attributes.get("measurements", ())
                    and "market_centre" in attributes.get("geography_levels", ()))
        measurements = set(attributes.get("measurements", ()))
        return (dataset == "kerala_agriculture"
                and bool(measurements & {"area", "production", "yield"})
                and "price" not in measurements)
    attributes = _decoded_attributes(term)
    if dataset == "cpi":
        return (term["code"].startswith("01.")
                and attributes.get("taxonomy_level") == "item")
    if dataset == "wpi":
        return term["code"].startswith("1101") and attributes.get("taxonomy_level") == "3"
    if dataset in {"kerala_market", "kerala_des"}:
        return "price" in attributes.get("measurements", ())
    if dataset == "kerala_agriculture":
        return "price" in attributes.get("measurements", ())
    return False


def _pair_candidates(terms, case_id):
    eligible = [term for term in terms if _eligible_term(term, case_id)]
    by_token = defaultdict(list)
    for term in eligible:
        for token in _tokens(term["label"]):
            by_token[token].append(term)

    document_frequency = Counter({
        token: len({term["id"] for term in rows}) for token, rows in by_token.items()
    })
    candidates = {}
    for token, rows in by_token.items():
        if len(rows) > MAX_CANDIDATE_WORD_FREQUENCY:
            continue
        for left, right in combinations(rows, 2):
            if left["dataset"] == right["dataset"]:
                continue
            if case_id == "boundary" and {left["dataset"], right["dataset"]} != {
                    "kerala_market", "kerala_agriculture"}:
                continue
            identity = tuple(sorted((left["id"], right["id"])))
            score = sum(
                math.log1p(len(eligible) / document_frequency[item])
                for item in (_tokens(left["label"]) & _tokens(right["label"]))
            )
            existing = candidates.get(identity)
            if existing is None or score > existing[0]:
                candidates[identity] = (score, left, right)

    family_groups = defaultdict(list)
    for score, left, right in candidates.values():
        if (left["dataset"], left["label"].casefold()) > (
                right["dataset"], right["label"].casefold()):
            left, right = right, left
        family = tuple(sorted((left["dataset"], right["dataset"])))
        family_groups[family].append((score, left, right))

    for values in family_groups.values():
        values.sort(key=lambda item: (
            -item[0], item[1]["label"].casefold(), item[2]["label"].casefold(),
            item[1]["id"], item[2]["id"],
        ))

    selected = []
    endpoint_counts = Counter()
    family_order = sorted(family_groups)
    family_limit = 2 if case_id == "open" else 8
    family_counts = Counter()
    while family_order and len(selected) < MAX_MENU_CANDIDATES:
        next_families = []
        for family in family_order:
            eligible_items = next((item for item in family_groups[family]
                                   if endpoint_counts[item[1]["id"]] < 2
                                   and endpoint_counts[item[2]["id"]] < 2), None)
            if eligible_items is not None and family_counts[family] < family_limit:
                selected.append((family, eligible_items))
                family_counts[family] += 1
                endpoint_counts[eligible_items[1]["id"]] += 1
                endpoint_counts[eligible_items[2]["id"]] += 1
                family_rows = family_groups[family]
                family_rows.remove(eligible_items)
            if family_groups[family] and family_counts[family] < family_limit:
                next_families.append(family)
        family_order = next_families

    return tuple({
        "candidate_id": f"C{index}",
        "lexical_score": round(score, 6),
        "common_terms": tuple(sorted(_tokens(left["label"]) & _tokens(right["label"]))),
        "left_id": left["id"],
        "right_id": right["id"],
        "source_pair": family,
    } for index, (family, (score, left, right)) in enumerate(selected))


def _attributes_for_model(attributes):
    return {
        key: value for key, value in attributes.items()
        if key in {
            "taxonomy_level", "geography_levels", "measurements", "units", "native_labels",
        }
    }


def _publisher_label(dataset):
    return {
        "cpi": "MoSPI Consumer Price Index",
        "wpi": "MoSPI Wholesale Price Index",
        "kerala_market": "Kerala DES market prices",
        "kerala_des": "Kerala DES state prices",
        "kerala_agriculture": "Kerala agriculture statistics",
    }.get(dataset, "Official economic source")


def _term_card(term, tools, path):
    source_evidence = []
    parent_chain = []
    current = term
    for depth in range(3):
        evidence_id = current["evidence_id"]
        evidence_rows_for_term = evidence_rows((evidence_id,), path)
        if len(evidence_rows_for_term) != 1:
            raise ValueError("A native term has unresolved source evidence.")
        evidence_card = tools.model_view(evidence_rows_for_term[0])
        source_evidence.append(evidence_card)
        if current["id"] != term["id"]:
            parent_chain.append({
                "label": current["label"],
                "attributes": _attributes_for_model(_decoded_attributes(current)),
                "evidence_handle": evidence_card["evidence_handle"],
            })
        if not current.get("parent_id"):
            break
        current = lookup_term(term["projection_id"], current["parent_id"], path)
        if not current:
            break
    term_handle = tools._handle("term", term["id"])
    return {
        "term_handle": term_handle,
        "publisher": _publisher_label(term["dataset"]),
        "literal_label": term["label"],
        "native_attributes": _attributes_for_model(_decoded_attributes(term)),
        "parent_chain": tuple(parent_chain),
        "source_evidence": tuple(source_evidence),
    }


def _read_projection_captures(path, projection_id):
    with reader(path) as db:
        row = db.execute("SELECT datasets FROM projection WHERE id=?", (projection_id,)).fetchone()
    if not row:
        raise ValueError("The requested source projection is unavailable.")
    return {item[0]: item[1] for item in json.loads(row["datasets"])}


def build_candidate_frame(case_id, *, projection_id=None, path=STORE):
    if case_id not in CASE_QUESTIONS:
        raise ValueError("Choose the open or boundary case.")
    projection = latest_projection(path)
    if not projection:
        raise ValueError("Project the captured publisher metadata before preparing a case.")
    projection_id = projection_id or projection["id"]
    terms = projection_terms(projection_id, path)
    pairs = _pair_candidates(terms, case_id)
    if not pairs:
        raise ValueError("No fresh, eligible cross-source candidate pair is available.")
    graph = NativeSemanticGraph(projection_id, path=path)
    card_tools = SemanticTools(
        graph, "run:prepare-only", path=path, max_tool_calls=1, compact_workspace=True,
    )
    term_map = {item["id"]: item for item in terms}
    candidates = []
    for pair in pairs:
        left, right = term_map[pair["left_id"]], term_map[pair["right_id"]]
        left_bindings, _ = graph.bindings(left["id"], limit=1)
        right_bindings, _ = graph.bindings(right["id"], limit=1)
        if not left_bindings or not right_bindings:
            continue
        candidates.append({
            **pair,
            "left": _term_card(left, card_tools, path),
            "right": _term_card(right, card_tools, path),
            "binding_available": True,
        })
    if not candidates:
        raise ValueError("No candidate pair has a qualified native series binding at both endpoints.")
    comparator = min(candidates, key=lambda item: (
        -item["lexical_score"], item["candidate_id"],
    ))["candidate_id"]
    return {
        "case_id": case_id,
        "question": CASE_QUESTIONS[case_id],
        "projection_id": projection_id,
        "candidate_frame_size": len(pairs),
        "candidate_menu": tuple(candidates),
        "lexical_comparator_candidate": comparator,
        "candidate_policy": "tf-idf label overlap with negation screening, exact endpoint coverage, and source-family diversity",
        "capture_map": _read_projection_captures(path, projection_id),
        # Private run-local identity maps are intentionally excluded from the public freeze
        # and every provider prompt. They let the local compiler resolve handles exactly.
        "_term_handles": dict(card_tools._reverse["term"]),
        "_evidence_handles": dict(card_tools._reverse["evidence"]),
    }


def selection_schema(candidate_ids):
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["select", "abstain"]},
            "candidate_id": {"type": "string", "enum": [*candidate_ids, "none"]},
            "reason": {"type": "string", "minLength": 1, "maxLength": 240},
            "analyst_objective": {"type": "string", "minLength": 1, "maxLength": 180},
        },
        "required": ["action", "candidate_id", "reason", "analyst_objective"],
        "additionalProperties": False,
    }


def evidence_request_schema(term_handles):
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["inspect", "ready", "abstain"]},
            "facet": {"type": "string", "enum": [
                "native_series", "publisher_hierarchy", "scope_counterexample", "none",
            ]},
            "term_handle": {"type": "string", "enum": list(term_handles)},
            "counterexample_facet": {"type": "string", "enum": [
                "meaning", "grade", "geography", "measure", "unit", "dataset", "parent", "none",
            ]},
            "reason": {"type": "string", "minLength": 1, "maxLength": 240},
        },
        "required": [
            "action", "facet", "term_handle", "counterexample_facet", "reason",
        ],
        "additionalProperties": False,
    }


def verdict_schema(evidence_handles):
    evidence = {"type": "array", "items": {
        "type": "string", "enum": list(evidence_handles),
    }, "minItems": 0, "maxItems": 4}
    return {
        "type": "object",
        "properties": {
            "decision": {"type": "string", "enum": [
                "distinct_from", "related_to", "abstain",
            ]},
            "interpretation": {"type": "string", "minLength": 1, "maxLength": 360},
            "basis_evidence_handles": {**evidence},
            "contrast_evidence_handles": {**evidence},
            "uncertainty": {"type": "string", "minLength": 1, "maxLength": 240},
            "alternative_explanation": {"type": "string", "minLength": 1, "maxLength": 220},
            "downstream_action": {"type": "string", "enum": [
                "exclude_as_direct_comparison", "compare_only_after_scope_check",
                "use_as_qualified_context", "request_more_evidence", "none",
            ]},
        },
        "required": [
            "decision", "interpretation", "basis_evidence_handles",
            "contrast_evidence_handles", "uncertainty", "alternative_explanation",
            "downstream_action",
        ],
        "additionalProperties": False,
    }


def validate_json_decision(response, schema):
    from src.axiom.groq_provider import _matches_schema
    if not isinstance(response, str) or len(response) > 12_000:
        raise ValueError("Model output is absent or exceeds the bounded response size.")
    value = json.loads(response, object_pairs_hook=_unique_pairs)
    if not _matches_schema(value, schema):
        raise ValueError("Model output violates the original application action schema.")
    return value


def compact_native_series_result(tools, result):
    """Expose only analyst-useful descriptor fields while retaining exact local evidence handles."""
    cards = []
    for descriptor in result.get("series", ()):
        evidence_handle = tools._handle("evidence", descriptor["evidence_id"])
        cards.append({
            key: descriptor[key] for key in (
                "label", "geography", "frequency", "measure", "unit",
                "population", "base_year", "native_edition",
            ) if descriptor.get(key) is not None
        } | {"evidence_handle": evidence_handle})
    return {"native_series": cards}


def _compact_term_view(term):
    if not isinstance(term, dict):
        return None
    return {key: term[key] for key in (
        "term_handle", "publisher", "label", "attributes", "parent_handle", "evidence_handle",
    ) if key in term}


def compact_inspection_result(tools, result):
    view = tools.model_view(result)
    evidence = view.get("evidence", ())
    return {
        "term": _compact_term_view(view.get("term")),
        "parent": _compact_term_view(view.get("parent")),
        "source_evidence": [{
            key: item[key] for key in ("evidence_handle", "publisher", "authority", "content")
            if key in item
        } for item in evidence if isinstance(item, dict)],
    }


def compact_counterexample_result(tools, result):
    view = tools.model_view(result)
    scope = view.get("scope", {})
    return {
        "searched_facet": view.get("searched_facet"),
        "scope": {key: scope[key] for key in ("publisher", "parent_handle") if key in scope},
        "counterexamples": [{
            "term": _compact_term_view(item.get("term")),
            "differences": item.get("differences", ()),
        } for item in view.get("counterexamples", ()) if isinstance(item, dict)],
        "search_exhausted": view.get("search_exhausted"),
    }


def _two_endpoints_claim_in_evidence(evidence_ids, endpoint_evidence, endpoint_ids):
    cited = set(evidence_ids)
    return all(cited & set(endpoint_evidence.get(endpoint_id, ()))
               for endpoint_id in endpoint_ids)


def compile_claim(tools, decision, endpoint_ids, evidence_owners, *, path):
    relation = decision["decision"]
    if relation == "abstain":
        return {"disposition": "abstained", "reason": decision["uncertainty"]}
    if relation not in {"distinct_from", "related_to"}:
        raise ValueError("The compiler supports only distinct_from and related_to.")
    basis_ids = tuple(dict.fromkeys(
        tools._resolve_evidence_handle(item) for item in decision["basis_evidence_handles"]
    ))
    contrast_ids = tuple(dict.fromkeys(
        tools._resolve_evidence_handle(item) for item in decision["contrast_evidence_handles"]
    ))
    if not contrast_ids or not _two_endpoints_claim_in_evidence(
            contrast_ids, evidence_owners, endpoint_ids):
        raise ValueError("A distinction needs applicable exposed evidence from both selected endpoints.")
    if relation == "related_to" and (
            not basis_ids or not _two_endpoints_claim_in_evidence(
                basis_ids, evidence_owners, endpoint_ids)):
        raise ValueError("A related_to basis needs applicable exposed source evidence at both endpoints.")
    all_evidence_ids = tuple(dict.fromkeys((*basis_ids, *contrast_ids)))
    evidence = evidence_rows(all_evidence_ids, path)
    if len(evidence) != len(all_evidence_ids):
        raise ValueError("One or more compiler citations no longer resolve.")
    expected_captures = _read_projection_captures(path, tools.projection_id)
    if any(item["authority"] not in ALLOWED_EVIDENCE_AUTHORITIES
           or expected_captures.get(item["dataset"]) != item["capture_id"]
           for item in evidence):
        raise ValueError("Compiler evidence is outside the pinned publisher capture or authority.")

    if relation == "distinct_from":
        obligation_evidence = {
            "distinguishing_feature": contrast_ids,
        }
    else:
        obligation_evidence = {
            "relationship_basis": basis_ids,
            "non_equivalence_check": contrast_ids,
        }
    obligations = [
        {
            "name": name,
            "status": "satisfied",
            "evidence_ids": obligation_evidence[name],
            "note": (
                "The Explorer selected the cited source facts. The compiler verified run, endpoint, "
                "authority and capture applicability. A human reviewer must assess semantic sufficiency."
            ),
        }
        for name in REQUIRED_OBLIGATIONS[relation]
    ]
    rationale = (
        decision["interpretation"].strip()
        + "\nUncertainty: " + (decision["uncertainty"].strip() or "Not supplied.")
        + "\nAlternative: " + decision["alternative_explanation"].strip()
        + "\nDownstream action: " + decision["downstream_action"]
    )
    if len(rationale) > 1200:
        raise ValueError("Compiled rationale exceeds the existing graph contract.")
    claim = tools.propose(
        subject_id=endpoint_ids[0], relation=relation, object_id=endpoint_ids[1],
        rationale=rationale, obligations=obligations, alternatives=[
            decision["alternative_explanation"],
        ], evidence_ids=all_evidence_ids,
    )
    integrity_valid, explanation = validate_claim(
        claim["claim_id"], tools.projection_id, path=path,
        catalogue=tools.graph.catalogue,
    )
    if not integrity_valid:
        raise ValueError("Compiled claim failed semantic-store evidence integrity: " + explanation)
    return {
        "disposition": "reviewable_candidate",
        "claim": claim,
        "evidence_integrity": explanation,
        "semantic_sufficiency": "awaiting independent human evaluation",
    }


class SemanticCompilerRun:
    """Three-call, one-retrieval Explorer workflow over a frozen public candidate menu."""

    def __init__(self, provider, case, *, path=STORE, max_calls=3, max_tools=MAX_TOOL_CALLS):
        if max_calls != MAX_PRIMARY_CALLS_PER_CASE:
            raise ValueError("Each primary Explorer case is capped at three submitted attempts.")
        if not 1 <= max_tools <= MAX_TOOL_CALLS:
            raise ValueError("Tool calls are capped at twelve per case.")
        self.provider = provider
        self.case = case
        self.path = Path(path)
        self.max_calls = max_calls
        self.graph = NativeSemanticGraph(case["projection_id"], path=self.path)
        self.run_id = "run:" + uuid.uuid4().hex
        self.tools = SemanticTools(
            self.graph, self.run_id, path=self.path, max_tool_calls=max_tools,
            compact_workspace=True,
        )
        for handle, identity in case.get("_term_handles", {}).items():
            self.tools.register_external_handle("term", handle, identity)
        for handle, identity in case.get("_evidence_handles", {}).items():
            self.tools.register_external_handle("evidence", handle, identity, exposed=True)
        self.call_count = 0
        self.history = []
        self.failure_stage = None
        self.endpoint_evidence = defaultdict(set)
        for candidate in case["candidate_menu"]:
            for side in ("left", "right"):
                card = candidate[side]
                term_handle = card["term_handle"]
                self.endpoint_evidence[self.tools.resolve_term_handle(term_handle)].update(
                    self.tools._reverse["evidence"][item["evidence_handle"]]
                    for item in card["source_evidence"]
                )

    def _model_call(self, role, prompt, schema):
        if self.call_count >= self.max_calls:
            raise ValueError("The frozen Explorer attempt budget is exhausted.")
        from scripts.phase10.attempt_ledger import reserve_attempt, finish_attempt
        attempt_id = reserve_attempt(
            role=f"{self.case['case_id']}_explorer", stage=role,
            run_id=self.run_id, path=self.path.parent,
        )
        self.call_count += 1
        prompt_digest = _sha(prompt)
        call = None
        try:
            stage_provider = self.provider.for_stage(role)
            call = stage_provider.propose(prompt, schema)
            if call.model_identity != stage_provider.model:
                raise ValueError("Provider returned an unexpected model identity.")
            decision = validate_json_decision(call.response, schema)
            receipt = asdict(call)
            history = {
                "role": role,
                "prompt_sha256": prompt_digest,
                "receipt": receipt,
                "decision": decision,
            }
            append_event(self.run_id, "model_call", history, self.path)
            finish_attempt(attempt_id, status="completed",
                           provider_metadata=call.provider_metadata,
                           input_tokens=call.input_tokens, output_tokens=call.output_tokens,
                           elapsed_s=call.elapsed_s, raw_response_sha256=_sha(call.response),
                           validation="passed", path=self.path.parent)
            self.history.append(history)
            return decision
        except Exception as error:
            safe_error = f"{type(error).__name__}: {str(error)[:180]}"
            event = {
                "role": role, "prompt_sha256": prompt_digest, "error": safe_error,
            }
            terminal = {"error_type": type(error).__name__, "validation": "failed"}
            if call is not None:
                receipt = {
                    "model_identity": call.model_identity,
                    "input_tokens": call.input_tokens,
                    "output_tokens": call.output_tokens,
                    "elapsed_s": call.elapsed_s,
                    "billed_usd": call.billed_usd,
                    "finish_reason": call.finish_reason,
                    "done": call.done,
                    "requested_output_tokens": call.requested_output_tokens,
                    "requested_context_tokens": call.requested_context_tokens,
                    "provider_metadata": call.provider_metadata,
                    "raw_response_sha256": _sha(call.response),
                }
                event["safe_call_receipt"] = receipt
                terminal.update({key: receipt[key] for key in (
                    "input_tokens", "output_tokens", "elapsed_s", "billed_usd",
                    "provider_metadata", "raw_response_sha256",
                )})
            append_event(self.run_id, "model_call", event, self.path)
            finish_attempt(attempt_id, status="failed", path=self.path.parent, **terminal)
            self.failure_stage = role
            raise

    @staticmethod
    def _card_by_handle(case, candidate_id):
        return next((item for item in case["candidate_menu"]
                     if item["candidate_id"] == candidate_id), None)

    def _selection_prompt(self):
        publisher_codes = {
            "MoSPI Consumer Price Index": "CPI",
            "MoSPI Wholesale Price Index": "WPI",
            "Kerala DES market prices": "K-MKT",
            "Kerala DES state prices": "K-DES",
            "Kerala agriculture statistics": "K-AGRI",
        }
        packet = {
            "question": self.case["question"],
            "publisher_legend": {
                code: name for name, code in publisher_codes.items()
            },
            "candidate_pairs": [[
                item["candidate_id"],
                publisher_codes[item["left"]["publisher"]],
                item["left"]["literal_label"],
                publisher_codes[item["right"]["publisher"]],
                item["right"]["literal_label"],
            ] for item in self.case["candidate_menu"]],
        }
        return (
            "Axiom Semantic Explorer. Select one useful cross-publisher relationship investigation "
            "for the analyst's question, or abstain if none is useful. Each menu row is candidate ID, "
            "publisher code, exact label, publisher code, exact label. Candidate pairs were gathered "
            "by lexical and coverage filters. A shared label is only a lead; choose a pair whose "
            "publisher scopes may change the analyst's next action. Full scope and measure evidence "
            "will be acquired after selection. Choose from this menu, not new terms. State a bounded objective. "
            "Do not decide equivalence, cause, statistical association, or publication authority. "
            "Return one JSON object only. Packet: "
            + json.dumps(packet, ensure_ascii=False, separators=(",", ":"))
        )

    def _evidence_prompt(self, selection):
        selected = self._card_by_handle(self.case, selection["candidate_id"])
        return (
            "Axiom Semantic Explorer. Inspect this selected source pair for the analyst's question "
            "before proposing a relation. "
            "Choose one evidence facet that could distinguish the alternatives, or declare ready only "
            "if the supplied publisher evidence is already enough to decide. Available facets are "
            "native series descriptors, publisher hierarchy and a scoped counterexample. Choose a "
            "counterexample facet only for that request, otherwise set it to none. Use facet none for "
            "ready or abstain. Choose one displayed term handle for a scoped counterexample. "
            "You may abstain when no available evidence "
            "can resolve the question. Use the supplied source cards only. Pair: "
            + json.dumps({"question": self.case["question"], "candidate": {
                key: selected[key] for key in ("candidate_id", "left", "right")
            }}, ensure_ascii=False, separators=(",", ":"))
        )

    def _verdict_prompt(self, selection, request, selected, acquired, evidence_handles):
        def endpoint_summary(card):
            attributes = card["native_attributes"]
            scope = {key: attributes[key] for key in (
                "taxonomy_level", "geography_levels", "measurements", "units",
            ) if key in attributes}
            parents = [{
                "label": parent["label"],
                "attributes": {key: value for key, value in parent["attributes"].items()
                               if key in {"taxonomy_level", "geography_levels", "measurements", "units"}},
                "evidence_handle": parent["evidence_handle"],
            } for parent in card["parent_chain"]]
            return {
                "term_handle": card["term_handle"],
                "publisher": card["publisher"],
                "literal_label": card["literal_label"],
                "scope_and_measure": scope,
                "parent_hierarchy": parents,
                "source_evidence_handles": [
                    item["evidence_handle"] for item in card["source_evidence"]
                ],
            }

        return (
            "Axiom Semantic Explorer. Make the final relationship decision from this selected "
            "pair, the initial source metadata, and the retrieved evidence. Choose distinct_from "
            "only for an applicable material distinction that changes an analyst's source choice. "
            "Choose related_to only with affirmative domain evidence and an explicit non-equivalence "
            "check. Never use lexical overlap alone, statistical findings, or causal language as "
            "semantic support. Cite only evidence handles below. Preserve what remains unknown. "
            "If the basis is not adequate, abstain. Obligations are derived by the local compiler. "
            "Give a useful next action. Return one JSON object only. Packet: "
            + json.dumps({
                "question": self.case["question"],
                "candidate_handle": selected["candidate_id"],
                "selected_pair": [endpoint_summary(selected["left"]),
                                  endpoint_summary(selected["right"])],
                "evidence_request": {key: request[key] for key in (
                    "action", "facet", "term_handle", "counterexample_facet",
                ) if key in request},
                "acquired_evidence": acquired,
                "available_evidence_handles": list(evidence_handles),
            }, ensure_ascii=False, separators=(",", ":"))
        )

    def _acquire_requested_evidence(self, request, selected):
        if (request["action"] in {"ready", "abstain"}
                and (request["facet"] != "none" or request["counterexample_facet"] != "none")):
            raise ValueError("Ready or abstain actions must select the no-tool facet.")
        if request["action"] == "abstain":
            return {"status": request["action"], "reason": request["reason"]}
        endpoint_handles = tuple(
            endpoint["term_handle"] for endpoint in (selected["left"], selected["right"])
        )
        handle = request["term_handle"]
        if handle not in endpoint_handles:
            raise ValueError("The Explorer requested a handle outside the selected pair.")
        if (request["facet"] == "scope_counterexample") == (
                request["counterexample_facet"] == "none"):
            raise ValueError("Counterexample requests need one facet; other requests must use none.")

        def retain_evidence(endpoint_handle, value):
            endpoint_id = self.tools.resolve_term_handle(endpoint_handle)

            def collect(item):
                if isinstance(item, dict):
                    found = [item["evidence_id"]] if isinstance(item.get("evidence_id"), str) else []
                    for child in item.values():
                        found.extend(collect(child))
                    return found
                if isinstance(item, (list, tuple)):
                    return [evidence_id for child in item for evidence_id in collect(child)]
                return []

            self.endpoint_evidence[endpoint_id].update(collect(value))

        def inspect_both():
            inspected = {}
            for endpoint_handle in endpoint_handles:
                item = self.tools.execute("inspect_term", {"term_handle": endpoint_handle})
                if "error" in item:
                    raise ValueError("Publisher evidence inspection failed: " + item["error"])
                retain_evidence(endpoint_handle, item)
                inspected[endpoint_handle] = compact_inspection_result(self.tools, item)
            return inspected

        if request["action"] == "ready":
            return {"status": "ready", "verified_endpoints": inspect_both()}
        if request["facet"] == "native_series":
            # A relationship comparison needs one exact descriptor per endpoint.
            # The model chooses the native-series facet; the compiler retrieves both
            # sides deterministically so neither obligation can drift across endpoints.
            results = {}
            for endpoint in (selected["left"], selected["right"]):
                result = self.tools.execute("list_bindings", {
                    "term_handle": endpoint["term_handle"], "limit": 4, "offset": 0,
                })
                if "error" in result or not result.get("series"):
                    raise ValueError("A selected endpoint has no resolvable native series descriptor.")
                endpoint_id = self.tools.resolve_term_handle(endpoint["term_handle"])
                for descriptor in result["series"]:
                    self.endpoint_evidence[endpoint_id].add(descriptor["evidence_id"])
                results[endpoint["term_handle"]] = compact_native_series_result(
                    self.tools, result,
                )
            return results
        if request["facet"] == "publisher_hierarchy":
            return inspect_both()
        if request["facet"] == "scope_counterexample":
            inspected = inspect_both()
            result = self.tools.execute("find_counterexample", {
                "term_handle": handle, "facet": request["counterexample_facet"], "limit": 1,
            })
            if "error" in result:
                raise ValueError("Scoped counterexample retrieval failed: " + result["error"])
            retain_evidence(handle, result)
            return {"verified_endpoints": inspected,
                    "counterexample": compact_counterexample_result(self.tools, result)}
        raise ValueError("Unsupported evidence facet.")

    def run(self):
        budget = {
            "max_model_attempts": self.max_calls,
            "max_tool_calls": self.tools.max_tool_calls,
            "workflow": "semantic_compiler_three_stage",
            "response_mode": "json_object",
            "obligation_policy_version": "relation-specific-compiler-v1",
        }
        save_run(
            self.run_id, self.case["projection_id"], "semantic_compiler",
            {"provider": self.provider.model, "case_id": self.case["case_id"]},
            budget, self.path,
        )
        result = {
            "run_id": self.run_id,
            "case_id": self.case["case_id"],
            "projection_id": self.case["projection_id"],
            "status": "partial",
            "model_calls": 0,
            "tool_calls": 0,
            "comparator_candidate_id": self.case["lexical_comparator_candidate"],
            "decision": None,
            "compiler": None,
            "failure_stage": None,
        }
        selection = None
        final = None
        try:
            candidates = [item["candidate_id"] for item in self.case["candidate_menu"]]
            selection = self._model_call(
                "compiler_selection", self._selection_prompt(), selection_schema(candidates),
            )
            append_event(self.run_id, "decision", {
                "stage": "selection", "decision": selection,
            }, self.path)
            if selection["action"] == "abstain":
                result["status"] = "complete_abstention"
                result["decision"] = {"selection": selection}
                return result
            selected = self._card_by_handle(self.case, selection["candidate_id"])
            if not selected:
                raise ValueError("The Explorer selected a candidate outside its frozen menu.")

            request = self._model_call(
                "compiler_evidence", self._evidence_prompt(selection),
                evidence_request_schema((
                    selected["left"]["term_handle"],
                    selected["right"]["term_handle"],
                )),
            )
            append_event(self.run_id, "decision", {
                "stage": "evidence_request", "decision": request,
            }, self.path)
            acquired = self._acquire_requested_evidence(request, selected)
            append_event(self.run_id, "evidence_acquisition", {
                "request": request, "result": acquired,
            }, self.path)
            if request["action"] == "abstain":
                result["status"] = "complete_abstention"
                result["decision"] = {"selection": selection, "evidence_request": request}
                return result
            endpoints = (
                self.tools.resolve_term_handle(selected["left"]["term_handle"]),
                self.tools.resolve_term_handle(selected["right"]["term_handle"]),
            )
            selected_evidence_ids = set().union(*(
                self.endpoint_evidence[endpoint_id] for endpoint_id in endpoints
            ))
            evidence_handles = tuple(
                handle for handle in self.tools.known_handles("evidence")
                if self.tools._resolve_evidence_handle(handle) in selected_evidence_ids
            )
            prompt = self._verdict_prompt(
                selection, request, selected, acquired, evidence_handles,
            )
            schema = verdict_schema(evidence_handles)
            final = self._model_call("compiler_verdict", prompt, schema)
            append_event(self.run_id, "decision", {"stage": "final_verdict", "decision": final}, self.path)
            compiler = compile_claim(
                self.tools, final, endpoints, self.endpoint_evidence, path=self.path,
            )
            append_event(self.run_id, "compiler_disposition", compiler, self.path)
            result.update({
                "status": compiler["disposition"],
                "decision": {"selection": selection, "evidence_request": request, "verdict": final},
                "compiler": compiler,
            })
        except Exception as error:
            result["status"] = "failed_closed"
            result["failure_stage"] = self.failure_stage or (
                "compiler" if final is not None else "exploration"
            )
            result["failure"] = f"{type(error).__name__}: {str(error)[:220]}"
            append_event(self.run_id, "compiler_failure", result, self.path)
        finally:
            result["model_calls"] = self.call_count
            result["tool_calls"] = self.tools.calls
            append_event(self.run_id, "case_summary", result, self.path)
            finish_run(
                self.run_id, result["status"],
                json.dumps({"status": result["status"], "model_calls": self.call_count,
                            "tool_calls": self.tools.calls}, sort_keys=True),
                self.path,
            )
        return result


def _sha(value):
    import hashlib
    if isinstance(value, str):
        value = value.encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def case_freeze_payload(case):
    data = {
        "freeze_version": "phase10-semantic-compiler-v2",
        "case_id": case["case_id"],
        "question": case["question"],
        "candidate_frame_size": case["candidate_frame_size"],
        "candidate_policy": case["candidate_policy"],
        "candidate_menu": [{
            "candidate_id": item["candidate_id"],
            "common_terms": item["common_terms"],
            "source_pair": item["source_pair"],
            "left": item["left"],
            "right": item["right"],
        } for item in case["candidate_menu"]],
        "budgets": {
            "model_attempts_per_case": 3,
            "evidence_tool_calls_per_case": MAX_TOOL_CALLS,
            "evidence_batches_after_selection": 1,
            "response_mode": "JSON Object Mode with local original-schema validation",
        },
        "acceptance": {
            "independent_semantic_score_minimum": 8,
            "minimum_dimension_scores": {
                "evidence_applicability": 2, "scope_fidelity": 2, "authority_safety": 2,
            },
            "critical_errors_allowed": 0,
            "publication": "human decision required; proposal remains non-authoritative",
        },
    }
    return data


def write_public_case_freeze(case, *, output):
    output = Path(output)
    if output.exists():
        raise FileExistsError("A frozen evaluation artifact already exists; refusing to overwrite it.")
    output.parent.mkdir(parents=True, exist_ok=True)
    data = case_freeze_payload(case)
    data["created_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return _sha(output.read_bytes())
