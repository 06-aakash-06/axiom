"""Run one frozen, call-bounded Phase 9C.4 local semantic trial."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from time import perf_counter
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import src.discovery.model as discovery_model
from src.axiom.semantic_agent import (
    SemanticAgents, comparison_schema, explorer_schema, pairwise_explorer_schema,
)
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_projection import PROJECTION_VERSION
from src.axiom.semantic_store import STORE, latest_projection, reader
from src.axiom.semantic_tools import SemanticTools
from src.discovery.model import Ollama

PHASE_CALL_LIMIT = 18
_real_urlopen = discovery_model.urlopen


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(value):
    return sha256(_json(value).encode()).hexdigest()


def _file_sha(path):
    return sha256(path.read_bytes()).hexdigest()


def _write(handle, value):
    handle.write(_json(value) + "\n")
    handle.flush()


def _events(run_id):
    with reader(STORE) as db:
        rows = db.execute(
            "SELECT sequence,kind,payload,created_at FROM run_event "
            "WHERE run_id=? ORDER BY sequence", (run_id,),
        )
        return tuple({**dict(row), "payload": json.loads(row["payload"])} for row in rows)


def _prior_calls(output, artifact_dir):
    count = 0
    for trace in sorted(artifact_dir.glob("*_trial_*.jsonl")):
        if trace == output:
            continue
        try:
            records = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
        except (OSError, json.JSONDecodeError) as error:
            raise SystemExit(f"Cannot account for previous Phase 9C.4 trace {trace}: {error}")
        count += sum(record.get("type") == "model_exchange" for record in records)
    return count


def _installed_model(model_name):
    import urllib.request

    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        models = json.load(response).get("models", ())
    return next((item for item in models if item.get("name") == model_name), None)


class _RoleProvider:
    def __init__(self, role, model, provider):
        self.role = role
        self.model = model
        self.provider = provider

    def propose(self, prompt, schema):
        _active["role"] = self.role
        try:
            return self.provider.propose(prompt, schema)
        finally:
            _active["role"] = None


_active = {"role": None, "trace": None}


def _audited_urlopen(request, timeout=180):
    body = json.loads(request.data.decode("utf-8"))
    record = {
        "type": "model_exchange", "role": _active["role"],
        "endpoint": request.full_url, "model": body.get("model"),
        "request_fields": sorted(body), "think_parameter": body.get("think", "omitted"),
        "options": body.get("options"), "format_schema": body.get("format"),
        "format_schema_sha256": _sha(body.get("format")), "prompt": body.get("prompt"),
        "prompt_sha256": sha256(body.get("prompt", "").encode()).hexdigest(),
    }
    try:
        with _real_urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except Exception as error:
        _write(_active["trace"], {
            **record, "provider_error": f"{type(error).__name__}: {str(error)[:300]}",
        })
        raise
    result = json.loads(raw)
    record.update({
        "http_done": result.get("done"), "done_reason": result.get("done_reason"),
        "prompt_eval_count": result.get("prompt_eval_count"),
        "eval_count": result.get("eval_count"),
        "thinking_chars": len(result.get("thinking") or ""),
        "response": result.get("response", ""),
        "total_duration_ns": result.get("total_duration"),
    })
    _write(_active["trace"], record)
    return BytesIO(raw)


def _verify_preview(tranche):
    for relative, expected in tranche.get("code_sha256", {}).items():
        code_path = ROOT / relative
        if not code_path.is_file() or _file_sha(code_path) != expected:
            raise SystemExit(f"Runtime implementation differs from the frozen trial: {relative}")
    projection = latest_projection(STORE)
    if not projection or projection["id"] != tranche["projection_id"]:
        raise SystemExit("Latest projection differs from the frozen Phase 9C.4 trial.")
    if tranche["projection_version"] != PROJECTION_VERSION:
        raise SystemExit("Projection version differs from the frozen Phase 9C.4 trial.")
    model = tranche["model"]
    installed = _installed_model(model["name"])
    if not installed or installed.get("digest") != model["digest"]:
        raise SystemExit("Installed model digest differs from the frozen Phase 9C.4 trial.")

    settings = tranche["provider"]
    graph = NativeSemanticGraph(projection["id"], path=STORE)
    tools = SemanticTools(graph, "run:phase9c4-preview", path=STORE)
    page = tools.model_view(tools.search_terms(
        tranche["case"]["query"], limit=12, offset=0,
    ))
    provider = Ollama(
        model["name"], num_ctx=settings["context_tokens"],
        num_predict=settings["output_tokens"], temperature=settings["temperature"],
        seed=settings["seed"], timeout=settings["timeout_seconds"],
    )
    agent = SemanticAgents(provider, path=STORE,
                           context_tokens=settings["context_tokens"],
                           output_tokens=settings["output_tokens"])
    if tranche.get("strategy", "standard") == "pairwise":
        term_handles = tuple(item["term_handle"] for item in page.get("terms", ())
                             if isinstance(item, dict) and isinstance(item.get("term_handle"), str))
        prompt = agent._pairwise_selection_prompt(
            tranche["case"]["mode"], tranche["case"]["query"], page,
        )
        schema = pairwise_explorer_schema(term_handles)
        template_prompt = agent._pairwise_assessment_prompt(
            tranche["case"]["query"], "{{DYNAMIC_PAIR_AND_EVIDENCE_PACKET}}",
        )
        template_schema = comparison_schema(("T0", "T1"), ("E0", "E1"))
        reconsider_prompt = agent._pairwise_assessment_prompt(
            tranche["case"]["query"], "{{DYNAMIC_PAIR_COUNTEREXAMPLE_PACKET}}",
            reconsider=True, counterexample_exhausted=True,
        )
        reconsider_schema = comparison_schema(("T0", "T1"), ("E0", "E1"),
                                               allow_counterexample=False)
        if (template_prompt != tranche.get("comparison_prompt_template")
                or template_schema != tranche.get("comparison_schema_template")
                or reconsider_prompt != tranche.get("comparison_reconsideration_prompt_template")
                or reconsider_schema != tranche.get("comparison_reconsideration_schema_template")):
            raise SystemExit("Adaptive comparison prompt or schema differs from the frozen trial.")
    else:
        prompt = agent._explorer_prompt(
            tranche["case"]["mode"], tranche["case"]["query"],
            [("initial_catalogue_page", page)], 0, 0,
        )
        schema = explorer_schema()
    if prompt != tranche["initial_prompt"] or schema != tranche["explorer_schema"]:
        raise SystemExit("Model-facing initial packet or output schema differs from the frozen trial.")
    if _sha(schema) != tranche["explorer_schema_sha256"]:
        raise SystemExit("Explorer schema digest does not match the frozen trial.")
    if tranche.get("strategy") == "pairwise" and page != tranche.get("initial_packet"):
        raise SystemExit("Initial source packet differs from the frozen Phase 9C.4 trial.")
    return projection, installed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tranche", default="artifacts/phase9c4/INITIAL_QWEN3_TRIAL.json")
    parser.add_argument("--preflight", action="store_true",
                        help="verify frozen inputs and runtime identity without inference")
    args = parser.parse_args()
    tranche_path = (ROOT / args.tranche).resolve()
    tranche = json.loads(tranche_path.read_text(encoding="utf-8"))
    output = (ROOT / tranche["output"]).resolve()
    artifact_dir = ROOT / "artifacts" / "phase9c4"
    if output.exists():
        raise SystemExit(f"Refusing to overwrite frozen trial evidence: {output}")
    if tranche["phase_model_call_limit"] != PHASE_CALL_LIMIT:
        raise SystemExit("Phase 9C.4 is capped at 18 new runtime calls.")
    if not 1 <= tranche["max_model_calls"] <= 6 or tranche["provider"].get("retries") != 0:
        raise SystemExit("Each trial is capped at six calls with zero retries.")
    prior_calls = _prior_calls(output, artifact_dir)
    if prior_calls + tranche["max_model_calls"] > PHASE_CALL_LIMIT:
        raise SystemExit("Frozen trial would exceed the remaining Phase 9C.4 call budget.")
    projection, installed = _verify_preview(tranche)
    if args.preflight:
        print(json.dumps({
            "preflight": "passed", "trial": tranche["id"],
            "model": tranche["model"]["name"], "digest": installed.get("digest"),
            "projection_id": projection["id"], "strategy": tranche.get("strategy", "standard"),
            "prior_phase_calls": prior_calls, "new_calls_allowed": tranche["max_model_calls"],
            "phase_limit": PHASE_CALL_LIMIT,
        }, indent=2), flush=True)
        return

    provider = tranche["provider"]
    model = tranche["model"]
    explorer_inner = Ollama(
        model["name"], num_ctx=provider["context_tokens"],
        num_predict=provider["output_tokens"], temperature=provider["temperature"],
        seed=provider["seed"], timeout=provider["timeout_seconds"],
    )
    critic_inner = Ollama(
        model["name"], num_ctx=provider["context_tokens"],
        num_predict=provider["output_tokens"], temperature=provider["temperature"],
        seed=provider["seed"], timeout=provider["timeout_seconds"],
    )
    explorer = _RoleProvider("explorer", model["name"], explorer_inner)
    critic = _RoleProvider("adjudicator", model["name"], critic_inner)
    agent = SemanticAgents(
        explorer, critic, path=STORE,
        context_tokens=provider["context_tokens"], output_tokens=provider["output_tokens"],
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x+", encoding="utf-8") as trace:
        _active["trace"] = trace
        _write(trace, {
            "type": "trial_started", "trial_id": tranche["id"],
            "run_id": agent.run_id, "projection_id": projection["id"],
            "projection_version": tranche["projection_version"],
            "model": model, "installed_model_metadata": {
                "digest": installed.get("digest"), "details": installed.get("details"),
                "capabilities": installed.get("capabilities"),
            },
            "provider": provider, "think_request": "omitted; Ollama runtime/model default",
            "max_model_calls": tranche["max_model_calls"],
            "prior_phase_calls": prior_calls,
            "phase_model_call_limit": PHASE_CALL_LIMIT, "retries": 0,
            "started_at": datetime.now(timezone.utc).isoformat(),
        })
        started = perf_counter()
        result = None
        run_error = None
        original_urlopen = discovery_model.urlopen
        discovery_model.urlopen = _audited_urlopen
        try:
            result = agent.run(
                projection["id"], mode=tranche["case"]["mode"],
                query=tranche["case"]["query"], max_calls=tranche["max_model_calls"],
                max_tools=tranche["case"]["max_tool_calls"], batches=1,
                stop_after_first_claim=True,
                strategy=tranche.get("strategy", "standard"),
            )
        except Exception as error:
            run_error = f"{type(error).__name__}: {str(error)[:300]}"
        finally:
            discovery_model.urlopen = original_urlopen
        wall_seconds = perf_counter() - started

        events = _events(agent.run_id)
        model_events = [item["payload"] for item in events if item["kind"] == "model_call"]
        tool_events = [item["payload"] for item in events if item["kind"] == "tool"]
        claims = list(result.claims) if result else []
        candidates = []
        candidate_error = None
        if claims:
            try:
                graph = NativeSemanticGraph(projection["id"], path=STORE)
                candidates = [asdict(item) for item in graph.candidates(
                    run_id=agent.run_id,
                    statuses=("draft", "unresolved", "adjudicated", "published", "reviewed"),
                    max_bindings=6,
                )]
            except Exception as error:
                candidate_error = f"{type(error).__name__}: {str(error)[:300]}"
        elapsed = [item.get("receipt", {}).get("elapsed_s", 0) for item in model_events]
        exchanges = []
        trace.seek(0)
        for line in trace:
            record = json.loads(line)
            if record.get("type") == "model_exchange":
                exchanges.append(record)
        phase_calls = prior_calls + len(exchanges)
        if phase_calls > PHASE_CALL_LIMIT:
            run_error = "Phase 9C.4 total model-call ceiling exceeded."
        _write(trace, {
            "type": "trial_result", "run_id": agent.run_id,
            "run_status": result.status if result else "failed",
            "model_calls": len(exchanges),
            "adjudicator_calls": sum(item.get("role") == "adjudicator" for item in exchanges),
            "tool_calls": result.tool_calls if result else len(tool_events),
            "wall_seconds": round(wall_seconds, 3),
            "inference_seconds": round(sum(x for x in elapsed if isinstance(x, (int, float))), 3),
            "call_latencies_seconds": elapsed,
            "failures": result.failures if result else (), "run_error": run_error,
            "model_config": result.model_config if result else None,
            "model_events": model_events, "tool_events": tool_events, "claims": claims,
            "candidate_count": len(candidates), "candidates": candidates,
            "candidate_error": candidate_error, "phase_calls_including_trial": phase_calls,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        })
        print(json.dumps({
            "trial": tranche["id"], "run_id": agent.run_id,
            "calls": len(exchanges),
            "adjudicator_calls": sum(item.get("role") == "adjudicator" for item in exchanges),
            "tools": len(tool_events), "claims": len(claims),
            "candidates": len(candidates), "wall_seconds": round(wall_seconds, 3),
            "error": run_error,
        }), flush=True)
        if run_error:
            raise SystemExit(run_error)


if __name__ == "__main__":
    main()
