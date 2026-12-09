"""Run the frozen, no-retry Phase 9C.2 local model screen once."""
from contextlib import closing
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
OUTPUT = ROOT / "artifacts" / "phase9c2" / "model_screen.jsonl"


def _write_line(handle, value):
    handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def _installed_models():
    request = urlopen("http://127.0.0.1:11434/api/tags", timeout=5)
    with request:
        payload = json.load(request)
    return {item["name"]: item["digest"] for item in payload.get("models", ())}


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


def _case_record(candidate, packet, result, elapsed):
    events = _events(result.run_id)
    calls = [item["payload"] for item in events if item["kind"] == "model_call"]
    tools = [item["payload"] for item in events if item["kind"] == "tool"]
    return {
        "type": "case_result",
        "candidate": candidate["model"],
        "packet_id": packet["id"],
        "query": packet["query"],
        "run_id": result.run_id,
        "run_status": result.status,
        "model_calls": result.model_calls,
        "tool_calls": result.tool_calls,
        "wall_seconds": round(elapsed, 3),
        "failures": result.failures,
        "valid_model_outputs": sum(item.get("parsed") is not None for item in calls),
        "model_events": calls,
        "tool_events": tools,
        "claims": _claims(result.run_id),
    }


def main():
    with TRANCHE.open(encoding="utf-8") as stream:
        tranche = json.load(stream)
    screen = tranche["model_screen"]
    if OUTPUT.exists():
        raise SystemExit(f"Refusing to repeat the frozen screen; trace already exists: {OUTPUT}")
    projection = latest_projection(STORE)
    if not projection or projection["id"] != tranche["projection"]["id"]:
        raise SystemExit("The current semantic projection differs from the frozen tranche.")
    installed = _installed_models()
    for candidate in screen["candidates"]:
        if installed.get(candidate["model"]) != candidate["digest"]:
            raise SystemExit(f"Installed model digest differs from the frozen screen: {candidate['model']}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("x", encoding="utf-8") as trace:
        _write_line(trace, {
            "type": "screen_started", "tranche_id": tranche["id"],
            "projection_id": projection["id"],
            "started_at": datetime.now(timezone.utc).isoformat(),
            "candidates": screen["candidates"], "packets": screen["packets"],
            "max_calls_per_case": screen["max_calls_per_case"],
            "max_total_calls": screen["max_total_model_calls_including_retries"],
            "retries": 0,
        })
        total_calls = 0
        candidate_calls = {item["model"]: 0 for item in screen["candidates"]}
        for candidate in screen["candidates"]:
            for packet in screen["packets"]:
                config = screen["provider"]
                explorer = Ollama(
                    candidate["model"], num_ctx=config["context_tokens"],
                    num_predict=config["max_output_tokens"], temperature=config["temperature"],
                    seed=config["seed"], timeout=config["timeout_seconds"],
                )
                adjudicator = Ollama(
                    candidate["model"], num_ctx=config["context_tokens"],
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
                    max_calls=screen["max_calls_per_case"],
                    max_tools=screen["max_tools_per_case"],
                    batches=screen["batches_per_case"],
                )
                elapsed = perf_counter() - start
                record = _case_record(candidate, packet, result, elapsed)
                total_calls += result.model_calls
                candidate_calls[candidate["model"]] += result.model_calls
                if total_calls > screen["max_total_model_calls_including_retries"]:
                    raise RuntimeError("The frozen model-call ceiling was exceeded.")
                _write_line(trace, record)
                print(json.dumps({
                    "candidate": candidate["model"], "packet": packet["id"],
                    "calls": result.model_calls, "valid": record["valid_model_outputs"],
                    "tools": result.tool_calls, "status": result.status,
                    "seconds": record["wall_seconds"], "failures": result.failures,
                }), flush=True)
        summary = {
            "type": "screen_finished",
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "total_model_calls": total_calls,
            "candidate_model_calls": candidate_calls,
            "within_frozen_ceiling": total_calls <= screen["max_total_model_calls_including_retries"],
            "independent_acceptance": False,
        }
        _write_line(trace, summary)
        print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
