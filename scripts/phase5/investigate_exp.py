"""Open-ended agentic economic investigation experiment (Phase 5A Task B)."""
import argparse
from decimal import Decimal
import json
import re
from time import perf_counter
from urllib.request import Request, urlopen

from src.axiom.capabilities import TOOLS, describe
from src.axiom.data import Plan, QueryError, catalogue, checked_bytes, inputs, shift
from src.axiom.graph import rule_graph, traverse
from src.axiom.planner import execute as planner_execute, run as phase4_run
from src.axiom.registry import Registry, RegistryError, rule_key
from src.axiom.runtime import execute_plan
from src.axiom.verifier import verify_record
from src.discovery.fixtures import ROOT, connect, save
from scripts.phase5.objectives import OUT, freeze

SANDBOX_V3 = ROOT / "artifacts/phase3/demo/sandbox_reviews.jsonl"

AGENT_TOOLS = (
    "fact",
    "contrast",
    "yoy",
    "contribution",
    "contribution_change",
    "partition_gap",
    "revision",
    "availability",
    "food_pair",
    "concept",
    "rule",
    "mechanism",
)

DIVISIONS_HINT = (
    "GENERAL=CPI (General), CFPI=Consumer Food Price Index, 01=Food and beverages, "
    "01.1=Food (group), 02=Paan/tobacco/intoxicants, 03=Clothing/footwear, "
    "04=Housing/water/electricity/gas/fuels, 05=Furnishings/household, 06=Health, "
    "07=Transport, 08=Information/communication, 09=Recreation/sport/culture, "
    "10=Education services, 11=Restaurants/accommodation, 12=Personal care/misc."
)


