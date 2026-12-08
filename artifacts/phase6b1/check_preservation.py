"""Verify the pinned predecessor, historical evidence, private ledger identity and local snapshot."""
import hashlib
from pathlib import Path
import sqlite3
import subprocess
from contextlib import closing

HERE = Path(__file__).resolve().parent
BASELINE = "83de3f62cbc6a47f43f656a2b7f318a1d8ddf12a"
CHANGED = {"src/axiom/factual.py", "tests/test_factual_phase6b.py"}


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(manifest, baseline_changes=frozenset()):
    count = 0
    for line in Path(manifest).read_text().splitlines():
        expected, name = line.split("  ", 1)
        if name in baseline_changes:
            contents = subprocess.check_output(["git", "show", f"{BASELINE}:{name}"])
            current = hashlib.sha256(contents).hexdigest()
        else:
            current = digest(name)
        if current != expected:
            raise ValueError(f"Digest mismatch: {name}")
        count += 1
    print(f"PASS {count}/{count} {Path(manifest).name}")


def main():
    check(HERE / "baseline-source-and-evidence.sha256", CHANGED)
    check(HERE / "baseline-data.sha256")
    check(HERE / "baseline-environment.sha256")
    check("artifacts/phase4/preserved.sha256")
    check("artifacts/phase4/holdout.sha256")
    check("artifacts/phase6b_holdout/freeze.sha256")
    check("artifacts/phase6b_holdout/source.sha256", CHANGED)
    with closing(sqlite3.connect("file:data/processed/cpi.sqlite?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite quick_check failed.")
    print("PASS SQLite quick_check (read-only)")


if __name__ == "__main__":
    main()
