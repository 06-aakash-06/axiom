import json
from pathlib import Path
import subprocess
import sys


def test_runner_rejects_answer_fields_before_starting(tmp_path):
    inputs=tmp_path/'questions.json'
    inputs.write_text(json.dumps([{'id':'Q1','question':'Example?','expected_answer':'not allowed'}]))
    output=tmp_path/'outputs'
    script=Path(__file__).resolve().parents[1]/'scripts/run_phase3_questions.py'
    run=subprocess.run([sys.executable,str(script),'--questions',str(inputs),'--output',str(output),
                        '--data-root',str(tmp_path)],capture_output=True,text=True)
    assert run.returncode != 0 and 'only unique question IDs and question text' in run.stderr
    assert not output.exists()


def test_runner_rejects_non_loopback_destination(tmp_path):
    inputs=tmp_path/'questions.json';inputs.write_text(json.dumps([{'id':'Q1','question':'Example?'}]))
    output=tmp_path/'outputs'
    script=Path(__file__).resolve().parents[1]/'scripts/run_phase3_questions.py'
    run=subprocess.run([sys.executable,str(script),'--questions',str(inputs),'--output',str(output),
                        '--data-root',str(tmp_path),'--url','https://example.org'],capture_output=True,text=True)
    assert run.returncode != 0 and 'loopback' in run.stderr
    assert not output.exists()
