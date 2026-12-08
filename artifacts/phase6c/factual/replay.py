"""Run the bounded exposed-case and matched-edition factual replay once."""
import argparse
import json
import runpy
from pathlib import Path

from src.axiom.factual import Session, run
from src.axiom.registry import DEFAULT, Registry
from src.discovery.model import Ollama

PRIOR = Path("artifacts/phase6b2_confirmation")
PERIOD = "August 2026"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prior = {case["id"]: case["question"]
             for case in json.loads((PRIOR / "manifest.json").read_text())}
    cases = {key: prior[key] for key in ("P01", "P02", "S01", "S02", "S04")}
    cases.update({
        "final-rate": f"What was the All India Combined headline CPI rate for {PERIOD}, final edition?",
        "provisional-inflation": f"Report provisional All India Combined headline CPI inflation for {PERIOD}.",
        "final-index": f"For {PERIOD}, give the final All India Combined headline CPI index level.",
        "provisional-index": f"Report the index level for the provisional All India Combined headline CPI in {PERIOD}.",
    })
    helpers = runpy.run_path(str(PRIOR / "run.py"))
    provider = Ollama(helpers["MODEL"])
    registry = Registry(DEFAULT)
    with args.output.open("x") as output:
        for key, question in cases.items():
            capture = helpers["Capture"](provider)
            result = run(question, registry, session=Session(), provider=capture)
            output.write(json.dumps({"id": key, "question": question, "model_calls": capture.calls,
                                     "result": result}, ensure_ascii=False) + "\n")
            output.flush()
            print(key, result["status"], flush=True)


if __name__ == "__main__":
    main()
