import hashlib
import json
from decimal import Decimal
import pytest
from openpyxl import Workbook
from src.axiom.cpi_workbook_weights import read_workbook_weights


def fixture(tmp_path, *, duplicate=False):
    folder=tmp_path/'publications';folder.mkdir()
    path=folder/'weights.xlsx'; book=Workbook(); sheet=book.active;sheet.title='5.3d'
    for _ in range(4): sheet.append([None]*15)
    def add(state,label,sector,code,share):
        sheet.append([state,label,sector,'Item',code,'S','Sub','C','Class','G','Group','D','Division',share,1])
    add('01','Alpha','1','A',0.1); add('01','Alpha','2','A',0.2); add('02','Beta','1','A',0.3)
    if duplicate: add('01','Alpha','1','A',0.1)
    book.save(path);book.close()
    meta={'status':200,'source_url':'https://www.mospi.gov.in/weights.xlsx?token=never-copy',
          'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'retrieved_at_utc':'2026-01-01'}
    (folder/'weights.xlsx.http.json').write_text(json.dumps(meta))
    return path


def test_workbook_source_aggregation_and_provenance(tmp_path):
    fixture(tmp_path)
    result=read_workbook_weights(['A'],'All India','Combined',raw_root=tmp_path)
    assert result.weights[0].all_india_share == Decimal('0.6')
    assert result.weights[0].worksheet_rows == (5,6,7)
    assert result.source_uri == 'https://www.mospi.gov.in/weights.xlsx'
    assert read_workbook_weights(['A'],'Alpha','Urban',raw_root=tmp_path).weights[0].all_india_share == Decimal('0.2')
    subclass = read_workbook_weights(['S'],'Alpha','Combined',raw_root=tmp_path,level='sub_class').weights[0]
    assert subclass.all_india_share == Decimal('0.3') and {row[5] for row in subclass.worksheet_entries} == {'A'}
    with pytest.raises(ValueError,match='missing'):
        read_workbook_weights(['missing'],'All India','Combined',raw_root=tmp_path)


def test_workbook_rejects_duplicate_and_hash_tampering(tmp_path):
    path=fixture(tmp_path,duplicate=True)
    with pytest.raises(ValueError,match='Duplicate'):
        read_workbook_weights(['A'],'All India','Combined',raw_root=tmp_path)
    path.write_bytes(path.read_bytes()+b'tampered')
    with pytest.raises(ValueError,match='digest'):
        read_workbook_weights(['A'],'All India','Combined',raw_root=tmp_path)
