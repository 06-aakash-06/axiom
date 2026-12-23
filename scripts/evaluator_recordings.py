"""Project frozen execution receipts into browser-safe, read-only recordings."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

RUN = "ab67a3f2e8ff50598dcd71a5c9174e16cce280c2"
QUESTIONS = tuple(f"Q{number}" for number in range(1, 13))
DESTINATION = Path(__file__).resolve().parents[1] / "src/axiom/evaluator_recordings"
FORBIDDEN = re.compile(
    r'(?:/(?:Users|home|tmp|private|captures|var/lib)/|file://|'
    r'\b(?:sk-[\w-]{16,}|gsk_[\w-]{16,}|tvly-[\w-]{16,})|'
    r'"(?:body|excerpt|raw_path|expected_answers|reference_answers|api_key|demo_token)"\s*:)', re.I
)
CALL_FIELDS = (
    "event", "call", "provider", "model_identity", "input_tokens", "output_tokens",
    "reasoning_tokens", "elapsed_s", "response_mode", "response_sha256", "finish_reason",
)
SOURCE_FIELDS = ("id", "kind", "source_uri", "sha256", "retrieved_at", "capture", "verification")
CITATION_FIELDS = (
    "id", "canonical_url", "publisher", "title", "published_at", "retrieved_at",
    "content_sha256", "scope", "claim_class", "limitations",
)
LOCATOR_FIELDS = (
    "source_row", "base_year", "period", "geography", "sector", "code", "index_centi",
    "yoy_centi", "imputation", "worksheet", "worksheet_rows", "weight_text", "basis",
    "quarter", "method", "leaf_count", "weight_basis",
)


def fields(item, names):
    return {key: item[key] for key in names if key in item}


def public_url(value):
    if not value:
        return None
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Unexpected source URI in recording")
    # Document and API identifiers are sufficient. Never publish query strings.
    return url._replace(query="", fragment="").geturl()


def stages(job, name):
    return [event["detail"] for event in job["events"] if event["stage"] == name]


def sql_groups(job, name):
    groups = {}
    for detail in stages(job, name):
        for query in detail["queries"]:
            key = query["template"], query.get("sql")
            group = groups.setdefault(key, {
                "template": key[0], "sql": key[1], "count": 0, "parameters": [],
            })
            group["count"] += 1
            if "parameters" in query and len(group["parameters"]) < 3:
                group["parameters"].append(query["parameters"])
    return list(groups.values())


def native_nodes(plan, rows, categories):
    codes = {category["code"] for category in plan["scope"]["categories"]}
    for row in rows:
        code = row.get("code") or row.get("root_code")
        if code:
            codes.add(code)
    nodes = {}
    for code in sorted(codes):
        while code is not None and code not in nodes:
            label, level, parent = categories[code]
            nodes[code] = {"code": code, "label": label, "level": level, "parent": parent}
            code = parent
    return list(nodes.values())


def evidence_receipts(question_id, receipts):
    counts = Counter(receipt["kind"] for receipt in receipts)
    selected = []
    per_kind = Counter()
    for receipt in receipts:
        kind = receipt["kind"]
        # The largest run has hundreds of operands. Keep paired samples for one identity.
        if question_id == "Q3" and kind in {"observation", "weight"}:
            if receipt["locator"]["code"] != "02.1.1.0.1.01":
                continue
        elif question_id not in {"Q11", "Q12"} and per_kind[kind] >= 12:
            continue
        per_kind[kind] += 1
        item = fields(receipt, SOURCE_FIELDS)
        if "source_uri" in item:
            item["source_uri"] = public_url(item["source_uri"])
        item["locator"] = fields(receipt["locator"], LOCATOR_FIELDS)
        item["formula"] = receipt.get("formula")
        item["input_count"] = len(receipt.get("input_receipt_ids", []))
        selected.append(item)
    return dict(counts), selected


def project(raw, categories):
    proposal = raw["proposal_job"]
    execution = raw["execution_job"]
    result = execution["result"]
    planner = stages(proposal, "Planner proposal")[0]
    trace = planner["trace"]
    plan = result["plan_v1"]
    counts, receipts = evidence_receipts(raw["id"], result["receipts"])
    citations = []
    for citation in result["citations"]:
        item = fields(citation, CITATION_FIELDS)
        item["canonical_url"] = public_url(item["canonical_url"])
        citations.append(item)
    return {
        "id": raw["id"], "question": raw["question"], "status": result["status"],
        "answer": result["answer"], "rows": result["rows"], "coverage": result["coverage"],
        "warnings": result["warnings"], "unresolved": result["unresolved"],
        "plan": plan,
        "model": {
            "calls": [fields(event, CALL_FIELDS) for event in trace if event["event"] == "model_call"],
            "repair_attempted": planner["repair_attempted"],
            "validated": [fields(event, ("operation", "measure", "candidate_counts")) for event in trace
                          if event["event"] == "proposal_validated"],
            "raw_proposal": "unavailable",
        },
        "grounding": {
            "binding_trace": [event for detail in stages(proposal, "Deterministic binding")
                              for event in detail["trace"]],
            "nodes": native_nodes(plan, result["rows"], categories),
            "reviewed_graph": "unavailable",
        },
        "sql": sql_groups(execution, "SQL execution"),
        "verification_sql": sql_groups(execution, "Verification SQL"),
        "verification": stages(execution, "Analytical verification"),
        "receipt_counts": counts, "receipts": receipts,
        "sources": citations, "claims": stages(execution, "Claim verification"),
        "research_events": [event for event in execution["events"]
                            if event["stage"] in {"External research started", "External research completed"}],
        "events": [fields(event, ("stage", "elapsed_ms")) for event in execution["events"]],
        "wall_s": raw["wall_s"],
    }


def load(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", type=Path, help="Private directory with the original ab67a3f receipts")
    parser.add_argument("catalogue", type=Path, help="Frozen CPI SQLite file, used read-only for category metadata")
    parser.add_argument("--write", action="store_true", help="Refresh public JSON files before validating")
    parser.add_argument("--url", help="Optionally verify HTTP question routes on a running local application")
    args = parser.parse_args()
    manifest = load(args.recordings / "manifest.json")
    assert manifest["commit"] == RUN and tuple(manifest["question_ids"]) == QUESTIONS
    assert not manifest["reference_answers_loaded"]
    from hashlib import file_digest
    with args.catalogue.open("rb") as handle:
        assert file_digest(handle, "sha256").hexdigest() == manifest["data_sha256"]
    with sqlite3.connect(args.catalogue.resolve().as_uri() + "?mode=ro", uri=True) as db:
        categories = {code: (label, level, parent) for code, label, level, parent in
                      db.execute("SELECT code,label,level,parent_code FROM category")}
    hashes = load(args.recordings / "SHA256.json")
    numeric = load(args.recordings.parent / "qwen-12-ab67a3f-numeric.json")["results"]
    numeric_by_id = {row["id"]: row for row in numeric}
    if args.write:
        DESTINATION.mkdir(exist_ok=True)
    assert {path.stem for path in DESTINATION.glob("Q*.json")} <= set(QUESTIONS)
    totals = Counter()
    for question_id in QUESTIONS:
        path = args.recordings / f"{question_id}.json"
        assert sha256(path.read_bytes()).hexdigest() == hashes[path.name]
        raw = load(path)
        assert raw["id"] == question_id
        projected = project(raw, categories)
        serialized = json.dumps(projected, ensure_ascii=False, separators=(",", ":")) + "\n"
        assert not FORBIDDEN.search(serialized), f"Unexpected private field or path in {question_id}"
        destination = DESTINATION / path.name
        if args.write:
            destination.write_text(serialized, encoding="utf-8")
        public = load(destination)
        assert public == projected
        assert public["question"] == raw["question"]
        assert public["rows"] == raw["execution_job"]["result"]["rows"]
        score = numeric_by_id[question_id]
        assert public["status"] == score["confirmed"]
        assert public["model"]["calls"] and public["plan"] and public["grounding"]["nodes"]
        assert public["sql"] and public["rows"] and public["verification"] and public["events"]
        assert public["model"]["raw_proposal"] == public["grounding"]["reviewed_graph"] == "unavailable"
        assert bool(public["research_events"]) == (question_id in {"Q10", "Q11"})
        assert len(public["claims"]) == score["claims_checked"]
        assert sum(claim["supported"] for claim in public["claims"]) == score["claims_supported"]
        totals.update(slots=score["returned"], correct=score["correct"], **{public["status"]: 1})
        if args.url:
            from urllib.request import urlopen
            with urlopen(f"{args.url.rstrip('/')}/benchmark/{question_id.lower()}", timeout=5) as response:
                page = response.read().decode()
            assert f'data-question="{question_id}"' in page
            for stage in ("question", "model", "grounding", "plan", "sql", "execution",
                          "research", "verification", "answer", "implementation"):
                assert f'id="{stage}"' in page
        print(f'{question_id}: exact question and rows, {score["returned"]} scored slots, {public["status"]}')
    assert totals == {"slots": 96, "correct": 96, "answered": 8, "partial": 4}
    print("Validated 12/12 frozen recordings, 96/96 scored slots, stage availability and publication checks.")


if __name__ == "__main__":
    main()
