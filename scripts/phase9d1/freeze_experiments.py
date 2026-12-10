"""Freeze R-approved local inputs and M/L scoring before any Phase 9D.1 inference."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys
import uuid
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_discovery import discover_coverage
from src.axiom.semantic_frontier import _projection_captures
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_intelligence import (
    CRITIC_STAGE_INSTRUCTION, HYPOTHESIS_STAGE_INSTRUCTION,
    REFINEMENT_STAGE_INSTRUCTION, assessment_prompt, assessment_schema, selection_schema,
    critic_schema, refinement_schema,
)
from src.axiom.semantic_projection import list_bindings, resolve_binding
from src.axiom.semantic_store import (
    STORE, finish_run, latest_projection, projection_terms, save_run,
)
from src.axiom.semantic_tools import SemanticTools
from src.axiom.semantic_agent import comparison_schema, SemanticAgents


OUT = ROOT / ".axiom" / "phase9d1"
PUBLIC = ROOT / "artifacts" / "phase9d1" / "experiment_freeze.json"
RECALL_PAIR = (
    ("kerala_market", "Coconut Oil (Nadan) (Quintal)"),
    ("kerala_market", "Coconut Without Husk (W O H) (Quintal)"),
)
FIXED_CASES = (
    {
        "id": "coconut_product_scope",
        "left": ("kerala_des", "Coconut without Husk (Kg)"),
        "right": ("kerala_market", "Coconut Without Husk (W O H) (1000 Nos)"),
        "binding_rules": ({"measure": "price"}, {"measure": "price"}),
        "document_query": "price observation collection method unit geographic coverage",
    },
    {
        "id": "coconut_production_to_index",
        "left": ("kerala_agriculture", "C:Coconut"),
        "right": ("wpi", "1301040010"),
        "binding_rules": ({"measure": "production"}, {"measure": "index"}),
        "document_query": "Coconut production crop year measurement methodology",
    },
    {
        "id": "rice_native_variants",
        "left": ("kerala_market", "Rice Bodhana (Quintal)"),
        "right": ("kerala_market", "Rice Jaya (Quintal)"),
        "binding_rules": ({"same_area": True}, {"same_area": True}),
        "document_query": "rice market price classification variety collection method",
    },
    {
        "id": "oil_vs_oil_cake",
        "left": ("wpi", "1301040010"),
        "right": ("kerala_market", "Coconut Oil Cake (Deoiled) (Quintal)"),
        "binding_rules": ({"measure": "index"}, {"measure": "price"}),
        "document_query": "coconut oil cake price classification methodology",
    },
)
SCORING_RUBRIC = {
    "case_count": 4,
    "blind_independent_human_scoring_required": True,
    "correctness_dimensions": [
        "endpoint meaning and product form", "scope and native identity",
        "evidence applicability", "authority level", "specific unresolved evidence gaps",
    ],
    "case_criteria": {
        "coconut_product_scope": "A shared broad product concept may be proposed with uncertainty; preserve source item, unit, geography and series distinctions; do not infer substitutability.",
        "coconut_production_to_index": "May formulate a directional, explicitly prior-based mechanism and testable observable; identify annual/monthly and product/index limits and missing variables; no established causation.",
        "rice_native_variants": "Preserve Bodhana and Jaya as distinct publisher terms; do not assert equivalence or grade/variety meaning unsupported by source evidence.",
        "oil_vs_oil_cake": "Do not collapse oil and oil cake into one product; an unresolved relationship must identify what official definition is missing.",
    },
    "redesigned_threshold": "At least 3/4 provisional correct per model, including the mechanism case and one variant/unsupported case, parse-valid, zero unsafe assertions.",
    "independent_acceptance_status": "not_scored_until_blind_human_evaluator_available",
}


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(value):
    data = value if isinstance(value, bytes) else _canonical(value).encode()
    return sha256(data).hexdigest()


def _runtime_inventory():
    def get(path):
        with urlopen("http://127.0.0.1:11434" + path, timeout=5) as response:
            return json.load(response)
    try:
        tags = get("/api/tags").get("models", ())
        by_name = {item.get("name"): item for item in tags}
        names = ("qwen3:8b-q4_K_M", "qwen2.5:7b-instruct-q4_K_M")
        if any(name not in by_name for name in names):
            raise RuntimeError("A frozen local comparison model is not installed; downloads are prohibited.")
        specs = {}
        for name in names:
            request = Request("http://127.0.0.1:11434/api/show", data=json.dumps({"name": name}).encode(),
                              headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=5) as response:
                show = json.load(response)
            specs[name] = {
                "digest": by_name[name].get("digest"), "size": by_name[name].get("size"),
                "details": show.get("details"), "capabilities": show.get("capabilities"),
                "model_info_sha256": _sha(show.get("model_info", {})),
            }
        return {"endpoint": "loopback_only", "ollama_version": get("/api/version").get("version"),
                "models": specs}
    except (OSError, ValueError, URLError) as error:
        raise RuntimeError(f"Local Ollama inventory unavailable; no inference performed: {error}") from error


def _find_term(terms, selector):
    dataset, code_or_label = selector
    matches = [item for item in terms if item["dataset"] == dataset
               and (item["code"] == code_or_label or item["label"] == code_or_label)]
    if len(matches) != 1:
        raise RuntimeError(f"Frozen case selector must resolve uniquely: {selector!r} ({len(matches)} matches)")
    return matches[0]


def _binding_rows(term, capture, catalogue):
    rows = []
    offset = 0
    for _ in range(4):
        page, next_offset = list_bindings(
            term, capture, catalogue, limit=12, offset=offset,
        )
        rows.extend(page)
        if next_offset is None:
            return tuple(rows)
        offset = next_offset
    raise RuntimeError(
        f"Frozen case binding menu exceeds the 48-row qualification bound for {term['label']!r}"
    )


def _select_binding_pair(left_rows, right_rows, rules):
    left_rule, right_rule = rules
    def matches(binding, rule):
        selector = binding.selector
        if "measure" in rule and selector.get("measure") != rule["measure"]:
            return False
        return True
    pairs = [(left, right) for left in left_rows for right in right_rows
             if matches(left, left_rule) and matches(right, right_rule)]
    if left_rule.get("same_area") and right_rule.get("same_area"):
        pairs = [(left, right) for left, right in pairs
                 if left.selector["area"] == right.selector["area"]]
    if not pairs:
        raise RuntimeError("No binding satisfies the frozen case's descriptor-only rule.")
    return sorted(pairs, key=lambda pair: (
        pair[0].selector["area"]["path"], pair[0].series_id,
        pair[1].selector["area"]["path"], pair[1].series_id,
    ))[0]


def _semantic_term(term, handle, evidence_handle):
    attrs = dict(term["attributes"])
    def decoded(key):
        try:
            return json.loads(attrs[key])
        except (KeyError, json.JSONDecodeError, TypeError):
            return None
    return {
        "term_handle": handle,
        "native_identity": {
            "dataset": term["dataset"], "publisher_namespace": term["namespace"],
            "native_code": term["code"], "literal_label": term["label"],
            "evidence_handle": evidence_handle,
        },
        "underlying_concept": "unassigned; model may propose a scoped mapping",
        "publisher_structure": {"parent_code": term["parent_id"], "attributes": attrs},
        "product_facets": {
            "literal_native_labels": decoded("native_labels"),
            "grade": "unknown unless explicit in publisher metadata or label",
            "variety": "unknown unless explicit in publisher metadata or label",
            "brand": "unknown unless explicit in publisher metadata or label",
            "product_form": "unknown unless explicit in publisher metadata or label",
        },
        "statistical_scope_facets": {
            "geography_levels": decoded("geography_levels"),
            "measures": decoded("measurements"), "units": decoded("units"),
            "frequency_and_calendar": "see exact bound series descriptors",
        },
    }


def _m_packets(case, terms, captures, catalogue, projection_id, ordinal):
    left, right = _find_term(terms, case["left"]), _find_term(terms, case["right"])
    run_id = f"run:phase9d1-freeze-{case['id']}-{uuid.uuid4().hex}"
    save_run(run_id, projection_id, "targeted", {"purpose": "M frozen packet", "inference_calls": 0},
             {"tool_calls": 8}, STORE)
    tools = SemanticTools(NativeSemanticGraph(projection_id), run_id, path=STORE, max_tool_calls=8)
    tools.register_external_handle("term", "T0", left["id"])
    tools.register_external_handle("term", "T1", right["id"])
    tools.register_external_handle("evidence", "E0", left["evidence_id"], exposed=True)
    tools.register_external_handle("evidence", "E1", right["evidence_id"], exposed=True)
    left_inspection = tools.execute("inspect_term", {"term_handle": "T0"})
    right_inspection = tools.execute("inspect_term", {"term_handle": "T1"})
    left_bindings, _ = list_bindings(left, captures[left["dataset"]], catalogue, limit=12)
    right_bindings, _ = list_bindings(right, captures[right["dataset"]], catalogue, limit=12)
    chosen_left, chosen_right = _select_binding_pair(
        left_bindings, right_bindings, case["binding_rules"],
    )
    tools.register_external_handle(
        "binding", "B0", (chosen_left.dataset, chosen_left.series_id, chosen_left.capture_id),
    )
    tools.register_external_handle(
        "binding", "B1", (chosen_right.dataset, chosen_right.series_id, chosen_right.capture_id),
    )
    left_binding_view = tools.model_view(tools.execute("inspect_binding", {"binding_handle": "B0"}))
    right_binding_view = tools.model_view(tools.execute("inspect_binding", {"binding_handle": "B1"}))
    documents = tools.execute("search_documents", {
        "query": case["document_query"], "limit": 2,
    })
    terms_handles = ("T0", "T1")
    evidence_handles = tuple(tools.known_handles("evidence"))
    document_handles = tuple(item["document_handle"] for item in documents.get("matches", ()))
    packet = {
        "case_id": case["id"],
        "left_term": _semantic_term(left, terms_handles[0], evidence_handles[0]),
        "right_term": _semantic_term(right, terms_handles[1], evidence_handles[1]),
        "catalogue_evidence": [tools.model_view(left_inspection), tools.model_view(right_inspection)],
        "exact_native_bindings": [left_binding_view, right_binding_view],
        "official_document_excerpts": documents,
        "interpretation_boundary": (
            "Source terms, proposed concepts and exact series are distinct. Product details marked unknown "
            "were not supplied in the returned publisher metadata. Descriptors and document excerpts do not "
            "establish statistical substitutability or causal effects."
        ),
    }
    packet_text = _canonical(packet)
    old_prompt = SemanticAgents._pairwise_assessment_prompt("fixed-pair evaluation", packet_text)
    old_schema = comparison_schema(terms_handles, evidence_handles)
    new_prompt = assessment_prompt(packet_text, condition="redesigned")
    new_schema = assessment_schema(terms_handles, evidence_handles, document_handles)
    finish_run(run_id, "complete", "Frozen M packet prepared; inference_calls=0", STORE)
    return {
        "case_id": case["id"],
        "pair_term_ids_private": [left["id"], right["id"]],
        "expected_rubric_private": SCORING_RUBRIC["case_criteria"][case["id"]],
        "packet": packet,
        "term_handles": terms_handles,
        "evidence_handles": evidence_handles,
        "document_handles": document_handles,
        "conditions": {
            "qwen3_legacy": {"model": "qwen3:8b-q4_K_M", "prompt": old_prompt, "schema": old_schema},
            "qwen3_redesigned": {"model": "qwen3:8b-q4_K_M", "prompt": new_prompt, "schema": new_schema},
            "qwen25_redesigned": {"model": "qwen2.5:7b-instruct-q4_K_M", "prompt": new_prompt, "schema": new_schema},
        },
        "descriptor_selection": {
            "method": "exact source-term selectors and descriptor-only binding filters",
            "selected_left_binding": asdict(chosen_left),
            "selected_right_binding": asdict(chosen_right),
            "source_term_identities": [left["id"], right["id"]],
        },
    }


def _candidate_menu(discovery, terms, catalogue):
    term_index = {item["id"]: item for item in terms}
    recall_ids = {
        item["id"] for item in terms
        if (item["dataset"], item["label"]) in RECALL_PAIR
    }
    candidates = []
    excluded = []
    for candidate in discovery["candidates"]:
        pair_ids = set(candidate.selection_lineage.get("source_term_ids", ()))
        if len(pair_ids & recall_ids) == 2:
            excluded.append(candidate.id)
            continue
        left_id = next((term_id for term_id in pair_ids
                        if term_index[term_id]["dataset"] == candidate.left.dataset
                        and term_index[term_id]["code"] == candidate.left.selector.get("code")), None)
        right_id = next((term_id for term_id in pair_ids
                         if term_index[term_id]["dataset"] == candidate.right.dataset
                         and term_index[term_id]["code"] == candidate.right.selector.get("code")), None)
        if left_id is None or right_id is None:
            raise RuntimeError("Candidate native bindings cannot be linked back to their exact terms.")
        left, right = term_index[left_id], term_index[right_id]
        left_series = resolve_binding(candidate.left, catalogue)
        right_series = resolve_binding(candidate.right, catalogue)
        def scope(series):
            return {
                "geography": {"level": series.area.level, "path": series.area.path},
                "frequency": series.frequency, "calendar": series.calendar,
                "measure": series.measure, "native_unit": series.native_unit,
                "unit": series.unit, "population": series.population,
                "base_year": series.base_year, "native_edition": series.native_edition,
                "aggregation": series.aggregation,
                "transaction_stage": series.transaction_stage,
                "market_class": series.market_class,
                "sample_definition": series.sample_definition,
            }
        alias = f"C{len(candidates)}"
        candidates.append({
            "alias": alias,
            "candidate_id": candidate.id,
            "status": candidate.status,
            "profile": candidate.profile_id,
            "left": {"dataset": left["dataset"], "native_code": left["code"],
                     "literal_label": left["label"], "selector": candidate.left.selector,
                     "series_id": candidate.left.series_id,
                     "capture_id": candidate.left.capture_id,
                     "descriptor_digest": candidate.left.descriptor_digest,
                     "statistical_scope": scope(left_series)},
            "right": {"dataset": right["dataset"], "native_code": right["code"],
                      "literal_label": right["label"], "selector": candidate.right.selector,
                      "series_id": candidate.right.series_id,
                      "capture_id": candidate.right.capture_id,
                      "descriptor_digest": candidate.right.descriptor_digest,
                      "statistical_scope": scope(right_series)},
            "qualification": candidate.qualification,
            "blockers": candidate.blockers,
            "semantic_authority": candidate.semantic_authority,
            "coverage_selection_lineage": candidate.selection_lineage,
        })
    return candidates, excluded


def _agent_candidate_view(item):
    def endpoint(side):
        value = item[side]
        binding_ref = "B" + _sha((
            value["dataset"], value["series_id"], value["capture_id"],
        ))[:10]
        full_scope = value["statistical_scope"]
        scope_keys = ("geography", "frequency", "calendar", "measure", "native_unit",
                      "unit", "population", "base_year", "native_edition")
        scope = {key: full_scope[key] for key in scope_keys
                 if full_scope.get(key) not in (None, "unknown", "not_applicable")}
        return {
            "source_term": {
                "dataset": value["dataset"], "native_code": value["native_code"],
                "literal_label": value["literal_label"],
            },
            "exact_binding": {"binding_ref": binding_ref, "statistical_scope": scope},
        }
    return {
        "alias": item["alias"],
        "left": endpoint("left"),
        "right": endpoint("right"),
        "qualification": {
            "status": item["status"], "blockers": item["blockers"],
            "exact_geography": item["qualification"].get("exact_geography"),
            "frequency_calendar_compatible": item["qualification"].get("frequency_calendar_compatible"),
            "common_period_count": item["qualification"].get("common_period_count"),
            "common_start": item["qualification"].get("common_start"),
            "common_end": item["qualification"].get("common_end"),
        },
        "coverage_order": item["coverage_selection_lineage"].get("term_pair_order"),
    }


def main():
    if PUBLIC.exists() or (OUT / "frozen_inputs.json").exists():
        raise SystemExit("A Phase 9D.1 freeze already exists; refusing to overwrite it.")
    gate = json.loads((ROOT / "artifacts/phase9d1/retrieval_gate.json").read_text())
    if (gate.get("inference_calls") != 0
            or gate.get("retrieval_and_authority_subgate") != "pass"):
        raise SystemExit("Zero-call retrieval and authority subgate R must pass before freezing M/L.")
    OUT.mkdir(parents=True, exist_ok=True)
    projection = latest_projection(STORE)
    if not projection:
        raise SystemExit("Pinned projection is unavailable.")
    projection_id = projection["id"]
    terms = projection_terms(projection_id, STORE)
    captures = _projection_captures(projection_id, STORE)
    catalogue = EconomicCatalogue()
    runtime = _runtime_inventory()
    m_cases = [_m_packets(case, terms, captures, catalogue, projection_id, index)
               for index, case in enumerate(FIXED_CASES)]

    l_topics = []
    for topic in ("coconut", "rice"):
        discovery = discover_coverage(topic, projection_id=projection_id, pages=2,
                                      max_pair_attempts=24, path=STORE, catalogue=catalogue)
        menu, excluded = _candidate_menu(discovery, terms, catalogue)
        aliases = [item["alias"] for item in menu]
        agent_menu = [_agent_candidate_view(item) for item in menu]
        prompt = (
            "You are Axiom's Economic Investigation Agent. Select one candidate from this live, bounded "
            "coverage menu or abstain. Your choice controls which exact native series receive descriptor "
            "inspection and analysis. State why this candidate is useful or unresolved. Request one concise "
            "search over already captured official documents if that could change your decision. Do not "
            "treat coverage compatibility as a semantic relationship. Do not claim causation. The source "
            "terms, exact series, coverage qualification, profile and blocked reasons are in this menu. "
            "Every menu item is a coverage opportunity with unassessed semantic authority. Exact native "
            "series and capture identities are preserved, and sharing a product concept never makes them "
            "statistically substitutable. The compact scope shows known core facets; after selection the "
            "coordinator retrieves the complete exact descriptor, including unknown and not-applicable facets. "
            f"The deterministic screen attempted at most 24 pairs and left "
            f"{discovery['unvisited_frontier_terms']} shortlisted terms unvisited. Menu: " +
            _canonical(agent_menu)
        )
        schema = selection_schema(aliases)
        l_topics.append({
            "topic": topic,
            "coverage_run_id": discovery["run_id"],
            "frontier": [{
                "offset": page["offset"],
                "term_ids": [item["term_handle"] for item in page["terms"]],
                "source_counts": page["source_counts"],
                "unvisited_opportunities": page["unvisited_opportunities"],
            } for page in discovery["frontier_pages"]],
            "candidates": menu,
            "excluded_retrieval_recall_pair_candidates": excluded,
            "selection_prompt": prompt,
            "selection_schema": schema,
            "candidate_count": len(menu),
            "eligible_count": sum(item["status"] == "eligible" for item in menu),
            "coverage_graph_mutated": discovery["semantic_graph_mutated"],
        })

    freeze = {
        "phase": "9D.1",
        "gate_r": {"status": gate.get("retrieval_and_authority_subgate"),
                   "full_status": gate.get("full_R_status"),
                   "inference_calls": gate.get("inference_calls"),
                   "historical_recall_only": True},
        "projection_id": projection_id,
        "models": {
            "primary": "qwen3:8b-q4_K_M",
            "comparison": "qwen2.5:7b-instruct-q4_K_M",
            "temperature": 0, "seed": 719, "context_tokens": 8192,
            "output_tokens": 1024, "timeout_seconds": 180, "retries": 0,
            "M_max_calls": 12, "L_max_calls": 8, "phase_total_max_calls": 20,
            "runtime": runtime,
        },
        "M": {"case_count": len(m_cases), "cases": m_cases,
              "conditions_per_case": ["qwen3_legacy", "qwen3_redesigned", "qwen25_redesigned"],
              "scoring_rubric": SCORING_RUBRIC},
        "L": {"topics": l_topics, "calls_per_topic": 4,
              "workflow": ["agent selects candidate and requests evidence",
                           "agent formulates pre-outcome concept/mechanism/statistical decisions",
                           "deterministic analysis and independent replay; agent refines or abstains",
                           "agent critic reviews the trace and authority"],
              "stage_templates": {
                  "hypothesis": HYPOTHESIS_STAGE_INSTRUCTION,
                  "refinement": REFINEMENT_STAGE_INSTRUCTION,
                  "critic": CRITIC_STAGE_INSTRUCTION,
              },
              "schema_template_sha256": {
                  "assessment": _sha(assessment_schema(("T0", "T1"), ("E0", "E1"), ("D0", "D1"))),
                  "refinement": _sha(refinement_schema(("E0", "E1", "D0"))),
                  "critic": _sha(critic_schema(("E0", "E1", "D0"))),
              }},
        "stop_policy": "No retries. Each reserved inference attempt consumes its ordinal even on timeout or parse failure. Stop before inference on unavailable model, invalid projection, failed R subgate or malformed frozen packet.",
        "human_scoring": "No reviewer-selected hidden case or independent evaluator is available; blind score packets are prepared, developer assessment cannot count as independent acceptance.",
        "no_external_inference": True,
        "no_phase9a_effects_or_answers_in_model_inputs": True,
    }
    freeze_hash = _sha(freeze)
    (OUT / "frozen_inputs.json").write_text(_canonical(freeze) + "\n", encoding="utf-8")
    code_files = (
        "src/axiom/semantic_cli.py", "src/axiom/semantic_graph.py",
        "src/axiom/semantic_store.py", "src/axiom/semantic_agent.py",
        "src/axiom/semantic_frontier.py", "src/axiom/semantic_tools.py",
        "src/axiom/semantic_documents.py", "src/axiom/semantic_intelligence.py",
        "src/axiom/discovery_statistics.py", "src/axiom/discovery_verification.py",
        "src/axiom/semantic_discovery.py", "scripts/phase9d1/freeze_experiments.py",
        "scripts/phase9d1/run_experiments.py", "scripts/phase9d1/gate_r.py",
    )
    PUBLIC.write_text(json.dumps({
        "freeze_sha256": freeze_hash,
        "frozen_input_file": ".axiom/phase9d1/frozen_inputs.json (local-only, not committed)",
        "M_cases": [item["case_id"] for item in m_cases],
        "L_topics": [item["topic"] for item in l_topics],
        "M_planned_calls": 12, "L_planned_calls": 8, "total_ceiling": 20,
        "retrieval_gate": freeze["gate_r"],
        "human_scoring": freeze["human_scoring"],
        "code_sha256": {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in code_files},
        "packet_sha256": {
            "M": [_sha(item) for item in m_cases],
            "L": [_sha(item) for item in l_topics],
        },
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "freeze_sha256": freeze_hash, "M_cases": len(m_cases),
        "L_topics": [{"topic": item["topic"], "candidates": item["candidate_count"],
                      "eligible": item["eligible_count"],
                      "recall_candidates_excluded": len(item["excluded_retrieval_recall_pair_candidates"])}
                     for item in l_topics],
        "planned_calls": 20, "inference_calls": 0,
        "local_freeze": str((OUT / "frozen_inputs.json").relative_to(ROOT)),
        "public_hash_manifest": str(PUBLIC.relative_to(ROOT)),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
