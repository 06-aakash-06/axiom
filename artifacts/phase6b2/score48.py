"""Run the unchanged frozen 48-turn scorer with disposable inputs."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
FROZEN = HERE.parent / "phase6b1_holdout"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    capture = args.directory.resolve()
    with TemporaryDirectory(dir=capture) as directory:
        work = Path(directory)
        legacy = work / "artifacts" / FROZEN.name
        legacy.mkdir(parents=True)
        (legacy / "manifest.json").symlink_to(FROZEN / "manifest.json")
        (legacy / "traces.jsonl").symlink_to(capture / "traces.jsonl")
        (work / "data").symlink_to(HERE.parents[1] / "data", target_is_directory=True)
        subprocess.run([sys.executable, FROZEN / "score.py"], cwd=work, check=True)
        with (capture / "scores.json").open("x") as output:
            output.write((legacy / "scores.json").read_text())


if __name__ == "__main__":
    main()
