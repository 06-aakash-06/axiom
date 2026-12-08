"""Check public claim binding and exact arithmetic in saved Phase 6F outputs."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from artifacts.phase6e.check_traces import inspect
from src.axiom.data import shift

HERE = Path(__file__).resolve().parent


def movement(claim, rows, baseline, reference):
    a, b, *lags = rows
    assert [a["period"], b["period"]] == [baseline, reference]
    assert all(row["series"] == claim["series"] for row in rows)
    if claim["operation"] == "observations":
        assert claim["unit"] == claim["series"]["unit"] and not lags
        return
    x, y = (Fraction(row["value"]) for row in (a, b))
    if claim["operation"] == "annual_rate_change":
        if claim["rate_kind"] == "published":
            assert not lags and claim["series"]["unit"] == "percent_yoy"
        else:
            assert claim["rate_kind"] == "derived_from_native_levels"
            assert [row["period"] for row in lags] == [shift(reference, -12), shift(baseline, -12)]
            y, x = (100 * (value / Fraction(row["value"]) - 1) for value, row in zip((y, x), lags, strict=True))
        assert (Fraction(claim["baseline_annual_rate"]), Fraction(claim["reference_annual_rate"])) == (x, y)
        unit, value = "percentage_point", y - x
    elif claim["operation"] == "difference":
        assert not lags and claim["series"]["unit"] == "percent_yoy"
        unit, value = "percentage_point", y - x
    else:
        assert claim["operation"] == "percent_change" and not lags
        unit, value = "percent", 100 * (y / x - 1)
    assert (claim["unit"], Fraction(claim["value"])) == (unit, value)


def audit(record, case):
    count = inspect(record)
    run = record["run"]
    sources = {row["id"]: row for row in run["sources"]}
    scope = case["request"]["target"]
    baseline, reference = case["request"]["baseline"], scope["period"]
    assert record["metrics"]["exact_target"]
    trace = {tool["id"]: tool for tool in run["trace"]}
    for kind, claims in run["findings"].items():
        for claim in claims:
            assert claim["verification"] == "scope_and_operands_replayed"
            rows = [sources[ref] for ref in claim["observation_ids"]]
            tool = trace[claim["result_id"]]
            assert tool["id"].endswith(run["run_id"]) and all(row["observed"] == row["expected"] for row in rows)
            if kind == "relationships":
                left_size = 4 if claim["left"].get("rate_kind") == "derived_from_native_levels" else 2
                movement(claim["left"], rows[:left_size], baseline, reference)
                movement(claim["right"], rows[left_size:], baseline, reference)
                x, y = (Fraction(claim[side]["value"]) for side in ("left", "right"))
                direction = ("both_flat" if not x and not y else "one_flat" if not x or not y else
                             "directional_divergence" if (x > 0) != (y > 0) else "directional_alignment")
                assert claim["observed_direction"] == direction
                continue
            candidate = run["discovery"]["candidates"][int(tool["action"].split(" c")[1])]
            assert candidate["permitted_use"] in {"direct_native_calculation", "contextual_same_series_calculation"}
            if candidate["permitted_use"] == "contextual_same_series_calculation":
                assert case["request"]["purpose"] == "qualified_context"
            if kind in {"headline", "mathematical"}:
                assert all(all(row["series"][k] == v for k, v in scope.items()
                               if k != "period" and (kind != "mathematical" or k != "unit")) for row in rows)
            if kind == "mathematical":
                assert claim["unit"] == "percentage_point" and all(r["series"]["unit"] == "index_point" for r in rows)
                assert [r["period"] for r in rows] == [baseline, shift(baseline, -12), reference, shift(reference, -12)]
                x, y, u, v = (Fraction(row["value"]) for row in rows)
                expected = (100 * (x/y - 1), 100 * (u/v - 1), 100 * (u-x)/y,
                            100 * u * (1/v - 1/y), 100 * (u/v - x/y))
                keys = ("baseline_derived_rate", "reference_derived_rate", "current_index_effect",
                        "prior_year_index_effect", "derived_rate_change")
                assert tuple(Fraction(claim[k]) for k in keys) == expected
            else:
                movement(claim, rows, baseline, reference)
    assert all(not run["completeness"]["objective_addressed"] or row["status"] == "satisfied"
               for row in run["completeness"]["obligations"].values())
    return count


def main():
    for trace, manifest in (("live.jsonl", "manifest.json"), ("live-continuation.jsonl", "manifest.json"),
                            ("live-demonstration.jsonl", "demonstration-manifest.json")):
        raw = (HERE / manifest).read_bytes()
        cases = {item["id"]: item for item in json.loads(raw)["cases"]}
        for line in (HERE / trace).read_text().splitlines():
            record = json.loads(line)
            assert record["manifest"] == sha256(raw).hexdigest()
            count = audit(record, cases[record["case"]])
            print(f'{record["case"]}: PASS {count} report bindings and arithmetic')


if __name__ == "__main__":
    main()
