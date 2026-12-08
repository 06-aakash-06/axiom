"""Capture one local Qwen development or exposed regression run in a new directory."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter
import traceback

from src.axiom.factual import Session, run
from src.axiom.registry import DEFAULT, Registry
from src.discovery.model import Ollama

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent / "phase6b_holdout"
MODEL = "qwen2.5:7b-instruct-q4_K_M"
DEVELOPMENT = (
    ("scope", "Give the combined rice CPI index in Assam in June 2026."),
    ("scope", "Urban instead, please."),
    ("scope", "And in September 2026?"),
    ("recovery", "What was potato inflation in Gujarat Combined in August 2026?"),
    ("recovery", "What about suburban?"),
    ("recovery", "And in September 2026?"),
    ("recovery", "Rural instead."),
    ("standalone-1", "How much higher was the potato CPI in Gujarat in June 2026 than May 2026?"),
    ("standalone-2", "Give the published year-over-year rate for aubergines in urban Kerala in October 2026."),
    ("standalone-3", "MoM percentage change in the urban rice CPI index in Assam in January 2026."),
    ("standalone-4", "What was the final All India headline inflation rate in September 2026?"),
    ("standalone-5", "Quote the rural clothing materials index in Odisha in August 2026."),
    ("standalone-6", "Give me onion CPI for 2026-13."),
    ("standalone-7", "What was the CPI index for durian in Kerala in October 2026?"),
    ("standalone-8", "Compare CPI for Kerala and Tamil Nadu in September 2026."),
)


class Capture:
    def __init__(self, provider):
        self.provider = provider
        self.calls = []

    def propose(self, prompt, schema):
        start = perf_counter()
        try:
            call = self.provider.propose(prompt, schema)
        except Exception as error:
            self.calls.append({"error_type": type(error).__name__, "elapsed_s": perf_counter() - start})
            raise
        self.calls.append(asdict(call))
        return call


def state(session):
    return {"scope": asdict(session.scope) if session.scope else None,
            "previous": session.previous, "pending": asdict(session.pending) if session.pending else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("development", "regression"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = (json.loads((OLD / "manifest.json").read_text()) if args.suite == "regression" else
             [{"id": f"D{n:02}", "session": session, "question": question}
              for n, (session, question) in enumerate(DEVELOPMENT, 1)])
    args.output.mkdir(parents=True, exist_ok=True)
    provider, registry, sessions = Ollama(MODEL), Registry(DEFAULT), {}
    with (args.output / "traces.jsonl").open("x") as output:
        for case in cases:
            session = sessions.setdefault(case["session"], Session())
            before, capture = state(session), Capture(provider)
            started = perf_counter()
            try:
                result, exception = run(case["question"], registry, session=session, provider=capture), None
            except Exception:
                result, exception = None, traceback.format_exc()
            elapsed = perf_counter() - started
            row = {"id": case["id"], "question": case["question"], "session": case["session"],
                   "session_before": before, "session_after": state(session), "model_calls": capture.calls,
                   "result": result, "exception": exception, "end_to_end_seconds": elapsed}
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            print(case["id"], result["status"] if result else "exception", round(elapsed, 3), flush=True)


if __name__ == "__main__":
    main()
