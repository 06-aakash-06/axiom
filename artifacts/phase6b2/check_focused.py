"""Check focused direction values against SQLite and verify edition provenance."""
import argparse
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3

DIRECTION = (
    ("D1", "Haryana", "Urban", "01.1.7.4.1.03", "2026-05", "2026-04"),
    ("D2", "Haryana", "Urban", "01.1.7.4.1.03", "2026-04", "2026-05"),
    ("D3", "Punjab", "Rural", "01.1.1.1.1.01", "2026-06", "2026-05"),
    ("D4", "Punjab", "Rural", "01.1.1.1.1.01", "2026-05", "2026-06"),
)
EDITIONS = (("E1", "final", "2026-11-12"), ("E2", "provisional", "2026-10-12"))


def results(directory):
    for line in (directory / "traces.jsonl").read_text().splitlines():
        row = json.loads(line)
        result = row["result"]
        assert result["status"] == "answered" and result["claims"]
        assert all(claim["verification"]["verified"] for claim in result["claims"])
        yield row["id"], result["answer"], [o for c in result["claims"] for o in c["operands"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direction", type=Path)
    parser.add_argument("editions", type=Path)
    args = parser.parse_args()
    with closing(sqlite3.connect("file:data/processed/cpi.sqlite?mode=ro", uri=True)) as db:
        for case, (key, geo, sector, category, ref, base) in zip(
            results(args.direction), DIRECTION, strict=True
        ):
            case_id, answer, operands = case
            scope = answer["scope"]
            assert (case_id, scope["geography"], scope["sector"], scope["category"], scope["period"],
                    answer["comparison_period"], answer["unit"]) == (key, geo, sector, category, ref, base, "index_point")
            values = [
                db.execute(
                    """SELECT observation_id, index_centi FROM cpi
                       WHERE series='Current' AND base_year=2024 AND period=? AND
                             geography=? AND sector=? AND code=?""",
                    (period, geo, sector, category),
                ).fetchall()
                for period in (ref, base)
            ]
            ((ref_id, ref_centi),), ((base_id, base_centi),) = values
            assert [o["id"] for o in operands] == [ref_id, base_id]
            expected = Decimal(ref_centi - base_centi) / 100
            assert Decimal(answer["value"]) == expected
            print(f"PASS {key}: {ref} minus {base} = {expected} index points")

    for (case_id, answer, operands), (key, edition, vintage) in zip(
        results(args.editions), EDITIONS, strict=True
    ):
        operand, = operands
        scope = answer["scope"]
        assert (case_id, scope["edition"], scope["period"], Decimal(answer["value"]),
                operand["vintage_kind"], operand["vintage"], operand["status"]) == (
                    key, edition, "2026-09", Decimal("5.54"), "as_issued", vintage, edition)
        print(f"PASS {key}: {edition} = 5.54%, publication {vintage}, archived observation {operand['id']}")


if __name__ == "__main__":
    main()
