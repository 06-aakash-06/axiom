"""Run one frozen Phase 9C.3 local recovery packet without overwriting traces."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from time import perf_counter
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.axiom.semantic_agent import SemanticAgents
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_projection import PROJECTION_VERSION
from src.axiom.semantic_store import STORE, latest_projection, reader
from src.discovery.model import Ollama

PHASE_MODEL_CALL_LIMIT = 12


def _events(run_id):
    with reader(STORE) as db:
        rows = db.execute(
            "SELECT sequence,kind,payload,created_at FROM run_event "
            "WHERE run_id=? ORDER BY sequence", (run_id,),
        )
        return tuple({**dict(row), "payload": json.loads(row["payload"])} for row in rows)


def _prior_calls(output, artifacts_dir):
    run_ids = []
    for trace in sorted(artifacts_dir.glob("recovery_trial_*.jsonl")):
        if trace == output:
            continue
        try:
            rows = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
        except (OSError, json.JSONDecodeError):
            raise SystemExit(f"Cannot account for previous Phase 9C.3 trace: {trace}")
        run_ids.extend(row["run_id"] for row in rows if row.get("type") == "trial_started")
    with reader(STORE) as db:
        return sum(db.execute(
            "SELECT count(*) FROM run_event WHERE run_id=? AND kind='model_call'", (run_id,),
        ).fetchone()[0] for run_id in run_ids)


def _installed_digest(model_name):
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        models = json.load(response).get("models", ())
    return next((item.get("digest") for item in models if item.get("name") == model_name), None)


def _write(handle, value):
    handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
    handle.flush()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tranche", default="artifacts/phase9c3/INITIAL_TRIAL.json")
    args = parser.parse_args()
    tranche_path = (ROOT / args.tranche).resolve()
    tranche = json.loads(tranche_path.read_text(encoding="utf-8"))
    output = (ROOT / tranche["output"]).resolve()
    artifacts_dir = ROOT / "artifacts" / "phase9c3"
    if output.exists():
        raise SystemExit(f"Refusing to overwrite frozen evidence: {output}")
    if tranche["projection_version"] != PROJECTION_VERSION:
        raise SystemExit("The implementation projection version differs from the frozen trial.")
    projection = latest_projection(STORE)
    if not projection or projection["id"] != tranche["projection_id"]:
        raise SystemExit("The latest projection differs from the frozen trial.")
    model = tranche["model"]
    if _installed_digest(model["name"]) != model["digest"]:
        raise SystemExit("The installed model digest differs from the frozen trial.")
    if tranche["phase_model_call_limit"] != PHASE_MODEL_CALL_LIMIT:
        raise SystemExit("Phase 9C.3 inference is capped at 12 total calls.")
    prior_calls = _prior_calls(output, artifacts_dir)
    remaining = tranche["phase_model_call_limit"] - prior_calls
    if tranche["max_model_calls"] > 6 or tranche["max_model_calls"] > remaining:
        raise SystemExit("The frozen trial exceeds the remaining 12-call Phase 9C.3 budget.")

    provider = tranche["provider"]
    explorer = Ollama(
        model["name"], num_ctx=provider["context_tokens"],
        num_predict=provider["output_tokens"], temperature=provider["temperature"],
        seed=provider["seed"], timeout=provider["timeout_seconds"],
    )
    adjudicator = Ollama(
        model["name"], num_ctx=provider["context_tokens"],
        num_predict=provider["output_tokens"], temperature=provider["temperature"],
        seed=provider["seed"], timeout=provider["timeout_seconds"],
    )
    agent = SemanticAgents(
        explorer, adjudicator, path=STORE,
        context_tokens=provider["context_tokens"], output_tokens=provider["output_tokens"],
    )
    case = tranche["case"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as trace:
        _write(trace, {
            "type": "trial_started", "trial_id": tranche["id"],
            "run_id": agent.run_id, "projection_id": projection["id"],
            "projection_version": tranche["projection_version"],
            "model": model, "case": case, "provider": provider,
            "max_model_calls": tranche["max_model_calls"], "prior_phase_calls": prior_calls,
            "phase_model_call_limit": tranche["phase_model_call_limit"], "retries": 0,
            "started_at": datetime.now(timezone.utc).isoformat(),
        })
        started = perf_counter()
        result = None
        run_error = None
        try:
            result = agent.run(
                projection["id"], mode=case["mode"], query=case["query"],
                max_calls=tranche["max_model_calls"], max_tools=case["max_tool_calls"],
                batches=1, stop_after_first_claim=True,
            )
        except Exception as error:
            run_error = f"{type(error).__name__}: {str(error)[:300]}"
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
        inference_seconds = sum(value for value in elapsed if isinstance(value, (int, float)))
        adjudicator_calls = sum(item.get("role") == "adjudicator" for item in model_events)
        used = len(model_events)
        if prior_calls + used > tranche["phase_model_call_limit"]:
            run_error = "Phase 9C.3 total model-call ceiling exceeded."
        _write(trace, {
            "type": "trial_result", "run_id": agent.run_id,
            "run_status": result.status if result else "failed",
            "model_calls": used, "adjudicator_calls": adjudicator_calls,
            "tool_calls": result.tool_calls if result else len(tool_events),
            "wall_seconds": round(wall_seconds, 3),
            "inference_seconds": round(inference_seconds, 3),
            "median_call_seconds": round(sorted(elapsed)[len(elapsed)//2], 3) if elapsed else None,
            "max_call_seconds": round(max(elapsed), 3) if elapsed else None,
            "failures": result.failures if result else (), "run_error": run_error,
            "model_config": result.model_config if result else None,
            "model_events": model_events, "tool_events": tool_events,
            "claims": claims, "candidate_count": len(candidates),
            "candidates": candidates, "candidate_error": candidate_error,
            "stopped_on_malformed_or_first_adjudicated_claim": True,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        })
        print(json.dumps({
            "trial": tranche["id"], "run_id": agent.run_id, "calls": used,
            "adjudicator_calls": adjudicator_calls, "tools": len(tool_events),
            "claims": len(claims), "candidates": len(candidates),
            "inference_seconds": round(inference_seconds, 3), "error": run_error,
        }), flush=True)
        if run_error:
            raise SystemExit(run_error)


if __name__ == "__main__":
    main()
