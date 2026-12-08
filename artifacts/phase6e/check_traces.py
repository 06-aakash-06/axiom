"""Audit temporal dependencies and public numeric bindings for recorded development runs."""
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def inspect(record):
    run = record["run"]
    rows = {tool["id"]: tool for tool in run["trace"]}
    sources = {source["id"]: source for source in run["sources"]}
    assert len(rows) == run["tool_calls"]
    assert run["model_calls"] == len(run["model_rounds"])
    for tool in rows.values():
        assert 0 <= tool["start_ns"] <= tool["end_ns"] <= run["latency_ns"]
        assert all(rows[ref]["end_ns"] <= tool["start_ns"] for ref in tool["dependencies"])
    findings = [finding for group in run["findings"].values() for finding in group]
    for finding in findings:
        tool = rows[finding["result_id"]]
        assert tool["success"] and tool["verification"] in {"calculation_replayed", "source_replayed"}
        ids = finding["observation_ids"]
        assert ids and all(ref in sources for ref in ids)
        result = tool["result"]
        if "value" in finding:
            assert finding["value"] == result["value"]
            assert finding["unit"] == result["unit"]
            assert finding["series"] == result["reference"]["series"]
            assert {result["reference"]["id"], result["baseline"]["id"]} <= set(ids)
        elif "observed_direction" in finding:
            assert finding["observed_direction"] == result["alignment"]
            for side in ("left", "right"):
                assert finding[side]["value"] == result[side]["value"]
                assert finding[side]["series"] == result[side]["reference"]["series"]
                assert {result[side]["reference"]["id"], result[side]["baseline"]["id"]} <= set(ids)
        elif "derived_rate_change" in finding:
            assert {row["id"] for row in result["operands"]} == set(ids)
            assert finding["derived_rate_change"] == result["total_pp"]
            assert finding["current_index_effect"] == result["numerator_effect_pp"]
            assert finding["prior_year_index_effect"] == result["denominator_effect_pp"]
            assert Fraction(finding["derived_rate_change"]) == (
                Fraction(finding["current_index_effect"]) + Fraction(finding["prior_year_index_effect"]))
        else:
            assert finding["operation"] == "observations"
            assert {row["id"] for row in result} == set(ids)
    assert {ref for assessment in run["hypotheses"] for ref in assessment["result_ids"]} <= {
        finding["result_id"] for finding in findings}
    return len(findings)


def main():
    for suffix in ("v1", "v2", "v3", "followup"):
        records = [json.loads(line) for line in (HERE / f"live-{suffix}.jsonl").read_text().splitlines()]
        findings = sum(inspect(record) for record in records)
        metrics = [r["metrics"] for r in records]
        print(suffix, json.dumps({
            "cases": len(records), "verified_bindings": findings,
            "native_headlines": sum(row["verified_native_headline"] for row in metrics),
            "targets": sum(row["exact_target"] for row in metrics),
            "model_calls": sum(row["model_calls"] for row in metrics),
            "tool_calls": sum(row["tool_calls"] for row in metrics),
            "cross_dataset_overlap_pairs": sum(row["cross_dataset_overlap_count"] for row in metrics),
            "post_calculation_tool_selection": sum(row["selected_tools_after_calculation"] for row in metrics),
            "terminations": Counter(row["termination"] for row in metrics),
        }))


if __name__ == "__main__":
    main()