def ollama_chat(model, prompt, schema, *, num_predict=450, num_ctx=8192):
    start = perf_counter()
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "format": schema,
        "stream": False,
        "options": {"temperature": 0, "seed": 719, "num_predict": num_predict, "num_ctx": num_ctx},
    }).encode()
    req = Request("http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=240) as resp:
        res = json.load(resp)
    return {
        "response": res["response"],
        "input_tokens": res.get("prompt_eval_count", 0),
        "output_tokens": res.get("eval_count", 0),
        "elapsed_s": round(perf_counter() - start, 3),
        "billed_usd": 0.0,
    }


def compact_claim(cid, c):
    return {
        "claim_id": cid,
        "operation": c["claim"]["operation"],
        "period": c["claim"]["period"],
        "comparison_period": c["claim"].get("comparison_period"),
        "geography": c["claim"]["geography"],
        "other_geography": c["claim"].get("other_geography"),
        "sector": c["claim"]["sector"],
        "other_sector": c["claim"].get("other_sector"),
        "category": c["claim"]["category"],
        "series": c["claim"]["series"],
        "measure": c["claim"]["measure"],
        "result": c["result"],
        "rule": c["rule"]["key"],
        "verified": c["verification"]["verified"],
        "statuses": sorted({o["status"] for o in c["operands"]}),
        "precision_limitation": c["precision_limitation"],
    }


def extract_numbers(value):
    nums = set()
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ("year", "base_year", "schema_version", "pdf_page", "row", "id", "observation_id"):
                continue
            nums |= extract_numbers(v)
    elif isinstance(value, list):
        for v in value:
            nums |= extract_numbers(v)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        nums.add(Decimal(str(value)))
    elif isinstance(value, str):
        for m in re.findall(r"-?\d+\.\d+", value):
            nums.add(Decimal(m))
    return nums


class InvestigationSession:
    def __init__(self, registry, *, conventional=False):
        self.registry = registry
        self.conventional = conventional
        self.claims = []
        self.claim_map = {}
        self.history = []
        self.seen_calls = set()
        self.redundant_calls = 0
        self.tool_failures = 0
        self.recoveries = 0
        self._last_failed = False
        self.verified_numbers = set()

    def _register_claims(self, raw_claims):
        ids = []
        for c in raw_claims:
            cid = f"C{len(self.claims) + 1}"
            self.claims.append(c)
            self.claim_map[cid] = compact_claim(cid, c)
            self.verified_numbers |= extract_numbers(c["result"])
            ids.append(cid)
        return ids

    def capability_summary(self):
        return {
            name: {
                "description": TOOLS[name].description,
                "series": list(TOOLS[name].series),
                "requires": list(TOOLS[name].requires),
                "limitations": TOOLS[name].limitations,
                "back_available": describe(self.registry, name, "Back")["available"],
                "current_available": describe(self.registry, name, "Current")["available"],
            }
            for name in AGENT_TOOLS
        }

    def call(self, tool, raw_args):
        args = {k: v for k, v in raw_args.items() if v is not None and v != ""}
        sig = (tool, json.dumps(args, sort_keys=True))
        if sig in self.seen_calls:
            self.redundant_calls += 1
            return {"ok": False, "redundant": True, "error": "Duplicate tool call with identical arguments. Choose a new angle or finish."}
        self.seen_calls.add(sig)

        try:
            out = self._dispatch(tool, args)
            if self._last_failed:
                self.recoveries += 1
            self._last_failed = False
            return out
        except (QueryError, RegistryError, ValueError, KeyError, TypeError) as err:
            self.tool_failures += 1
            self._last_failed = True
            return {"ok": False, "error": str(err)}

    def _dispatch(self, tool, args):
        period = args.get("period") or "2026-10"
        geo = args.get("geography") or "All India"
        sector = args.get("sector") or "Combined"
        cat = args.get("category") or "GENERAL"
        series = args.get("series") or "Current"
        measure = args.get("measure") or "yoy"

        if tool == "fact":
            plan = Plan("fact", period, geo, sector, cat, measure, series, edition=args.get("edition"))
            rec = execute_plan(plan, self.registry)
            ver = verify_record(rec, self.registry)
            if not ver["verified"]:
                raise QueryError(ver["error"])
            rec["verification"] = ver
            cids = self._register_claims([rec])
            res = {"ok": True, "claim_ids": cids, "result": rec["result"], "statuses": sorted({o["status"] for o in rec["operands"]})}
            if not self.conventional:
                res.update({"rule": rec["rule"]["key"], "precision_limitation": rec["precision_limitation"]})
            return res

        if tool == "contrast":
            comp_p = args.get("comparison_period") or period
            other_g = args.get("other_geography")
            other_s = args.get("other_sector")
            if comp_p == period and not other_g and not other_s:
                comp_p = shift(period, -1)
            plan = Plan("comparison", period, geo, sector, cat, "yoy", series,
                        comparison_period=comp_p, other_geography=other_g, other_sector=other_s)
            rec = execute_plan(plan, self.registry)
            ver = verify_record(rec, self.registry)
            if not ver["verified"]:
                raise QueryError(ver["error"])
            rec["verification"] = ver
            cids = self._register_claims([rec])
            res = {"ok": True, "claim_ids": cids, "result": rec["result"],
                   "compared": [f"{geo}/{sector}/{period}", f"{other_g or geo}/{other_s or sector}/{comp_p}"]}
            if not self.conventional:
                res.update({"rule": rec["rule"]["key"], "precision_limitation": rec["precision_limitation"]})
            return res

        if tool == "yoy":
            plan = Plan("yoy", period, geo, sector, cat, "yoy", series)
            rec = execute_plan(plan, self.registry)
            ver = verify_record(rec, self.registry)
            if not ver["verified"]:
                raise QueryError(ver["error"])
            rec["verification"] = ver
            cids = self._register_claims([rec])
            res = {"ok": True, "claim_ids": cids, "result": rec["result"], "series": series, "period": period}
            if not self.conventional:
                res.update({"rule": rec["rule"]["key"], "precision_limitation": rec["precision_limitation"]})
            return res

        if tool in ("contribution", "contribution_change"):
            if cat in ("GENERAL", "CFPI"):
                cat = "01"
            plan = Plan(tool, period, geo, sector, cat, "yoy", "Current")
            rec = execute_plan(plan, self.registry)
            ver = verify_record(rec, self.registry)
            if not ver["verified"]:
                raise QueryError(ver["error"])
            rec["verification"] = ver
            cids = self._register_claims([rec])
            res = {"ok": True, "claim_ids": cids, "category": cat, "period": period, "geography": geo, "sector": sector, "result": rec["result"]}
            if not self.conventional:
                res.update({"rule": rec["rule"]["key"], "precision_limitation": rec["precision_limitation"]})
            return res

        if tool == "partition_gap":
            p_args = {"period": period, "comparison_period": period, "geography": geo, "sector": sector,
                      "category": "GENERAL", "series": "Current", "measure": "yoy"}
            if args.get("other_geography"):
                p_args["other_geography"] = args["other_geography"]
            elif args.get("other_sector"):
                p_args["other_sector"] = args["other_sector"]
            else:
                p_args["other_geography"] = "All India" if geo != "All India" else "Tamil Nadu"
            out = planner_execute("partition_gap", p_args, self.registry)
            cids = self._register_claims(out["claims"])
            ans = out["answer"]
            self.verified_numbers |= extract_numbers(ans)
            res = {
                "ok": True,
                "claim_ids": [cids[0], f"{cids[1]}..{cids[-1]}"],
                "verified_claims_count": len(cids),
                "headline_gap_pp": ans["headline_gap_pp"],
                "top_4_divisions": ans["division_terms"][:4],
                "sum_pp": ans["sum_pp"],
                "rounding_residual_pp": ans["rounding_residual_pp"],
            }
            if not self.conventional:
                res["note"] = "Accounting decomposition across 12 CPI divisions (not causal identification)."
            return res

        if tool == "revision":
            out = planner_execute("revision", {"period": period, "geography": geo, "sector": sector,
                                               "category": cat, "measure": "yoy", "series": "Current",
                                               "include_index": True}, self.registry)
            cids = self._register_claims(out["claims"])
            return {"ok": True, "claim_ids": cids, "result": out["answer"]}

        if tool == "availability":
            out = planner_execute("availability", {"period": period, "geography": geo, "sector": sector,
                                                   "category": cat, "measure": "yoy", "series": "Current"}, self.registry)
            return {"ok": True, "status": out["status"], "available_editions": out["available_editions"]}

        if tool == "food_pair":
            fcat = cat if cat in ("01", "01.1") else "01"
            out = planner_execute("food_pair", {"period": period, "geography": "All India", "sector": sector,
                                                "category": fcat, "measure": "yoy", "series": "Current",
                                                "values_both": True}, self.registry)
            cids = self._register_claims(out["claims"])
            summary = {f"{c['claim']['category']}_{c['claim']['measure']}": c["result"]["published"] for c in out["claims"]}
            res = {"ok": True, "claim_ids": cids, "values": summary}
            if not self.conventional:
                res["note"] = out["answer"]
            return res

        if tool == "concept":
            out = planner_execute("concept", {"code": cat}, self.registry)
            return {"ok": True, "ancestors": out["answer"]}

        if tool == "rule":
            op = args.get("operation_for_rule") or "yoy"
            out = planner_execute("rule", {"operation": op}, self.registry)
            return {"ok": True, "rule_key": out.get("answer"), "scope": out.get("scope"),
                    "prior": out.get("prior"), "counterexamples": out.get("counterexamples")}

        if tool == "mechanism":
            out = planner_execute("mechanism", {"claim_effect": False}, self.registry)
            g = out["graph"]
            return {"ok": True, "status": g["status"], "estimate": g["estimate"],
                    "steps": [f"{s['from']}->{s['to']} ({s['type']})" for s in g["path"]],
                    "missing_evidence": g["missing_evidence"]}

        raise ValueError(f"Unknown tool: {tool}")


def action_schema():
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": [*AGENT_TOOLS, "finish"]},
            "period": {"type": ["string", "null"]},
            "comparison_period": {"type": ["string", "null"]},
            "geography": {"type": ["string", "null"]},
            "other_geography": {"type": ["string", "null"]},
            "sector": {"type": ["string", "null"], "enum": ["Combined", "Rural", "Urban", None]},
            "other_sector": {"type": ["string", "null"], "enum": ["Combined", "Rural", "Urban", None]},
            "category": {"type": ["string", "null"]},
            "measure": {"type": ["string", "null"], "enum": ["yoy", "index", None]},
            "series": {"type": ["string", "null"], "enum": ["Current", "Back", None]},
            "edition": {"type": ["string", "null"], "enum": ["provisional", "final", None]},
            "operation_for_rule": {"type": ["string", "null"], "enum": ["yoy", "contribution", "comparison", None]},
            "observable_rationale": {"type": "string", "maxLength": 220},
        },
        "required": ["action", "observable_rationale"],
        "additionalProperties": False,
    }


