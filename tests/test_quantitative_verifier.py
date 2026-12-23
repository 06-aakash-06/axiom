from dataclasses import replace
import pytest
from src.axiom.analytical_contracts import (CategoryRef, CompareParams, HybridParams, ImputationAuditParams, Measure,
    Operation, PlanV1, QuarterlyYoyParams, RankParams, Sector, ThresholdParams)
from src.axiom.cpi_analytics import CpiAnalyticalEngine
from src.axiom.cpi_analytics_verify import ReceiptVerifier
from src.axiom.quantitative_verifier import QuantitativePlanVerifier
from src.axiom.research_gate import CompletionGate
from src.discovery.fixtures import digest
from tests.test_cpi_analytics import _build_synthetic_db, _scope


@pytest.mark.parametrize('dimension', ['geography','category'])
def test_result_sql_replays_other_comparison_dimensions(tmp_path, dimension):
    db,replay=_build_synthetic_db(tmp_path)
    capture='cpi-snapshot:'+digest(db)
    if dimension == 'geography':
        scope=_scope(capture=capture, geographies=('State_01','State_02'), sectors=(Sector.RURAL,),
                     categories=(CategoryRef('01','division'),),periods=('2026-08',))
        left,right='State_01','State_02'
    else:
        scope=_scope(capture=capture, geographies=('All India',), sectors=(Sector.URBAN,),
                     categories=(CategoryRef('01.1.1.1.1.01','item'),CategoryRef('01.1.1.1.1.02','item')),
                     periods=('2026-07',))
        left,right='01.1.1.1.1.01','01.1.1.1.1.02'
    plan=PlanV1('1','Comparison',scope,Operation.COMPARE,Measure.INDEX,
                CompareParams(dimension,left,right),(),('native_scope_bound',),())
    result,audit=CpiAnalyticalEngine(db,replay_adapter=replay).execute_with_audit(plan)
    assert audit.queries[-1][0] == 'T_CPI_RESULT_COMPARE'
    assert QuantitativePlanVerifier(db,receipt_verifier=ReceiptVerifier(replay_adapter=replay)).verify(plan,[result])


@pytest.mark.parametrize('operation', ['rank', 'threshold', 'reference', 'compare', 'quarter_ratio', 'quarter_mean', 'imputation'])
def test_independent_quantitative_verification_and_tampering(tmp_path, operation):
    db, replay = _build_synthetic_db(tmp_path)
    capture = 'cpi-snapshot:' + digest(db)
    scope = _scope(capture=capture)
    if operation == 'rank':
        scope = replace(scope, geographies=tuple(f'State_{i:02}' for i in range(1,37)), categories=(CategoryRef('GENERAL','general'),))
        op, measure, params = Operation.RANK, Measure.PUBLISHED_YOY, RankParams(5,'desc')
    elif operation == 'threshold':
        scope = replace(scope, sectors=(Sector.URBAN,), periods=('2026-07',), categories=(
            CategoryRef('01.1.1.1.1.01','item'), CategoryRef('01.1.1.1.1.02','item'),
            CategoryRef('01.1.2.1.1.01','item')))
        op, measure, params = Operation.THRESHOLD, Measure.PUBLISHED_YOY, ThresholdParams('gt','10.00',None)
    elif operation == 'reference':
        scope = replace(scope, geographies=('State_01','State_02'), sectors=(Sector.RURAL,), periods=('2026-08',))
        op, measure, params = Operation.THRESHOLD, Measure.INDEX, ThresholdParams('gt','0',
            {'period':'2026-08','geography':'All India','sector':'Rural','category_code':'01'})
    elif operation == 'compare':
        scope = replace(scope, sectors=(Sector.URBAN, Sector.RURAL))
        op, measure, params = Operation.COMPARE, Measure.PUBLISHED_YOY, CompareParams('sector','Urban','Rural')
    elif operation.startswith('quarter'):
        scope = replace(scope, periods=('2026-01','2026-02','2026-03'))
        method = 'ratio_of_quarter_mean_indices' if operation == 'quarter_ratio' else 'mean_monthly_yoy'
        op, measure, params = Operation.QUARTERLY_YOY, (Measure.INDEX if operation == 'quarter_ratio' else Measure.PUBLISHED_YOY), QuarterlyYoyParams(('2026-Q1',),method)
    else:
        scope = replace(scope, periods=('2026-01','2026-02','2026-03'))
        op, measure, params = Operation.IMPUTATION_AUDIT, Measure.INDEX, ImputationAuditParams(True)
    plan = PlanV1('1','Synthetic independent check',scope,op,measure,params,(),('native_scope_bound',),())
    result = CpiAnalyticalEngine(db, replay_adapter=replay).execute(plan)
    verifier = QuantitativePlanVerifier(db, receipt_verifier=ReceiptVerifier(replay_adapter=replay))
    assert verifier.verify(plan,[result])
    assert CompletionGate(verifier).evaluate(plan, [result], []).status == 'answered'
    assert verifier.last_queries and all('parameters' in q for q in verifier.last_queries)
    broken = dict(result.rows[0])
    if operation == 'imputation': broken['current'] = dict(broken['current'], Y=99)
    elif operation == 'compare': broken['difference'] = '999'
    else: broken['value'] = '999'
    assert not verifier.verify(plan,[replace(result, rows=(broken,*result.rows[1:]))])
    if operation == 'imputation':
        grouped = [dict(row) for row in result.rows[0]['grouped']]
        grouped[0]['current'] = dict(grouped[0]['current'], Y=99)
        altered = dict(result.rows[0], grouped=grouped)
        assert not verifier.verify(plan,[replace(result, rows=(altered,))])
        assert 'does not establish' in result.rows[0]['null_interpretation']
    assert not verifier.verify(plan,[replace(result, receipts=result.receipts[:-1])])
    if operation == 'rank':
        assert len(result.rows) == 6  # The fifth and sixth candidates tie at the cutoff.
        assert not verifier.verify(plan,[replace(result, rows=result.rows[:-1])])


