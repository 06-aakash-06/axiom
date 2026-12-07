"""Integrated local investigation, evidence replay and impact commands."""
import argparse
import json
from pathlib import Path
import sys

from src.axiom.capabilities import TOOLS, describe
from src.axiom.data import QueryError
from src.axiom.impact import ClaimStore, impact
from src.axiom.factual import run
from src.axiom.planner import run as legacy_run
from src.axiom.registry import DEFAULT, Registry, RegistryError
from src.axiom.verifier import verify_composition, verify_record
from src.discovery.fixtures import ROOT, save
from src.discovery.model import Ollama

DEMO = ROOT / "artifacts/phase4"


def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sandbox",action="store_true",help="Use the isolated review walkthrough ledger.")
    parser.add_argument("--registry",type=Path)
    parser.add_argument("--store",type=Path)
    commands=parser.add_subparsers(dest="cmd",required=True)
    ask=commands.add_parser("ask")
    ask.add_argument("question")
    ask.add_argument("--legacy",action="store_true",help="Use the archived investigation workflow.")
    ask.add_argument("--model",help="A locally installed Ollama model")
    ask.add_argument("--save",type=Path)
    ask.add_argument("--index",action="store_true",help="Record verified claims in the investigation index")
    ask.add_argument("--brief",action="store_true")
    caps=commands.add_parser("capabilities")
    caps.add_argument("--series",choices=("Back","Current"),default="Current")
    replay=commands.add_parser("verify")
    replay.add_argument("record",type=Path)
    replay.add_argument("--mode",choices=("both","current","historical"),default="both")
    changes=commands.add_parser("impact")
    changes.add_argument("event",type=Path)
    changes.add_argument("--pending-only",action="store_true")
    args=parser.parse_args()
    registry=Registry(args.registry or (DEMO/"sandbox_reviews.jsonl" if args.sandbox else DEFAULT),
                      sandbox=args.sandbox)
    store=ClaimStore(args.store or (DEMO/"claims.jsonl" if args.sandbox else ClaimStore().path))
    try:
        if args.cmd=="ask":
            if args.sandbox and args.index and not args.store:
                raise QueryError("Choose a separate --store to index new sandbox investigations.")
            result=(legacy_run if args.legacy else run)(args.question,registry,provider=Ollama(args.model) if args.model else None)
            if args.index and result["claims"]:
                result["investigation_id"]=store.add(args.question,result["claims"],registry,
                                                     trace=result["trace"],answer=result["answer"])
            if args.save:
                save(args.save,result)
            if args.brief:
                result={**result,"claims":[{**{k:c[k] for k in ("claim","result","rule","verification","precision_limitation")},
                          "sources":[{**o["source"],"status":o["status"],"vintage":o["vintage"]} for o in c["operands"]]}
                          for c in result["claims"]]}
        elif args.cmd=="verify":
            payload=json.loads(args.record.read_text())
            records=payload.get("claims",[payload])
            modes=("current","historical") if args.mode=="both" else (args.mode,)
            result=[{mode:verify_record(record,registry,mode=mode) for mode in modes} for record in records]
            if "composition" in payload:
                result.append({mode:verify_composition(payload,registry,mode=mode,
                               component_verdicts=[r[mode] for r in result]) for mode in modes})
        elif args.cmd=="impact":
            result=impact(store,registry,json.loads(args.event.read_text()),revalidate=not args.pending_only)
        else:
            result={name:describe(registry,name,args.series) for name in TOOLS}
    except (QueryError,RegistryError,KeyError,ValueError,OSError) as error:
        print(json.dumps({"status":"error","message":str(error)}))
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.cmd=="verify" and (not result or any(not any(x["verified"] for x in row.values()) for row in result)):
        return 2
    return 0


if __name__=="__main__":
    sys.exit(cli())
