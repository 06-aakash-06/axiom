"""Propose versioned rule overlays and test applicability on contradictory evidence."""
from dataclasses import replace
import json

from src.discovery.expressions import Expr, parse
from src.discovery.fixtures import Case, OUTPUT, connect, load, month_ordinal, save
from src.discovery.grammar import generate
from src.discovery.search import assess, validate

STATUSES = {
    "proposed", "empirically_supported", "methodologically_confirmed", "approved",
    "contradicted", "superseded", "insufficient_evidence",
}


def guarded(candidate, *conditions):
    expr = candidate.expr
    for condition in reversed(conditions):
        expr = Expr("when", (expr,), condition)
    return replace(candidate, expr=parse(expr.export()))


def applicable_context(case):
    return replace(case, source={**case.source, "matched_dimensions": True, "same_release": True})


def select_trusted(rules):
    return [r for r in rules if r["namespace"] == "production" and r["status"] == "approved"
            and r["approval"]["state"] == "approved" and r["approval"].get("reviewer")]


def legacy_cases(db):
    index = {}
    results = []
    for oid, period, sector, value, target in db.execute("""
        SELECT observation_id, period, sector_id, index_centi, yoy_centi FROM observation
        WHERE series='Back' AND geography_id=1 AND base_year=2024 ORDER BY period, sector_id
    """):
        ordinal = month_ordinal(period)
        prior = index.get((ordinal-12, sector))
        index[ordinal, sector] = value
        if prior is not None and target is not None:
            results.append(Case(f"obs:{oid}", value/100, target/100, {12: prior/100}, (), .005, .005,
                                f"general:{sector}", {"target": oid, "period": period, "series": "Back",
                                                       "matched_dimensions": True, "same_release": True}))
    return results


def revision_example(db):
    rows = db.execute("""
        SELECT published_on,status,index_text,yoy_text,document,pdf_page FROM release_observation
        WHERE period='2026-07' AND geography='All India' AND sector='Combined' AND category='CPI (General)'
        ORDER BY published_on
    """).fetchall()
    prior = db.execute("""
        SELECT index_centi FROM observation
        WHERE series='Current' AND base_year=2024 AND period='2025-07' AND geography_id=1 AND sector_id=3
        AND category_code='GENERAL'
    """).fetchone()[0]
    early, late = rows
    return Case("stress:real-mixed-release", float(late[2]), float(early[3]), {12: prior/100}, (), .005, .005,
                "general:3", {"series": "Current", "matched_dimensions": True, "same_release": False,
                              "release_provisional": early, "release_final": late,
                              "description": "Deliberate mixed-edition query assembled from real release rows"})


