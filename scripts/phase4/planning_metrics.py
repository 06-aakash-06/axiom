"""Read scored artifacts to isolate planning and explicit-dimension measures."""
import json

from scripts.phase4.evaluate import OUT
from src.discovery.fixtures import save


def main():
    key={q["id"]:q for q in json.loads((OUT/"holdout.json").read_text())}
    results={}
    for path in sorted(OUT.glob("holdout-*.json")):
        if path.name=="holdout-planning-metrics.json":
            continue
        trace=json.loads(path.read_text())["cases"]
        applicable=[r for r in trace if key[r["id"]]["type"]=="answered"]
        scoped=[r for r in applicable if any(k in key[r["id"]] for k in ("period","geographies","series"))]
        def context_ok(r):
            q=key[r["id"]]
            claims=r["output"]["claims"]
            if not claims:
                return False
            if q.get("period") and any(c["claim"]["period"]!=q["period"] for c in claims):
                return False
            if q.get("series") and any(c["claim"]["series"]!=q["series"] for c in claims):
                return False
            return not q.get("geographies") or set(q["geographies"])=={
                o["geography"] for c in claims for o in c["operands"]}
        result={
            "correct_tool": [sum(r["output"].get("operation")==key[r["id"]]["goal"] for r in applicable),len(applicable)],
            "correct_explicit_context": [sum(context_ok(r) for r in scoped),len(scoped)],
            "invalid_model_actions": sum(e["event"]=="invalid_model_action" for r in trace for e in r["output"]["trace"]),
        }
        results[path.stem]=result
    save(OUT/"holdout-planning-metrics.json",results)
    print(json.dumps(results,indent=2))


if __name__=="__main__":
    main()
