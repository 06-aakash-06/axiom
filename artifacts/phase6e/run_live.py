"""Execute the frozen local Qwen development manifest once, saving each outcome."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from src.axiom.investigation_agent import encode, investigate
from src.axiom.investigation_contracts import Budget, parse_request
from src.axiom.datasets import Observation
from src.axiom.semantic_ontology import Edge
from src.discovery.model import Ollama

HERE = Path(__file__).resolve().parent


def public(value):
    """Publish source links, digests and compact observation IDs without source bodies."""
    if isinstance(value, Observation):
        value = encode(value)
    elif isinstance(value, Edge):
        value = {**vars(value), "id": value.id, "semantics": value.semantics}
    elif not isinstance(value, (dict, list, tuple, str, int, float, bool, type(None))):
        value = encode(value)
    if isinstance(value, dict):
        return {str(k): public(v) for k, v in value.items() if k not in {"locators", "path_on_disk"}
                and not (k == "path" and isinstance(v, str))}
    if isinstance(value, (tuple, list)):
        return [public(entry) for entry in value]
    if isinstance(value, str):
        if re.match(r"^(?:cpi|kerala_des|wpi|ppac)\|", value):
            return "observation:sha256:" + sha256(value.encode()).hexdigest()
        return value.replace(str(HERE.parent.parent) + "/", "")
    return value


def metrics(result, case):
    native = result["validated_target"]
    expected_target = case["request"]["target"]
    discovery = result["discovery"]
    trace = result["trace"]
    findings = result["findings"]
    sources = result["sources"]
    memberships = {f'{item["series"].dataset}:{item["series"].code}' for item in sources}
    attempts = [call for call in trace if call.action.startswith("retrieve ")]
    overlaps = []
    for i, a in enumerate(attempts):
        for b in attempts[i + 1:]:
            overlap = min(a.end_ns, b.end_ns) - max(a.start_ns, b.start_ns)
            if a.success and b.success and overlap > 0 and a.action.split(":")[1] != b.action.split(":")[1]:
                overlaps.append({"calls": [a.id, b.id], "overlap_ns": overlap})
    criteria = {}
    for item in case["expected"]:
        if item == "decomposition":
            hit = bool(findings["mathematical"])
        elif item == "directional_divergence":
            hit = any(x["observed_direction"] == item for x in findings["relationships"])
        elif item.startswith("reject:"):
            dataset = item.split(":")[1]
            hit = discovery is not None and any(
                c.series.startswith(f"series:{dataset}:") and c.permitted_use == "rejected"
                and any(f.dimension == "geography" and f.status == "incompatible"
                        for f in c.qualification.findings) for c in discovery.candidates)
        elif item == "no_complement":
            hit = "complementary" in result["gaps"]
        else:
            hit = item in memberships
        criteria[item] = hit
    rejected = discovery is not None and [c.id for c in discovery.candidates if c.permitted_use == "rejected"]
    selected_rounds = [r for r in result["model_rounds"] if r.get("proposal", {}).get("calls")]
    post_evidence = any(any(c.success and c.verification == "calculation_replayed"
                            for c in trace[:r["tool_start"]]) for r in selected_rounds)
    return {
        "exact_target": all(getattr(native, field) == value for field, value in expected_target.items()
                            if field != "period") and result["request"].target.period == expected_target["period"],
        "verified_native_headline": bool(findings["headline"]),
        "verified_published_findings": sum(map(len, findings.values())),
        "criteria": criteria,
        "discovery_permissions": Counter(c.permitted_use for c in discovery.candidates) if discovery else {},
        "rejected_candidates": len(rejected or ()), "sequential_model_tool_rounds": len(selected_rounds),
        "selected_tools_after_calculation": post_evidence,
        "failed_tool_calls": {c.id: c.error for c in trace if not c.success},
        "rejected_model_rounds": [r["round"] for r in result["model_rounds"] if "error" in r],
        "cross_dataset_overlap_count": len(overlaps),
        "max_cross_dataset_overlap": max(overlaps, key=lambda x: x["overlap_ns"], default=None),
        "model_calls": result["model_calls"], "tool_calls": result["tool_calls"],
        "latency_s": round(result["latency_ns"] / 1e9, 3), "termination": result["termination"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New JSONL file, never overwritten.")
    parser.add_argument("--manifest", default="development-v3.json", choices=("development.json", "development-v2.json", "development-v3.json", "development-followup.json"))
    args = parser.parse_args()
    manifest_bytes = (HERE / args.manifest).read_bytes()
    digest = sha256(manifest_bytes).hexdigest()
    if digest != (HERE / args.manifest).with_suffix(".sha256").read_text().split()[0]:
        raise ValueError("Development manifest SHA-256 mismatch.")
    manifest = json.loads(manifest_bytes)
    budget = Budget(**manifest["budget"])
    with args.output.open("x") as out:
        for case in manifest["cases"]:
            result = investigate(parse_request(case["request"]), provider=Ollama(manifest["model"]), budget=budget)
            measured = metrics(result, case)
            record = {"case": case["id"], "classification": case["classification"], "manifest": digest,
                      "model": manifest["model"], "metrics": measured, "run": result}
            out.write(json.dumps(public(record), ensure_ascii=False, separators=(",", ":")) + "\n")
            out.flush()
            print(case["id"], json.dumps(measured), flush=True)


if __name__ == "__main__":
    main()
