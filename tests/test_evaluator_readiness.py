import hashlib
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts import research_data

from scripts.evaluator_launch import prepare
from src.axiom.discovery_runtime import reserve_runtime_call
from src.axiom.local_ui import evaluator_question_page


def test_bundle_rejects_unmanifested_files_and_symlinks(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(research_data, 'REQUIRED', {'capture'})
    (tmp_path / 'capture').write_bytes(b'capture')
    entry = {'bytes': 7, 'sha256': hashlib.sha256(b'capture').hexdigest()}
    (tmp_path / 'manifest.json').write_text(json.dumps({'version': research_data.VERSION, 'files': {'capture': entry}}))
    assert research_data.validate(tmp_path) == 1
    (tmp_path / 'extra').write_bytes(b'extra')
    with pytest.raises(ValueError, match='unmanifested'):
        research_data.validate(tmp_path)
    (tmp_path / 'extra').unlink()
    (tmp_path / 'link').symlink_to(tmp_path / 'capture')
    with pytest.raises(ValueError, match='symlinks'):
        research_data.validate(tmp_path)


def test_capture_preflight_rejects_changed_bytes(tmp_path):
    data, research, runtime = (tmp_path / name for name in ('data_root', 'research_root', 'runtime'))
    (data / 'data/processed').mkdir(parents=True)
    (data / 'data/raw').mkdir()
    (research / 'research/phase9a/samples').mkdir(parents=True)
    runtime.mkdir()
    (data / 'data/processed/cpi.sqlite').touch()
    raw = research / 'research/phase9a/samples/source.csv'
    raw.write_bytes(b'original')
    with sqlite3.connect(data / 'data/processed/economic.sqlite') as db:
        db.execute('create table artifact (path text, digest text)')
        db.execute('insert into artifact values (?,?)', ('research/phase9a/samples/source.csv', hashlib.sha256(b'original').hexdigest()))
    store = tmp_path / 'semantic.sqlite'
    with sqlite3.connect(store) as db:
        db.execute('create table example (n int)')
    root, count = prepare(data, research, store, runtime)
    assert count == 1 and (root / 'research/phase9a/samples/source.csv').read_bytes() == b'original'
    assert (root / 'data/raw').is_dir() and not (root / 'data/raw').is_symlink()
    (data / 'data/raw/escape').symlink_to(raw)
    with pytest.raises(ValueError, match='must not contain symlinks'):
        prepare(data, research, store, runtime)
    (data / 'data/raw/escape').unlink()
    raw.write_bytes(b'changed')
    with pytest.raises(ValueError, match='hash mismatch'):
        prepare(data, research, store, runtime)


def test_session_budget_remains_bounded(tmp_path):
    ledger = tmp_path / 'ledger'
    args = dict(run_id='r', action='a', model='m', output_tokens=180, prompt_sha256='a' * 64, max_calls=2, max_tokens=360)
    assert reserve_runtime_call(ledger, **args)[0] == 1
    assert reserve_runtime_call(ledger, **args)[0] == 2
    assert reserve_runtime_call(ledger, **args) == (None, 'ten_call_ceiling_reached')


def test_question_routes_never_substitute_datasets():
    def ask(q):
        return evaluator_question_page({'question': [q]}, None, None, {})
    with patch('src.axiom.local_ui.page', return_value='<form method="post">') as page:
        assert 'action="/discovery"' in ask('Compare Kerala CPI Carrot and DES Carrot monthly price changes.')
        assert page.call_args.args[0] == '/discovery'
        ask('What is CPI Rice in Kerala Rural in August 2026?')
        assert page.call_args.args[0] == '/explore'
        page.reset_mock()
        assert 'outside the supported routes' in ask('What is WPI Petrol in August 2026?')
        assert 'cannot establish causality' in ask('Did Kerala CPI Carrot cause DES Carrot monthly changes?')
        assert 'outside the supported routes' in ask('Compare Kerala Rural CPI Carrot and DES Carrot monthly price changes.')
        assert 'outside the supported routes' in ask('Compare Kerala CPI Carrot and DES Tomato monthly price changes.')
        page.assert_not_called()
