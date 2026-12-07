"""Freeze or verify Axiom's pre-search experimental datasets."""
from src.discovery.fixtures import freeze, verify

if __name__ == "__main__":
    freeze()
    manifest = verify()
    for name, file in manifest["files"].items():
        print(name, file["count"], file["sha256"])