def boundary_test(temporal, aggregation):
    dev = [applicable_context(c) for c in load("official_temporal", "dev")]
    test = [applicable_context(c) for c in load("official_temporal", "test")]
    groups = [applicable_context(c) for c in load("official_hierarchy", "test")]
    with connect() as db:
        legacy = legacy_cases(db)
        revision = revision_example(db)
        published = db.execute("""
            SELECT COUNT(yoy_centi), SUM(yoy_centi IS NULL), MIN(CASE WHEN yoy_centi IS NOT NULL THEN period END)
            FROM observation WHERE series='Current' AND base_year=2024
        """).fetchone()
        compatible = db.execute("""
            SELECT COUNT(*) FROM observation a JOIN observation b
              ON b.series=a.series AND b.base_year=a.base_year AND b.geography_id=a.geography_id
             AND b.sector_id=a.sector_id AND b.category_code=a.category_code
             AND b.period=printf('%04d%s', CAST(substr(a.period,1,4) AS INT)-1, substr(a.period,5))
            WHERE a.series='Current' AND a.base_year=2024 AND a.yoy_centi IS NOT NULL
              AND a.index_centi IS NOT NULL AND b.index_centi>0
        """).fetchone()[0]
    legacy_dev = [c for c in legacy if c.source["period"] < "2022-01"]
    legacy_test = [c for c in legacy if c.source["period"] >= "2022-01"]
    temporal_v1 = guarded(temporal, "matched_dimensions", "same_release")
    # Numeric failures are assessed with the original Current precision convention.
    failing = [c for c in legacy_dev if assess(temporal_v1, c)["outcome"] == "fail"]
    widened = validate(temporal_v1, [replace(c, input_half=.05) for c in legacy_dev])
    probes = {
        "current_series": len(failing) > 0 and all(c.source["series"] != "Current" for c in failing),
        "base_year_2024": False,  # both series share the same displayed base
        "exclude_one_sector": bool(failing) and len({c.stratum for c in failing}) == 1,
        "changed_precision_validates_back_discovery": widened["fail"] == 0,
    }
    condition = "current_series" if probes["current_series"] and validate(temporal_v1, dev)["fail"] == 0 else None
    narrowed = guarded(temporal, "matched_dimensions", "same_release", condition) if condition else temporal_v1
    rollup = guarded(aggregation, "matched_dimensions", "same_release", "closed_partition")
    def alter(case, suffix, **fields):
        return replace(case, id="stress:"+suffix, **fields)

    raw = test[0]
    group = next(g for g in groups if len(g.children) > 1)
    checks = [
        ("official_compatible", temporal_v1, narrowed, raw, True),
        ("official_back", temporal_v1, narrowed, next(c for c in legacy_test
                                            if assess(temporal_v1, c)["outcome"] == "fail"), False),
        ("mixed_geography_or_base", temporal_v1, narrowed, alter(raw, "mixed-dimensions",
          source={**raw.source, "matched_dimensions": False}), False),
        ("mixed_release", temporal_v1, narrowed, revision, False),
        ("absent_lag", temporal_v1, narrowed, alter(raw, "missing-lag", history={}), False),
        ("closed_children", aggregation, rollup, group, True),
        ("dropped_child", aggregation, rollup, alter(group, "dropped-child", children=group.children[1:]), False),
        ("absent_target", temporal_v1, narrowed, alter(raw, "absent-target", y=None), False),
    ]
    cases = []
    for label, before, after, case, expected in checks:
        a, b = assess(before, case), assess(after, case)
        cases.append({"label": label, "case": case.id, "source": case.source, "applicable": expected,
                      "before": a, "after": b})
    artifact = {
        "coverage_full_panel": {"reported_yoy": published[0], "missing_yoy": published[1],
                                "first_yoy_month": published[2], "compatible_12_month_pairs": compatible},
        "granular_sample_no_rounding": {
            "temporal_violations": sum(assess(temporal, c, False)["outcome"] == "fail" for c in test),
            "hierarchy_violations": sum(assess(aggregation, c, False)["outcome"] == "fail" for c in groups),
        },
        "round_to_displayed_point_violations": {
            "temporal": sum(assess(temporal, c)["point_error"] > .005+1e-10 for c in test),
            "hierarchy": sum(assess(aggregation, c)["point_error"] > .005+1e-10 for c in groups),
        },
        "retrieved_existing_rule": "axiom:cpi-rate-reconciliation@1",
        "candidate_refinements": probes, "selected_condition": condition,
        "legacy_alternative_new_precision_dev": widened,
        "legacy_alternative_new_precision_test": validate(temporal_v1,
                                                          [replace(c, input_half=.05) for c in legacy_test]),
        "precision_decision": "Keep the narrow 0.01 Current rule. Legacy 0.1 precision is a separate evaluation contract.",
        "initial_back_dev": validate(temporal_v1, legacy_dev), "initial_back_test": validate(temporal_v1, legacy_test),
        "after_back_test": validate(narrowed, legacy_test), "after_current_test": validate(narrowed, test),
        "applicability_cases": cases,
        "applicability_correct_before": sum((c["before"]["outcome"] != "inapplicable") == c["applicable"] for c in cases),
        "applicability_correct_after": sum((c["after"]["outcome"] != "inapplicable") == c["applicable"] for c in cases),
    }
    save(OUTPUT / "boundaries.json", artifact)
    return narrowed, rollup, artifact


