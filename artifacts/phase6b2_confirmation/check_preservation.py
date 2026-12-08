"""Verify the pre-run baseline, frozen inputs, local data and inherited protections."""
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=Path(__file__).resolve().parents[2]
BASELINE="4ca899575600deac62ddfb7abb5451e841a4989b"


def check(name, cwd):
    subprocess.run(["shasum","-a","256","-c",str(HERE/name)],cwd=cwd,check=True)


def main():
    subprocess.run(["git","cat-file","-e",BASELINE],check=True)
    for name in ("application.sha256","documentation.sha256","snapshot.sha256",
                 "raw-evidence.sha256","ledger.sha256","dependencies.sha256"):
        check(name,ROOT)
    check("freeze.sha256",HERE)
    subprocess.run(["env","PYTHONPATH=.",".venv313/bin/python",
                    "artifacts/phase6b2/check_preservation.py"],cwd=ROOT,check=True)
    print("PASS confirmation inputs and inherited protected artifacts")


if __name__=="__main__":
    main()
