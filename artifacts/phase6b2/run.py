"""Capture a frozen exposed benchmark or a focused check in a new directory."""
import argparse
import json
from pathlib import Path

from time import perf_counter
import traceback

from artifacts.phase6b1.run import Capture, MODEL, state
from src.axiom.factual import Session, run
from src.axiom.registry import DEFAULT, Registry
from src.discovery.model import Ollama

HERE = Path(__file__).resolve().parent
EDITIONS = (
    "What was the final All India headline inflation rate in September 2026?",
    "What was the provisional All India headline inflation rate in September 2026?",
)

DIRECTION = (
    "For Haryana Urban carrot CPI, May 2026 minus April 2026.",
    "For Haryana Urban carrot CPI, subtract May 2026 from April 2026.",
    "For Punjab Rural rice CPI, give the index-point change from May to June 2026.",
    "In index points, how much lower was Punjab Rural rice CPI in May 2026 than June 2026?",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("phase6b_holdout", "phase6b1_holdout", "editions", "direction"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    checks = {"editions": ("E", EDITIONS), "direction": ("D", DIRECTION)}
    if args.suite in checks:
        prefix, questions = checks[args.suite]
        cases = [{"id": f"{prefix}{n}", "session": f"{prefix}{n}", "question": question}
                 for n, question in enumerate(questions, 1)]
    else:
        cases = json.loads((HERE.parent / args.suite / "manifest.json").read_text())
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
            row = {"id": case["id"], "question": case["question"], "session": case["session"],
                   "session_before": before, "session_after": state(session), "model_calls": capture.calls,
                   "result": result, "exception": exception, "end_to_end_seconds": perf_counter() - started}
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            print(case["id"], result["status"] if result else "exception", flush=True)


if __name__ == "__main__":
    main()
