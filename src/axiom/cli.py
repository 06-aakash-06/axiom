"""Local CLI for grounded lookup, investigations, human review and claim replay."""
import argparse
import json
from pathlib import Path
import sys

from scripts.phase3.freeze import OUT
from src.axiom.factual import Session, run as factual_run
from src.axiom.data import Plan,QueryError,catalogue,interpret
from src.axiom.registry import DEFAULT,Registry,RegistryError,fingerprint,rule_key
from src.axiom.runtime import execute_plan
from src.axiom.verifier import verify_record
from src.discovery.fixtures import save


def proposals():
    return json.loads((OUT/"proposals.json").read_text())


def ask(question,registry, *, experimental=False):
    trace=[]
    try:
        plan=interpret(question)
        trace.append({"event":"interpret","method":"deterministic_typed_router","operation":plan.operation,
                      "series":plan.series,"period":plan.period})
        trace.append({"event":"select_tool","tool":plan.operation})
        evidence=execute_plan(plan,registry,experimental=experimental)
        trace.append({"event":"select_rule_and_retrieve","rule":evidence["rule"]["key"],
                      "mode":evidence["rule"]["mode"],"operands":len(evidence["operands"])})
        outcome=verify_record(evidence,registry,allow_experimental=experimental)
        trace.append({"event":"independent_verify","result":outcome})
        if not outcome["verified"]:
            return {"status":"abstain","reason":outcome["error"],"trace":trace}
        evidence["verification"]=outcome
        return {"status":"verified","trace":trace,"evidence":evidence}
    except (QueryError,RegistryError) as error:
        message=str(error)
        clarification=message.startswith(("Which","Choose","Clarify","Specify"))
        trace.append({"event":"clarify" if clarification else "abstain","reason":message})
        return {"status":"clarify" if clarification else "abstain","reason":message,"trace":trace}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry",type=Path,default=DEFAULT)
    parser.add_argument("--sandbox-ledger",action="store_true",help="Read the isolated demonstration ledger.")
    commands=parser.add_subparsers(dest="action",required=True)
    query=commands.add_parser("ask",help="Interpret and verify a supported CPI question")
    query.add_argument("question")
    query.add_argument("--experimental",action="store_true")
    query.add_argument("--save",type=Path)
    query.add_argument("--brief",action="store_true")
    commands.add_parser("chat",help="Ask successive factual CPI questions. Use /reset to clear context.")
    replay=commands.add_parser("verify",help="Independently replay an evidence JSON file")
    replay.add_argument("record",type=Path)
    replay.add_argument("--experimental",action="store_true")
    commands.add_parser("stage",help="Enter generated proposals in the local ledger; no approval")
    inspect=commands.add_parser("review",help="Inspect a proposal, evidence and its prior version")
    inspect.add_argument("rule",nargs="?")
    decision=commands.add_parser("decide",help="Human review action for the owning local account")
    decision.add_argument("rule")
    decision.add_argument("decision",choices=("approve","reject","restore"))
    decision.add_argument("--confirm",required=True)
    decision.add_argument("--note",required=True)
    commands.add_parser("catalogue",help="List supported CPI concepts")
    commands.add_parser("causal",help="Traverse the evidence-aware oil-to-inflation mechanism")
    args=parser.parse_args()
    registry=Registry(args.registry,sandbox=args.sandbox_ledger)
    if args.sandbox_ledger and args.action not in ("ask","verify","review"):
        parser.error("The CLI sandbox flag is read-only.")
    try:
        if args.action=="chat":
            session=Session()
            for line in sys.stdin:
                question=line.strip()
                if question=="/reset":
                    session.reset()
                    print(json.dumps({"status":"reset"}),flush=True)
                elif question:
                    print(json.dumps(factual_run(question,registry,session=session),ensure_ascii=False),flush=True)
            return 0
        if args.action=="ask":
            if args.experimental and not args.sandbox_ledger:
                registry.stage(proposals())
            output=(ask(args.question,registry,experimental=True) if args.experimental
                    else factual_run(args.question,registry))
            if output["status"]=="answered" and len(output["claims"])==1:
                output["evidence"]=output["claims"][0]
                if args.save:
                    save(args.save,output["evidence"])
                if args.brief:
                    output.pop("claims")
                    output.pop("evidence")
            if args.save and output["status"]=="verified":
                save(args.save,output["evidence"])
            if args.brief and output["status"]=="verified":
                evidence=output.pop("evidence")
                output.update({key:evidence[key] for key in ("claim","rule","result","precision_limitation","verification")})
                output["status_and_vintage"]=[{key:source[key] for key in ("id","period","status","vintage")}
                                               for source in evidence["operands"][:2]]
                output["sources"]=list(dict.fromkeys([r["source"]["url"] for r in evidence["operands"]]+
                                                     [d["url"] for d in evidence["documents"]]))
                if args.save:
                    output["evidence_file"]=str(args.save.resolve())
        elif args.action=="verify":
            output=verify_record(json.loads(args.record.read_text()),registry,allow_experimental=args.experimental)
        elif args.action=="stage":
            registry.stage(proposals())
            output={"status":"staged","approval":"No change","rules":[rule_key(s) for s in proposals()]}
        elif args.action=="review":
            events,specs,states,active=registry.state()
            if args.rule:
                item=specs[args.rule]
                key=item["supersedes_if_approved"]
                output={"proposal":item,"prior_version":specs.get(key),"status":states[args.rule],
                        "confirm_digest":fingerprint(item),"events":[e for e in events if e["rule"] in (args.rule,key)]}
            else:
                output={"rules":[{"rule":k,"status":v,"currently_active":any(a[0]==k for a in active.values())}
                                 for k,v in states.items()],"active":active,"namespace":registry.namespace}
        elif args.action=="decide":
            output=registry.decide(args.rule,args.decision,args.confirm,args.note)
        elif args.action=="causal":
            from src.axiom.graph import traverse
            output=traverse("crude_oil","headline_inflation")
        else:
            output=catalogue()
    except (ValueError,OSError,KeyError) as error:
        print(json.dumps({"status":"error","message":str(error)}))
        return 2
    print(json.dumps(output,ensure_ascii=False,indent=2))
    return 2 if output.get("status") in ("abstain","clarify","error","unsupported","unavailable","clarification_required","verification_failed") or output.get("verified") is False else 0


if __name__=="__main__":
    sys.exit(main())
