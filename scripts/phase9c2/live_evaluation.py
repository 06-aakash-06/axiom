"""Run the frozen, bounded Phase 9C.2 post-selection live tranche once."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.axiom.semantic_agent import SemanticAgents
from src.axiom.semantic_store import STORE, latest_projection, reader
from src.discovery.model import Ollama

TRANCHE = ROOT / "artifacts" / "phase9c2" / "INITIAL_TRANCHE.json"
OUTPUT = ROOT / "artifacts" / "phase9c2" / "live_evaluation.jsonl"


def _write_line(handle, value):
    handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def _installed_digest(model):
    request = urlopen("http://127.0.0.1:11434/api/tags", timeout=5)
    with request:
        payload = json.load(request)
    return next((item["digest"] for item in payload.get("models", ())
                 if item.get("name") == model), None)


def _events(run_id):
    with reader(STORE) as db:
        rows = db.execute(
            "SELECT sequence,kind,payload,created_at FROM run_event WHERE run_id=? ORDER BY sequence",
            (run_id,),
        )
        return tuple({**dict(row), "payload": json.loads(row["payload"])} for row in rows)


def _claims(run_id):
    with reader(STORE) as db:
        rows = db.execute(
            "SELECT id,version,subject_id,relation,object_id,rationale,evidence_ids,obligations,"
            "alternatives,status,predecessor FROM claim WHERE run_id=? ORDER BY created_at,id",
            (run_id,),
        )
        return tuple({
            **dict(row), "evidence_ids": json.loads(row["evidence_ids"]),
            "obligations": json.loads(row["obligations"]),
            "alternatives": json.loads(row["alternatives"]),
        } for row in rows)


def main():
    with TRANCHE.open(encoding="utf-8") as stream:
        tranche = json.load(stream)
    live = tranche["live_evaluation"]
    screen = tranche["model_screen"]
    model = screen["candidates"][0]
    if OUTPUT.exists():
        raise SystemExit(f"Refusing to repeat the frozen live tranche: {OUTPUT}")
    projection = latest_projection(STORE)
    if not projection or projection["id"] != tranche["projection"]["id"]:
        raise SystemExit("The active semantic projection differs from the frozen tranche.")
    if _installed_digest(model["model"]) != model["digest"]:
        raise SystemExit("The selected model digest differs from its screened revision.")

    config = live["provider"]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    total_calls = 0
    with OUTPUT.open("x", encoding="utf-8") as trace:
        _write_line(trace, {
            "type": "live_started", "tranche_id": tranche["id"],
            "projection_id": projection["id"], "model": model,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "cases": live["cases"], "max_calls_per_case": live["max_calls_per_case"],
            "max_total_calls": live["max_total_model_calls"], "retries": 0,
        })
        for packet in live["cases"]:
            explorer = Ollama(
                model["model"], num_ctx=config["context_tokens"],
                num_predict=config["max_output_tokens"], temperature=config["temperature"],
                seed=config["seed"], timeout=config["timeout_seconds"],
            )
            adjudicator = Ollama(
                model["model"], num_ctx=config["context_tokens"],
                num_predict=config["max_output_tokens"], temperature=config["temperature"],
                seed=config["seed"], timeout=config["timeout_seconds"],
            )
            agent = SemanticAgents(
                explorer, adjudicator, path=STORE,
                context_tokens=config["context_tokens"],
                output_tokens=config["max_output_tokens"],
            )
            start = perf_counter()
            result = agent.run(
                projection["id"], mode=packet["mode"], query=packet["query"],
                max_calls=live["max_calls_per_case"],
                max_tools=live["max_tools_per_case"],
                batches=live["batches_per_case"],
            )
            elapsed = perf_counter() - start
            events = _events(result.run_id)
            calls = [item["payload"] for item in events if item["kind"] == "model_call"]
            tools = [item["payload"] for item in events if item["kind"] == "tool"]
            total_calls += result.model_calls
            if total_calls > live["max_total_model_calls"]:
                raise RuntimeError("The frozen live model-call ceiling was exceeded.")
            _write_line(trace, {
                "type": "live_case_result", "case_id": packet["id"], "query": packet["query"],
                "role": packet["role"], "run_id": result.run_id, "run_status": result.status,
                "model_calls": result.model_calls, "tool_calls": result.tool_calls,
                "wall_seconds": round(elapsed, 3), "failures": result.failures,
                "schema_valid_calls": sum(item.get("parsed") is not None for item in calls),
                "model_events": calls, "tool_events": tools, "claims": _claims(result.run_id),
            })
            print(json.dumps({
                "case": packet["id"], "run_id": result.run_id, "calls": result.model_calls,
                "schema_valid": sum(item.get("parsed") is not None for item in calls),
                "tools": result.tool_calls, "status": result.status,
                "seconds": round(elapsed, 3), "failures": result.failures,
            }), flush=True)
        summary = {
            "type": "live_finished", "finished_at": datetime.now(timezone.utc).isoformat(),
            "total_model_calls": total_calls,
            "within_frozen_ceiling": total_calls <= live["max_total_model_calls"],
            "independent_acceptance": False,
        }
        _write_line(trace, summary)
        print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
