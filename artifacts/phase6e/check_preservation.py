"""Verify prior evaluation, evidence, ledgers and frozen sources without restoring old code."""
from contextlib import closing
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

from artifacts.phase6c import check_preservation as phase6c

BASELINE = "3fa8feef2bfe8ae086225b20501f13bc22143425"
CATALOGUE_CHANGES = {
    "src/axiom/datasets.py", "src/axiom/graph.py", "src/axiom/semantic_ontology.py",
}


def main():
    inherited = import_module("artifacts.phase6b2.check_preservation")
    checker = inherited.historical
    # Existing runtime exceptions are replayed against the historical Git bytes
    # using the same manifest reader as Phase 6D.
    historical_changes = CATALOGUE_CHANGES | {"AGENTS.md"}
    for name in ("baseline-source-and-evidence.sha256", "baseline-data.sha256",
                 "baseline-environment.sha256"):
        checker.check(checker.HERE / name, checker.CHANGED | historical_changes)
    for name in ("artifacts/phase4/preserved.sha256", "artifacts/phase4/holdout.sha256",
                 "artifacts/phase6b_holdout/freeze.sha256", "artifacts/phase6b_holdout/source.sha256"):
        checker.check(name, checker.CHANGED | historical_changes)
    checker.BASELINE = inherited.BASELINE
    for name in ("artifacts/phase6b1/final-runtime.sha256", "artifacts/phase6b1_holdout/freeze.sha256",
                 "artifacts/phase6b1_holdout/frozen-inputs.sha256", "artifacts/phase6b1_holdout/raw-evidence.sha256"):
        checker.check(name, inherited.CHANGED | historical_changes)
    checker.BASELINE = phase6c.BASELINE
    for name in ("application.sha256", "documentation.sha256", "snapshot.sha256",
                 "raw-evidence.sha256", "ledger.sha256", "dependencies.sha256", "scoring-history.sha256"):
        checker.check(phase6c.PRIOR / name, phase6c.CHANGED_RUNTIME | CATALOGUE_CHANGES)
    for name in ("freeze.sha256", "manifest.sha256"):
        subprocess.run(["shasum", "-a", "256", "-c", name], cwd=phase6c.PRIOR, check=True)

    subprocess.run(["git", "diff", "--exit-code", BASELINE, "--", "AGENTS.md", "README.md", "artifacts",
                    "data", "research", "src", ":(exclude)artifacts/phase6e",
                    *[f":(exclude){name}" for name in CATALOGUE_CHANGES],
                    ":(exclude)src/axiom/investigation_*.py"], check=True)
    print("PASS protected files match the Phase 6E Git baseline")

    captures = json.loads((phase6c.PHASE6A / "manifest.json").read_text())["captures"]
    count = 0
    for item in captures:
        for file_key, digest_key in (("metadata_path", "metadata_sha256"),
                                     ("sample_path", "sample_sha256_current")):
            name = item[file_key]
            if name is not None:
                if checker.digest(phase6c.PHASE6A / name) != item[digest_key]:
                    raise ValueError(f"Phase 6A capture mismatch: {name}")
                count += 1
    print(f"PASS {count} Phase 6A captures and sidecar hashes")
    checker.check("artifacts/phase6c/source-captures.sha256")
    with closing(sqlite3.connect("file:data/processed/cpi.sqlite?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("CPI snapshot integrity check failed.")
    print("PASS SQLite quick_check (read-only)")

    # The review material is kept in the task workspace, even during replay.
    with TemporaryDirectory(dir="artifacts/phase6e", prefix="phase6d-replay-") as replay:
        import sys
        subprocess.run([sys.executable, "artifacts/phase6d/demonstrate.py", replay], check=True,
                       stdout=subprocess.DEVNULL)
        files = list(Path(replay).glob("*.json"))
        changed = [path.name for path in files if path.read_bytes() !=
                   (Path("artifacts/phase6d") / path.name).read_bytes()]
        if len(files) != 6 or changed:
            raise ValueError(f"Phase 6D export replay mismatch: {changed}; {len(files)} output files.")
    print("PASS six Phase 6D exports reproduced byte for byte")


if __name__ == "__main__":
    main()
