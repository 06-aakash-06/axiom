"""Run question-only inputs against a local Axiom API; never load scoring references."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


def file_hash(path):
    h=sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def write_new(path, value):
    fd=os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as out:
        json.dump(value,out,indent=2,ensure_ascii=False,allow_nan=False)
        out.write('\n')


def request(base,path,payload=None):
    raw=json.dumps(payload).encode() if payload is not None else None
    headers={'Content-Type':'application/json','X-Axiom-Research':'1'} if raw else {}
    with urlopen(Request(base+path,data=raw,headers=headers),timeout=20) as response:
        return json.load(response)


def run_job(base,payload):
    identity=request(base,'/research/jobs',payload)['id']
    deadline=time.monotonic()+240
    while time.monotonic()<deadline:
        job=request(base,'/research/jobs?id='+quote(identity,safe=''))
        if job['status'] != 'running': return job
        time.sleep(.5)
    raise TimeoutError('The job exceeded the runner deadline.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--questions',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--data-root',required=True,type=Path)
    parser.add_argument('--url',default='http://127.0.0.1:18766')
    args=parser.parse_args()
    parsed=urlsplit(args.url)
    if parsed.scheme!='http' or parsed.hostname not in {'127.0.0.1','localhost'} or parsed.path not in ('','/'):
        raise ValueError('The benchmark runner requires a loopback HTTP API.')
    questions=json.loads(args.questions.read_text())
    if (not isinstance(questions,list) or not questions or any(not isinstance(q,dict) or set(q)!={'id','question'}
            or not isinstance(q['id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,32}',q['id'])
            or not isinstance(q['question'],str) or not 1 <= len(q['question']) <= 600 for q in questions)
            or len({q['id'] for q in questions}) != len(questions)):
        raise ValueError('Input must contain only unique question IDs and question text.')
    status=subprocess.check_output(['git','status','--porcelain'],text=True)
    if status.strip(): raise RuntimeError('Freeze a clean application commit before execution.')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    args.output.mkdir(mode=0o700,parents=False,exist_ok=False)
    root=args.data_root.resolve()
    manifest={'commit':commit,'questions_sha256':file_hash(args.questions), 'runner_sha256':file_hash(__file__),
              'data_sha256':{str(p):file_hash(root/p) for p in ('data/processed/cpi.sqlite',
                  'data/raw/metadata/current_filters.json','data/raw/publications/weights.xlsx')},
              'mode':'natural followed by runner-confirmed plan','confirmation_actor':'benchmark_runner',
              'reference_answers_or_sql_loaded':False,'model_identity_evidence':'model-identities.json',
              'question_ids':[q['id'] for q in questions]}
    write_new(args.output/'manifest.json',manifest)
    identities = {}
    for item in questions:
        started=time.monotonic();record={'id':item['id'],'question':item['question']}
        try:
            first=run_job(args.url,{'mode':'natural','question':item['question']})
            record['proposal_job']=first
            identities[item['id']] = [trace.get('model_identity') for event in first.get('events',[])
                if event.get('stage') == 'Planner proposal' for trace in event.get('detail',{}).get('trace',[])
                if trace.get('event') == 'model_call']
            record['execution_job']=(run_job(args.url,{'mode':'confirm','id':first['id']})
                                     if first['status']=='confirmation' else None)
        except Exception as error:
            record['runner_error']=type(error).__name__
        record['wall_s']=round(time.monotonic()-started,3)
        path=args.output/(item['id']+'.json');write_new(path,record)
        execution=record.get('execution_job');first=record.get('proposal_job',{})
        print(json.dumps({'id':item['id'],'proposal':first.get('status'),
              'execution':execution.get('status') if execution else None,
              'runner_error':record.get('runner_error'),'wall_s':record['wall_s']}),flush=True)
    write_new(args.output/'model-identities.json',identities)
    hashes={p.name:file_hash(p) for p in sorted(args.output.glob('*.json'))}
    write_new(args.output/'SHA256.json',hashes)
    print('Raw outputs frozen; no scoring performed.',flush=True)


if __name__ == '__main__': main()
