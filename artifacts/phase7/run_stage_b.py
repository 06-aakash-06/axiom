"""Run each frozen Stage B finalist once against all factual and typed cases."""
from datetime import datetime
from hashlib import sha256
import json
import random
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import urlopen

from artifacts.phase6e.run_live import public
from artifacts.phase7.screening_runner import (
    RecordingProvider, host_memory_state, investigation_criteria, raw_proposal,
    runtime_state, score_factual,
)
from src.axiom.factual import Intent, Session, proposal_prompt, run as run_factual
from src.axiom.investigation_agent import investigate
from src.axiom.investigation_contracts import Budget, parse_request
from src.axiom.registry import Registry
from src.discovery.model import Ollama

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "stage-b-manifest.json"
GROUND = HERE / "stage-b-ground-truth.json"
SCORING = HERE / "stage-b-scoring.md"
LOCK = HERE / "stage-b-runtime-lock.json"
DATABASE = ROOT / "data/processed/cpi.sqlite"
OUTPUT_DIR = HERE / "stage-b-runs"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    runner_hash = digest(Path(__file__))
    if digest(MANIFEST) != MANIFEST.with_suffix(".sha256").read_text().split()[0]:
        raise SystemExit("Stage B manifest hash mismatch.")
    manifest = json.loads(MANIFEST.read_text())
    if digest(GROUND) != manifest["ground_truth_sha256"] or digest(GROUND) != GROUND.with_suffix(".sha256").read_text().split()[0]:
        raise SystemExit("Stage B ground-truth hash mismatch.")
    if digest(SCORING) != manifest["scoring_sha256"]:
        raise SystemExit("Stage B scoring hash mismatch.")
    if digest(DATABASE) != manifest["database_sha256"]:
        raise SystemExit("CPI snapshot changed after Stage B freeze.")
    if digest(LOCK) != LOCK.with_suffix(".sha256").read_text().split()[0]:
        raise SystemExit("Stage B runtime lock hash mismatch.")
    lock = json.loads(LOCK.read_text())
    if [item["name"] for item in lock["models"]] != manifest["candidate_ids"]:
        raise SystemExit("Stage B finalist list differs from its runtime lock.")
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=10) as response:
        local = {item["name"]: item for item in json.load(response)["models"]}
    for model in lock["models"]:
        if local.get(model["name"], {}).get("digest") != model["digest"]:
            raise SystemExit(f"Local model digest changed after freeze: {model['name']}")

    ground = json.loads(GROUND.read_text())
    factual_ground = {row["id"]: row for row in ground["factual"]}
    investigation_ground = {row["id"]: row for row in ground["investigations"]}
    OUTPUT_DIR.mkdir(exist_ok=True)
    order = list(lock["models"])
    random.Random(manifest["protocol"]["candidate_order_seed"]).shuffle(order)
    print("Candidate order:", ", ".join(item["name"] for item in order), flush=True)
    budget = Budget(**manifest["protocol"]["investigation_budget"])

    for item in order:
        tag = item["name"]
        output_path = OUTPUT_DIR / (tag.replace(":", "_").replace("/", "_") + ".jsonl")
        with output_path.open("x", encoding="utf-8") as output:
            subprocess.run(["ollama", "stop", tag], check=False, capture_output=True, text=True, timeout=60)
            header = {"record_type": "candidate_start", "attempt_id": "stage-b-finalist-validation",
                      "model": tag, "digest": item["digest"], "model_size_bytes": item["size_bytes"],
                      "runner_sha256": runner_hash, "manifest_sha256": digest(MANIFEST),
                      "started_at": datetime.now().astimezone().isoformat(),
                      "runtime_before": runtime_state(), "host_memory_before": host_memory_state()}
            output.write(json.dumps(header, ensure_ascii=False) + "\n")
            output.flush()
            provider = RecordingProvider(tag)
            sessions = {}
            with TemporaryDirectory(prefix="axiom-phase7-stage-b-") as temporary:
                registry = Registry(Path(temporary) / "empty-rules.jsonl", sandbox=True)
                for case in manifest["factual_turns"]:
                    session = sessions.setdefault(case["session"], Session())
                    call_start = len(provider.calls)
                    prompt = proposal_prompt(case["question"], session)
                    started = perf_counter()
                    try:
                        result = run_factual(case["question"], registry, session=session, provider=provider)
                        error = None
                    except Exception as exception:
                        result = None
                        error = {"type": type(exception).__name__, "message": str(exception)}
                    elapsed = perf_counter() - started
                    calls = provider.calls[call_start:]
                    scored = None
                    scoring_error = serialization_error = None
                    safe_result = None
                    if result is not None:
                        try:
                            scored = score_factual(case, result, calls, factual_ground[case["id"]].get("value"))
                        except Exception as exception:
                            scoring_error = {"type": type(exception).__name__, "message": str(exception)}
                        try:
                            safe_result = public(result)
                        except Exception as exception:
                            serialization_error = {"type": type(exception).__name__, "message": str(exception)}
                    record = {"record_type": "factual", "attempt_id": "stage-b-finalist-validation",
                              "model": tag, "runner_sha256": runner_hash, "manifest_sha256": digest(MANIFEST),
                              "case": case["id"], "session": case["session"], "question": case["question"],
                              "provider_calls": calls,
                              "raw_proposal": raw_proposal({"provider_calls": calls}, case["proposal_expected"]),
                              "scoring": scored, "scoring_error": scoring_error,
                              "serialization_error": serialization_error, "elapsed_total_s": round(elapsed, 4),
                              "input_tokens": sum(c.get("call", {}).get("input_tokens", 0) for c in calls),
                              "output_tokens": sum(c.get("call", {}).get("output_tokens", 0) for c in calls),
                              "runtime_after_case": runtime_state(), "result": safe_result, "error": error}
                    output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                    output.flush()
                    print(tag, case["id"], "raw=", record["raw_proposal"].get("correct"), "e2e=",
                          None if scored is None else scored["end_to_end_correct"], flush=True)

                for case in manifest["investigations"]:
                    call_start = len(provider.calls)
                    started = perf_counter()
                    try:
                        result = investigate(parse_request(case["request"]), provider=provider, budget=budget)
                        error = None
                    except Exception as exception:
                        result = None
                        error = {"type": type(exception).__name__, "message": str(exception)}
                    elapsed = perf_counter() - started
                    calls = provider.calls[call_start:]
                    scored = None
                    scoring_error = serialization_error = None
                    safe_result = None
                    if result is not None:
                        try:
                            scored = investigation_criteria(case, result, investigation_ground[case["id"]], calls)
                        except Exception as exception:
                            scoring_error = {"type": type(exception).__name__, "message": str(exception)}
                        try:
                            safe_result = public(result)
                        except Exception as exception:
                            serialization_error = {"type": type(exception).__name__, "message": str(exception)}
                    record = {"record_type": "investigation", "attempt_id": "stage-b-finalist-validation",
                              "model": tag, "runner_sha256": runner_hash, "manifest_sha256": digest(MANIFEST),
                              "case": case["id"], "provider_calls": calls,
                              "scoring": scored, "scoring_error": scoring_error,
                              "serialization_error": serialization_error, "elapsed_total_s": round(elapsed, 4),
                              "input_tokens": sum(c.get("call", {}).get("input_tokens", 0) for c in calls),
                              "output_tokens": sum(c.get("call", {}).get("output_tokens", 0) for c in calls),
                              "runtime_after_case": runtime_state(), "result": safe_result, "error": error}
                    output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                    output.flush()
                    print(tag, case["id"], "status=", None if scored is None else scored["status_actual"],
                          "objective=", None if scored is None else scored["obligations_correct"],
                          "criteria=", None if scored is None else f"{scored['evidence_criteria_met']}/{scored['evidence_criteria_total']}",
                          flush=True)
            stopped = perf_counter()
            subprocess.run(["ollama", "stop", tag], check=False, capture_output=True, text=True, timeout=60)
            footer = {"record_type": "candidate_end", "attempt_id": "stage-b-finalist-validation",
                      "model": tag, "runner_sha256": runner_hash,
                      "completed_at": datetime.now().astimezone().isoformat(),
                      "total_model_calls": len(provider.calls), "runtime_after": runtime_state(),
                      "host_memory_after": host_memory_state(), "stop_elapsed_s": round(perf_counter() - stopped, 4)}
            output.write(json.dumps(footer, ensure_ascii=False) + "\n")
            output.flush()
        print("Completed", tag, "calls", len(provider.calls), "file", output_path.name, flush=True)


if __name__ == "__main__":
    main()
