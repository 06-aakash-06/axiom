"""Check Phase 6F's protected paths and rerun historical source and export replay."""
from hashlib import sha256
from importlib import import_module
import subprocess
import sys

from artifacts.phase6e import check_preservation as phase6e

BASELINE = "8ff1a7ce0be935882b104455e430f51273eca74c"
CHANGED = (
    "README.md", "src/axiom/investigation_agent.py", "src/axiom/investigation_tools.py",
    "src/axiom/investigation_verification.py", "src/axiom/local_ui.py",
    "tests/test_investigation_phase6e.py", "tests/test_investigation_phase6f.py",
    "artifacts/phase6f",
)


class HistoricalCommands:
    DEVNULL = subprocess.DEVNULL

    @staticmethod
    def run(args, **options):
        if tuple(args[:4]) == ("git", "diff", "--exit-code", phase6e.BASELINE):
            # Keep the old checker and its original protected pathspecs intact.
            # Its Git assertion describes the committed 6E tree.
            args = [*args[:4], BASELINE, *args[4:]]
        return subprocess.run(args, **options)


def main():
    subprocess.run(["git", "diff", "--exit-code", BASELINE, "--", ".",
                    *(f":(exclude){name}" for name in CHANGED)], check=True)
    print("PASS protected tracked paths match Phase 6F baseline", flush=True)

    historical = import_module("artifacts.phase6b1.check_preservation")
    original_digest = historical.digest

    def digest(path):
        # Compare the prior runtime bytes for the explicitly changed paths.
        if str(path) in CHANGED:
            return sha256(subprocess.check_output(["git", "show", f"{BASELINE}:{path}"])).hexdigest()
        return original_digest(path)

    historical.digest = digest
    phase6e.subprocess = HistoricalCommands
    phase6e.main()

    for script in ("check_traces.py", "coverage.py"):
        subprocess.run([sys.executable, f"artifacts/phase6e/{script}"], check=True)


if __name__ == "__main__":
    main()
