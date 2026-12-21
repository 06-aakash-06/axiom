
import pytest

from src.axiom.data import QueryError
from src.axiom.economic_sources import INDIA, series_for
from src.axiom.research_workspace import Binding, Operation, ResearchEngine, Unsupported, date_tokens


def native(dataset, code, frequency, measure, unit):
    return Binding(series_for(dataset, code, code, INDIA, frequency, measure, unit, unit), 'frozen')


def test_interpretation_does_not_treat_month_as_year():
    assert date_tokens('From Jan. 2025 to October 2026') == ('2025-01', '2026-10')
    assert date_tokens('The quote for 2026-11-05') == ('2026-11-05',)


def test_incompatible_comparison_is_blocked():
    price = native('ppac', 'petrol', 'monthly', 'price', 'INR/litre')
    index = native('cpi', 'petrol', 'monthly', 'index', 'index_point')
    with pytest.raises(Unsupported, match='compatible native scopes'):
        ResearchEngine.plan(Operation.COMPARE, (price, index), ('2026-10',))
    with pytest.raises(Unsupported, match='causal'):
        ResearchEngine().interpret('Did PPAC petrol cause CPI inflation?')


def test_period_budget_rejects_before_enumerating_large_range():
    price = native('ppac', 'diesel', 'daily', 'price', 'INR/litre')
    with pytest.raises(QueryError, match='60-period budget'):
        ResearchEngine.plan(Operation.HISTORY, (price,), ('0001-01-01', '9999-12-31'))


def test_structured_rejects_untyped_binding():
    with pytest.raises(QueryError, match='Invalid catalogue operand'):
        ResearchEngine().structured({'operation': 'fact', 'periods': ['2026-10'], 'operands': [
            {'dataset': [], 'series_id': 'made-up', 'capture': 'made-up'},
        ]})


def test_point_intent_distinguishes_source_phrasing_from_time_window():
    from src.axiom.research_workspace import identify_operation, words

    assert words("Chennai’s diesel") == 'chennai diesel'
    assert identify_operation('give the index from mospi cpi', period_count=1) == Operation.FACT
    assert identify_operation('index from january to october', period_count=2) == Operation.HISTORY


def test_crop_table_reconciles_overlapping_identical_marked_text():
    from src.axiom.economic_agriculture import crop_rows

    header = ('AGRICULTURAL YEAR 2024-25\nArea (ha) (Tones) (Kg/ha)\n'
              '* Production of rice\n** Production in million nuts\n'
              '# Production in bales of 170 kg\n" Nuts/Ha\n')
    rows = [f'{i} Crop {i}   123.45  12.34  456' for i in range(1, 19)]
    rows[2] = '3 Sample fruit   123.45   **12.34\n                          *12.34     "456'
    values = list(crop_rows(28, header + '\n'.join(rows)))
    production = values[7]
    assert (production.series.label, production.value, production.series.unit) == (
        'Sample fruit', '12.34', 'million nuts')
    rows[2] = rows[2].replace('*12.34     ', '*99.99     ')
    with pytest.raises(QueryError, match='layout changed'):
        list(crop_rows(28, header + '\n'.join(rows)))
