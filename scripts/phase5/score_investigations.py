"""Score open-ended investigation outputs transparently against frozen objectives."""
from decimal import Decimal
import json
import re

from scripts.phase5.objectives import OUT, freeze


def report_numbers(report):
    text = report.get("summary", "") + "\n" + "\n".join(
        f.get("finding", "") for f in report.get("key_findings", [])
    )
    cleaned = re.sub(r"\b20\d{2}-\d{2}\b", " ", text)
    cleaned = re.sub(r"\b20(?:1\d|2[0-6])\b", " ", cleaned)
    cleaned = re.sub(r"\bC\d+\b", " ", cleaned)
    return [Decimal(x) for x in re.findall(r"-?\d+\.\d+", cleaned)]


def number_supported(num, verified_nums):
    return any(abs(num - v) <= Decimal("0.015") for v in verified_nums)


def scope_audit(obj_id, run):
    """Deterministically verify whether the tool calls actually targeted the objective's scope."""
    claims = list(run.get("claims_summary", {}).values())
    history = run.get("history", [])
    actions = [h.get("action") for h in history if isinstance(h, dict) and "action" in h]
    args_list = [h.get("args", {}) for h in history if isinstance(h, dict) and "args" in h]

    if obj_id == "OBJ01":
        # Needs 2026-08, 2026-09, 2026-10 coverage + sector/division + revision/availability
        periods = {c["period"] for c in claims} | {c.get("comparison_period") for c in claims if c.get("comparison_period")}
        has_aug = "2026-08" in periods
        has_sep_oct = {"2026-09", "2026-10"} <= periods
        has_sector_or_div = any(c["other_sector"] or c["category"] != "GENERAL" for c in claims)
        has_status = any(a in ("revision", "availability") for a in actions)
        target_hits = sum((has_aug, has_sep_oct, has_sector_or_div, has_status))
        scope_matched = has_aug and has_sep_oct
    elif obj_id == "OBJ02":
        # Needs Kerala and 2026-09
        has_kerala = any(c["geography"] == "Kerala" or c.get("other_geography") == "Kerala" for c in claims)
        has_sep = any(c["period"] == "2026-09" for c in claims)
        has_decomp = any(a == "partition_gap" and h.get("result", {}).get("ok") for a, h in zip(actions, history))
        target_hits = sum((has_kerala, has_sep, has_decomp))
        scope_matched = has_kerala and has_sep
    elif obj_id == "OBJ03":
        # Needs 2026-10 food_pair + contribution + sector/01.1 check
        has_fp = any(a == "food_pair" and h.get("result", {}).get("ok") for a, h in zip(actions, history))
        has_contrib = any(c["operation"].startswith("contribution") and c["category"] == "01" for c in claims)
        has_sector = any(c["other_sector"] or c["sector"] in ("Rural", "Urban") for c in claims)
        target_hits = sum((has_fp, has_contrib, has_sector))
        scope_matched = has_fp
    elif obj_id == "OBJ04":
        # Needs Back series reconciliation + Current comparison + edition/rule check
        has_back = any(c["series"] == "Back" for c in claims) or any(a.get("series") == "Back" for a in args_list)
        has_current = any(c["series"] == "Current" for c in claims)
        has_rule_or_rev = any(a in ("rule", "revision", "availability") for a in actions)
        target_hits = sum((has_back, has_current, has_rule_or_rev))
        scope_matched = has_back and has_current
    elif obj_id == "OBJ05":
        # Needs explicit Transport 07 query (not accidental inclusion inside default partition_gap) + mechanism traversal
        has_07 = any(a.get("category") == "07" for a in args_list) or any(
            h.get("action") in ("fact", "contribution", "contribution_change") and h.get("args", {}).get("category") == "07"
            for h in history
        )
        has_mech = any(a == "mechanism" and h.get("result", {}).get("ok") for a, h in zip(actions, history))
        target_hits = sum((has_07, has_mech))
        scope_matched = has_07 and has_mech
    elif obj_id == "OBJ06":
        # Needs Chandigarh probe (Rural fail + Urban/Combined recovery) + Oct availability
        has_chd_probe = any(a.get("geography") == "Chandigarh" or a.get("other_geography") == "Chandigarh" for a in args_list)
        has_chd_claim = any(c["geography"] == "Chandigarh" or c.get("other_geography") == "Chandigarh" for c in claims)
        has_avail = any(a == "availability" and h.get("result", {}).get("ok") for a, h in zip(actions, history))
        target_hits = sum((has_chd_probe, has_chd_claim, has_avail))
        scope_matched = has_chd_probe and has_chd_claim
    else:
        target_hits, scope_matched = 0, False

    return {"scope_matched": scope_matched, "target_scope_hits": target_hits}


