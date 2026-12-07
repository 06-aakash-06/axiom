"""Replay assignment reference pairs through the operational factual path."""
import json
from src.axiom.factual import run
from src.axiom.registry import DEFAULT, Registry
from test_factual_phase6b import Model, proposal
from test_references import REFERENCE

registry = Registry(DEFAULT)
for (period, geography, category), pair in REFERENCE.items():
    label = "headline" if category == "CPI (General)" else category
    for measure, expected in zip(("index", "yoy"), pair, strict=True):
        wording = "CPI index" if measure == "index" else "inflation"
        question = f"What was {label} {wording} in {geography} Combined in {period}?"
        payload = proposal(measure=measure, period=period)
        result = run(question, registry, provider=Model(payload))
        print(json.dumps({"question": question, "expected": expected, **result}), flush=True)
        assert result["status"] == "answered" and result["answer"]["value"] == expected, result
