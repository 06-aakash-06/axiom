"""Score the bounded development transcript against frozen observations."""
import json
from pathlib import Path
import sqlite3
from decimal import Decimal

folder = Path(__file__).resolve().parent
with sqlite3.connect("file:data/processed/cpi.sqlite?mode=ro", uri=True) as db:
    def value(geo, label, period, sector, column):
        rows = db.execute(f"""SELECT o.{column} FROM observation o
            JOIN geography g ON g.geo_id=o.geography_id
            JOIN sector s ON s.sector_id=o.sector_id
            JOIN category k ON k.code=o.category_code
            WHERE o.series='Current' AND o.base_year=2024 AND
              g.source_label=? AND k.label=? AND o.period=? AND s.source_label=?""",
                          (geo, label, period, sector)).fetchall()
        if len(rows) != 1:
            raise ValueError("Ground truth is not unique.")
        return Decimal(rows[0][0]) / 100

    def onion(geo, month):
        return value(geo, "Onion", f"2026-{month}", "Combined", "yoy_centi")

    targets = [
        (onion("Tamil Nadu", "10"), "Tamil Nadu", "Combined", "01.1.7.4.1.01", "percent_yoy", None),
        (onion("Tamil Nadu", "10") - onion("Tamil Nadu", "09"), "Tamil Nadu", "Combined",
         "01.1.7.4.1.01", "percentage_point", "2026-09"),
        (onion("Kerala", "10") - onion("Kerala", "09"), "Kerala", "Combined",
         "01.1.7.4.1.01", "percentage_point", "2026-09"),
        (value("Kerala", "Onion", "2026-10", "Combined", "index_centi"), "Kerala", "Combined",
         "01.1.7.4.1.01", "index_point", None),
        (value("Kerala", "Brinjal", "2026-10", "Combined", "index_centi"), "Kerala", "Combined",
         "01.1.7.2.1.03", "index_point", None),
        (value("Kerala", "Brinjal", "2026-10", "Urban", "yoy_centi"), "Kerala", "Urban",
         "01.1.7.2.1.03", "percent_yoy", None),
        None,
    ]

rows = [json.loads(line) for line in (folder / "live.jsonl").read_text().splitlines()]
details = []
for row, target in zip(rows, targets, strict=True):
    if target is None:
        correct = row["status"] == "clarification_required" and not row["claims"]
    elif row["status"] == "answered":
        answer = row["answer"]
        scope = answer["scope"]
        correct = (scope["period"] == "2026-10" and scope["series"] == "Current"
                   and scope["base_year"] == 2024 and
                   (Decimal(answer["value"]), scope["geography"], scope["sector"],
                    scope["category"], answer["unit"], answer["comparison_period"]) == target
                   and all(claim["verification"]["verified"] for claim in row["claims"]))
    else:
        correct = False
    details.append({"question": row["question"], "correct": correct, "status": row["status"],
                    "expected": target, "answer": row["answer"]})
print(json.dumps({"model": "qwen2.5:7b-instruct-q4_K_M",
                  "development_cases": len(details), "correct": sum(r["correct"] for r in details),
                  "conversation_correct": sum(r["correct"] for r in details[:5]),
                  "conversation_turns": 5, "details": details}, default=str, indent=2))