def test_composite_requires_each_analytical_step_to_verify(tmp_path):
    db, replay = _build_synthetic_db(tmp_path)
    capture = 'cpi-snapshot:' + digest(db)
    parent_scope = _scope(capture=capture, geographies=('All India','State_01','State_02'),
        sectors=(Sector.COMBINED,Sector.URBAN,Sector.RURAL),
        categories=(CategoryRef('GENERAL','general'),CategoryRef('01','division')))
    rank_scope = replace(parent_scope, geographies=('State_01','State_02'), sectors=(Sector.COMBINED,),
                         categories=(CategoryRef('GENERAL','general'),))
    compare_scope = replace(parent_scope, geographies=('All India',), sectors=(Sector.URBAN,Sector.RURAL),
                            categories=(CategoryRef('01','division'),))
    rank = PlanV1('1','Rank',rank_scope,Operation.RANK,Measure.PUBLISHED_YOY,RankParams(1,'desc'),(),('native_scope_bound',),())
    compare = PlanV1('1','Compare',compare_scope,Operation.COMPARE,Measure.PUBLISHED_YOY,
                     CompareParams('sector','Urban','Rural'),(),('native_scope_bound',),())
    composite = PlanV1('1','Composite',parent_scope,Operation.HYBRID,Measure.INDEX,
                       HybridParams((rank,compare),()),(),('native_scope_bound',),())
    engine = CpiAnalyticalEngine(db,replay_adapter=replay)
    results = [engine.execute(rank),engine.execute(compare)]
    verifier = QuantitativePlanVerifier(db,receipt_verifier=ReceiptVerifier(replay_adapter=replay))
    assert CompletionGate(verifier).evaluate(composite,results,[]).status == 'answered'
    bad = replace(results[1], rows=(dict(results[1].rows[0], difference='999'),))
    assert CompletionGate(verifier).evaluate(composite,[results[0],bad],[]).status == 'partial'