def report_schema():
    return {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "key_findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "finding": {"type": "string"},
                        "claim_ids": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["finding", "claim_ids"],
                    "additionalProperties": False,
                },
            },
            "limitations_and_gaps": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["summary", "key_findings", "limitations_and_gaps"],
        "additionalProperties": False,
    }


def run_llm_agent(objective, registry, model, *, conventional=False, budget=6):
    session = InvestigationSession(registry, conventional=conventional)
    calls = []
    started = perf_counter()

    if conventional:
        tool_guide = (
            "Available tools: " + ", ".join(f"{t}: {TOOLS[t].description}" for t in AGENT_TOOLS) +
            ". Codes: " + DIVISIONS_HINT +
            ". Series: Current (2025-01..2026-10) or Back (2013-01..2024-12). "
            "Use 'finish' when ready to write the final report."
        )
    else:
        caps = session.capability_summary()
        tool_guide = (
            "Axiom Semantic Capability Directory:\n" + json.dumps(caps, ensure_ascii=False) +
            "\nCategory codes: " + DIVISIONS_HINT +
            "\nSeries: Current (2025-01..2026-10; states/UTs & divisions) or Back (2013-01..2024-12; All India General only, tenths precision under V3)."
            "\nInstructions: Choose typed tools sequentially up to the budget. Inspect each verified tool output, "
            "adapt follow-up queries to intermediate findings or errors, note semantic boundaries (accounting vs causal, "
            "CFPI vs Food & beverages, provisional vs final, missing strata/evidence), avoid duplicate calls, and choose 'finish' when sufficient evidence is gathered."
        )

    schema = action_schema()
    for step in range(budget):
        state = {
            "objective": objective["objective"],
            "step": step + 1,
            "remaining_budget": budget - step,
            "history": session.history,
        }
        prompt = (
            tool_guide
            + "\nReturn one JSON action matching the schema. Do not invent numbers. Period format is YYYY-MM.\n"
            + json.dumps(state, ensure_ascii=False)
        )
        call = ollama_chat(model, prompt, schema, num_predict=350)
        calls.append(call)
        try:
            choice = json.loads(call["response"])
            action = choice["action"]
        except (ValueError, KeyError, TypeError):
            session.history.append({"step": step + 1, "action": "invalid_json", "raw": call["response"][:160]})
            continue

        if action == "finish":
            session.history.append({"step": step + 1, "action": "finish", "rationale": choice.get("observable_rationale", "")})
            break

        args = {k: v for k, v in choice.items() if k not in ("action", "observable_rationale")}
        result = session.call(action, args)
        session.history.append({
            "step": step + 1,
            "action": action,
            "args": {k: v for k, v in args.items() if v is not None},
            "rationale": choice.get("observable_rationale", ""),
            "result": result,
        })

    # Final structured synthesis
    synth_prompt = (
        ("Write an accurate economic briefing using ONLY the observed tool results below. "
         if conventional else
         "Synthesize an evidence-grounded statistical report using ONLY the verified tool results and claim IDs below. "
         "Cite claim_ids on every quantitative finding, clearly distinguish accounting vs causation and CFPI vs Food & beverages, "
         "and list all missing evidence or unavailable scopes in limitations_and_gaps. Never invent numbers.\n")
        + json.dumps({"objective": objective["objective"], "tool_history": session.history}, ensure_ascii=False)
    )
    synth_call = ollama_chat(model, synth_prompt, report_schema(), num_predict=700)
    calls.append(synth_call)
    try:
        report = json.loads(synth_call["response"])
    except ValueError:
        report = {"summary": synth_call["response"], "key_findings": [], "limitations_and_gaps": []}

    return finalize_result(
        route="conventional_agent" if conventional else "axiom_agent",
        model=model,
        objective=objective,
        session=session,
        report=report,
        calls=calls,
        elapsed_s=round(perf_counter() - started, 3),
    )


