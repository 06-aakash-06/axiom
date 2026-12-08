"""Check frozen sources and historical evidence without restoring old code."""
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import subprocess

PRIOR = Path("artifacts/phase6b2_confirmation")
PHASE6A = Path("research/phase6a")
BASELINE = "c3bf92efd68239d6f3974c19931c9e583ac2e373"
CHANGED_RUNTIME = {"src/axiom/factual.py", "src/axiom/factual_semantics.py"}
PREEXISTING = PRIOR / "handover.md"


def main():
    inherited = import_module("artifacts.phase6b2.check_preservation")
    checker = inherited.historical
    checker.main()
    checker.BASELINE = inherited.BASELINE
    for manifest in ("artifacts/phase6b1/final-runtime.sha256",
                     "artifacts/phase6b1_holdout/freeze.sha256",
                     "artifacts/phase6b1_holdout/frozen-inputs.sha256",
                     "artifacts/phase6b1_holdout/raw-evidence.sha256"):
        checker.check(manifest, inherited.CHANGED)
    checker.BASELINE = BASELINE
    for manifest in ("application.sha256", "documentation.sha256", "snapshot.sha256",
                     "raw-evidence.sha256", "ledger.sha256", "dependencies.sha256",
                     "scoring-history.sha256"):
        checker.check(PRIOR / manifest, CHANGED_RUNTIME)
    for manifest in ("freeze.sha256", "manifest.sha256"):
        subprocess.run(["shasum", "-a", "256", "-c", manifest], cwd=PRIOR, check=True)
    protected_diff = subprocess.check_output(
        ["git", "diff", "--name-only", BASELINE, "--", "artifacts", "data", "research"],
        text=True).splitlines()
    for name in protected_diff:
        path = Path(name)
        if path == PREEXISTING:
            print(f"WORKTREE EXCEPTION: preserved pre-existing, unstaged {path} edit")
        elif not path.is_relative_to("artifacts/phase6c"):
            raise ValueError(f"Protected historical path changed: {path}")
    captures = json.loads((PHASE6A / "manifest.json").read_text())["captures"]
    samples = 0
    for item in captures:
        for file_key, digest_key in (("metadata_path", "metadata_sha256"),
                                     ("sample_path", "sample_sha256_current")):
            path = item[file_key]
            if path is not None:
                if sha256((PHASE6A / path).read_bytes()).hexdigest() != item[digest_key]:
                    raise ValueError(f"Phase 6A capture mismatch: {path}")
                samples += file_key == "sample_path"
    print(f"PASS {len(captures)} Phase 6A metadata sidecars and {samples} archived sample hashes")
    checker.check("artifacts/phase6c/source-captures.sha256")
    print("PASS Phase 6C source and historical preservation")


if __name__ == "__main__":
    main()