def build_overlay(results, evidence):
    selected = {}
    for row in results:
        if row["method"] == "targeted" and row["seed"] == 3 and row["passes_heldout_gate"]:
            selected[row["task"]] = row
    if not all(task in selected for task in ("official_temporal", "official_hierarchy")):
        return
    rules = []
    def selected_expression(task):
        result = selected[task]
        return next(c for c in generate(task) if c.id == result["candidate"])

    rate = selected_expression("official_temporal")
    mean = selected_expression("official_hierarchy")
    if (rate.id != evidence["official_temporal"]["reviewed_candidate"]
            or mean.id != evidence["official_hierarchy"]["reviewed_candidate"]):
        raise ValueError("The selected expressions require separate scope review")
    narrowed, rollup, boundaries = boundary_test(rate, mean)
    dataset = json.loads((OUTPUT / "split_manifest.json").read_text())["snapshot_sha256"]
    common = {"schema_version": 1, "namespace": "phase2-proposal", "relationship_type": "mathematical",
              "approval": {"state": "pending_human_review"}, "dataset": {"id": "mospi:cpi:2024", "sha256": dataset}}

    def rule(task, c, ident, version, inputs, applies, exclusions, supersedes=None):
        row = selected[task]
        return {**common, "id": ident, "version": version, "status": row["evidence_status"],
                "expression": c.expr.export(), "inputs": inputs, "concepts": inputs,
                "dimensions": ["base_year", "series", "period", "geography", "sector", "category", "release_basis"],
                "applicability": applies, "exclusions": exclusions, "discovery": row["discovery_selected"],
                "validation": row["validation"], "official_evidence": evidence[task]["evidence"],
                "counterexamples": "boundaries.json", "supersedes_if_approved": supersedes,
                "approval_request": "Review scope and cited source, then approve in a separately authenticated change."}

    rate_id = "axiom:cpi-rate-reconciliation"
    v1 = {**common, "namespace": "phase2-demonstration", "id": rate_id, "version": 1,
          "status": "approved", "approval": {"state": "approved", "reviewer": "simulated review fixture"},
          "expression": guarded(rate, "matched_dimensions", "same_release").expr.export(),
          "applicability": ["Assume index and rate print precision of 0.01 across all 2024-labelled series"],
          "inputs": ["current_index", "index_lag_12"], "concepts": ["index", "published_yoy"],
          "dimensions": ["base_year", "geography", "sector", "category", "release_basis"],
          "counterexamples": "boundaries.json", "supersedes_if_approved": None,
          "discovery": selected["official_temporal"]["discovery_selected"],
          "validation": selected["official_temporal"]["validation"],
          "official_evidence": evidence["official_temporal"]["evidence"],
          "note": "Seeded demonstration history with an overly broad applicability claim. Only current observations supported it."}
    rules.append(v1)
    rules.append(rule("official_temporal", narrowed, rate_id, 2, ["index", "index_lag_12", "published_yoy"],
                      ["Same series/base/geography/sector/category", "Current series", "compatible publication basis",
                       "Required lag and published target exist", "0.01 printed precision"],
                      ["Linked Back precision", "missing lag", "cross-series, cross-edition or cross-geography mix"], rate_id+"@1"))
    rules.append(rule("official_hierarchy", rollup, "axiom:cpi-parent-index", 1, ["child_index", "child_weight", "parent_index"],
                      ["One immediate-child partition in same vintage and context", "positive fixed weights",
                       "weights close to parent within 1e-9"], ["missing weights or children", "overlapping or partial partitions",
                                                              "different series or vintages", "inflation contributions"]))
    for record in rules:
        if record["status"] not in STATUSES:
            raise ValueError("Unknown rule status")
        parse(record["expression"])
    save(OUTPUT / "ontology_overlay.json", {"rules": rules, "trusted_operational_versions": select_trusted(rules),
         "events": [
             {"event": "replay_existing_version", "id": rate_id, "version": 1},
             {"event": "contradiction_detected", "source": "official Back series", "results": "boundaries.json"},
             {"event": "investigate_scope", "choices": boundaries["candidate_refinements"]},
             {"event": "validation_passed", "with_condition": boundaries["selected_condition"]},
             {"event": "request_human_approval", "id": rate_id, "version": 2},
         ], "phase1_ontology_unchanged": True})
    proposals = [r for r in rules if r["namespace"] == "phase2-proposal"]
    synthetic = []
    for task in ("synthetic_temporal", "synthetic_hierarchy"):
        if task not in selected:
            continue
        row = selected[task]
        candidate = next(c for c in generate(task) if c.id == row["candidate"])
        synthetic.append({
            "id": "axiom:simulation:" + task, "version": 1, "namespace": "synthetic_control",
            "status": "empirically_supported", "expression": candidate.expr.export(),
            "dataset": {"id": task, "kind": "synthetic"}, "discovery": row["discovery_selected"],
            "validation": row["validation"], "official_evidence": [], "approval": {"state": "ineligible"},
        })
    save(OUTPUT / "discovered_rules.json", proposals + synthetic)