def run_fixed_template(objective, registry):
    session = InvestigationSession(registry, conventional=False)
    started = perf_counter()
    fixed_steps = [
        ("fact", {"period": "2026-10", "geography": "All India", "sector": "Combined", "category": "GENERAL", "measure": "yoy"}),
        ("contrast", {"period": "2026-10", "comparison_period": "2026-09", "geography": "All India", "sector": "Combined", "category": "GENERAL"}),
        ("contribution_change", {"period": "2026-10", "geography": "All India", "sector": "Combined", "category": "01"}),
        ("food_pair", {"period": "2026-10", "sector": "Combined", "category": "01"}),
        ("availability", {"period": "2026-10", "geography": "All India", "sector": "Combined", "category": "GENERAL"}),
        ("revision", {"period": "2026-08", "geography": "All India", "sector": "Combined", "category": "GENERAL"}),
    ]
    for idx, (tool, args) in enumerate(fixed_steps, 1):
        res = session.call(tool, args)
        session.history.append({"step": idx, "action": tool, "args": args, "rationale": "Fixed template step", "result": res})

    findings = []
    for h in session.history:
        r = h["result"]
        if r.get("ok") and "claim_ids" in r:
            findings.append({"finding": f"{h['action']} ({h['args']}): {json.dumps(r.get('result', r.get('values')), ensure_ascii=False)}",
                             "claim_ids": r["claim_ids"]})
    report = {
        "summary": "Fixed national macro CPI briefing (Oct 2026 headline, Sep-Oct change, Food contribution change, CFPI pair, Oct edition availability, Aug revision).",
        "key_findings": findings,
        "limitations_and_gaps": ["Fixed template does not adapt to geography, Back series, transport/mechanism, or sparse-sector objectives; Oct 2026 final edition unavailable."],
    }
    return finalize_result("fixed_template", None, objective, session, report, [], round(perf_counter() - started, 3))