def score_run(obj, run):
    verified_nums = [Decimal(x) for x in run["verified_numbers"]]
    emitted = report_numbers(run["report"])
    unsupported = [str(x) for x in emitted if not number_supported(x, verified_nums)]
    actions = [h["action"] for h in run.get("history", []) if isinstance(h, dict) and "action" in h]
    events = [h.get("event") for h in run.get("history", []) if isinstance(h, dict)]
    parse_ok = bool(run["report"].get("key_findings") or run["route"] == "phase4_single_shot")
    sa = scope_audit(obj["id"], run)

    return {
        "id": obj["id"],
        "route": run["route"],
        "scope_matched": sa["scope_matched"],
        "target_scope_hits": sa["target_scope_hits"],
        "report_parsed_ok": parse_ok,
        "verified_claims_count": run["verified_claims_count"],
        "tool_calls": run["tool_calls"],
        "redundant_calls": run["redundant_calls"],
        "tool_failures": run["tool_failures"],
        "recoveries": run["recoveries"],
        "model_calls": run["model_calls"],
        "input_tokens": run["input_tokens"],
        "output_tokens": run["output_tokens"],
        "elapsed_s": run["elapsed_s"],
        "emitted_decimal_count": len(emitted),
        "unsupported_decimals": unsupported,
        "unsupported_claim_rate": (len(unsupported) / len(emitted)) if emitted else 0.0,
        "actions_sequence": actions or events,
    }


def main():
    objectives = {o["id"]: o for o in freeze()}
    summary = {}
    for path in sorted(OUT.glob("investigation-*.json")):
        if path.name == "investigation-metrics.json":
            continue
        data = json.loads(path.read_text())
        scored = [score_run(objectives[r["id"]], r) for r in data["runs"]]
        summary[path.stem] = {
            "route": data["route"],
            "model": data.get("model"),
            "totals": {
                "objectives_scope_matched": f"{sum(x['scope_matched'] for x in scored)}/{len(scored)}",
                "reports_parsed_ok": f"{sum(x['report_parsed_ok'] for x in scored)}/{len(scored)}",
                "verified_claims": sum(x["verified_claims_count"] for x in scored),
                "tool_calls": sum(x["tool_calls"] for x in scored),
                "redundant_calls": sum(x["redundant_calls"] for x in scored),
                "tool_failures": sum(x["tool_failures"] for x in scored),
                "recoveries": sum(x["recoveries"] for x in scored),
                "model_calls": sum(x["model_calls"] for x in scored),
                "input_tokens": sum(x["input_tokens"] for x in scored),
                "output_tokens": sum(x["output_tokens"] for x in scored),
                "elapsed_s": round(sum(x["elapsed_s"] for x in scored), 2),
                "emitted_decimals": sum(x["emitted_decimal_count"] for x in scored),
                "unsupported_decimals": sum(len(x["unsupported_decimals"]) for x in scored),
            },
            "runs": scored,
        }
    (OUT / "investigation-metrics.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v["totals"] for k, v in summary.items()}, indent=2))


if __name__ == "__main__":
    main()
