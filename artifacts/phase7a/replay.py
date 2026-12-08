"""Replay frozen conversations with captured proposals or a bounded live subset."""
import argparse
import json
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from artifacts.phase6e.run_live import public
from artifacts.phase7.screening_runner import RecordingProvider, score_factual
from src.axiom.factual import Session, run
from src.axiom.registry import Registry
from src.discovery.model import ModelCall

ROOT = Path("artifacts/phase7a")
STAGE = Path("artifacts/phase7")
QWEN = "qwen2.5:7b-instruct-q4_K_M"
LLAMA = "llama3.2:3b"


class Scripted:
    def __init__(self, call):
        self.call = call

    def propose(self, prompt, schema):
        return ModelCall(**self.call)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["qwen", "llama", "live", "budget"])
    args = parser.parse_args()
    cases = json.loads((STAGE / "stage-d-manifest.json").read_text())["factual_turns"]
    ground = {row["id"]: row for row in json.loads((STAGE / "stage-d-ground-truth.json").read_text())["factual"]}
    sources = {QWEN: ROOT / "qwen-baseline.jsonl", LLAMA: STAGE / "stage-d-runs/llama3.2_3b.jsonl"}
    variants = [(LLAMA, None)] if args.mode == "llama" else [(QWEN, None)]
    if args.mode == "budget":
        variants = [(model, cap) for model in sources for cap in (180, 320)]
        budget = {(r["model"], r["cap"], r["case"]): r for r in
                  map(json.loads, (ROOT / "budget.jsonl").read_text().splitlines())}
    with TemporaryDirectory() as temp, (ROOT / f"replay-{args.mode}.jsonl").open("x") as out:
        for model, cap in variants:
            saved = {row["case"]: row for row in map(json.loads, sources[model].read_text().splitlines())
                     if row.get("record_type", "factual") == "factual"}
            sessions = {}
            registry = Registry(Path(temp) / "rules.jsonl", sandbox=True)
            for case in cases:
                cid = case["id"]
                if args.mode == "live" and cid not in {
                    "S02", "S10", "S11", "V03", "V04", "V06", "X06",
                    *(f"C{i:02}" for i in range(1, 13)),
                }:
                    continue
                variant = budget.get((model, cap, cid)) if cap else None
                call = saved[cid]["provider_calls"][0]["call"]
                if variant:
                    response = variant["completion"]
                    call = dict(response=response["response"], input_tokens=response["prompt_eval_count"],
                                output_tokens=response["eval_count"], elapsed_s=variant["elapsed_s"], billed_usd=0)
                provider = RecordingProvider(model) if args.mode == "live" else Scripted(call)
                started = perf_counter()
                result = run(case["question"], registry, session=sessions.setdefault(case["session"], Session()),
                             provider=provider)
                expected = case["expected"]
                value = Fraction(ground[cid]["value"]) if expected["disposition"] == "answer" else None
                row = dict(case=cid, model=model, cap=cap, replaced=bool(variant), expected=expected,
                           result=public(result), elapsed_s=perf_counter()-started,
                           scoring=score_factual(case, result, [], value))
                if args.mode == "live":
                    row["provider_calls"] = provider.calls
                print(json.dumps(row, ensure_ascii=False), file=out, flush=True)


if __name__ == "__main__":
    main()
