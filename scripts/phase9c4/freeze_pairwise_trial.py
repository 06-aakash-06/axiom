"""Freeze a pairwise Phase 9C.4 trial without making model calls."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.axiom.semantic_agent import SemanticAgents, comparison_schema, pairwise_explorer_schema
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_projection import PROJECTION_VERSION
from src.axiom.semantic_store import STORE, latest_projection
from src.axiom.semantic_tools import SemanticTools

RUNTIME_FILES = (
    "scripts/phase9c4/freeze_pairwise_trial.py",
    "scripts/phase9c4/run_trial.py",
    "src/axiom/semantic_agent.py",
    "src/axiom/semantic_cli.py",
    "src/axiom/semantic_graph.py",
    "src/axiom/semantic_tools.py",
    "src/discovery/model.py",
)


def _sha(path):
    return sha256(path.read_bytes()).hexdigest()


def _model(name):
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        models = json.load(response).get("models", ())
    return next((item for item in models if item.get("name") == name), None)


def _runtime():
    with urlopen("http://127.0.0.1:11434/api/version", timeout=5) as response:
        return json.load(response).get("version")


def _show(name):
    body = json.dumps({"name": name}).encode()
    request = Request(
        "http://127.0.0.1:11434/api/show", data=body,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=5) as response:
        data = json.load(response)
    return {key: data.get(key) for key in ("details", "capabilities", "model_info")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--trial-id", required=True)
    parser.add_argument("--output", required=True, help="new JSONL trace path")
    parser.add_argument("--query", default="coconut")
    args = parser.parse_args()
    config_path = Path(args.output).resolve()
    if not str(config_path).startswith(str(ROOT / "artifacts" / "phase9c4")):
        raise SystemExit("Frozen trial configuration must live under artifacts/phase9c4/.")
    if config_path.exists():
        raise SystemExit(f"Refusing to overwrite a frozen trial: {config_path}")
    model = _model(args.model)
    if not model:
        raise SystemExit(f"Requested runtime model is not installed: {args.model}")
    projection = latest_projection(STORE)
    if not projection:
        raise SystemExit("The pinned semantic projection is unavailable.")
    graph = NativeSemanticGraph(projection["id"], path=STORE)
    tools = SemanticTools(graph, "run:phase9c4-freeze-preview", path=STORE)
    page = tools.model_view(tools.search_terms(args.query, limit=12, offset=0))
    term_handles = tuple(item["term_handle"] for item in page.get("terms", ())
                         if isinstance(item, dict) and isinstance(item.get("term_handle"), str))
    prompt = SemanticAgents._pairwise_selection_prompt("targeted", args.query, page)
    schema = pairwise_explorer_schema(term_handles)
    comparison_template = SemanticAgents._pairwise_assessment_prompt(
        args.query, "{{DYNAMIC_PAIR_AND_EVIDENCE_PACKET}}",
    )
    reconsider_template = SemanticAgents._pairwise_assessment_prompt(
        args.query, "{{DYNAMIC_PAIR_COUNTEREXAMPLE_PACKET}}",
        reconsider=True, counterexample_exhausted=True,
    )
    comparison_contract = comparison_schema(("T0", "T1"), ("E0", "E1"))
    reconsider_contract = comparison_schema(("T0", "T1"), ("E0", "E1"),
                                             allow_counterexample=False)
    code_hashes = {name: _sha(ROOT / name) for name in RUNTIME_FILES}
    trial_name = f"{args.trial_id}.jsonl"
    output = Path("artifacts/phase9c4") / trial_name
    document = {
        "id": args.trial_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "strategy": "pairwise",
        "model": {
            "name": model["name"], "digest": model.get("digest"),
            "details": model.get("details"),
            "selection_status": "bounded local recovery candidate; no hosted inference",
        },
        "runtime": {"ollama_version": _runtime(), "show": _show(model["name"])},
        "provider": {
            "context_tokens": 8192, "output_tokens": 1024, "temperature": 0,
            "seed": 719, "timeout_seconds": 180, "retries": 0,
            "think_parameter": "omitted; Ollama runtime/model default",
        },
        "projection_id": projection["id"],
        "projection_version": PROJECTION_VERSION,
        "case": {
            "mode": "targeted", "query": args.query, "max_batches": 1,
            "max_tool_calls": 16,
            "stop_policy": "Stop on explicit abstention, first malformed action, or after one claim and its adjudication path.",
        },
        "max_model_calls": 6, "phase_model_call_limit": 18,
        "output": str(output), "code_sha256": code_hashes,
        "agent_behavior": {
            "model_selects_pair_from_returned_terms": True,
            "coordinator_retrieves_selected_terms_and_evidence": True,
            "model_selects_or_abstains_on_relation": True,
            "model_selects_endpoint_orientation": True,
            "evidence_handles_limited_to_selected_pair": True,
            "concept_and_binding_handles_excluded_from_semantic_endpoints": True,
            "coordinator_compiles_claim_ids_and_required_obligations": True,
            "two_calls_reserved_for_adjudication_and_one_counterexample_round_trip": True,
        },
        "initial_packet": page,
        "initial_prompt": prompt,
        "explorer_schema": schema,
        "explorer_schema_sha256": sha256(json.dumps(
            schema, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest(),
        "comparison_prompt_template": comparison_template,
        "comparison_schema_template": comparison_contract,
        "comparison_reconsideration_prompt_template": reconsider_template,
        "comparison_reconsideration_schema_template": reconsider_contract,
        "adaptive_context_policy": (
            "The exact comparison packet depends on the model-selected pair. The live trace records the exact "
            "returned metadata, evidence handles, rendered prompt and dynamic JSON schema before each request."
        ),
    }
    config_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "frozen_config": str(config_path.relative_to(ROOT)), "model": model["name"],
        "model_digest": model.get("digest"), "projection_id": projection["id"],
        "term_handles": list(term_handles), "prompt_chars": len(prompt),
        "schema_chars": len(json.dumps(schema)), "model_calls": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
