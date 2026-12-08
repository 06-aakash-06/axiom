"""Check historical manifests and pin the actual Phase 6D worktree baseline."""
from contextlib import closing
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import subprocess

from artifacts.phase6c import check_preservation as phase6c

BASELINE = "b298f278191d3f373a705b7cd05d75760f113fbc"


def main():
    inherited = import_module("artifacts.phase6b2.check_preservation")
    old = inherited.historical
    # The authorized public-repository instructions are already in the pinned
    # Phase 6D baseline. Verify their historical bytes against the older manifest.
    for name in ("baseline-source-and-evidence.sha256", "baseline-data.sha256",
                 "baseline-environment.sha256"):
        old.check(old.HERE / name, old.CHANGED | {"AGENTS.md", "src/axiom/graph.py"})
    for name in ("artifacts/phase4/preserved.sha256", "artifacts/phase4/holdout.sha256",
                 "artifacts/phase6b_holdout/freeze.sha256", "artifacts/phase6b_holdout/source.sha256"):
        old.check(name, old.CHANGED | {"AGENTS.md", "src/axiom/graph.py"})
    old.BASELINE = inherited.BASELINE
    for name in ("artifacts/phase6b1/final-runtime.sha256", "artifacts/phase6b1_holdout/freeze.sha256",
                 "artifacts/phase6b1_holdout/frozen-inputs.sha256", "artifacts/phase6b1_holdout/raw-evidence.sha256"):
        old.check(name, inherited.CHANGED | {"AGENTS.md", "src/axiom/graph.py"})
    old.BASELINE = phase6c.BASELINE
    for name in ("application.sha256", "documentation.sha256", "snapshot.sha256",
                 "raw-evidence.sha256", "ledger.sha256", "dependencies.sha256", "scoring-history.sha256"):
        old.check(phase6c.PRIOR / name, phase6c.CHANGED_RUNTIME)
    for name in ("freeze.sha256", "manifest.sha256"):
        subprocess.run(["shasum", "-a", "256", "-c", name], cwd=phase6c.PRIOR, check=True)
    subprocess.run(["git", "diff", "--exit-code", BASELINE, "--", "AGENTS.md", "README.md", "artifacts",
                    "data", "research", "src/axiom/datasets.py", "src/axiom/factual.py", "src/axiom/local_ui.py",
                    "src/axiom/cli.py", "src/axiom/registry.py", "src/axiom/verifier.py",
                    ":(exclude)artifacts/phase6d"], check=True)
    print("PASS protected worktree paths match b298f27 including the Phase 6B.2 formatting and policy commit")
    captures = json.loads((phase6c.PHASE6A / "manifest.json").read_text())["captures"]
    checked = 0
    for item in captures:
        for file_key, digest_key in (("metadata_path", "metadata_sha256"),
                                     ("sample_path", "sample_sha256_current")):
            name = item[file_key]
            if name is not None:
                if old.digest(phase6c.PHASE6A / name) != item[digest_key]:
                    raise ValueError(f"Phase 6A capture mismatch: {name}")
                checked += 1
    print(f"PASS {checked} Phase 6A capture and sidecar hashes")
    old.check("artifacts/phase6c/source-captures.sha256")
    with closing(sqlite3.connect("file:data/processed/cpi.sqlite?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("CPI snapshot integrity check failed.")
    print("PASS SQLite quick_check (read-only)")


if __name__ == "__main__":
    main()
