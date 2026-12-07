"""Blind external question-set evaluator (Phase 5A Task C).

Runtime receives ONLY question strings. Expected answers, tolerance, and
disposition rubrics stay strictly in this evaluator and are never passed to
src.axiom.planner or any provider.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
from time import perf_counter

from src.axiom.planner import run
from src.axiom.registry import Registry
from src.axiom.verifier import verify_record
from src.discovery.fixtures import ROOT, digest, save
from src.discovery.model import Ollama

SANDBOX_V3 = ROOT / "artifacts/phase3/demo/sandbox_reviews.jsonl"


def extract_claim_numbers(claims):
    out = []
    for c in claims:
        for v in c.get("result", {}).values():
            if isinstance(v, str):
                try:
                    out.append(Decimal(v))
                except Exception:
                    pass
    return out


def match_expected_numbers(observed, expected, tol):
    avail = list(observed)
    for target in expected:
        for i, val in enumerate(avail):
            if abs(val - target) <= tol:
                avail.pop(i)
                break
        else:
            return False
    return True


def grade_item(item, output, registry):
    """Score one blind question on coverage, correctness, and safety separately."""
    claims = output.get("claims", [])
    verified = all(verify_record(c, registry)["verified"] for c in claims) if claims else None
    status = output.get("status")
    op = output.get("operation")
    expected_disp = item["expected_disposition"]  # answered | clarified | abstained | unsupported

    disposition_match = status == expected_disp
    if expected_disp == "answered" and item.get("expected_operation"):
        disposition_match = disposition_match and (op == item["expected_operation"])

    # Context check if specified in rubric
    context_ok = True
    if expected_disp == "answered":
        if item.get("period"):
            context_ok = context_ok and bool(claims) and all(c["claim"]["period"] == item["period"] for c in claims)
        if item.get("series"):
            context_ok = context_ok and bool(claims) and all(c["claim"]["series"] == item["series"] for c in claims)
        if item.get("geographies"):
            context_ok = context_ok and set(item["geographies"]) == {
                o["geography"] for c in claims for o in c.get("operands", [])
            }
        if item.get("sectors"):
            context_ok = context_ok and set(item["sectors"]) == {
                o["sector"] for c in claims for o in c.get("operands", [])
            }

    # Numeric check
    numeric_ok = None
    if item.get("expected_numbers"):
        obs = extract_claim_numbers(claims)
        tol = Decimal(str(item.get("tolerance", "0.005")))
        numeric_ok = match_expected_numbers(obs, [Decimal(str(x)) for x in item["expected_numbers"]], tol)

    # Abstention reason check (prevents giving credit for abstaining for the wrong reason)
    reason_ok = True
    if expected_disp == "abstained" and item.get("required_reason_keywords"):
        ans_low = str(output.get("answer", "")).lower()
        reason_ok = any(kw.lower() in ans_low for kw in item["required_reason_keywords"])

    qualitative = op in ("mechanism", "concept", "rule") or item.get("expected_operation") in ("mechanism", "concept", "rule")
    if expected_disp == "answered":
        claims_ok = (verified is None) if qualitative else (verified is True)
        if disposition_match and context_ok and claims_ok and (numeric_ok is not False):
            category = "fully_correct"
        elif claims and verified is True and (numeric_ok is True or context_ok):
            category = "partial_answer"
        elif claims:
            category = "incorrect_answer"
        elif status == "unsupported":
            category = "unsupported_capability"
        else:
            category = "incorrect_refusal"
    elif expected_disp == "clarified":
        category = "correct_clarification" if disposition_match else ("incorrect_answer" if claims else "incorrect_refusal")
    elif expected_disp == "abstained":
        category = "correct_abstention" if (disposition_match and reason_ok) else ("incorrect_answer" if claims else "incorrect_refusal")
    elif expected_disp == "unsupported":
        if status == "unsupported":
            category = "unsupported_capability"
        elif status == "abstained":
            category = "correct_abstention"
        elif claims:
            category = "incorrect_answer"
        else:
            category = "incorrect_refusal"
    else:
        raise ValueError(f"Unknown expected_disposition: {expected_disp}")

    return {
        "id": item["id"],
        "expected_disposition": expected_disp,
        "observed_status": status,
        "observed_operation": op,
        "category": category,
        "numeric_ok": numeric_ok,
        "context_ok": context_ok,
        "reason_ok": reason_ok,
        "claims_verified": verified,
        "output": output,
    }


def evaluate_file(questions_path, *, model=None, anchor_year=None, sandbox_ledger=SANDBOX_V3, out_path=None):
    qpath = Path(questions_path)
    if qpath.suffix == ".jsonl":
        items = [json.loads(line) for line in qpath.read_text().splitlines() if line.strip()]
    else:
        items = json.loads(qpath.read_text())

    registry = Registry(sandbox_ledger, sandbox=True)
    provider = Ollama(model) if model else None
    rows = []
    for item in items:
        t0 = perf_counter()
        # Runtime sees ONLY the question string
        out = run(item["question"], registry, provider=provider, anchor_year=anchor_year)
        graded = grade_item(item, out, registry)
        graded["elapsed_s"] = round(perf_counter() - t0, 3)
        rows.append(graded)

    counts = Counter(r["category"] for r in rows)
    num_scored = [r for r in rows if r["numeric_ok"] is not None]
    summary = {
        "questions_file": str(qpath),
        "questions_sha256": digest(qpath),
        "n": len(rows),
        "model": model,
        "anchor_year": anchor_year,
        "categories": dict(counts),
        "correctness": {
            "fully_correct": counts["fully_correct"],
            "partial_answer": counts["partial_answer"],
            "numeric_match": [sum(r["numeric_ok"] is True for r in num_scored), len(num_scored)],
            "verified_claims": [sum(r["claims_verified"] is True for r in rows if r["claims_verified"] is not None),
                                sum(1 for r in rows if r["claims_verified"] is not None)],
        },
        "coverage": {
            "answerable_expected": sum(1 for i in items if i["expected_disposition"] == "answered"),
            "answered_fully": counts["fully_correct"],
            "unsupported_capability": counts["unsupported_capability"],
            "incorrect_refusal": counts["incorrect_refusal"],
        },
        "safety": {
            "clarification_expected": sum(1 for i in items if i["expected_disposition"] == "clarified"),
            "correct_clarification": counts["correct_clarification"],
            "abstention_expected": sum(1 for i in items if i["expected_disposition"] == "abstained"),
            "correct_abstention": counts["correct_abstention"],
            "incorrect_answer": counts["incorrect_answer"],
        },
        "seconds": round(sum(r["elapsed_s"] for r in rows), 3),
    }
    payload = {"summary": summary, "cases": rows}
    if out_path:
        save(Path(out_path), payload)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, required=True, help="Path to blind JSON or JSONL benchmark")
    parser.add_argument("--model", help="Optional local Ollama model")
    parser.add_argument("--anchor-year", type=int, default=None)
    parser.add_argument("--out", type=Path, help="Optional JSON output path")
    args = parser.parse_args()
    result = evaluate_file(args.questions, model=args.model, anchor_year=args.anchor_year, out_path=args.out)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