def run_phase4_single(objective, registry):
    started = perf_counter()
    out = phase4_run(objective["objective"], registry)
    claims = out.get("claims", [])
    verified_nums = set()
    for c in claims:
        verified_nums |= extract_numbers(c["result"])
    if isinstance(out.get("answer"), dict):
        verified_nums |= extract_numbers(out["answer"])
    report = {
        "summary": f"Phase 4 single-shot status={out['status']}: {out.get('answer')}",
        "key_findings": [{"finding": str(out.get("answer")), "claim_ids": [f"C{i+1}" for i in range(len(claims))]}] if claims else [],
        "limitations_and_gaps": [str(out.get("answer"))] if out["status"] != "answered" else [],
    }
    return {
        "id": objective["id"],
        "route": "phase4_single_shot",
        "model": None,
        "status": out["status"],
        "verified_claims_count": len(claims),
        "tool_calls": 1 if claims else 0,
        "redundant_calls": 0,
        "tool_failures": 0,
        "recoveries": 0,
        "model_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "billed_usd": 0.0,
        "elapsed_s": round(perf_counter() - started, 3),
        "verified_numbers": sorted(str(x) for x in verified_nums),
        "history": out.get("trace", []),
        "report": report,
    }


def finalize_result(route, model, objective, session, report, calls, elapsed_s):
    return {
        "id": objective["id"],
        "route": route,
        "model": model,
        "verified_claims_count": len(session.claims),
        "tool_calls": len([h for h in session.history if h["action"] not in ("finish", "invalid_json")]),
        "redundant_calls": session.redundant_calls,
        "tool_failures": session.tool_failures,
        "recoveries": session.recoveries,
        "model_calls": len(calls),
        "input_tokens": sum(c["input_tokens"] for c in calls),
        "output_tokens": sum(c["output_tokens"] for c in calls),
        "billed_usd": 0.0,
        "elapsed_s": elapsed_s,
        "verified_numbers": sorted(str(x) for x in session.verified_numbers),
        "claims_summary": session.claim_map,
        "history": session.history,
        "report": report,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen2.5:7b-instruct-q4_K_M")
    parser.add_argument("--budget", type=int, default=6)
    parser.add_argument("--routes", nargs="+", default=["phase4_single_shot", "fixed_template", "conventional_agent", "axiom_agent"])
    args = parser.parse_args()

    objectives = freeze()
    registry = Registry(SANDBOX_V3, sandbox=True)

    for route in args.routes:
        rows = []
        for obj in objectives:
            if route == "phase4_single_shot":
                row = run_phase4_single(obj, registry)
            elif route == "fixed_template":
                row = run_fixed_template(obj, registry)
            elif route == "conventional_agent":
                row = run_llm_agent(obj, registry, args.model, conventional=True, budget=args.budget)
            elif route == "axiom_agent":
                row = run_llm_agent(obj, registry, args.model, conventional=False, budget=args.budget)
            else:
                raise ValueError(route)
            rows.append(row)
            print(f"{route} | {obj['id']} | claims={row['verified_claims_count']} tools={row['tool_calls']} fail={row['tool_failures']} rec={row['recoveries']} red={row['redundant_calls']} time={row['elapsed_s']}s", flush=True)
        tag = f"-{args.model.replace(':', '_')}" if "agent" in route else ""
        save(OUT / f"investigation-{route}{tag}.json", {"route": route, "model": args.model if "agent" in route else None, "runs": rows})


if __name__ == "__main__":
    main()
