"""Check the prior runtime from Git and compare protected evidence with its hashes."""
from importlib import import_module
from pathlib import Path
import subprocess

historical = import_module("artifacts.phase6b1.check_preservation")
BASELINE = "0ee4804b0d7d8b33d607f73ac6a705bdcfcb3a89"
CHANGED = {"src/axiom/factual.py", "src/axiom/factual_semantics.py", "tests/test_factual_phase6b1.py"}


def main():
    historical.main()
    historical.BASELINE = BASELINE
    for manifest in (
        "artifacts/phase6b1/final-runtime.sha256",
        "artifacts/phase6b1_holdout/freeze.sha256",
        "artifacts/phase6b1_holdout/frozen-inputs.sha256",
        "artifacts/phase6b1_holdout/raw-evidence.sha256",
    ):
        historical.check(manifest, CHANGED)
    changed = subprocess.check_output([
        "git", "diff", "--name-only", BASELINE, "--", "artifacts", "data",
    ], text=True).splitlines()
    phase = Path("artifacts/phase6b2")
    protected = [path for path in changed if not Path(path).is_relative_to(phase)]
    if protected:
        raise RuntimeError(f"Tracked historical evidence changed: {protected}")
    print("PASS tracked historical artifacts and data match pinned phase baseline")


if __name__ == "__main__":
    main()
