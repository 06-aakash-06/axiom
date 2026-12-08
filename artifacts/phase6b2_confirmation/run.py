"""Run every frozen confirmation case once through the normal factual workflow."""
from dataclasses import asdict
import argparse
import json
from pathlib import Path
import time
import subprocess
import urllib.request
import traceback

from src.axiom.factual import Session, run
from src.axiom.registry import DEFAULT, Registry
from src.discovery.model import Ollama

HERE=Path(__file__).resolve().parent
MODEL="qwen2.5:7b-instruct-q4_K_M"


def session_state(session):
    return {"scope":asdict(session.scope) if session.scope else None,
            "previous":session.previous,
            "pending":asdict(session.pending) if session.pending else None}


class Capture:
    def __init__(self, provider):
        self.provider=provider
        self.calls=[]

    def propose(self,prompt,schema):
        started=time.perf_counter()
        try:
            call=self.provider.propose(prompt,schema)
        except Exception as error:
            self.calls.append({"error_type":type(error).__name__,
                               "elapsed_s":time.perf_counter()-started})
            raise
        self.calls.append(asdict(call))
        return call


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",nargs="?",type=Path,default=HERE)
    args=parser.parse_args()
    output_dir=args.output.resolve()
    output_dir.mkdir(parents=True,exist_ok=True)
    with (HERE/"configuration.json").open() as source:
        config=json.load(source)
    subprocess.run([".venv313/bin/python","artifacts/phase6b2_confirmation/check_preservation.py"],
                   cwd=HERE.parents[1],check=True)
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags") as response:
        installed=json.load(response)["models"]
    model=next(item for item in installed if item["name"]==MODEL)
    if model["digest"]!=config["model_digest"]:
        raise RuntimeError("Installed Qwen digest differs from the frozen configuration.")
    with urllib.request.urlopen("http://127.0.0.1:11434/api/version") as response:
        version=json.load(response)["version"]
    if version!=config["ollama_version"]:
        raise RuntimeError("Ollama version differs from the frozen configuration.")
    manifest=json.loads((HERE/"manifest.json").read_text())
    if len(manifest)!=24:
        raise ValueError("Expected the frozen 24-turn benchmark.")
    provider,registry,sessions=Ollama(MODEL),Registry(DEFAULT),{}
    with (output_dir/"traces.jsonl").open("x") as output:
        for case in manifest:
            session=sessions.setdefault(case["session"],Session())
            before,capture=session_state(session),Capture(provider)
            started=time.perf_counter()
            try:
                result=run(case["question"],registry,session=session,provider=capture)
                error=None
            except Exception:
                result,error=None,traceback.format_exc()
            row={"id":case["id"],"question":case["question"],"session":case["session"],
                 "session_before":before,"session_after":session_state(session),
                 "model_calls":capture.calls,"result":result,"exception":error,
                 "end_to_end_seconds":time.perf_counter()-started}
            output.write(json.dumps(row,ensure_ascii=False)+"\n")
            output.flush()
            print(case["id"],result["status"] if result else "exception",flush=True)


if __name__=="__main__":
    main()
