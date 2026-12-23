"""Allowlisted, parameterized SQL query compiler and read-only SQLite guard for CPI analytics."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
import sqlite3
from time import monotonic
from typing import Any, Iterator

from src.axiom.analytical_contracts import (
    Budget,
    BudgetExceeded,
    BudgetTracker,
    CompareParams,
    ContractError,
    HierarchyCountParams,
    ImputationAuditParams,
    Operation,
    PlanV1,
    QuarterlyYoyParams,
    ThresholdParams,
    Unsupported,
    WeightedBasketParams,
)


_ALLOWLISTED_TABLES = frozenset({
    "observation",
    "category",
    "geography",
    "sector",
    "source_page",
    "release_status_evidence",
    "published_item_weight",
})

_ALLOWLISTED_FUNCTIONS = frozenset({
    "coalesce",
    "count",
    "distinct",
    "instr",
    "lower",
    "max",
    "min",
    "rank",
    "sum",
    "upper",
})

VALID_WEIGHT_BASES = frozenset({
    "all_india_2024",
    "within_state_2024",
    "observation_weight_text",
    "published_workbook_all_india_share_2024",
    "published_workbook_scoped_subclass_share_2024",
    "published_item_weight",
})

_OBS_SELECT = """
SELECT
    o.observation_id,
    o.base_year,
    o.series,
    o.period,
    g.source_label AS geography,
    s.source_label AS sector,
    c.code AS category_code,
    c.level AS category_level,
    c.label AS category_label,
    c.parent_code AS parent_code,
    o.index_centi,
    o.yoy_centi,
    o.weight_text,
    o.imputation,
    COALESCE(rse.status, 'unknown') AS release_status,
    rse.evidence_scope AS evidence_scope,
    rse.document AS status_document,
    p.raw_path,
    o.source_row,
    p.request_url,
    p.sha256 AS source_sha256,
    p.retrieved_at
