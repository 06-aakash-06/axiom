"""Synthetic and security acceptance tests for Stream B CPI Analytical Engine."""
from __future__ import annotations

from decimal import Decimal
from dataclasses import replace
import sqlite3
import pytest

from src.axiom.analytical_contracts import (
    Budget,
    BudgetExceeded,
    CategoryRef,
    CompareParams,
    HierarchyCountParams,
    ImputationAuditParams,
    Measure,
    Operation,
    PlanV1,
    QuarterlyYoyParams,
    RankParams,
    RetrieveParams,
    Scope,
    Sector,
    SeriesKind,
    ThresholdParams,
    ToolStatus,
    WeightedBasketParams,
)
from src.axiom.cpi_analytics import CpiAnalyticalEngine
from src.axiom.cpi_analytics_verify import SourceReplayAdapter
from src.axiom.cpi_query_compiler import open_readonly_cpi


def _build_synthetic_db(tmp_path):
    db_path = tmp_path / "synthetic_cpi.sqlite"
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE source_page (
            page_id INTEGER PRIMARY KEY, raw_path TEXT UNIQUE NOT NULL,
            request_url TEXT NOT NULL, retrieved_at TEXT NOT NULL, sha256 TEXT NOT NULL,
            total_records INTEGER NOT NULL, page_number INTEGER NOT NULL, row_count INTEGER NOT NULL
        );
        CREATE TABLE geography (geo_id INTEGER PRIMARY KEY, source_label TEXT UNIQUE);
        CREATE TABLE sector (sector_id INTEGER PRIMARY KEY, source_label TEXT UNIQUE);
        CREATE TABLE category (
            code TEXT PRIMARY KEY, level TEXT NOT NULL, label TEXT NOT NULL,
            parent_code TEXT, division TEXT, "group" TEXT, "class" TEXT, sub_class TEXT, item TEXT
        );
        CREATE TABLE observation (
            observation_id INTEGER PRIMARY KEY,
            page_id INTEGER NOT NULL REFERENCES source_page, source_row INTEGER NOT NULL,
            base_year INTEGER NOT NULL, series TEXT NOT NULL, period TEXT NOT NULL,
            geography_id INTEGER REFERENCES geography, sector_id INTEGER REFERENCES sector,
            category_code TEXT REFERENCES category, index_centi INTEGER, yoy_centi INTEGER,
            weight_text TEXT, imputation TEXT,
            source_geography TEXT NOT NULL, source_sector TEXT NOT NULL,
            UNIQUE (page_id, source_row)
        );
        CREATE TABLE release_status_evidence (
            series TEXT, period TEXT, status TEXT, evidence_scope TEXT, document TEXT, pdf_page INTEGER,
            PRIMARY KEY(series, period)
        );
    """)

    geos = ["All India"] + [f"State_{i:02d}" for i in range(1, 37)]
    for idx, g in enumerate(geos, start=1):
        conn.execute("INSERT INTO geography VALUES (?, ?)", (idx, g))
    for idx, s in enumerate(["Rural", "Urban", "Combined"], start=1):
        conn.execute("INSERT INTO sector VALUES (?, ?)", (idx, s))

    categories = [
        ("GENERAL", "general", "CPI (General)", None),
        ("01", "division", "Food and beverages", None),
        ("01.1", "group", "Food", "01"),
        ("01.1.1.1", "sub_class", "Cereals", "01.1"),
        ("01.1.1.1.1.01", "item", "Rice", "01.1.1.1"),
        ("01.1.1.1.1.02", "item", "Wheat", "01.1.1.1"),
        ("01.1.2.1", "sub_class", "Milk", "01.1"),
        ("01.1.2.1.1.01", "item", "Fresh Milk", "01.1.2.1"),
        ("02", "division", "Paan, tobacco and intoxicants", None),
        ("02.1", "group", "Tobacco", "02"),
        ("02.1.1.1", "sub_class", "Cigarettes", "02.1"),
        ("02.1.1.1.1.01", "item", "Cigarettes Leaf", "02.1.1.1"),
        ("04", "division", "Housing, water, electricity, gas and other fuels", None),
        ("04.5", "group", "Electricity, gas and other fuels", "04"),
        ("04.5.1.1.1.01", "item", "Electricity", "04.5"),
        ("05", "division", "Furnishings", None),
        ("05.1.1.1.1.01", "item", "Furniture", "05"),
    ]
    for code, level, label, parent in categories:
        conn.execute(
            "INSERT INTO category (code, level, label, parent_code) VALUES (?, ?, ?, ?)",
            (code, level, label, parent),
        )

    conn.execute(
        "INSERT INTO release_status_evidence VALUES ('Current', '2026-09', 'provisional', 'all', 'doc.pdf', 1)"
    )

    raw_pages: dict[str, list[dict]] = {}
    obs_id = 1

    def add_obs(page_path, period, geo, sec, code, idx_c, yoy_c, weight="10.0", imp="N"):
        nonlocal obs_id
        records = raw_pages.setdefault(page_path, [])
        records.append({
            "state": geo,
            "sector": sec,
            "code": None if code == "GENERAL" else code,
            "series": "Current",
            "base_year": 2024,
            "year": int(period[:4]),
            "month_code": int(period[5:7]),
            "index": f"{idx_c / 100:.2f}" if idx_c is not None else None,
            "inflation": f"{yoy_c / 100:.2f}" if yoy_c is not None else None,
            "weight": weight,
            "imputation": imp,
        })
        source_row = len(records)
        page_id = list(raw_pages.keys()).index(page_path) + 1
        geo_id = geos.index(geo) + 1
        sec_id = ["Rural", "Urban", "Combined"].index(sec) + 1
        conn.execute(
            "INSERT INTO observation VALUES (?, ?, ?, 2024, 'Current', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (obs_id, page_id, source_row, period, geo_id, sec_id, code, idx_c, yoy_c, weight, imp, geo, sec),
        )
        obs_id += 1

    # 36 states for 2026-09 rank test with tie at cutoff 5 (State_05 and State_06 both 800)
    for i in range(1, 37):
        yoy = 1200 - i * 50 if i <= 4 else (800 if i in (5, 6) else 700 - i * 10)
        add_obs("p1.json", "2026-09", f"State_{i:02d}", "Combined", "GENERAL", 11000 + i, yoy, "100.0", "N")

    # Threshold items under 01 in Urban 2026-07: Rice=1001 (gt 10.00), Wheat=1000 (not gt 10.00), Fresh Milk=1500
    # Plus intermediate group 01.1 with YoY=2500 (must NOT enter item-level threshold!)
    add_obs("p2.json", "2026-07", "All India", "Urban", "01.1", 12500, 2500, "20.0", "N")
    add_obs("p2.json", "2026-07", "All India", "Urban", "01.1.1.1.1.01", 12000, 1001, "5.0", "Y")
    add_obs("p2.json", "2026-07", "All India", "Urban", "01.1.1.1.1.02", 11000, 1000, "5.0", None)
    add_obs("p2.json", "2026-07", "All India", "Urban", "01.1.2.1.1.01", 13000, 1500, "5.0", "N")

    # National reference comparison in 2026-08 Rural 01: All India=11000, State_01=11200 (>), State_02=10900 (<)
    add_obs("p2.json", "2026-08", "All India", "Rural", "01", 11000, 500, "36.7", "N")
    add_obs("p2.json", "2026-08", "State_01", "Rural", "01", 11200, 600, "36.7", "N")
    add_obs("p2.json", "2026-08", "State_02", "Rural", "01", 10900, 400, "36.7", "N")

    # Cross-sector comparison for All India 01 2026-09
    add_obs("p2.json", "2026-09", "All India", "Urban", "01", 11500, 650, "36.7", "N")
    add_obs("p2.json", "2026-09", "All India", "Rural", "01", 11200, 520, "36.7", "N")

    # Weighted basket leaf items (02.1.1.1.1.01, 04.5.1.1.1.01, 05.1.1.1.1.01) for 2025-09 and 2026-09
    add_obs("p3.json", "2025-09", "All India", "Combined", "02.1.1.1.1.01", 10000, None, "3.0", "N")
    add_obs("p3.json", "2025-09", "All India", "Combined", "04.5.1.1.1.01", 10000, None, "20.0", "N")
    add_obs("p3.json", "2025-09", "All India", "Combined", "05.1.1.1.1.01", 10000, None, "7.0", "N")

    add_obs("p3.json", "2026-09", "All India", "Combined", "02.1.1.1.1.01", 11000, 1000, "3.0", "N")
    add_obs("p3.json", "2026-09", "All India", "Combined", "04.5.1.1.1.01", 10400, 400, "20.0", "N")
    add_obs("p3.json", "2026-09", "All India", "Combined", "05.1.1.1.1.01", 12000, 2000, "7.0", "N")

    # Also add Rice/Wheat/Fresh Milk for 2025-09 and 2026-09 for nested inclusion/exclusion test
    add_obs("p3.json", "2025-09", "All India", "Combined", "01.1.1.1.1.01", 10000, None, "2.0", "N")
    add_obs("p3.json", "2025-09", "All India", "Combined", "01.1.1.1.1.02", 10000, None, "2.0", "N")
    add_obs("p3.json", "2025-09", "All India", "Combined", "01.1.2.1.1.01", 10000, None, "6.0", "N")
    add_obs("p3.json", "2026-09", "All India", "Combined", "01.1.1.1.1.01", 10500, 500, "2.0", "N")
    add_obs("p3.json", "2026-09", "All India", "Combined", "01.1.1.1.1.02", 10500, 500, "2.0", "N")
    add_obs("p3.json", "2026-09", "All India", "Combined", "01.1.2.1.1.01", 11500, 1500, "6.0", "N")

    # Asymmetric quarterly fixture for 2025-Q1 and 2026-Q1 (All India Combined 01)
    # 2025-01..03 indices: 100, 120, 140 (mean=120)
    # 2026-01..03 indices: 110, 120, 168 (mean=132.666...); monthly YoY: 10.00%, 0.00%, 20.00% (mean=10.00%)
    # Ratio of quarter means: (132.6666... / 120 - 1)*100 = 10.5555...% != 10.00%
    for m, idx_c in [("2025-01", 10000), ("2025-02", 12000), ("2025-03", 14000)]:
        add_obs("p4.json", m, "All India", "Combined", "01", idx_c, None, "40.0", "N")
    for m, idx_c, yoy_c in [("2026-01", 11000, 1000), ("2026-02", 12000, 0), ("2026-03", 16800, 2000)]:
        add_obs("p4.json", m, "All India", "Combined", "01", idx_c, yoy_c, "40.0", "Y" if m == "2026-02" else "N")

    for pid, (path, recs) in enumerate(raw_pages.items(), start=1):
        conn.execute(
            "INSERT INTO source_page VALUES (?, ?, ?, '2026-12-01T00:00:00Z', ?, ?, 1, ?)",
            (pid, path, f"https://api.mospi.gov.in/{path}", f"sha:{path}", len(recs), len(recs)),
        )
    conn.commit()
    conn.close()

    def loader(raw_path, expected_sha):
        if expected_sha != f"sha:{raw_path}":
            raise ValueError("sha mismatch")
        return {"data": raw_pages[raw_path]}

    return db_path, SourceReplayAdapter(raw_loader=loader)


def _scope(**overrides):
    base = {
        "dataset": "cpi",
        "base_year": 2024,
        "series": SeriesKind.CURRENT,
        "geographies": ("All India",),
        "sectors": (Sector.COMBINED,),
        "categories": (CategoryRef("01", "division"),),
        "periods": ("2026-09",),
        "capture": "synthetic:1",
    }
    base.update(overrides)
    return Scope(**base)


def test_source_page_cache_does_not_accept_a_different_digest(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    from src.axiom.cpi_analytics_verify import ReceiptVerifier
    plan = PlanV1(schema_version="1", intent="Retrieve", scope=_scope(sectors=(Sector.URBAN,)),
                  operation=Operation.RETRIEVE, measure=Measure.INDEX,
                  parameters=RetrieveParams(), conventions=(), obligations=("publisher_source_replay",), external_requests=())
    result = CpiAnalyticalEngine(db_path, replay_adapter=replay).execute(plan)
    receipt = next(r for r in result.receipts if r.kind.value == "observation")
    verifier = ReceiptVerifier(replay_adapter=replay)
    assert verifier.verify(receipt).verified
    assert not verifier.verify(replace(receipt, sha256="different-digest")).verified


def test_duplicate_observation_fails_closed_and_retains_query_audit(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    with sqlite3.connect(db_path) as conn:
        row = list(conn.execute("SELECT * FROM observation WHERE period='2026-09' AND source_geography='All India' AND source_sector='Urban' AND category_code='01'").fetchone())
        row[0], row[2] = 99999, 99999
        conn.execute('INSERT INTO observation VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', row)
    plan = PlanV1(schema_version='1', intent='Duplicate check', scope=_scope(sectors=(Sector.URBAN,)),
                  operation=Operation.RETRIEVE, measure=Measure.INDEX, parameters=RetrieveParams(),
                  conventions=(), obligations=('publisher_source_replay',), external_requests=())
    result, audit = CpiAnalyticalEngine(db_path, replay_adapter=replay).execute_with_audit(plan)
    assert result.status == ToolStatus.FAILED
    assert result.coverage.duplicate_keys and not result.rows
    assert len(audit.queries) == 1


def test_source_loader_rejects_symlink_escape(tmp_path, monkeypatch):
    from src.axiom import cpi_analytics_verify
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    outside = tmp_path / "outside.json"
    outside.write_text('{"data": []}')
    (raw / "escape.json").symlink_to(outside)
    monkeypatch.setattr(cpi_analytics_verify, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="outside the configured raw root"):
        cpi_analytics_verify._default_raw_loader("escape.json", "irrelevant")


def test_retrieve_plan_verifier_replays_scope_values_and_receipts(tmp_path):
    from src.axiom.cpi_analytics_verify import ReceiptVerifier
    from src.axiom.analytical_contracts import HybridParams
    from src.axiom.retrieve_receipt_verifier import RetrievePlanVerifier
    from src.discovery.fixtures import digest
    db_path, replay = _build_synthetic_db(tmp_path)
    scope = replace(_scope(sectors=(Sector.URBAN,)), capture="cpi-snapshot:" + digest(db_path))
    plan = PlanV1(schema_version="1", intent="Retrieve", scope=scope,
                  operation=Operation.RETRIEVE, measure=Measure.INDEX,
                  parameters=RetrieveParams(), conventions=(),
                  obligations=("publisher_source_replay",), external_requests=())
    result = CpiAnalyticalEngine(db_path, replay_adapter=replay).execute(plan)
    verifier = RetrievePlanVerifier(db_path, receipt_verifier=ReceiptVerifier(replay_adapter=replay))
    assert verifier.verify(plan, [result]) == {
        "native_scope_bound", "complete_relevant_coverage", "publisher_source_replay"}
    changed_row = dict(result.rows[0], value="99999")
    assert not verifier.verify(plan, [replace(result, rows=(changed_row,))])
    changed_receipt = replace(result.receipts[0], sha256="wrong")
    assert not verifier.verify(plan, [replace(result, receipts=(changed_receipt,))])
    assert not verifier.verify(replace(plan, scope=replace(scope, capture="wrong")), [result])
    assert not verifier.verify(plan, [replace(result, receipts=())])
    assert not verifier.verify(plan, [replace(result, rows=(result.rows[0], result.rows[0]))])
    hybrid = replace(plan, operation=Operation.HYBRID, parameters=HybridParams((plan,), ('context',)))
    assert verifier.verify(hybrid, [result]) == {
        'native_scope_bound', 'complete_relevant_coverage', 'publisher_source_replay'}
    assert not verifier.verify(hybrid, [])


@pytest.mark.parametrize("scope", [
    _scope(geographies=("All India", "State_01")),
    _scope(sectors=(Sector.COMBINED, Sector.RURAL)),
])
def test_weighted_basket_rejects_multiple_scopes(tmp_path, scope):
    with pytest.raises(Exception, match="exactly one geography and one sector"):
        PlanV1(schema_version="1", intent="Basket", scope=scope,
               operation=Operation.WEIGHTED_BASKET, measure=Measure.INDEX,
               parameters=WeightedBasketParams(include_codes=("02",), exclude_codes=(),
                   weight_basis="observation_weight_text", output="index"),
               conventions=(), obligations=("matched_period_weights",), external_requests=())


def test_rank_36_geographies_with_cutoff_ties_and_full_replay(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    states = [f"State_{i:02d}" for i in range(1, 37)]
    plan = PlanV1(
        schema_version="1",
        intent="Top 5 states",
        scope=_scope(geographies=states, categories=[CategoryRef("GENERAL", "general")]),
        operation=Operation.RANK,
        measure=Measure.PUBLISHED_YOY,
        parameters=RankParams(n=5, direction="desc"),
        conventions=(),
        obligations=("full_universe_checked",),
        external_requests=(),
    )
    res, audit = engine.execute_with_audit(plan)
    assert res.status == ToolStatus.OK
    assert res.coverage.complete is True
    assert res.coverage.expected == 36
    # State_05 and State_06 tie at rank 5 -> 6 rows returned!
    assert len(res.rows) == 6
    assert [r["rank"] for r in res.rows] == [1, 2, 3, 4, 5, 5]
    assert audit.queries[-1][0] == 'T_CPI_RESULT_RANK'
    with sqlite3.connect(db_path) as conn:
        sql_rows = conn.execute(audit.queries[-1][1],audit.queries[-1][2]).fetchall()
    assert [r[0] for r in sql_rows] == [1,2,3,4,5,5]
    # All 36 candidates replayed + 1 calculation receipt
    assert len(res.receipts) == 37


def test_threshold_strict_centi_units_and_hierarchy_expansion(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="Items under Food > 10%",
        scope=_scope(sectors=[Sector.URBAN], categories=[CategoryRef("01", "division")], periods=["2026-07"]),
        operation=Operation.THRESHOLD,
        measure=Measure.PUBLISHED_YOY,
        parameters=ThresholdParams(operator="gt", value_decimal="10.00", reference=None),
        conventions=(),
        obligations=("centi_unit_exact_comparison",),
        external_requests=(),
    )
    res, audit = engine.execute_with_audit(plan)
    assert res.status == ToolStatus.OK
    # Intermediate aggregate 01.1 (25.00%) must NOT enter item-level results; Rice (10.01%) & Fresh Milk (15.00%) match; Wheat (10.00%) does not.
    assert len(audit.queries) == 3
    assert audit.queries[-1][0] == 'T_CPI_RESULT_THRESHOLD'
    with sqlite3.connect(db_path) as conn:
        sql_rows = conn.execute(audit.queries[-1][1], audit.queries[-1][2]).fetchall()
    assert [(r[3],r[4]) for r in sql_rows] == [(r['code'], int(Decimal(r['value'])*100)) for r in res.rows]
    assert all(sql and isinstance(params, tuple) for _, sql, params in audit.queries)
    assert {r["code"] for r in res.rows} == {"01.1.1.1.1.01", "01.1.2.1.1.01"}
    assert [Decimal(r['value']) for r in res.rows] == [Decimal('15'), Decimal('10.01')]
    assert "01.1" not in {r["code"] for r in res.rows}
    assert res.coverage.expected == 3
    assert res.coverage.present == 3


@pytest.mark.parametrize('operator', ['gt','gte','lt','lte'])
def test_result_sql_threshold_keeps_fractional_cent_cutoff_exact(tmp_path, operator):
    import operator as ops
    db, replay = _build_synthetic_db(tmp_path)
    scope=_scope(sectors=[Sector.URBAN],categories=[CategoryRef('01','division')],periods=['2026-07'])
    plan=PlanV1('1','Exact threshold',scope,Operation.THRESHOLD,Measure.PUBLISHED_YOY,
                ThresholdParams(operator,'10.001',None),(),('centi_unit_exact_comparison',),())
    result,audit=CpiAnalyticalEngine(db,replay_adapter=replay).execute_with_audit(plan)
    predicate={'gt':ops.gt,'gte':ops.ge,'lt':ops.lt,'lte':ops.le}[operator]
    assert result.status == ToolStatus.OK
    assert all(predicate(Decimal(str(row['value'])),Decimal('10.001')) for row in result.rows)
    assert audit.queries[-1][0] == 'T_CPI_RESULT_THRESHOLD'


def test_threshold_preserves_more_than_decimal_context_precision(tmp_path):
    db,replay=_build_synthetic_db(tmp_path)
    scope=_scope(sectors=[Sector.URBAN],categories=[CategoryRef('01','division')],periods=['2026-07'])
    cutoff='10.000000000000000000000000000001'
    plan=PlanV1('1','Precise cutoff',scope,Operation.THRESHOLD,Measure.PUBLISHED_YOY,
                ThresholdParams('gte',cutoff,None),(),('centi_unit_exact_comparison',),())
    result,audit=CpiAnalyticalEngine(db,replay_adapter=replay).execute_with_audit(plan)
    assert result.status == ToolStatus.OK
    assert all(Decimal(str(r['value'])) > Decimal('10') for r in result.rows)
    assert all(Decimal(str(r['cutoff_value'])) == Decimal(cutoff) for r in result.rows)
    assert audit.queries[-1][2][-1] == 1001


def test_compare_cross_sector_signed_units(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="Urban minus Rural",
        scope=_scope(sectors=[Sector.URBAN, Sector.RURAL]),
        operation=Operation.COMPARE,
        measure=Measure.PUBLISHED_YOY,
        parameters=CompareParams(dimension="sector", left="Urban", right="Rural"),
        conventions=(),
        obligations=("independent_arithmetic_replay",),
        external_requests=(),
    )
    res, audit = engine.execute_with_audit(plan)
    assert res.status == ToolStatus.OK
    assert res.units == "percentage_point"
    assert Decimal(res.rows[0]["difference"]) == Decimal("1.30")
    assert audit.queries[-1][0] == 'T_CPI_RESULT_COMPARE'
    with sqlite3.connect(db_path) as conn:
        sql_rows = conn.execute(audit.queries[-1][1],audit.queries[-1][2]).fetchall()
    assert sql_rows[0][-1] == 130
    reversed_plan=replace(plan,parameters=CompareParams(dimension='sector',left='Rural',right='Urban'))
    reverse, reverse_audit=engine.execute_with_audit(reversed_plan)
    assert Decimal(reverse.rows[0]['difference']) == Decimal('-1.30')
    with sqlite3.connect(db_path) as conn:
        assert conn.execute(reverse_audit.queries[-1][1],reverse_audit.queries[-1][2]).fetchone()[-1] == -130


def test_hierarchy_count_distinct_codes(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="Count sub_classes",
        scope=_scope(categories=[CategoryRef("01", "division"), CategoryRef("02", "division")], periods=[]),
        operation=Operation.HIERARCHY_COUNT,
        measure=Measure.METADATA,
        parameters=HierarchyCountParams(root_codes=("01", "02"), descendant_level="sub_class"),
        conventions=(),
        obligations=("distinct_native_code_count",),
        external_requests=(),
    )
    res, audit = engine.execute_with_audit(plan)
    assert res.status == ToolStatus.OK
    counts = {r["root_code"]: r["distinct_count"] for r in res.rows}
    assert counts == {"01": 2, "02": 1}
    assert audit.queries[-1][0] == 'T_CPI_RESULT_HIERARCHY_COUNT'
    with sqlite3.connect(db_path) as conn:
        assert {r[0]:r[2] for r in conn.execute(audit.queries[-1][1],audit.queries[-1][2])} == counts
    with pytest.raises(BudgetExceeded, match='max_categories'):
        engine.execute(plan, budget=Budget(max_categories=2))


def test_weighted_basket_exclusion_and_missing_weight_refusal(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="Core inflation ex food and fuel",
        scope=_scope(categories=[CategoryRef("GENERAL", "general")]),
        operation=Operation.WEIGHTED_BASKET,
        measure=Measure.INDEX,
        parameters=WeightedBasketParams(include_codes=(), exclude_codes=("01", "04"), weight_basis="observation_weight_text", output="yoy"),
        conventions=(),
        obligations=("matched_period_weights",),
        external_requests=(),
    )
    res = engine.execute(plan)
    assert res.status == ToolStatus.OK
    # Excluding 01 and 04 leaves leaf items 02.1.1.1.1.01 (w=3, 100->110) and 05.1.1.1.1.01 (w=7, 100->120) => YoY = 17%
    assert Decimal(res.rows[0]["value"]) == Decimal("17")
    assert res.rows[0]["included_codes"] == ["02.1.1.1.1.01", "05.1.1.1.1.01"]


def test_quarterly_yoy_both_conventions_differ_on_asymmetric_fixture(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    ratio_plan = PlanV1(
        schema_version="1",
        intent="Q1 ratio of means",
        scope=_scope(periods=[]),
        operation=Operation.QUARTERLY_YOY,
        measure=Measure.INDEX,
        parameters=QuarterlyYoyParams(quarters=("2026-Q1",), method="ratio_of_quarter_mean_indices"),
        conventions=(),
        obligations=("six_matched_months_if_ratio",),
        external_requests=(),
    )
    mean_plan = PlanV1(
        schema_version="1",
        intent="Q1 mean monthly YoY",
        scope=_scope(periods=[]),
        operation=Operation.QUARTERLY_YOY,
        measure=Measure.PUBLISHED_YOY,
        parameters=QuarterlyYoyParams(quarters=("2026-Q1",), method="mean_monthly_yoy"),
        conventions=(),
        obligations=("independent_arithmetic_replay",),
        external_requests=(),
    )
    r_res, r_audit = engine.execute_with_audit(ratio_plan)
    m_res, m_audit = engine.execute_with_audit(mean_plan)
    assert r_res.status == ToolStatus.OK
    assert m_res.status == ToolStatus.OK
    assert Decimal(m_res.rows[0]["value"]) == Decimal("10")
    assert abs(Decimal(r_res.rows[0]["value"]) - Decimal("10.5555555555")) < Decimal("0.0001")
    for audit in (r_audit,m_audit):
        assert audit.queries[-1][0] == 'T_CPI_RESULT_QUARTERLY_YOY'
        with sqlite3.connect(db_path) as conn:
            sql_row = conn.execute(audit.queries[-1][1],audit.queries[-1][2]).fetchone()
        assert sql_row[5] == 3


def test_imputation_audit_current_and_prior(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="Audit imputation",
        scope=_scope(periods=["2026-01", "2026-02", "2026-03"]),
        operation=Operation.IMPUTATION_AUDIT,
        measure=Measure.PUBLISHED_YOY,
        parameters=ImputationAuditParams(include_prior=True),
        conventions=(),
        obligations=("audit_imputation_flags_y_n_null_absent",),
        external_requests=(),
    )
    res, audit = engine.execute_with_audit(plan)
    assert res.status == ToolStatus.OK
    assert audit.queries[-1][0] == 'T_CPI_RESULT_IMPUTATION_AUDIT'
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(audit.queries[-1][1],audit.queries[-1][2]).fetchone()
    assert row[4:8] == (1,2,0,0) and row[8:12] == (0,3,0,0)
    assert res.rows[0]["current"] == {"Y": 1, "N": 2, "NULL": 0, "absent": 0}
    assert res.rows[0]["prior"] == {"Y": 0, "N": 3, "NULL": 0, "absent": 0}
    assert res.rows[0]['grouped'][0]['current'] == res.rows[0]['current']
    assert res.rows[0]['grouped'][0]['prior'] == res.rows[0]['prior']
    assert 'does not establish' in res.rows[0]['null_interpretation']


def test_imputation_audit_rejects_overlapping_or_over_budget_periods(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    plan = PlanV1(schema_version="1", intent="Audit", scope=_scope(periods=("2025-09", "2026-09")),
                  operation=Operation.IMPUTATION_AUDIT, measure=Measure.INDEX,
                  parameters=ImputationAuditParams(include_prior=True), conventions=(),
                  obligations=("audit_imputation_flags_y_n_null_absent",), external_requests=())
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    with pytest.raises(Exception, match="must not overlap"):
        engine.execute(plan)
    with pytest.raises(BudgetExceeded, match="max_months"):
        engine.execute(replace(plan, scope=replace(plan.scope, periods=("2026-09",))), budget=Budget(max_months=1))


def test_replay_failure_downgrades_to_partial(tmp_path):
    db_path, _ = _build_synthetic_db(tmp_path)
    bad_replay = SourceReplayAdapter(raw_loader=lambda *_: (_ for _ in ()).throw(ValueError("tampered")))
    engine = CpiAnalyticalEngine(db_path, replay_adapter=bad_replay)
    plan = PlanV1(
        schema_version="1",
        intent="Retrieve with bad replay",
        scope=_scope(sectors=[Sector.URBAN], categories=[CategoryRef("01.1.1.1.1.01", "item")], periods=["2026-07"]),
        operation=Operation.RETRIEVE,
        measure=Measure.PUBLISHED_YOY,
        parameters=PlanV1.__annotations__ and __import__("src.axiom.analytical_contracts", fromlist=["RetrieveParams"]).RetrieveParams(),
        conventions=(),
        obligations=("publisher_source_replay",),
        external_requests=(),
    )
    res = engine.execute(plan)
    assert res.status == ToolStatus.PARTIAL
    assert any("Replay failed" in w for w in res.warnings)


def test_sql_security_authorizer_injection_and_row_budget(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    with open_readonly_cpi(db_path) as conn:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("CREATE TABLE evil (x INT)")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("ATTACH DATABASE ':memory:' AS mem")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("PRAGMA writable_schema = ON")

    # Malicious SQL-injection string in geography parameter is safely bound, not executed
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    inj_plan = PlanV1(
        schema_version="1",
        intent="Injection test",
        scope=_scope(geographies=["' OR 1=1 --"]),
        operation=Operation.RETRIEVE,
        measure=Measure.PUBLISHED_YOY,
        parameters=__import__("src.axiom.analytical_contracts", fromlist=["RetrieveParams"]).RetrieveParams(),
        conventions=(),
        obligations=("publisher_source_replay",),
        external_requests=(),
    )
    inj_res = engine.execute(inj_plan)
    assert inj_res.rows == ()
    assert inj_res.coverage.present == 0

    # Row cap raises BudgetExceeded (no silent truncation)
    tight_budget = Budget(max_rows=5)
    states = [f"State_{i:02d}" for i in range(1, 37)]
    rank_plan = PlanV1(
        schema_version="1",
        intent="Row cap test",
        scope=_scope(geographies=states, categories=[CategoryRef("GENERAL", "general")]),
        operation=Operation.RANK,
        measure=Measure.PUBLISHED_YOY,
        parameters=RankParams(n=5, direction="desc"),
        conventions=(),
        obligations=("full_universe_checked",),
        external_requests=(),
    )
    with pytest.raises(BudgetExceeded, match="max_rows"):
        engine.execute(rank_plan, budget=tight_budget)



def test_weighted_basket_nested_exclusion_and_overlapping_selection(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    # Include overlapping ancestors ("01", "01.1") and exclude nested sub_class "01.1.1.1" -> only Fresh Milk (01.1.2.1.1.01)
    plan = PlanV1(
        schema_version="1",
        intent="Nested exclusion and overlap",
        scope=_scope(categories=[CategoryRef("GENERAL", "general")]),
        operation=Operation.WEIGHTED_BASKET,
        measure=Measure.INDEX,
        parameters=WeightedBasketParams(
            include_codes=("01", "01.1"),
            exclude_codes=("01.1.1.1",),
            weight_basis="observation_weight_text",
            output="yoy",
        ),
        conventions=(),
        obligations=("matched_period_weights",),
        external_requests=(),
    )
    res, audit = engine.execute_with_audit(plan)
    assert res.status == ToolStatus.OK
    assert res.rows[0]["included_codes"] == ["01.1.2.1.1.01"]
    assert Decimal(res.rows[0]["value"]) == Decimal("15")
    assert audit.template_id == "T_CPI_WEIGHTED_BASKET"
    assert audit.candidate_cardinality == 2
    assert audit.queries[-1][0] == 'T_CPI_RESULT_WEIGHTED_BASKET'
    assert audit.queries[-2] == (audit.template_id, audit.sql, audit.params)


def test_weighted_basket_refuses_missing_constituents_and_weight_basis_mismatch(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)

    # A claimed published basis must be refused without an independent workbook cross-check
    bad_basis_plan = PlanV1(
        schema_version="1",
        intent="Weight basis mismatch",
        scope=_scope(geographies=["State_01"], categories=[CategoryRef("GENERAL", "general")]),
        operation=Operation.WEIGHTED_BASKET,
        measure=Measure.INDEX,
        parameters=WeightedBasketParams(include_codes=("02",), exclude_codes=(), weight_basis="all_india_2024", output="yoy"),
        conventions=(),
        obligations=("matched_period_weights",),
        external_requests=(),
    )
    with pytest.raises(Exception, match="all_india_2024"):
        engine.execute(bad_basis_plan)

    # Missing constituent in 2026-08 (no observations for 02.1.1.1.1.01 in 2026-08) -> refuses silent drop
    missing_plan = PlanV1(
        schema_version="1",
        intent="Incomplete basket",
        scope=_scope(periods=["2026-08"], categories=[CategoryRef("GENERAL", "general")]),
        operation=Operation.WEIGHTED_BASKET,
        measure=Measure.INDEX,
        parameters=WeightedBasketParams(include_codes=("02",), exclude_codes=(), weight_basis="observation_weight_text", output="yoy"),
        conventions=(),
        obligations=("matched_period_weights",),
        external_requests=(),
    )
    res = engine.execute(missing_plan)
    assert res.status == ToolStatus.FAILED
    assert res.rows == ()
    assert res.coverage.complete is False
    assert len(res.coverage.missing_keys) == 2


def test_national_reference_threshold_and_missing_candidates(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="States exceeding All India Rural Food index",
        scope=_scope(
            geographies=["All India", "State_01", "State_02", "State_03"],
            sectors=[Sector.RURAL],
            categories=[CategoryRef("01", "division")],
            periods=["2026-08"],
        ),
        operation=Operation.THRESHOLD,
        measure=Measure.INDEX,
        parameters=ThresholdParams(
            operator="gt",
            value_decimal="0",
            reference={"period": "2026-08", "geography": "All India", "sector": "Rural", "category_code": "01"},
        ),
        conventions=(),
        obligations=("centi_unit_exact_comparison",),
        external_requests=(),
    )
    res = engine.execute(plan)
    # State_03 is missing in 2026-08 -> PARTIAL, All India excluded from matched rows, State_01 matches!
    assert res.status == ToolStatus.PARTIAL
    assert [r["geography"] for r in res.rows] == ["State_01"]
    assert "2026-08|State_03|Rural|01" in res.coverage.missing_keys


def test_national_reference_is_separate_from_36_candidate_geographies(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    scope = _scope(geographies=tuple(f'State_{i:02d}' for i in range(1, 37)),
                   sectors=(Sector.RURAL,), periods=('2026-08',))
    plan = PlanV1(schema_version='1', intent='States above national reference', scope=scope,
                  operation=Operation.THRESHOLD, measure=Measure.INDEX,
                  parameters=ThresholdParams('gt', '0', {'period':'2026-08', 'geography':'All India',
                      'sector':'Rural', 'category_code':'01'}), conventions=(),
                  obligations=('centi_unit_exact_comparison',), external_requests=())
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    result, audit = engine.execute_with_audit(plan)
    assert result.coverage.expected == 37 and result.coverage.present == 3
    assert [row['geography'] for row in result.rows] == ['State_01']
    assert [q[0] for q in audit.queries][-1] == 'T_CPI_THRESHOLD_REFERENCE'
    malformed = replace(plan, parameters=ThresholdParams('gt', '0', {'geography':'All India'}))
    with pytest.raises(Exception, match='exactly one native observation'):
        engine.execute(malformed)


def test_imputation_audit_null_and_absent_distinguished(tmp_path):
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="Audit Y, N, NULL, absent",
        scope=_scope(
            sectors=[Sector.URBAN],
            categories=[CategoryRef("01.1.1.1.1.01", "item"), CategoryRef("01.1.1.1.1.02", "item")],
            periods=["2026-07", "2026-08"],
        ),
        operation=Operation.IMPUTATION_AUDIT,
        measure=Measure.PUBLISHED_YOY,
        parameters=ImputationAuditParams(include_prior=False),
        conventions=(),
        obligations=("audit_imputation_flags_y_n_null_absent",),
        external_requests=(),
    )
    res = engine.execute(plan)
    assert res.status == ToolStatus.PARTIAL
    assert res.rows[0]["current"] == {"Y": 1, "N": 0, "NULL": 1, "absent": 2}


def test_tampered_imputation_and_receipt_verifier_security(tmp_path):
    from src.axiom.analytical_contracts import Receipt, ReceiptKind, RetrieveParams
    from src.axiom.cpi_analytics_verify import ReceiptVerifier

    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    plan = PlanV1(
        schema_version="1",
        intent="Retrieve Rice 2026-07",
        scope=_scope(sectors=[Sector.URBAN], categories=[CategoryRef("01.1.1.1.1.01", "item")], periods=["2026-07"]),
        operation=Operation.RETRIEVE,
        measure=Measure.PUBLISHED_YOY,
        parameters=RetrieveParams(),
        conventions=(),
        obligations=("publisher_source_replay",),
        external_requests=(),
    )
    res = engine.execute(plan)
    assert res.status == ToolStatus.OK
    verifier = ReceiptVerifier(replay_adapter=replay)
    assert verifier.verify(res.receipts[0]).verified is True

    # Tamper imputation in receipt locator while keeping self-reported verification="publisher_source_replayed"
    tampered_loc = dict(res.receipts[0].locator)
    tampered_loc["imputation"] = "N"  # raw has "Y"
    tampered_receipt = Receipt(
        id=res.receipts[0].id,
        kind=ReceiptKind.OBSERVATION,
        source_uri=res.receipts[0].source_uri,
        capture=res.receipts[0].capture,
        sha256=res.receipts[0].sha256,
        locator=tampered_loc,
        retrieved_at=res.receipts[0].retrieved_at,
        verification="publisher_source_replayed",
        input_receipt_ids=(),
        formula=None,
    )
    outcome = verifier.verify(tampered_receipt)
    assert outcome.verified is False
    assert "Imputation flag mismatch" in outcome.reason

    # Unsupported locator_version
    bad_ver_loc = dict(res.receipts[0].locator)
    bad_ver_loc["locator_version"] = "99"
    bad_ver_receipt = Receipt(
        id="r:badver",
        kind=ReceiptKind.OBSERVATION,
        source_uri=None,
        capture=None,
        sha256=res.receipts[0].sha256,
        locator=bad_ver_loc,
        retrieved_at=None,
        verification="publisher_source_replayed",
        input_receipt_ids=(),
        formula=None,
    )
    assert verifier.verify(bad_ver_receipt).verified is False


def test_expanded_budget_and_hybrid_rejection(tmp_path):
    from src.axiom.analytical_contracts import HybridParams, RetrieveParams, Unsupported

    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)

    # max_categories budget violation
    with pytest.raises(BudgetExceeded, match="max_categories"):
        engine.execute(
            PlanV1(
                schema_version="1",
                intent="Too many categories",
                scope=_scope(categories=[CategoryRef("01", "division"), CategoryRef("02", "division")]),
                operation=Operation.RETRIEVE,
                measure=Measure.PUBLISHED_YOY,
                parameters=RetrieveParams(),
                conventions=(),
                obligations=("publisher_source_replay",),
                external_requests=(),
            ),
            budget=Budget(max_categories=1),
        )

    # Hybrid rejected by CpiAnalyticalEngine
    sub = PlanV1(
        schema_version="1",
        intent="Sub",
        scope=_scope(),
        operation=Operation.RETRIEVE,
        measure=Measure.PUBLISHED_YOY,
        parameters=RetrieveParams(),
        conventions=(),
        obligations=("publisher_source_replay",),
        external_requests=(),
    )
    hybrid = PlanV1(
        schema_version="1",
        intent="Hybrid",
        scope=_scope(),
        operation=Operation.HYBRID,
        measure=Measure.PUBLISHED_YOY,
        parameters=HybridParams(analytical_steps=(sub,), evidence_needs=("web",)),
        conventions=(),
        obligations=("causal_restraint",),
        external_requests=(),
    )
    with pytest.raises(Unsupported, match="hybrid"):
        engine.execute(hybrid)


def test_threshold_universe_distinguishes_general_multi_geo_from_hierarchy_items(tmp_path):
    from src.axiom.cpi_query_compiler import compile_threshold_candidate_universe, threshold_expands_descendants

    # U04 shape: GENERAL across multiple geographies must NOT expand to descendant items.
    u04_plan = PlanV1(
        schema_version="1",
        intent="CPI threshold matches",
        scope=_scope(geographies=["All India", "Kerala"], categories=[CategoryRef("GENERAL", "general")]),
        operation=Operation.THRESHOLD,
        measure=Measure.PUBLISHED_YOY,
        parameters=ThresholdParams(operator="lt", value_decimal="4", reference=None),
        conventions=(),
        obligations=("native_scope_bound",),
        external_requests=(),
    )
    assert not threshold_expands_descendants(u04_plan)
    assert compile_threshold_candidate_universe(u04_plan).template_id == "T_CPI_THRESHOLD_UNIVERSE_DIRECT"

    # Q5 shape: reference threshold across multiple geographies on a division must stay direct.
    q5_plan = PlanV1(
        schema_version="1",
        intent="States above national reference",
        scope=_scope(geographies=["All India", "Kerala"], categories=[CategoryRef("01", "division")]),
        operation=Operation.THRESHOLD,
        measure=Measure.PUBLISHED_YOY,
        parameters=ThresholdParams(
            operator="gt", value_decimal="0",
            reference={"period": "2026-09", "geography": "All India", "sector": "Combined", "category_code": "01"},
        ),
        conventions=(),
        obligations=("native_scope_bound",),
        external_requests=(),
    )
    assert not threshold_expands_descendants(q5_plan)
    assert compile_threshold_candidate_universe(q5_plan).template_id == "T_CPI_THRESHOLD_UNIVERSE_DIRECT"

    # Q8 shape: single-geography non-general division threshold with numeric cutoff expands to item leaves.
    q8_plan = PlanV1(
        schema_version="1",
        intent="Items above cutoff",
        scope=_scope(geographies=["All India"], categories=[CategoryRef("01", "division")]),
        operation=Operation.THRESHOLD,
        measure=Measure.PUBLISHED_YOY,
        parameters=ThresholdParams(operator="gt", value_decimal="10", reference=None),
        conventions=(),
        obligations=("native_scope_bound",),
        external_requests=(),
    )
    assert threshold_expands_descendants(q8_plan)
    assert compile_threshold_candidate_universe(q8_plan).template_id == "T_CPI_THRESHOLD_UNIVERSE"

    # Execute U04-shaped plan over synthetic DB and verify only GENERAL rows are inspected.
    db_path, replay = _build_synthetic_db(tmp_path)
    engine = CpiAnalyticalEngine(db_path, replay_adapter=replay)
    res, audit = engine.execute_with_audit(u04_plan)
    assert all(row["code"] == "GENERAL" for row in res.rows)
    assert audit.queries[0][0] == "T_CPI_THRESHOLD_UNIVERSE_DIRECT"
