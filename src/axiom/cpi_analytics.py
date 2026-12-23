"""Deterministic, source-replayed CPI analytical engine implementing CpiAnalyticalEngineProtocol."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
import operator as op_mod
from pathlib import Path
from time import monotonic
from typing import Any

from src.axiom.analytical_contracts import (
    Budget,
    BudgetTracker,
    CompareParams,
    ContractError,
    Coverage,
    CpiAnalyticalEngineProtocol,
    HierarchyCountParams,
    ImputationAuditParams,
    Measure,
    Operation,
    PlanV1,
    QuarterlyYoyParams,
    RankParams,
    Receipt,
    ReceiptKind,
    SCHEMA_VERSION,
    ThresholdParams,
    ToolResult,
    ToolStatus,
    Unsupported,
    WeightedBasketParams,
)
from src.axiom.cpi_analytics_verify import (
    LOCATOR_VERSION,
    SourceReplayAdapter,
    centi_to_decimal,
    make_observation_receipt,
    parse_positive_weight,
    replay_compare,
    replay_quarter_mean_yoy,
    replay_quarter_ratio_yoy,
    replay_weighted_index,
    replay_weighted_yoy,
)
from src.axiom.cpi_query_compiler import (
    compile_plan,
    compile_result_query,
    compile_threshold_candidate_universe,
    compile_threshold_reference,
    compile_weighted_basket_observations,
    compile_weighted_result_query,
    execute_compiled,
    open_readonly_cpi,
    quarter_months,
    shift_period,
)
from src.discovery.fixtures import STORE as DEFAULT_CPI_DB


_THRESHOLD_OPS = {
    "gt": op_mod.gt,
    "lt": op_mod.lt,
    "gte": op_mod.ge,
    "lte": op_mod.le,
}


@dataclass(frozen=True)
class AuditRecord:
    """Additive internal SQL audit record (does not alter ToolResult or shared contracts)."""

    template_id: str
    sql: str
    params: tuple[Any, ...]
    duration_ms: float
    candidate_cardinality: int
    returned_rows: int
    coverage: Coverage
    queries: tuple[tuple[str, str, tuple[Any, ...]], ...] = ()


class CpiAnalyticalEngine(CpiAnalyticalEngineProtocol):
    """Read-only SQLite CPI analytical executor with full operand replay and Decimal verification."""

    def __init__(self, db_path: str | Path | None = None, *, replay_adapter: SourceReplayAdapter | None = None):
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_CPI_DB
        self.replay = replay_adapter or SourceReplayAdapter()

    def execute(self, plan: PlanV1, *, budget: Budget | None = None) -> ToolResult:
        result, _ = self.execute_with_audit(plan, budget=budget)
        return result

    def execute_with_audit(self, plan: PlanV1, *, budget: Budget | None = None) -> tuple[ToolResult, AuditRecord]:
        if not isinstance(plan, PlanV1):
            raise ContractError("CpiAnalyticalEngine.execute requires a validated PlanV1.")
        budget = budget or Budget()
        BudgetTracker(budget).check_scope(plan.scope)
        if plan.operation == Operation.HYBRID:
            raise Unsupported("CpiAnalyticalEngine does not execute hybrid plans directly.")

        started = monotonic()
        compiled = compile_plan(plan, budget=budget)
        resolved_leaves: tuple[str, ...] = ()
        threshold_universe: tuple[str, ...] | None = None
        queries: list[tuple[str, str, tuple[Any, ...]]] = []

        with open_readonly_cpi(self.db_path, timeout_s=budget.sql_timeout_s) as conn:
            def audited(query):
                queries.append((query.template_id, query.sql, query.params))
                return execute_compiled(conn, query)
            if plan.operation == Operation.WEIGHTED_BASKET:
                leaf_rows = audited(compiled)
                resolved_leaves = tuple(r["code"] for r in leaf_rows)
                if (plan.parameters.weight_basis == 'published_workbook_scoped_subclass_share_2024'
                        and set(resolved_leaves) != set(plan.parameters.include_codes)):
                    raise Unsupported('The requested subclass basket is not completely bound.')
                compiled = compile_weighted_basket_observations(plan, resolved_leaves, budget=budget)
            elif plan.operation == Operation.THRESHOLD:
                uni_query = compile_threshold_candidate_universe(plan, budget=budget)
                threshold_universe = tuple(r["code"] for r in audited(uni_query))
            raw_rows = [dict(r) for r in audited(compiled)]
            if plan.operation == Operation.THRESHOLD and plan.parameters.reference is not None:
                ref = plan.parameters.reference
                ref_query = compile_threshold_reference(plan, budget=budget)
                if ref['geography'] not in plan.scope.geographies:
                    raw_rows.extend(dict(r) for r in audited(ref_query))
                    if len(raw_rows) > budget.max_rows:
                        raise BudgetExceeded('max_rows', budget.max_rows, len(raw_rows))

        duration_ms = round((monotonic() - started) * 1000.0, 3)

        if plan.operation == Operation.HIERARCHY_COUNT:
            res = self._exec_hierarchy_count(plan, raw_rows)
            if res.status == ToolStatus.OK:
                self._verify_result_sql(plan, compiled, res, budget, queries)
            return res, AuditRecord(
                template_id=compiled.template_id,
                sql=compiled.sql,
                params=compiled.params,
                duration_ms=duration_ms,
                candidate_cardinality=res.coverage.expected,
                returned_rows=len(res.rows),
                coverage=res.coverage,
                queries=tuple(queries),
            )

        # Fail closed on duplicate observation keys.
        by_key: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        duplicates: list[str] = []
        for row in raw_rows:
            key = (row["period"], row["geography"], row["sector"], row["category_code"])
            if key in by_key:
                duplicates.append("|".join(key))
            else:
                by_key[key] = row

        if duplicates:
            cov = Coverage(
                expected=len(raw_rows),
                present=len(by_key),
                missing_keys=(),
                null_values=0,
                duplicate_keys=tuple(sorted(set(duplicates))),
                complete=False,
                truncated=False,
            )
            res = ToolResult(
                schema_version=SCHEMA_VERSION,
                status=ToolStatus.FAILED,
                rows=(),
                units="",
                coverage=cov,
                receipts=(),
                warnings=("Duplicate observation keys encountered; failing closed.",),
            )
            return res, AuditRecord(
                template_id=compiled.template_id,
                sql=compiled.sql,
                params=compiled.params,
                duration_ms=duration_ms,
                candidate_cardinality=len(raw_rows),
                returned_rows=0,
                coverage=cov,
                queries=tuple(queries),
            )

        if plan.operation == Operation.RETRIEVE:
            res = self._exec_retrieve(plan, raw_rows, by_key)
        elif plan.operation == Operation.RANK:
            res = self._exec_rank(plan, raw_rows, by_key)
        elif plan.operation == Operation.THRESHOLD:
            assert threshold_universe is not None
            res = self._exec_threshold(plan, raw_rows, by_key, threshold_universe)
        elif plan.operation == Operation.COMPARE:
            res = self._exec_compare(plan, raw_rows, by_key)
        elif plan.operation == Operation.WEIGHTED_BASKET:
            res = self._exec_weighted_basket(plan, raw_rows, by_key, resolved_leaves)
        elif plan.operation == Operation.QUARTERLY_YOY:
            res = self._exec_quarterly_yoy(plan, raw_rows, by_key)
        elif plan.operation == Operation.IMPUTATION_AUDIT:
            res = self._exec_imputation_audit(plan, raw_rows, by_key)
        else:
            raise Unsupported(f"Unsupported operation: {plan.operation}")

        if (res.status == ToolStatus.OK and plan.operation in {Operation.RANK, Operation.THRESHOLD, Operation.COMPARE, Operation.QUARTERLY_YOY}
                or plan.operation == Operation.IMPUTATION_AUDIT and res.status in {ToolStatus.OK, ToolStatus.PARTIAL}):
            self._verify_result_sql(plan, compiled, res, budget, queries, raw_rows)

        if res.status == ToolStatus.OK and plan.operation == Operation.WEIGHTED_BASKET:
            self._verify_weighted_result_sql(plan, compiled, res, budget, queries, raw_rows)

        audit = AuditRecord(
            template_id=compiled.template_id,
            sql=compiled.sql,
            params=compiled.params,
            duration_ms=duration_ms,
            candidate_cardinality=res.coverage.expected,
            returned_rows=len(res.rows),
            coverage=res.coverage,
            queries=tuple(queries),
        )
        return res, audit

    def _verify_weighted_result_sql(self, plan, operands, result, budget, queries, source_rows):
        workbook = {receipt.locator['code']: Decimal(receipt.locator['weight_text'])
                    for receipt in result.receipts if receipt.verification == 'publisher_workbook_loaded'}
        weights = [workbook[row['category_code']] if workbook else parse_positive_weight(row['weight_text'])
                   for row in source_rows]
        # Split exact scaled weights into integer limbs so even full-precision
        # workbook weights fit SQLite SUM without conversion to binary floats.
        places = max(0, max(-value.as_tuple().exponent for value in weights))
        if places > 60 or any(value.adjusted() > 30 for value in weights):
            return
        scale = 10 ** places
        ratios = [value.as_integer_ratio() for value in weights]
        units = [numerator * (scale // denominator) for numerator, denominator in ratios]
        limb_base = 10**8
        limbs = (len(str(max(units))) + 7) // 8
        bindings = [
            (row['period'], row['category_code'], limb, (weight // limb_base**limb) % limb_base)
            for row, weight in zip(source_rows, units) for limb in range(limbs)
        ]
        if (len(bindings) > 7000 or
                limb_base * sum(abs(row['index_centi']) for row in source_rows) >= 2**63):
            return
        query = compile_weighted_result_query(plan, operands, bindings, budget=budget)
        sql_rows = defaultdict(list)
        with open_readonly_cpi(self.db_path, timeout_s=budget.sql_timeout_s) as db:
            for row in execute_compiled(db, query):
                sql_rows[row['period']].append(row)
        for row in result.rows:
            def index_at(period):
                parts = sql_rows.get(period, ())
                if len(parts) != limbs or any(part['matched_count'] != row['resolved_leaf_count'] for part in parts):
                    raise ContractError('Result SQL has incomplete weighted basket operands.')
                numerator = sum(part['weighted_centi_sum'] * limb_base**part['limb'] for part in parts)
                denominator = sum(part['weight_units'] * limb_base**part['limb'] for part in parts)
                return Decimal(numerator) / Decimal(denominator * 100)
            current = index_at(row['period'])
            prior = index_at(row['prior_period']) if row['prior_period'] else None
            value = replay_weighted_yoy(current, prior) if prior is not None else current
            expected = tuple(Decimal(str(row[key])) if row[key] is not None else None
                             for key in ('basket_index', 'prior_basket_index', 'value'))
            # Decimal replay rounds intermediate products and running sums.
            # Compare at ten decimal places, finer than the public replay
            # tolerance, while preserving the exact SQL operands in the audit.
            if any((actual is None) != (replayed is None) or
                   (actual is not None and abs(actual - replayed) > Decimal('1e-10'))
                   for actual, replayed in zip((current, prior, value), expected)):
                raise ContractError('Result SQL disagrees with the replayed weighted basket.')
        queries.append((query.template_id, query.sql, query.params))

    def _verify_result_sql(self, plan, operands, result, budget, queries, source_rows=()):
        """Cross-check executable integer result SQL against the independently replayed result."""
        if plan.operation == Operation.COMPARE and any(
                abs(Decimal(str(row[key])) * 100) >= 2**62
                for row in result.rows for key in ('left_value','right_value')):
            return  # SQLite integer subtraction could overflow; retain Decimal replay only.
        if plan.operation == Operation.QUARTERLY_YOY and any(
                row[field] is not None and abs(row[field]) >= 2**60
                for row in source_rows for field in ('index_centi','yoy_centi')):
            return  # Integer quarter sums could overflow; retain Decimal replay only.
        query = compile_result_query(plan, operands, budget=budget)
        if query is None:
            return
        with open_readonly_cpi(self.db_path, timeout_s=budget.sql_timeout_s) as db:
            sql_rows = [dict(row) for row in execute_compiled(db, query)]
        queries.append((query.template_id, query.sql, query.params))
        if plan.operation == Operation.HIERARCHY_COUNT:
            expected = sorted((r['root_code'],r['root_label'],r['distinct_count']) for r in result.rows)
            actual = sorted((r['root_code'],r['root_label'],r['distinct_count']) for r in sql_rows)
        elif plan.operation in (Operation.RANK, Operation.THRESHOLD):
            def key(row, rank=False):
                values = (row['period'],row['geography'],row['sector'],row['code'],
                          Decimal(str(row['value'])) * 100)
                return (row['rank'], *values) if rank else values
            rank = plan.operation == Operation.RANK
            expected = [key(r,rank) for r in result.rows]
            actual = [((r['result_rank'],) if rank else ()) +
                      (r['period'],r['geography'],r['sector'],r['category_code'],Decimal(r['value_centi']))
                      for r in sql_rows]
        elif plan.operation == Operation.IMPUTATION_AUDIT:
            def counts(row, prefix):
                return (row[prefix+'_yes'],row[prefix+'_no'],row[prefix+'_null'],row[prefix+'_absent'])
            expected = []
            for row in result.rows[0]['grouped']:
                values = (row['quarter'],row['geography'],row['sector'],row['code'],
                          tuple(row['current'][k] for k in ('Y','N','NULL','absent')))
                if plan.parameters.include_prior:
                    values += (tuple(row['prior'][k] for k in ('Y','N','NULL','absent')),)
                expected.append(values)
            actual = []
            for row in sql_rows:
                values = (row['quarter'],row['geography'],row['sector'],row['code'],counts(row,'current'))
                if plan.parameters.include_prior: values += (counts(row,'prior'),)
                actual.append(values)
        elif plan.operation == Operation.QUARTERLY_YOY:
            expected = [(r['quarter'],r['geography'],r['sector'],r['code'],Decimal(str(r['value'])))
                        for r in result.rows]
            actual = []
            ratio = plan.parameters.method == 'ratio_of_quarter_mean_indices'
            for row in sql_rows:
                if row['current_count'] != 3 or (ratio and row['prior_count'] != 3):
                    raise ContractError('Result SQL has incomplete quarterly operands.')
                current = (Decimal(row['current_sum_centi']) / 100) / 3
                if ratio:
                    prior = (Decimal(row['prior_sum_centi']) / 100) / 3
                    if prior <= 0: raise ContractError('Result SQL has a non-positive prior quarter.')
                    value = (current / prior - 1) * 100
                else:
                    value = current
                actual.append((row['quarter'],row['geography'],row['sector'],row['category_code'],value))
        else:
            dimension = plan.parameters.dimension
            fields = {'sector':('period','geography','category_code'),
                      'geography':('period','sector','category_code'),
                      'category':('period','geography','sector')}[dimension]
            expected = sorted((tuple(r['slice']), Decimal(str(r['left_value']))*100,
                               Decimal(str(r['right_value']))*100, Decimal(str(r['difference']))*100)
                              for r in result.rows)
            actual = sorted((tuple(r[f] for f in fields), Decimal(r['left_centi']),
                             Decimal(r['right_centi']), Decimal(r['difference_centi'])) for r in sql_rows)
        if actual != expected:
            raise ContractError('Result-level SQL disagrees with the replayed analytical result.')

    def _replay_all(
        self, rows: list[dict[str, Any]], *, check_weight: bool = True, weight_basis: str | None = None
    ) -> tuple[list[Receipt], list[str], bool]:
        receipts: list[Receipt] = []
        warnings: list[str] = []
        all_ok = True
        unknown_vintages = 0
        for row in rows:
            if row.get("release_status") == "unknown":
                unknown_vintages += 1
            outcome = self.replay.verify_observation(row, check_weight=check_weight)
            if not outcome.verified:
                all_ok = False
                warnings.append(
                    f"Replay failed for {row['period']}|{row['geography']}|{row['sector']}|{row['category_code']}: {outcome.reason}"
                )
            receipts.append(make_observation_receipt(row, outcome))
            if weight_basis is not None:
                receipts.append(make_observation_receipt(row, outcome, kind=ReceiptKind.WEIGHT, weight_basis=weight_basis))
        if unknown_vintages:
            warnings.append(f"{unknown_vintages} observation(s) have release_status='unknown' (no press-release vintage entry).")
        return receipts, warnings, all_ok

    @staticmethod
    def _measure_field(measure: Measure) -> tuple[str, str]:
        if measure == Measure.INDEX:
            return "index_centi", "index_point"
        return "yoy_centi", "percent_yoy"

    def _expected_keys_for_scope(
        self, plan: PlanV1, periods: tuple[str, ...] | None = None, codes: tuple[str, ...] | None = None
    ) -> list[tuple[str, str, str, str]]:
        scope = plan.scope
        ps = periods if periods is not None else scope.periods
        cs = codes if codes is not None else tuple(c.code for c in scope.categories)
        return [
            (p, g, s.value, c)
            for p in ps
            for g in scope.geographies
            for s in scope.sectors
            for c in cs
        ]

    def _exec_hierarchy_count(self, plan: PlanV1, raw_rows: list[dict[str, Any]]) -> ToolResult:
        assert isinstance(plan.parameters, HierarchyCountParams)
        grouped: dict[str, dict[str, Any]] = {
            code: {"root_code": code, "root_label": None, "descendant_level": plan.parameters.descendant_level, "codes": set()}
            for code in plan.parameters.root_codes
        }
        for row in raw_rows:
            rc = row["root_code"]
            if rc in grouped:
                grouped[rc]["root_label"] = row["root_label"]
                grouped[rc]["codes"].add(row["descendant_code"])

        out_rows = []
        missing_roots = []
        for code in plan.parameters.root_codes:
            entry = grouped[code]
            codes_sorted = sorted(entry["codes"])
            if not codes_sorted and entry["root_label"] is None:
                missing_roots.append(code)
            out_rows.append({
                "root_code": code,
                "root_label": entry["root_label"],
                "descendant_level": entry["descendant_level"],
                "distinct_count": len(codes_sorted),
                "descendant_codes": codes_sorted,
            })

        complete = len(missing_roots) == 0
        cov = Coverage(
            expected=len(plan.parameters.root_codes),
            present=len(plan.parameters.root_codes) - len(missing_roots),
            missing_keys=tuple(missing_roots),
            null_values=0,
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        receipt = Receipt(
            id=f"meta:hierarchy:{plan.parameters.descendant_level}",
            kind=ReceiptKind.CALCULATION,
            source_uri=None,
            capture=plan.scope.capture,
            sha256=None,
            locator={
                "locator_version": LOCATOR_VERSION,
                "root_codes": list(plan.parameters.root_codes),
                "descendant_level": plan.parameters.descendant_level,
            },
            retrieved_at=None,
            verification="native_recursive_distinct_code_count",
            input_receipt_ids=(),
            formula=f"COUNT(DISTINCT code) WHERE level={plan.parameters.descendant_level}",
        )
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=ToolStatus.OK if complete else ToolStatus.PARTIAL,
            rows=tuple(out_rows),
            units="count",
            coverage=cov,
            receipts=(receipt,),
            warnings=tuple(f"Root code {c!r} not found." for c in missing_roots),
        )

    def _exec_retrieve(
        self, plan: PlanV1, raw_rows: list[dict[str, Any]], by_key: dict[tuple[str, str, str, str], dict[str, Any]]
    ) -> ToolResult:
        centi_field, units = self._measure_field(plan.measure)
        expected_keys = self._expected_keys_for_scope(plan)
        missing = ["|".join(k) for k in expected_keys if k not in by_key]
        nulls = sum(1 for r in raw_rows if r[centi_field] is None)
        receipts, warnings, replay_ok = self._replay_all(raw_rows)

        out_rows = []
        for r in raw_rows:
            val = centi_to_decimal(r[centi_field])
            out_rows.append({
                "period": r["period"],
                "geography": r["geography"],
                "sector": r["sector"],
                "code": r["category_code"],
                "category": r["category_label"],
                "level": r["category_level"],
                "value": val,
                "imputation": r["imputation"],
                "release_status": r["release_status"],
            })

        complete = len(missing) == 0 and nulls == 0 and replay_ok
        status = ToolStatus.OK if complete else (ToolStatus.PARTIAL if raw_rows else ToolStatus.FAILED)
        cov = Coverage(
            expected=len(expected_keys),
            present=len(raw_rows),
            missing_keys=tuple(missing),
            null_values=nulls,
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=status,
            rows=tuple(out_rows),
            units=units,
            coverage=cov,
            receipts=tuple(receipts),
            warnings=tuple(warnings),
        )

    def _exec_rank(
        self, plan: PlanV1, raw_rows: list[dict[str, Any]], by_key: dict[tuple[str, str, str, str], dict[str, Any]]
    ) -> ToolResult:
        assert isinstance(plan.parameters, RankParams)
        centi_field, units = self._measure_field(plan.measure)
        expected_keys = self._expected_keys_for_scope(plan)
        missing = ["|".join(k) for k in expected_keys if k not in by_key]
        null_rows = [r for r in raw_rows if r[centi_field] is None]
        eligible = [r for r in raw_rows if r[centi_field] is not None]

        receipts, warnings, replay_ok = self._replay_all(raw_rows)
        if null_rows:
            warnings.append(f"{len(null_rows)} candidate row(s) had NULL {centi_field} and were excluded from ranking.")

        reverse = plan.parameters.direction == "desc"
        eligible.sort(key=lambda r: (
            -r[centi_field] if reverse else r[centi_field],
            r["geography"],
            r["period"],
            r["sector"],
            r["category_code"],
        ))

        ranked_rows = []
        prev_val = None
        current_rank = 0
        for idx, r in enumerate(eligible, start=1):
            val_centi = r[centi_field]
            if prev_val is None or val_centi != prev_val:
                current_rank = idx
                prev_val = val_centi
            if current_rank <= plan.parameters.n:
                ranked_rows.append({
                    "rank": current_rank,
                    "period": r["period"],
                    "geography": r["geography"],
                    "sector": r["sector"],
                    "code": r["category_code"],
                    "category": r["category_label"],
                    "value": centi_to_decimal(val_centi),
                    "imputation": r["imputation"],
                    "release_status": r["release_status"],
                })

        complete = len(missing) == 0 and len(null_rows) == 0 and replay_ok
        calc_receipt = Receipt(
            id=f"calc:rank:{plan.parameters.direction}:{plan.parameters.n}",
            kind=ReceiptKind.CALCULATION,
            source_uri=None,
            capture=plan.scope.capture,
            sha256=None,
            locator={
                "locator_version": LOCATOR_VERSION,
                "n": plan.parameters.n,
                "direction": plan.parameters.direction,
                "tie_policy": plan.parameters.tie_policy,
            },
            retrieved_at=None,
            verification="independent_competition_rank_replay" if replay_ok else "replay_incomplete",
            input_receipt_ids=tuple(rec.id for rec in receipts),
            formula=f"competition_rank({centi_field}, {plan.parameters.direction}) <= {plan.parameters.n}",
        )
        receipts.append(calc_receipt)

        cov = Coverage(
            expected=len(expected_keys),
            present=len(raw_rows),
            missing_keys=tuple(missing),
            null_values=len(null_rows),
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        status = ToolStatus.OK if complete else (ToolStatus.PARTIAL if ranked_rows else ToolStatus.FAILED)
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=status,
            rows=tuple(ranked_rows),
            units=units,
            coverage=cov,
            receipts=tuple(receipts),
            warnings=tuple(warnings),
        )

    def _exec_threshold(
        self,
        plan: PlanV1,
        raw_rows: list[dict[str, Any]],
        by_key: dict[tuple[str, str, str, str], dict[str, Any]],
        candidate_codes: tuple[str, ...],
    ) -> ToolResult:
        assert isinstance(plan.parameters, ThresholdParams)
        centi_field, units = self._measure_field(plan.measure)
        op_fn = _THRESHOLD_OPS[plan.parameters.operator]

        expected_keys = self._expected_keys_for_scope(plan, codes=candidate_codes)
        missing = ["|".join(k) for k in expected_keys if k not in by_key]

        ref = plan.parameters.reference
        reference_row = None
        if isinstance(ref, dict) and {"period", "geography", "sector", "category_code"} <= set(ref):
            ref_key = (ref["period"], ref["geography"], ref["sector"], ref["category_code"])
            if ref_key not in expected_keys:
                expected_keys.append(ref_key)
                if ref_key not in by_key:
                    missing.append('|'.join(ref_key))
            reference_row = by_key.get(ref_key)
            if reference_row is None or reference_row[centi_field] is None:
                all_missing = list(dict.fromkeys([*missing, "|".join(ref_key)]))
                cov = Coverage(len(expected_keys), len(raw_rows), tuple(all_missing), 0, (), False, False)
                return ToolResult(
                    schema_version=SCHEMA_VERSION,
                    status=ToolStatus.PARTIAL,
                    rows=(),
                    units=units,
                    coverage=cov,
                    receipts=(),
                    warnings=(f"Reference row {'|'.join(ref_key)} is missing or null.",),
                )
            cutoff_centi = Decimal(reference_row[centi_field])
        else:
            threshold = Decimal(plan.parameters.value_decimal)
            parts = threshold.as_tuple()
            cutoff_centi = Decimal((parts.sign, parts.digits, parts.exponent + 2))

        receipts, warnings, replay_ok = self._replay_all(raw_rows)
        null_rows = [r for r in raw_rows if r[centi_field] is None]
        if null_rows:
            warnings.append(f"{len(null_rows)} candidate row(s) had NULL {centi_field} and were excluded.")

        matched_rows = []
        for r in raw_rows:
            if reference_row is not None and r["observation_id"] == reference_row["observation_id"]:
                continue
            if r[centi_field] is None:
                continue
            if op_fn(Decimal(r[centi_field]), cutoff_centi):
                matched_rows.append({
                    "period": r["period"],
                    "geography": r["geography"],
                    "sector": r["sector"],
                    "code": r["category_code"],
                    "category": r["category_label"],
                    "level": r["category_level"],
                    "value": centi_to_decimal(r[centi_field]),
                    "cutoff_value": (cutoff_centi / Decimal(100) if reference_row is not None
                                     else Decimal(plan.parameters.value_decimal)),
                    "imputation": r["imputation"],
                    "release_status": r["release_status"],
                })

        direction = -1 if plan.parameters.operator in ('gt','gte') else 1
        matched_rows.sort(key=lambda r: (r['period'], direction * r['value'],
                                         r['geography'], r['sector'], r['code']))

        complete = len(missing) == 0 and len(null_rows) == 0 and replay_ok and len(expected_keys) > 0
        calc_receipt = Receipt(
            id=f"calc:threshold:{plan.parameters.operator}",
            kind=ReceiptKind.CALCULATION,
            source_uri=None,
            capture=plan.scope.capture,
            sha256=None,
            locator={
                "locator_version": LOCATOR_VERSION,
                "operator": plan.parameters.operator,
                "cutoff_centi": str(cutoff_centi),
            },
            retrieved_at=None,
            verification="centi_unit_exact_threshold_replay" if replay_ok else "replay_incomplete",
            input_receipt_ids=tuple(rec.id for rec in receipts),
            formula=f"{centi_field} {plan.parameters.operator} {cutoff_centi}",
        )
        receipts.append(calc_receipt)
        cov = Coverage(
            expected=len(expected_keys),
            present=len(raw_rows),
            missing_keys=tuple(missing),
            null_values=len(null_rows),
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=ToolStatus.OK if complete else (ToolStatus.PARTIAL if raw_rows else ToolStatus.FAILED),
            rows=tuple(matched_rows),
            units=units,
            coverage=cov,
            receipts=tuple(receipts),
            warnings=tuple(warnings),
        )

    def _exec_compare(
        self, plan: PlanV1, raw_rows: list[dict[str, Any]], by_key: dict[tuple[str, str, str, str], dict[str, Any]]
    ) -> ToolResult:
        assert isinstance(plan.parameters, CompareParams)
        centi_field, _ = self._measure_field(plan.measure)
        diff_units = "index_point" if plan.measure == Measure.INDEX else "percentage_point"
        dim = plan.parameters.dimension
        left_val_key = plan.parameters.left
        right_val_key = plan.parameters.right

        if dim == "sector":
            slices = [(p, g, c.code) for p in plan.scope.periods for g in plan.scope.geographies for c in plan.scope.categories]
            expected = len(slices) * 2
            key_pair = lambda sl: ((sl[0], sl[1], left_val_key, sl[2]), (sl[0], sl[1], right_val_key, sl[2]))
        elif dim == "geography":
            slices = [(p, s.value, c.code) for p in plan.scope.periods for s in plan.scope.sectors for c in plan.scope.categories]
            expected = len(slices) * 2
            key_pair = lambda sl: ((sl[0], left_val_key, sl[1], sl[2]), (sl[0], right_val_key, sl[1], sl[2]))
        else:
            slices = [(p, g, s.value) for p in plan.scope.periods for g in plan.scope.geographies for s in plan.scope.sectors]
            expected = len(slices) * 2
            key_pair = lambda sl: ((sl[0], sl[1], sl[2], left_val_key), (sl[0], sl[1], sl[2], right_val_key))

        used_rows: list[dict[str, Any]] = []
        missing_keys: list[str] = []
        null_count = 0
        pairs_to_compute: list[tuple[tuple[str, ...], dict[str, Any], dict[str, Any]]] = []
        for sl in slices:
            lk, rk = key_pair(sl)
            lr, rr = by_key.get(lk), by_key.get(rk)
            if lr is None:
                missing_keys.append("|".join(lk))
            if rr is None:
                missing_keys.append("|".join(rk))
            if lr is not None:
                used_rows.append(lr)
                if lr[centi_field] is None:
                    null_count += 1
            if rr is not None:
                used_rows.append(rr)
                if rr[centi_field] is None:
                    null_count += 1
            if lr is not None and rr is not None and lr[centi_field] is not None and rr[centi_field] is not None:
                pairs_to_compute.append((sl, lr, rr))

        receipts, warnings, replay_ok = self._replay_all(used_rows)
        receipt_by_obs = {r.locator["raw_path"] + "#" + str(r.locator["source_row"]): r.id for r in receipts}

        out_rows = []
        for sl, lr, rr in pairs_to_compute:
            l_dec = centi_to_decimal(lr[centi_field])
            r_dec = centi_to_decimal(rr[centi_field])
            assert l_dec is not None and r_dec is not None
            diff = replay_compare(l_dec, r_dec)
            out_rows.append({
                "slice": sl,
                "dimension": dim,
                "left": left_val_key,
                "right": right_val_key,
                "left_value": l_dec,
                "right_value": r_dec,
                "difference": diff,
                "units": diff_units,
            })
            l_rid = receipt_by_obs.get(lr["raw_path"] + "#" + str(lr["source_row"]), "")
            r_rid = receipt_by_obs.get(rr["raw_path"] + "#" + str(rr["source_row"]), "")
            receipts.append(Receipt(
                id=f"calc:compare:{'|'.join(sl)}",
                kind=ReceiptKind.CALCULATION,
                source_uri=None,
                capture=plan.scope.capture,
                sha256=None,
                locator={"locator_version": LOCATOR_VERSION, "slice": list(sl), "left": left_val_key, "right": right_val_key},
                retrieved_at=None,
                verification="independent_decimal_replay" if replay_ok else "replay_incomplete",
                input_receipt_ids=tuple(x for x in (l_rid, r_rid) if x),
                formula=f"{left_val_key} - {right_val_key}",
            ))

        complete = len(missing_keys) == 0 and null_count == 0 and replay_ok
        cov = Coverage(
            expected=expected,
            present=len(used_rows),
            missing_keys=tuple(missing_keys),
            null_values=null_count,
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=ToolStatus.OK if complete else (ToolStatus.PARTIAL if out_rows else ToolStatus.FAILED),
            rows=tuple(out_rows),
            units=diff_units,
            coverage=cov,
            receipts=tuple(receipts),
            warnings=tuple(warnings),
        )

    def _exec_weighted_basket(
        self,
        plan: PlanV1,
        raw_rows: list[dict[str, Any]],
        by_key: dict[tuple[str, str, str, str], dict[str, Any]],
        target_leaves: tuple[str, ...],
    ) -> ToolResult:
        assert isinstance(plan.parameters, WeightedBasketParams)
        geo = plan.scope.geographies[0]
        sec = plan.scope.sectors[0].value
        want_yoy = plan.parameters.output == "yoy"
        units = "percent_yoy" if want_yoy else "index_point"

        all_periods = list(plan.scope.periods)
        if want_yoy:
            for p in plan.scope.periods:
                prior = shift_period(p, -12)
                if prior not in all_periods:
                    all_periods.append(prior)
        expected_keys = self._expected_keys_for_scope(plan, periods=tuple(sorted(set(all_periods))), codes=target_leaves)
        missing_keys = ["|".join(k) for k in expected_keys if k not in by_key]

        by_period: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
        for r in raw_rows:
            by_period[r["period"]][r["category_code"]] = r

        subclass_basis = plan.parameters.weight_basis == 'published_workbook_scoped_subclass_share_2024'
        workbook_basis = plan.parameters.weight_basis in {'published_workbook_all_india_share_2024',
                                                           'published_workbook_scoped_subclass_share_2024'}
        receipts, warnings, replay_ok = self._replay_all(
            raw_rows, check_weight=True, weight_basis=None if workbook_basis else plan.parameters.weight_basis
        )
        workbook_weights = {}
        if workbook_basis:
            from src.axiom.cpi_workbook_weights import read_workbook_weights
            source = read_workbook_weights(target_leaves, geo, sec, level='sub_class' if subclass_basis else 'item')
            workbook_weights = {item.code:item.all_india_share for item in source.weights}
            for item in source.weights:
                receipts.append(Receipt(
                    id=f'weight:workbook:{geo}:{sec}:{item.code}', kind=ReceiptKind.WEIGHT,
                    source_uri=source.source_uri, capture=plan.scope.capture, sha256=source.sha256,
                    locator={'locator_version':'workbook-1', 'worksheet':'5.3d',
                             'worksheet_rows':list(item.worksheet_rows), 'code':item.code,
                             'worksheet_entries':[list(entry) for entry in item.worksheet_entries],
                             'geography':geo, 'sector':sec, 'basis':plan.parameters.weight_basis,
                             'weight_text':str(item.all_india_share)}, retrieved_at=source.retrieved_at,
                    verification='publisher_workbook_loaded', input_receipt_ids=(), formula=None))
        out_rows = []
        null_count = 0

        for period in plan.scope.periods:
            curr_map = by_period.get(period, {})
            if set(curr_map) != set(target_leaves):
                warnings.append(
                    f"Incomplete basket in {period}: expected {len(target_leaves)} leaf items, found {len(curr_map)}; refusing partial renormalization."
                )
                continue
            if want_yoy:
                prior_period = shift_period(period, -12)
                prior_map = by_period.get(prior_period, {})
                if set(prior_map) != set(target_leaves):
                    warnings.append(
                        f"Incomplete prior basket in {prior_period}: expected {len(target_leaves)} leaf items, found {len(prior_map)}; refusing partial renormalization."
                    )
                    continue
            else:
                prior_period = None
                prior_map = {}

            curr_pairs: list[tuple[Decimal, Decimal]] = []
            prior_pairs: list[tuple[Decimal, Decimal]] = []
            period_valid = True
            for code in target_leaves:
                cr = curr_map[code]
                cw = workbook_weights.get(code) if workbook_basis else parse_positive_weight(cr["weight_text"])
                ci = centi_to_decimal(cr["index_centi"])
                if ci is None:
                    null_count += 1
                    period_valid = False
                    break
                if cw is None:
                    warnings.append(f"Invalid or non-positive weight for {code} in {period}.")
                    period_valid = False
                    break
                curr_pairs.append((cw, ci))
                if want_yoy:
                    pr = prior_map[code]
                    pw = workbook_weights.get(code) if workbook_basis else parse_positive_weight(pr["weight_text"])
                    pi = centi_to_decimal(pr["index_centi"])
                    if pi is None:
                        null_count += 1
                        period_valid = False
                        break
                    if pw is None or pw != cw:
                        warnings.append(f"Weight mismatch or invalid prior weight for {code} between {period} and {prior_period}.")
                        period_valid = False
                        break
                    prior_pairs.append((pw, pi))

            if not period_valid:
                continue

            curr_idx = replay_weighted_index(curr_pairs)
            if want_yoy:
                prior_idx = replay_weighted_index(prior_pairs)
                val = replay_weighted_yoy(curr_idx, prior_idx)
                formula = "(sum(w*idx_t)/sum(w)) / (sum(w*idx_{t-12})/sum(w)) * 100 - 100"
            else:
                prior_idx = None
                val = curr_idx
                formula = "sum(w*idx_t)/sum(w)"

            out_rows.append({
                "period": period,
                "prior_period": prior_period,
                "geography": geo,
                "sector": sec,
                "included_codes": list(target_leaves),
                "excluded_codes": list(plan.parameters.exclude_codes),
                "resolved_leaf_count": len(target_leaves),
                "weight_basis": plan.parameters.weight_basis,
                "weight_sum": sum((w for w, _ in curr_pairs), Decimal(0)),
                "basket_index": curr_idx,
                "prior_basket_index": prior_idx,
                "value": val,
                "units": units,
            })
            receipts.append(Receipt(
                id=f"calc:weighted_basket:{period}",
                kind=ReceiptKind.CALCULATION,
                source_uri=None,
                capture=plan.scope.capture,
                sha256=None,
                locator={
                    "locator_version": LOCATOR_VERSION,
                    "period": period,
                    "leaf_count": len(target_leaves),
                    "exclude_codes": list(plan.parameters.exclude_codes),
                    "weight_basis": plan.parameters.weight_basis,
                },
                retrieved_at=None,
                verification="independent_decimal_replay" if replay_ok else "replay_incomplete",
                input_receipt_ids=tuple(rec.id for rec in receipts if rec.kind in {ReceiptKind.OBSERVATION, ReceiptKind.WEIGHT}),
                formula=formula,
            ))

        complete = len(out_rows) == len(plan.scope.periods) and len(missing_keys) == 0 and null_count == 0 and replay_ok
        cov = Coverage(
            expected=len(expected_keys),
            present=len(raw_rows),
            missing_keys=tuple(missing_keys),
            null_values=null_count,
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=ToolStatus.OK if complete else (ToolStatus.PARTIAL if out_rows else ToolStatus.FAILED),
            rows=tuple(out_rows),
            units=units,
            coverage=cov,
            receipts=tuple(receipts),
            warnings=tuple(warnings),
        )

    def _exec_quarterly_yoy(
        self, plan: PlanV1, raw_rows: list[dict[str, Any]], by_key: dict[tuple[str, str, str, str], dict[str, Any]]
    ) -> ToolResult:
        assert isinstance(plan.parameters, QuarterlyYoyParams)
        method = plan.parameters.method
        is_ratio = method == "ratio_of_quarter_mean_indices"
        centi_field = "index_centi" if is_ratio else "yoy_centi"
        units = "percent_yoy"

        receipts, warnings, replay_ok = self._replay_all(raw_rows)
        receipt_by_obs = {r.locator["raw_path"] + "#" + str(r.locator["source_row"]): r.id for r in receipts}
        out_rows = []
        missing_keys: list[str] = []
        null_count = 0
        expected = 0

        for g in plan.scope.geographies:
            for s in plan.scope.sectors:
                for c in plan.scope.categories:
                    for q in plan.parameters.quarters:
                        ms = quarter_months(q)
                        prior_ms = tuple(shift_period(m, -12) for m in ms) if is_ratio else ()
                        expected += len(ms) + len(prior_ms)
                        curr_vals: list[Decimal] = []
                        prior_vals: list[Decimal] = []
                        input_ids: list[str] = []
                        ok = True
                        for m in ms:
                            row = by_key.get((m, g, s.value, c.code))
                            if row is None:
                                missing_keys.append(f"{m}|{g}|{s.value}|{c.code}")
                                ok = False
                            else:
                                input_ids.append(receipt_by_obs.get(row["raw_path"] + "#" + str(row["source_row"]), ""))
                                val = centi_to_decimal(row[centi_field])
                                if val is None:
                                    null_count += 1
                                    ok = False
                                else:
                                    curr_vals.append(val)
                        for pm in prior_ms:
                            row = by_key.get((pm, g, s.value, c.code))
                            if row is None:
                                missing_keys.append(f"{pm}|{g}|{s.value}|{c.code}")
                                ok = False
                            else:
                                input_ids.append(receipt_by_obs.get(row["raw_path"] + "#" + str(row["source_row"]), ""))
                                val = centi_to_decimal(row["index_centi"])
                                if val is None:
                                    null_count += 1
                                    ok = False
                                else:
                                    prior_vals.append(val)
                        if not ok:
                            continue
                        q_yoy = replay_quarter_ratio_yoy(curr_vals, prior_vals) if is_ratio else replay_quarter_mean_yoy(curr_vals)
                        out_rows.append({
                            "quarter": q,
                            "method": method,
                            "geography": g,
                            "sector": s.value,
                            "code": c.code,
                            "value": q_yoy,
                            "units": units,
                        })
                        receipts.append(Receipt(
                            id=f"calc:quarterly:{q}:{g}:{s.value}:{c.code}",
                            kind=ReceiptKind.CALCULATION,
                            source_uri=None,
                            capture=plan.scope.capture,
                            sha256=None,
                            locator={
                                "locator_version": LOCATOR_VERSION,
                                "quarter": q,
                                "method": method,
                                "geography": g,
                                "sector": s.value,
                                "code": c.code,
                            },
                            retrieved_at=None,
                            verification="independent_decimal_replay" if replay_ok else "replay_incomplete",
                            input_receipt_ids=tuple(x for x in input_ids if x),
                            formula=method,
                        ))

        out_rows.sort(key=lambda row: (row['quarter'], row['geography'], row['sector'], row['code']))
        complete = len(missing_keys) == 0 and null_count == 0 and replay_ok
        cov = Coverage(
            expected=expected,
            present=len(raw_rows),
            missing_keys=tuple(missing_keys),
            null_values=null_count,
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=ToolStatus.OK if complete else (ToolStatus.PARTIAL if out_rows else ToolStatus.FAILED),
            rows=tuple(out_rows),
            units=units,
            coverage=cov,
            receipts=tuple(receipts),
            warnings=tuple(warnings),
        )

    def _exec_imputation_audit(
        self, plan: PlanV1, raw_rows: list[dict[str, Any]], by_key: dict[tuple[str, str, str, str], dict[str, Any]]
    ) -> ToolResult:
        assert isinstance(plan.parameters, ImputationAuditParams)
        receipts, warnings, replay_ok = self._replay_all(raw_rows)

        def audit_periods(periods: tuple[str, ...]) -> dict[str, Any]:
            keys = self._expected_keys_for_scope(plan, periods)
            counts = {"Y": 0, "N": 0, "NULL": 0, "absent": 0}
            details = []
            missing = []
            for k in keys:
                row = by_key.get(k)
                if row is None:
                    counts["absent"] += 1
                    missing.append("|".join(k))
                    details.append({"key": "|".join(k), "flag": "absent"})
                else:
                    flag = row["imputation"]
                    bucket = "NULL" if flag is None else str(flag)
                    counts[bucket] = counts.get(bucket, 0) + 1
                    details.append({"key": "|".join(k), "flag": flag})
            return {"counts": counts, "details": details, "missing": missing, "expected": len(keys)}

        curr_audit = audit_periods(plan.scope.periods)
        all_missing = list(curr_audit["missing"])
        total_expected = curr_audit["expected"]
        result_row: dict[str, Any] = {"current": curr_audit["counts"], "current_rows": curr_audit["details"],
            "null_interpretation": "NULL is an unreported flag and does not establish that imputation was absent."}

        if plan.parameters.include_prior:
            prior_periods = tuple(shift_period(p, -12) for p in plan.scope.periods)
            prior_audit = audit_periods(prior_periods)
            all_missing.extend(prior_audit["missing"])
            total_expected += prior_audit["expected"]
            result_row["prior"] = prior_audit["counts"]
            result_row["prior_rows"] = prior_audit["details"]

        grouped = {}
        for month in plan.scope.periods:
            quarter = f'{month[:4]}-Q{(int(month[5:7])-1)//3+1}'
            for geography in plan.scope.geographies:
                for sector in plan.scope.sectors:
                    for category in plan.scope.categories:
                        group_key = (quarter, geography, sector.value, category.code)
                        group = grouped.setdefault(group_key, {'quarter':quarter, 'geography':geography,
                            'sector':sector.value, 'code':category.code,
                            'current':{'Y':0,'N':0,'NULL':0,'absent':0},
                            **({'prior':{'Y':0,'N':0,'NULL':0,'absent':0}} if plan.parameters.include_prior else {})})
                        for name, period in (('current',month), ('prior',shift_period(month,-12))):
                            if name == 'prior' and not plan.parameters.include_prior: continue
                            item = by_key.get((period, geography, sector.value, category.code))
                            flag = 'absent' if item is None else item['imputation']
                            group[name]['NULL' if flag is None else flag] += 1
        result_row['grouped'] = [grouped[key] for key in sorted(grouped)]

        complete = len(all_missing) == 0 and replay_ok
        cov = Coverage(
            expected=total_expected,
            present=len(raw_rows),
            missing_keys=tuple(all_missing),
            null_values=curr_audit["counts"]["NULL"] + (prior_audit["counts"]["NULL"] if plan.parameters.include_prior else 0),
            duplicate_keys=(),
            complete=complete,
            truncated=False,
        )
        return ToolResult(
            schema_version=SCHEMA_VERSION,
            status=ToolStatus.OK if complete else ToolStatus.PARTIAL,
            rows=(result_row,),
            units="count",
            coverage=cov,
            receipts=tuple(receipts),
            warnings=tuple(warnings),
        )