def test_hierarchy_reconciles_publisher_metadata_and_rejects_tampering(tmp_path, monkeypatch):
    import hashlib, json, sqlite3
    from src.axiom import quantitative_verifier as module
    from src.axiom.analytical_contracts import HierarchyCountParams
    db, replay = _build_synthetic_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute('DELETE FROM category')
        rows = [
            ('GENERAL','general','General',None,'General',None,None,None,None),
            ('D','division','Food','GENERAL','Food',None,None,None,None),
            ('G','group','Cereals','D','Food','Cereals',None,None,None),
            ('C','class','Grains','G','Food','Cereals','Grains',None,None),
            ('S','sub_class','Raw grains','C','Food','Cereals','Grains','Raw grains',None),
            ('I','item','Rice','S','Food','Cereals','Grains','Raw grains','Rice'),
        ]
        conn.executemany('INSERT INTO category VALUES (?,?,?,?,?,?,?,?,?)',rows)
    data = {
      'division':[{'division_code':0,'division_name':'General'}, {'division_code':1,'division_name':'Food'}],
      'group':[{'group_code':1,'group_name':'Cereals','division_code':1}],
      'Class':[{'class_code':1,'class_name':'Grains','group_code':1,'division_code':1}],
      'sub_class':[{'sub_class_code':1,'sub_class_name':'Raw grains','class_code':1,'group_code':1,'division_code':1}],
      'item':[{'item_code':1,'item_name':'Rice','sub_class_code':1,'class_code':1,'group_code':1,'division_code':1}],
    }
    root = tmp_path / 'raw_root'; metadata = root / 'data/raw/metadata'; metadata.mkdir(parents=True)
    body = json.dumps({'statusCode':True,'data':[data]}).encode()
    (metadata / 'current_filters.json').write_bytes(body)
    (metadata / 'current_filters.json.http.json').write_text(json.dumps({'status':200,
        'source_url':'https://api.mospi.gov.in/api/filters','parameters':{'base_year':2024,'series_code':'Current'},
        'sha256':hashlib.sha256(body).hexdigest()}))
    monkeypatch.setattr(module,'ROOT',root)
    scope = _scope(capture='cpi-snapshot:'+digest(db),categories=(CategoryRef('D','division'),),periods=())
    plan = PlanV1('1','Count items',scope,Operation.HIERARCHY_COUNT,Measure.METADATA,
                  HierarchyCountParams(('D',),'item'),(),('native_scope_bound',),())
    result = CpiAnalyticalEngine(db,replay_adapter=replay).execute(plan)
    verifier = QuantitativePlanVerifier(db,receipt_verifier=ReceiptVerifier(replay_adapter=replay))
    assert CompletionGate(verifier).evaluate(plan,[result],[]).status == 'answered'
    assert not verifier.verify(plan,[replace(result,rows=(dict(result.rows[0], distinct_count=2),))])
    raw_record = {'state':'All India','sector':'Combined','code':'I','series':'Current','base_year':2024,
                  'year':2026,'month_code':9,'index':'101.00','inflation':'10.01','weight':'1','imputation':'N'}
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO source_page VALUES (999, 'synthetic.json', 'https://api.mospi.gov.in/cpi', '2026-12-01', 'synthetic-hash', 1, 1, 1)")
        conn.execute("INSERT INTO observation VALUES (99999, 999, 1, 2024, 'Current', '2026-09', 1, 3, 'I', 10100, 1001, '1', 'N', 'All India', 'Combined')")
    loader = lambda path, sha: {'data':[raw_record]} if (path,sha) == ('synthetic.json','synthetic-hash') else None
    replay = __import__('src.axiom.cpi_analytics_verify', fromlist=['SourceReplayAdapter']).SourceReplayAdapter(raw_loader=loader)
    scope = replace(scope, capture='cpi-snapshot:'+digest(db), periods=('2026-09',))
    threshold = PlanV1('1','Threshold in food',scope,Operation.THRESHOLD,Measure.PUBLISHED_YOY,
                       ThresholdParams('gt','10',None),(),('native_scope_bound',),())
    threshold_result = CpiAnalyticalEngine(db,replay_adapter=replay).execute(threshold)
    verifier = QuantitativePlanVerifier(db,receipt_verifier=ReceiptVerifier(replay_adapter=replay))
    assert CompletionGate(verifier).evaluate(threshold,[threshold_result],[]).status == 'answered'
    assert not verifier.verify(threshold,[replace(threshold_result,rows=())])
    import gzip
    partition = root/'data/raw/cpi/current/2026-08/item'; partition.mkdir(parents=True)
    source_record = dict(raw_record, month_code=8, state='Alpha', division='Food', group='Cereals',
                         **{'class':'Grains','sub_class':'Raw grains','item':'Rice'})
    payload = {'statusCode':True,'meta_data':{'page':1,'totalRecords':1,'totalPages':1,'recordPerPage':5000},
               'data':[source_record]}
    page_body=json.dumps(payload).encode(); page=partition/'0001.json.gz'; page.write_bytes(gzip.compress(page_body))
    page_params={'base_year':2024,'series':'Current','year':2026,'month_code':8,'viz_req':'true','page':1,
                 'division_code':'0,1','group_code':'1','class_code':'1','sub_class_code':'1','item_code':'1'}
    (partition/'0001.json.gz.http.json').write_text(json.dumps({'status':200,
        'source_url':'https://api.mospi.gov.in/api/cpi/getCPIData','parameters':page_params,
        'sha256':hashlib.sha256(page_body).hexdigest()}))
    absent_scope=replace(scope,categories=(CategoryRef('I','item'),),periods=('2026-08',))
    absent_plan=PlanV1('1','Audit absent flag',absent_scope,Operation.IMPUTATION_AUDIT,Measure.INDEX,
                      ImputationAuditParams(False),(),('native_scope_bound',),())
    absent_result=CpiAnalyticalEngine(db,replay_adapter=replay).execute(absent_plan)
    assert absent_result.rows[0]['current']['absent'] == 1
    assert CompletionGate(verifier).evaluate(absent_plan,[absent_result],[]).status == 'answered'
    page.write_bytes(gzip.compress(page_body+b' '))
    assert not verifier.verify(absent_plan,[absent_result])
    payload['data'].append(dict(source_record, state='All India'))
    payload['meta_data']['totalRecords'] = 2
    contradictory = json.dumps(payload).encode(); page.write_bytes(gzip.compress(contradictory))
    (partition/'0001.json.gz.http.json').write_text(json.dumps({'status':200,
        'source_url':'https://api.mospi.gov.in/api/cpi/getCPIData','parameters':page_params,
        'sha256':hashlib.sha256(contradictory).hexdigest()}))
    assert not verifier.verify(absent_plan,[absent_result])
    from openpyxl import Workbook
    from src.axiom import cpi_workbook_weights
    from src.axiom.analytical_contracts import WeightedBasketParams
    monkeypatch.setattr(cpi_workbook_weights,'ROOT',root)
    publications = root / 'data/raw/publications'; publications.mkdir()
    book=Workbook(); sheet=book.active; sheet.title='5.3d'
    for _ in range(4): sheet.append([None]*15)
    sheet.append(['01','Alpha','1','Rice','I','S','Raw grains','C','Grains','G','Cereals','D','Food',0.1,1])
    sheet.append(['01','Alpha','2','Rice','I','S','Raw grains','C','Grains','G','Cereals','D','Food',0.2,1])
    workbook_path=publications/'weights.xlsx'; book.save(workbook_path); book.close()
    (publications/'weights.xlsx.http.json').write_text(json.dumps({'status':200,
        'source_url':'https://www.mospi.gov.in/weights.xlsx', 'retrieved_at_utc':'2026-12-01',
        'sha256':hashlib.sha256(workbook_path.read_bytes()).hexdigest()}))
    prior_record = dict(raw_record, year=2025, index='100.00')
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO observation VALUES (99998, 999, 2, 2024, 'Current', '2025-09', 1, 3, 'I', 10000, 1001, '1', 'N', 'All India', 'Combined')")
        conn.execute('CREATE TABLE published_item_weight (worksheet_row INTEGER, workbook_state_code TEXT, geography_label TEXT, workbook_sector_code TEXT, item_code TEXT, all_india_share TEXT, subclass_code TEXT)')
        conn.executemany('INSERT INTO published_item_weight VALUES (?,?,?,?,?,?,?)',[(5,'01','Alpha','1','I','0.1','S'),(6,'01','Alpha','2','I','0.2','S')])
    replay = __import__('src.axiom.cpi_analytics_verify', fromlist=['SourceReplayAdapter']).SourceReplayAdapter(
        raw_loader=lambda path,sha: {'data':[raw_record,prior_record]})
    scope=replace(scope,capture='cpi-snapshot:'+digest(db))
    basket=PlanV1('1','Workbook basket',scope,Operation.WEIGHTED_BASKET,Measure.INDEX,
        WeightedBasketParams(('D',),(),'published_workbook_all_india_share_2024','yoy'),(),('native_scope_bound',),())
    basket_result=CpiAnalyticalEngine(db,replay_adapter=replay).execute(basket)
    verifier=QuantitativePlanVerifier(db,receipt_verifier=ReceiptVerifier(replay_adapter=replay))
    assert CompletionGate(verifier).evaluate(basket,[basket_result],[]).status == 'answered'
    assert not verifier.verify(basket,[replace(basket_result, rows=(dict(basket_result.rows[0],value='99'),))])
    weight = next(r for r in basket_result.receipts if r.kind.value == 'weight')
    altered = replace(weight, sha256='wrong')
    assert not verifier.verify(basket,[replace(basket_result,receipts=tuple(altered if r == weight else r for r in basket_result.receipts))])
    subclass_current = dict(raw_record, code='S', index='103.00')
    subclass_prior = dict(prior_record, code='S', index='100.00')
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO observation VALUES (99997, 999, 3, 2024, 'Current', '2026-09', 1, 3, 'S', 10300, 1001, '1', 'N', 'All India', 'Combined')")
        conn.execute("INSERT INTO observation VALUES (99996, 999, 4, 2024, 'Current', '2025-09', 1, 3, 'S', 10000, 1001, '1', 'N', 'All India', 'Combined')")
    replay = __import__('src.axiom.cpi_analytics_verify', fromlist=['SourceReplayAdapter']).SourceReplayAdapter(
        raw_loader=lambda path,sha: {'data':[raw_record,prior_record,subclass_current,subclass_prior]})
    subclass_scope=replace(scope,capture='cpi-snapshot:'+digest(db),categories=(CategoryRef('S','sub_class'),))
    subclass_plan=PlanV1('1','Subclass basket',subclass_scope,Operation.WEIGHTED_BASKET,Measure.INDEX,
        WeightedBasketParams(('S',),(),'published_workbook_scoped_subclass_share_2024','yoy'),(),('native_scope_bound',),())
    subclass_result=CpiAnalyticalEngine(db,replay_adapter=replay).execute(subclass_plan)
    subclass_verifier=QuantitativePlanVerifier(db,receipt_verifier=ReceiptVerifier(replay_adapter=replay))
    assert CompletionGate(subclass_verifier).evaluate(subclass_plan,[subclass_result],[]).status == 'answered'
    assert subclass_result.rows[0]['value'] == '3.00'
    bad_weight=next(r for r in subclass_result.receipts if r.kind.value == 'weight')
    bad_weight=replace(bad_weight, locator=dict(bad_weight.locator,weight_text='9'))
    assert not subclass_verifier.verify(subclass_plan,[replace(subclass_result,receipts=tuple(
        bad_weight if r.kind.value == 'weight' else r for r in subclass_result.receipts))])
    nodes=subclass_verifier._catalogue()
    altered_nodes={code:dict(node) for code,node in nodes.items()}
    altered_nodes['I']['parent_code']='G'
    monkeypatch.setattr(subclass_verifier,'_catalogue',lambda:altered_nodes)
    assert not subclass_verifier.verify(subclass_plan,[subclass_result])
    (metadata / 'current_filters.json').write_bytes(body+b' ')
    assert not verifier.verify(basket,[basket_result])
    (metadata / 'current_filters.json').write_bytes(body)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE published_item_weight SET all_india_share='0.9' WHERE worksheet_row=5")
    altered_plan = replace(basket, scope=replace(basket.scope,capture='cpi-snapshot:'+digest(db)))
    altered_result = CpiAnalyticalEngine(db,replay_adapter=replay).execute(altered_plan)
    assert not verifier.verify(altered_plan,[altered_result])