FROM observation o
JOIN category c ON c.code = o.category_code
JOIN geography g ON g.geo_id = o.geography_id
JOIN sector s ON s.sector_id = o.sector_id
JOIN source_page p ON p.page_id = o.page_id
LEFT JOIN release_status_evidence rse ON rse.series = o.series AND rse.period = o.period
""".strip()


@dataclass(frozen=True)
class CompiledQuery:
    template_id: str
    sql: str
    params: tuple[Any, ...]
    operation: Operation
    row_limit: int
    metadata: dict[str, Any]


def shift_period(period: str, months: int) -> str:
    year, month = map(int, period.split("-"))
    y, m = divmod(year * 12 + month - 1 + months, 12)
    return f"{y:04d}-{m + 1:02d}"


def quarter_months(quarter: str) -> tuple[str, str, str]:
    year, q_str = quarter.split("-Q")
    q = int(q_str)
    start_month = (q - 1) * 3 + 1
    return tuple(f"{year}-{m:02d}" for m in range(start_month, start_month + 3))


def _placeholders(count: int) -> str:
    if count <= 0:
        raise ContractError("SQL placeholder list must be non-empty.")
    return ", ".join("?" for _ in range(count))


def compile_result_query(plan: PlanV1, operands: CompiledQuery, *, budget: Budget) -> CompiledQuery | None:
    """Reproduce exact discrete results in centi-units; Decimal remains authoritative."""
    op = plan.operation
    field = 'index_centi' if plan.measure.value == 'index' else 'yoy_centi'
    base = f'WITH base AS ({operands.sql})'
    params = operands.params
    if op == Operation.RANK:
        direction = 'DESC' if plan.parameters.direction == 'desc' else 'ASC'
        sql = (base + f', ranked AS (SELECT *, RANK() OVER (ORDER BY {field} {direction}) AS result_rank '
               f'FROM base WHERE {field} IS NOT NULL) SELECT result_rank,period,geography,sector,category_code, '
               f'{field} AS value_centi FROM ranked WHERE result_rank <= ? '
               f'ORDER BY {field} {direction}, geography,period,sector,category_code')
        params += (plan.parameters.n,)
    elif op == Operation.THRESHOLD:
        ref = plan.parameters.reference
        operator = {'gt':'>','gte':'>=','lt':'<','lte':'<='}[plan.parameters.operator]
        if ref is not None:
            reference = compile_threshold_reference(plan, budget=budget)
            base += f', reference AS ({reference.sql})'
            predicate = f'{field} {operator} (SELECT {field} FROM reference)'
            params += reference.params
            exclude = ' AND NOT (period=? AND geography=? AND sector=? AND category_code=?)'
            params += (ref['period'],ref['geography'],ref['sector'],ref['category_code'])
        else:
            threshold = Decimal(plan.parameters.value_decimal)
            parts = threshold.as_tuple()
            cutoff = Decimal((parts.sign, parts.digits, parts.exponent + 2))
            if cutoff and cutoff.adjusted() > 18: return None
            if plan.parameters.operator == 'gt': bound = int(cutoff.to_integral_value(rounding=ROUND_FLOOR)) + 1; operator = '>='
            elif plan.parameters.operator == 'gte': bound = int(cutoff.to_integral_value(rounding=ROUND_CEILING)); operator = '>='
            elif plan.parameters.operator == 'lt': bound = int(cutoff.to_integral_value(rounding=ROUND_CEILING)) - 1; operator = '<='
            else: bound = int(cutoff.to_integral_value(rounding=ROUND_FLOOR)); operator = '<='
            if not -(2**63) <= bound < 2**63: return None
            predicate = f'{field} {operator} ?'; params += (bound,); exclude = ''
        direction = 'DESC' if plan.parameters.operator in ('gt','gte') else 'ASC'
        sql = (base + f' SELECT period,geography,sector,category_code,{field} AS value_centi FROM base '
               f'WHERE {field} IS NOT NULL AND {predicate}{exclude} '
               f'ORDER BY period,{field} {direction},geography,sector,category_code')
    elif op == Operation.COMPARE:
        assert isinstance(plan.parameters, CompareParams)
        dimension = {'category':'category_code','geography':'geography','sector':'sector'}[plan.parameters.dimension]
        columns = ['period','geography','sector','category_code']
        shared = [name for name in columns if name != dimension]
        join = ' AND '.join(f'a.{name}=b.{name}' for name in shared)
        select = ','.join('a.' + name for name in shared)
        sql = (base + f' SELECT {select}, a.{field} AS left_centi, b.{field} AS right_centi, '
               f'a.{field}-b.{field} AS difference_centi FROM base a JOIN base b ON {join} '
               f'WHERE a.{dimension}=? AND b.{dimension}=? AND a.{field} IS NOT NULL AND b.{field} IS NOT NULL '
               f'ORDER BY {select}')
        params += (plan.parameters.left,plan.parameters.right)
    elif op == Operation.HIERARCHY_COUNT:
        sql = (base + ' SELECT root_code,root_label,COUNT(DISTINCT descendant_code) AS distinct_count '
               'FROM base GROUP BY root_code,root_label ORDER BY root_code')
    elif op == Operation.QUARTERLY_YOY:
        ratio = plan.parameters.method == 'ratio_of_quarter_mean_indices'
        field = 'index_centi' if ratio else 'yoy_centi'
        months = [(q,m,shift_period(m,-12)) for q in plan.parameters.quarters for m in quarter_months(q)]
        month_values = ','.join('(?,?,?)' for _ in months)
        base += f', requested(quarter,current_period,prior_period) AS (VALUES {month_values})'
        sql = (base + f' SELECT requested.quarter,c.geography,c.sector,c.category_code, '
               f'SUM(c.{field}) AS current_sum_centi,COUNT(c.{field}) AS current_count'
               + (f',SUM(p.{field}) AS prior_sum_centi,COUNT(p.{field}) AS prior_count' if ratio else '')
               + ' FROM requested JOIN base c ON c.period=requested.current_period '
               + ('LEFT JOIN base p ON p.period=requested.prior_period AND p.geography=c.geography '
                  'AND p.sector=c.sector AND p.category_code=c.category_code ' if ratio else '')
               + 'GROUP BY requested.quarter,c.geography,c.sector,c.category_code '
                 'ORDER BY requested.quarter,c.geography,c.sector,c.category_code')
        params += tuple(x for triple in months for x in triple)
    elif op == Operation.IMPUTATION_AUDIT:
        requested = tuple(plan.scope.periods)
        def values(n): return ','.join('(?)' for _ in range(n))
        months = ','.join('(?,?,?)' for _ in requested)
        month_params = tuple(x for m in requested for x in
                             (m, shift_period(m,-12), f'{m[:4]}-Q{(int(m[5:7])-1)//3+1}'))
        geos = plan.scope.geographies
        sectors = tuple(s.value for s in plan.scope.sectors)
        codes = tuple(c.code for c in plan.scope.categories)
        base += (f', requested(current_period,prior_period,quarter) AS (VALUES {months}), '
                 f'geos(geography) AS (VALUES {values(len(geos))}), '
                 f'sectors(sector) AS (VALUES {values(len(sectors))}), '
                 f'codes(code) AS (VALUES {values(len(codes))})')
        def counts(alias, prefix):
            return ', '.join(f'SUM(CASE WHEN {condition} THEN 1 ELSE 0 END) AS {prefix}_{name}'
                for name,condition in (('yes',f"{alias}.observation_id IS NOT NULL AND {alias}.imputation='Y'"),
                    ('no',f"{alias}.observation_id IS NOT NULL AND {alias}.imputation='N'"),
                    ('null',f'{alias}.observation_id IS NOT NULL AND {alias}.imputation IS NULL'),
                    ('absent',f'{alias}.observation_id IS NULL')))
        sql = (base + ' SELECT requested.quarter,geos.geography,sectors.sector,codes.code, ' + counts('c','current')
               + (', ' + counts('p','prior') if plan.parameters.include_prior else '')
               + ' FROM requested CROSS JOIN geos CROSS JOIN sectors CROSS JOIN codes '
               'LEFT JOIN base c ON c.period=requested.current_period AND c.geography=geos.geography '
               'AND c.sector=sectors.sector AND c.category_code=codes.code '
               + ('LEFT JOIN base p ON p.period=requested.prior_period AND p.geography=geos.geography '
                  'AND p.sector=sectors.sector AND p.category_code=codes.code ' if plan.parameters.include_prior else '')
               + 'GROUP BY requested.quarter,geos.geography,sectors.sector,codes.code '
                 'ORDER BY requested.quarter,geos.geography,sectors.sector,codes.code')
        params += (*month_params,*geos,*sectors,*codes)
    else:
        return None
    return CompiledQuery('T_CPI_RESULT_' + op.value.upper(), sql, params, op, budget.max_rows,
                         {'units':'integer centi-units; divide by 100 exactly' if op != Operation.HIERARCHY_COUNT else 'count'})


def compile_weighted_result_query(plan, operands, weights, *, budget):
    """Aggregate verified, fixed-point weights with integer centi-index values."""
    values = ','.join('(?,?,?,?)' for _ in weights)
    params = operands.params + tuple(value for row in weights for value in row)
    sql = (f'WITH base AS ({operands.sql}), weights(period,code,limb,units) AS (VALUES {values}) '
           'SELECT base.period, weights.limb, SUM(weights.units * base.index_centi) AS weighted_centi_sum, '
           'SUM(weights.units) AS weight_units, COUNT(base.index_centi) AS matched_count '
           'FROM base JOIN weights ON base.period=weights.period AND base.category_code=weights.code '
           'GROUP BY base.period, weights.limb ORDER BY base.period, weights.limb')
    return CompiledQuery('T_CPI_RESULT_WEIGHTED_BASKET', sql, params, plan.operation, budget.max_rows,
                         {'units':'Combine sums by limb before dividing weighted centi-index sums by weight sums and 100.'})


def _cpi_authorizer(action: int, arg1: str | None, arg2: str | None, db_name: str | None, trigger: str | None) -> int:
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        if arg1 in _ALLOWLISTED_TABLES or (arg1 and arg1.startswith(("tree", "inc_tree", "exc_tree"))):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        if arg2 and arg2.casefold() in _ALLOWLISTED_FUNCTIONS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA:
        if arg1 and arg1.casefold() == "query_only":
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_RECURSIVE:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


@contextmanager
def open_readonly_cpi(db_path: str | Path, *, timeout_s: float = 20.0) -> Iterator[sqlite3.Connection]:
    """Open CPI SQLite read-only with PRAGMA query_only=ON, authorizer, and progress timeout."""
    path = Path(db_path).resolve()
    if not path.is_file():
        raise ContractError(f"CPI database does not exist: {path.name}")
    uri = f"{path.as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=timeout_s)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only = ON")
        conn.set_authorizer(_cpi_authorizer)
        deadline = monotonic() + timeout_s

        def _progress() -> int:
            if monotonic() > deadline:
                return 1
            return 0

        conn.set_progress_handler(_progress, 10_000)
        yield conn
    except sqlite3.OperationalError as error:
        if "interrupted" in str(error).casefold():
            raise BudgetExceeded("sql_timeout_s", timeout_s, timeout_s, "SQL query exceeded timeout budget.") from error
        raise
    finally:
        conn.set_progress_handler(None, 0)
        conn.close()


def execute_compiled(conn: sqlite3.Connection, compiled: CompiledQuery) -> list[sqlite3.Row]:
    """Execute a compiled query and enforce max_rows without silent truncation."""
    cursor = conn.execute(compiled.sql, compiled.params)
    rows = cursor.fetchmany(compiled.row_limit + 1)
    if len(rows) > compiled.row_limit:
        limit_name = compiled.metadata.get('limit_name', 'max_rows')
        raise BudgetExceeded(
            limit_name,
            compiled.row_limit,
            len(rows),
            f"Query {compiled.template_id} exceeded {limit_name}={compiled.row_limit}.",
        )
    return rows


def validate_weight_basis(plan: PlanV1) -> None:
    """Validate weight_basis compatibility against scope geography."""
    assert isinstance(plan.parameters, WeightedBasketParams)
    basis = plan.parameters.weight_basis
    if basis not in VALID_WEIGHT_BASES:
        raise Unsupported(f"Unsupported weight_basis {basis!r}.")
    if basis not in {"observation_weight_text", "published_workbook_all_india_share_2024", "published_workbook_scoped_subclass_share_2024"}:
        raise Unsupported(f"weight_basis {basis!r} is not independently sourced.")


def compile_basket_leaf_resolution(
    params: WeightedBasketParams, *, budget: Budget | None = None
) -> CompiledQuery:
    """Compile recursive parent_code traversal resolving disjoint leaf items for weighted_basket."""
    budget = budget or Budget()
    inc = params.include_codes
    exc = params.exclude_codes

    if params.weight_basis == 'published_workbook_scoped_subclass_share_2024':
        if not inc or exc:
            raise Unsupported('Subclass baskets require explicit included subclasses and no exclusions.')
        sql = f"SELECT code FROM category WHERE level='sub_class' AND code IN ({_placeholders(len(inc))}) ORDER BY code"
        return CompiledQuery('T_CPI_SUBCLASS_BASKET_SCOPE', sql, inc, Operation.WEIGHTED_BASKET,
                             budget.max_categories, {'limit_name':'max_categories'})

    if inc:
        inc_cte = f"""
        inc_tree(code, level, depth, path) AS (
            SELECT code, level, 0, ',' || code || ','
            FROM category
            WHERE code IN ({_placeholders(len(inc))})
            UNION ALL
            SELECT c.code, c.level, t.depth + 1, t.path || c.code || ','
            FROM category c
            JOIN inc_tree t ON c.parent_code = t.code
            WHERE t.depth < 10 AND instr(t.path, ',' || c.code || ',') = 0
        )
        """
        inc_params: tuple[Any, ...] = tuple(inc)
    else:
        inc_cte = """
        inc_tree(code, level, depth, path) AS (
            SELECT code, level, 0, ',' || code || ','
            FROM category
            WHERE level = 'item' AND code != 'GENERAL'
        )
        """
        inc_params = ()

    if exc:
        exc_cte = f"""
        , exc_tree(code, level, depth, path) AS (
            SELECT code, level, 0, ',' || code || ','
            FROM category
            WHERE code IN ({_placeholders(len(exc))})
            UNION ALL
            SELECT c.code, c.level, t.depth + 1, t.path || c.code || ','
            FROM category c
            JOIN exc_tree t ON c.parent_code = t.code
            WHERE t.depth < 10 AND instr(t.path, ',' || c.code || ',') = 0
        )
        """
        exc_filter = "AND i.code NOT IN (SELECT code FROM exc_tree)"
        exc_params: tuple[Any, ...] = tuple(exc)
    else:
        exc_cte = ""
        exc_filter = ""
        exc_params = ()

    sql = f"""
    WITH RECURSIVE
    {inc_cte.strip()}
    {exc_cte.strip()}
    SELECT DISTINCT i.code, i.level
    FROM inc_tree i
    WHERE i.level = 'item'
      {exc_filter}
    ORDER BY i.code
    """.strip()

    return CompiledQuery(
        template_id="T_CPI_BASKET_LEAVES",
        sql=sql,
        params=inc_params + exc_params,
        operation=Operation.WEIGHTED_BASKET,
        row_limit=budget.max_categories,
        metadata={"include_codes": inc, "exclude_codes": exc, "limit_name": "max_categories"},
    )


def threshold_expands_descendants(plan: PlanV1) -> bool:
    """Expand a threshold plan to descendant item leaves only for single-geography sub-general hierarchy filtering."""
    return (
        isinstance(plan.parameters, ThresholdParams)
        and plan.parameters.reference is None
        and len(plan.scope.geographies) == 1
        and all(c.level != "general" for c in plan.scope.categories)
        and any(c.level != "item" for c in plan.scope.categories)
    )


def compile_threshold_candidate_universe(plan: PlanV1, *, budget: Budget | None = None) -> CompiledQuery:
    """Independently establish expected item-level or direct candidate codes from category metadata."""
    assert isinstance(plan.parameters, ThresholdParams)
    budget = budget or Budget()
    codes = tuple(c.code for c in plan.scope.categories)
    if threshold_expands_descendants(plan):
        sql = f"""
        WITH RECURSIVE tree(code, level, depth, path) AS (
            SELECT code, level, 0, ',' || code || ','
            FROM category
            WHERE code IN ({_placeholders(len(codes))})
            UNION ALL
            SELECT c.code, c.level, t.depth + 1, t.path || c.code || ','
            FROM category c
            JOIN tree t ON c.parent_code = t.code
            WHERE t.depth < 10 AND instr(t.path, ',' || c.code || ',') = 0
        )
        SELECT DISTINCT code
        FROM tree
        WHERE level = 'item'
        ORDER BY code
        """.strip()
        return CompiledQuery(
            template_id="T_CPI_THRESHOLD_UNIVERSE",
            sql=sql,
            params=codes,
            operation=Operation.THRESHOLD,
            row_limit=budget.max_categories,
            metadata={"expanded_from": codes, "limit_name": "max_categories"},
        )
    sql = f"SELECT DISTINCT code FROM category WHERE code IN ({_placeholders(len(codes))}) ORDER BY code"
    return CompiledQuery(
        template_id="T_CPI_THRESHOLD_UNIVERSE_DIRECT",
        sql=sql,
        params=codes,
        operation=Operation.THRESHOLD,
        row_limit=budget.max_categories,
        metadata={"direct": codes, "limit_name": "max_categories"},
    )


def compile_weighted_basket_observations(
    plan: PlanV1, leaf_codes: tuple[str, ...], *, budget: Budget | None = None
) -> CompiledQuery:
    """Compile observation query for resolved disjoint leaf codes across current and prior periods."""
    assert isinstance(plan.parameters, WeightedBasketParams)
    if not leaf_codes:
        raise Unsupported("Weighted basket resolved to zero constituent leaf items.")
    budget = budget or Budget()
    scope = plan.scope
    geos = scope.geographies
    secs = tuple(s.value for s in scope.sectors)
    all_periods = list(scope.periods)
    if plan.parameters.output == "yoy":
        for p in scope.periods:
            prior = shift_period(p, -12)
            if prior not in all_periods:
                all_periods.append(prior)
    all_periods = sorted(set(all_periods))
    if len(all_periods) > budget.max_months:
        raise BudgetExceeded('max_months', budget.max_months, len(all_periods))

    sql = (
        f"{_OBS_SELECT}\n"
        f"WHERE o.base_year = ? AND o.series = ?\n"
        f"  AND g.source_label IN ({_placeholders(len(geos))})\n"
        f"  AND s.source_label IN ({_placeholders(len(secs))})\n"
        f"  AND c.code IN ({_placeholders(len(leaf_codes))})\n"
        f"  AND o.period IN ({_placeholders(len(all_periods))})\n"
        f"ORDER BY o.period, c.code"
    )
    return CompiledQuery(
        template_id="T_CPI_WEIGHTED_BASKET",
        sql=sql,
        params=(scope.base_year, scope.series.value, *geos, *secs, *leaf_codes, *all_periods),
        operation=Operation.WEIGHTED_BASKET,
        row_limit=budget.max_rows,
        metadata={"leaf_codes": leaf_codes, "periods": tuple(all_periods)},
    )


def compile_threshold_reference(plan: PlanV1, *, budget: Budget) -> CompiledQuery:
    ref = plan.parameters.reference
    if (not isinstance(ref, dict) or set(ref) != {'period', 'geography', 'sector', 'category_code'}
            or any(not isinstance(value, str) or not value for value in ref.values())):
        raise Unsupported('Threshold reference must identify exactly one native observation.')
    scope = plan.scope
    if (ref['geography'] != 'All India' or ref['period'] not in scope.periods
            or ref['sector'] not in {s.value for s in scope.sectors}
            or ref['category_code'] not in {c.code for c in scope.categories}):
        raise Unsupported('External threshold reference must be All India and match the candidate period, sector, and category.')
    sql = (_OBS_SELECT + '\nWHERE o.base_year = ? AND o.series = ? AND o.period = ? '
           'AND g.source_label = ? AND s.source_label = ? AND c.code = ?')
    return CompiledQuery('T_CPI_THRESHOLD_REFERENCE', sql,
        (scope.base_year, scope.series.value, ref['period'], ref['geography'], ref['sector'], ref['category_code']),
        Operation.THRESHOLD, budget.max_rows, {})


def compile_plan(plan: PlanV1, *, budget: Budget | None = None) -> CompiledQuery:
    """Compile a validated PlanV1 into an allowlisted, parameterized SQL template."""
    if not isinstance(plan, PlanV1):
        raise ContractError("compile_plan requires a validated PlanV1.")
    budget = budget or Budget()
    BudgetTracker(budget).check_scope(plan.scope)

    op = plan.operation
    if op == Operation.HYBRID:
        raise Unsupported("Hybrid plans must be decomposed by the Coordinator before CPI compilation.")

    scope = plan.scope
    geos = scope.geographies
    secs = tuple(s.value for s in scope.sectors)
    codes = tuple(c.code for c in scope.categories)
    periods = scope.periods

    if op == Operation.HIERARCHY_COUNT:
        assert isinstance(plan.parameters, HierarchyCountParams)
        root_codes = plan.parameters.root_codes
        if len(root_codes) > budget.max_categories:
            raise BudgetExceeded('max_categories', budget.max_categories, len(root_codes))
        sql = f"""
        WITH RECURSIVE tree(root_code, code, level, depth, path) AS (
            SELECT code, code, level, 0, ',' || code || ','
            FROM category
            WHERE code IN ({_placeholders(len(root_codes))})
            UNION ALL
            SELECT t.root_code, c.code, c.level, t.depth + 1, t.path || c.code || ','
            FROM category c
            JOIN tree t ON c.parent_code = t.code
            WHERE t.depth < 10 AND instr(t.path, ',' || c.code || ',') = 0
        )
        SELECT DISTINCT t.root_code, r.label AS root_label, t.code AS descendant_code, t.level AS descendant_level
        FROM tree t
        JOIN category r ON r.code = t.root_code
        WHERE t.level = ?
        ORDER BY t.root_code, t.code
        """.strip()
        return CompiledQuery(
            template_id="T_CPI_HIERARCHY_COUNT",
            sql=sql,
            params=(*root_codes, plan.parameters.descendant_level),
            operation=op,
            row_limit=min(budget.max_rows, budget.max_categories),
            metadata={"root_codes": root_codes, "descendant_level": plan.parameters.descendant_level,
                      "limit_name": "max_categories" if budget.max_categories <= budget.max_rows else "max_rows"},
        )

    if op == Operation.WEIGHTED_BASKET:
        assert isinstance(plan.parameters, WeightedBasketParams)
        validate_weight_basis(plan)
        return compile_basket_leaf_resolution(plan.parameters, budget=budget)

    if op == Operation.QUARTERLY_YOY:
        assert isinstance(plan.parameters, QuarterlyYoyParams)
        needed_months: list[str] = []
        for q in plan.parameters.quarters:
            ms = quarter_months(q)
            needed_months.extend(ms)
            if plan.parameters.method == "ratio_of_quarter_mean_indices":
                needed_months.extend(shift_period(m, -12) for m in ms)
        needed_months = sorted(set(needed_months))
        if len(needed_months) > budget.max_months:
            raise BudgetExceeded('max_months', budget.max_months, len(needed_months))
        sql = (
            f"{_OBS_SELECT}\n"
            f"WHERE o.base_year = ? AND o.series = ?\n"
            f"  AND g.source_label IN ({_placeholders(len(geos))})\n"
            f"  AND s.source_label IN ({_placeholders(len(secs))})\n"
            f"  AND c.code IN ({_placeholders(len(codes))})\n"
            f"  AND o.period IN ({_placeholders(len(needed_months))})\n"
            f"ORDER BY g.source_label, s.source_label, c.code, o.period"
        )
        return CompiledQuery(
            template_id="T_CPI_QUARTERLY_YOY",
            sql=sql,
            params=(scope.base_year, scope.series.value, *geos, *secs, *codes, *needed_months),
            operation=op,
            row_limit=budget.max_rows,
            metadata={"needed_months": tuple(needed_months)},
        )

    if op == Operation.IMPUTATION_AUDIT:
        assert isinstance(plan.parameters, ImputationAuditParams)
        audit_periods = list(periods)
        if plan.parameters.include_prior:
            if set(periods).intersection(shift_period(p, -12) for p in periods):
                raise Unsupported('Current and prior audit periods must not overlap.')
            for p in periods:
                prior = shift_period(p, -12)
                if prior not in audit_periods:
                    audit_periods.append(prior)
        audit_periods = sorted(set(audit_periods))
        if len(audit_periods) > budget.max_months:
            raise BudgetExceeded('max_months', budget.max_months, len(audit_periods))
        sql = (
            f"{_OBS_SELECT}\n"
            f"WHERE o.base_year = ? AND o.series = ?\n"
            f"  AND g.source_label IN ({_placeholders(len(geos))})\n"
            f"  AND s.source_label IN ({_placeholders(len(secs))})\n"
            f"  AND c.code IN ({_placeholders(len(codes))})\n"
            f"  AND o.period IN ({_placeholders(len(audit_periods))})\n"
            f"ORDER BY o.period, g.source_label, s.source_label, c.code"
        )
        return CompiledQuery(
            template_id="T_CPI_IMPUTATION_AUDIT",
            sql=sql,
            params=(scope.base_year, scope.series.value, *geos, *secs, *codes, *audit_periods),
            operation=op,
            row_limit=budget.max_rows,
            metadata={"audit_periods": tuple(audit_periods)},
        )

    if op == Operation.THRESHOLD and threshold_expands_descendants(plan):
        # Traverse descendants via parent_code and restrict strictly to leaf items (c.level = 'item').
        sql = f"""
        WITH RECURSIVE tree(code, depth, path) AS (
            SELECT code, 0, ',' || code || ','
            FROM category
            WHERE code IN ({_placeholders(len(codes))})
            UNION ALL
            SELECT c.code, t.depth + 1, t.path || c.code || ','
            FROM category c
            JOIN tree t ON c.parent_code = t.code
            WHERE t.depth < 10 AND instr(t.path, ',' || c.code || ',') = 0
        )
        {_OBS_SELECT}
        JOIN tree tr ON tr.code = c.code
        WHERE c.level = 'item'
          AND o.base_year = ? AND o.series = ?
          AND g.source_label IN ({_placeholders(len(geos))})
          AND s.source_label IN ({_placeholders(len(secs))})
          AND o.period IN ({_placeholders(len(periods))})
        ORDER BY o.period, g.source_label, s.source_label, c.code
        """.strip()
        return CompiledQuery(
            template_id="T_CPI_THRESHOLD_HIERARCHY",
            sql=sql,
            params=(*codes, scope.base_year, scope.series.value, *geos, *secs, *periods),
            operation=op,
            row_limit=budget.max_rows,
            metadata={"hierarchy_expanded": True},
        )

    sql = (
        f"{_OBS_SELECT}\n"
        f"WHERE o.base_year = ? AND o.series = ?\n"
        f"  AND g.source_label IN ({_placeholders(len(geos))})\n"
        f"  AND s.source_label IN ({_placeholders(len(secs))})\n"
        f"  AND c.code IN ({_placeholders(len(codes))})\n"
        f"  AND o.period IN ({_placeholders(len(periods))})\n"
        f"ORDER BY o.period, g.source_label, s.source_label, c.code"
    )
    return CompiledQuery(
        template_id=f"T_CPI_{op.value.upper()}",
        sql=sql,
        params=(scope.base_year, scope.series.value, *geos, *secs, *codes, *periods),
        operation=op,
        row_limit=budget.max_rows,
        metadata={},
    )
