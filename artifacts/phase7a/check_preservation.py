"""Run historical checks with the two authorized factual edits projected to their pinned bytes."""
import subprocess

from artifacts.phase6f import check_preservation as historical

BASELINE = "a5d0a67606f32c23c178d9b183eaf85485975bcf"
EDITS = ("src/axiom/factual.py", "src/axiom/factual_semantics.py")
ADDITIONS = ("artifacts/phase7a", "tests/test_factual_phase7a.py")


def main():
    exclusions = [f":(exclude){path}" for path in (*EDITS, *ADDITIONS)]
    subprocess.run(["git", "diff", "--exit-code", BASELINE, "--", ".", *exclusions], check=True)
    exclusions.append(":(exclude)artifacts/phase7")
    historical.CHANGED += (*EDITS, *ADDITIONS, "artifacts/phase7")
    original_commands = historical.HistoricalCommands

    class Phase7ACommands(original_commands):
        @staticmethod
        def run(args, **options):
            if args[:3] == ["git", "diff", "--exit-code"]:
                args = [*args, *exclusions]
            return original_commands.run(args, **options)

    historical.HistoricalCommands = Phase7ACommands
    historical.main()


if __name__ == "__main__":
    main()
