"""Run the frozen targeted scope checks using the operational local model."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from artifacts.phase6e.run_live import public
from artifacts.phase7.screening_runner import RecordingProvider
from src.axiom.factual import run
from src.axiom.registry import Registry

root = Path("artifacts/phase7a")
inputs = (root / "confirmation.json").read_bytes()
assert hashlib.sha256(inputs).hexdigest() == (root / "confirmation.sha256").read_text().split()[0]
with TemporaryDirectory() as temp, (root / "confirmation-results.jsonl").open("x") as out:
    registry = Registry(Path(temp) / "rules.jsonl", sandbox=True)
    for case in json.loads(inputs):
        provider = RecordingProvider("qwen2.5:7b-instruct-q4_K_M")
        result = run(case["question"], registry, provider=provider)
        expected = case["scope"]
        if expected:
            passed = result["status"] == "answered" and all(
                result["answer"]["scope"].get(key) == value for key, value in expected.items())
        else:
            passed = result["status"] in {"clarification_required", "unsupported"} and not result["claims"]
        print(json.dumps(dict(case=case, result=public(result), passed=passed,
                              provider_calls=provider.calls)), file=out, flush=True)
