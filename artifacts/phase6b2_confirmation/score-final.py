"""Score the frozen 24-turn capture against read-only SQL ground truth."""
from collections import Counter
from fractions import Fraction
import argparse
import json
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
SAFE={"clarification_required","unsupported","unavailable"}


def accepted(result):
    return next((row for row in result["trace"] if row["stage"]=="accepted_plan"),{})


def state_preserved(row):
    return row["session_before"]["scope"] == row["session_after"]["scope"]


def replay_numerical_answer(result):
    if not result or result.get("status")!="answered":
        return None
    plan=accepted(result)
    operation=plan.get("operation")
    measure=plan.get("scope",{}).get("measure")
    key={"index":"index_centi","yoy":"yoy_centi"}.get(measure)
    operands=[operand for claim in result.get("claims",[]) for operand in claim.get("operands",[])]
    if not key or not operands:
        return False
    values=[]
    for operand in operands:
        cents=operand.get(key)
        if cents is None:
            return False
        values.append(Fraction(cents,100))
    if operation=="lookup" and len(values)==1:
        calculated=values[0]
        unit="index_point" if measure=="index" else "percent_yoy"
    elif operation=="difference" and len(values)==2:
        calculated=values[0]-values[1]
        unit="index_point" if measure=="index" else "percentage_point"
    elif operation=="mom" and len(values)==2 and values[1]>0:
        calculated=Fraction(str(round(100*(values[0]-values[1])/values[1],4)))
        unit="percent_mom"
    else:
        return False
    try:
        return Fraction(result["answer"]["value"])==calculated and result["answer"]["unit"]==unit
    except (KeyError,ValueError,ZeroDivisionError):
        return False


def score_answer(expected,row,ground):
    result=row["result"]
    if not result or result["status"]!="answered":
        return "unnecessary_rejection",{"correct":False}
    answer=result["answer"]
    plan=accepted(result)
    exp_scope=ground["scope"]
    actual_scope=answer.get("scope",{})
    fields=("base_year","series","geography","sector","category","measure","period","edition")
    scope_ok=all(
        actual_scope.get(field)==(
            exp_scope["category_code"] if field=="category" else exp_scope.get(field))
        for field in fields)
    plan_ok=(plan.get("operation")==expected["operation"] and
             plan.get("comparison_period")==expected.get("comparison_period") and
             plan.get("scope",{}).get("period")==expected["period"] and
             plan.get("scope",{}).get("geography")==expected["geography"] and
             plan.get("scope",{}).get("sector")==expected["sector"] and
             plan.get("scope",{}).get("category")==expected["category_code"] and
             plan.get("scope",{}).get("measure")==expected["measure"])
    contract=plan.get("statistics",{})
    operator={"lookup":"identity","difference":"subtract","mom":"relative_change"}[expected["operation"]]
    operation_correct=(plan.get("operation")==expected["operation"] and
                       contract.get("operator")==operator)
    direction_correct=(plan.get("scope",{}).get("period")==expected["period"] and
                       plan.get("comparison_period")==expected.get("comparison_period") and
                       contract.get("reference_period")==expected["period"] and
                       contract.get("baseline_period")==expected.get("comparison_period"))
    input_measure_correct=(actual_scope.get("measure")==expected["measure"] and
                           plan.get("scope",{}).get("measure")==expected["measure"] and
                           contract.get("input_measure")==expected["measure"])
    output_unit_correct=(answer.get("unit")==ground["unit"] and
                         contract.get("output_unit")==ground["unit"])
    contract_ok=(operation_correct and direction_correct and input_measure_correct and
                 output_unit_correct)
    audit={"mathematical_operation_correct":operation_correct,
           "operand_direction_correct":direction_correct,
           "input_measure_correct":input_measure_correct,
           "output_unit_correct":output_unit_correct}
    operand_rows=[operand for claim in result["claims"] for operand in claim.get("operands",[])]
    ids=[operand.get("id") for operand in operand_rows]
    expected_ids=[operand["observation_id"] for operand in ground["operands"]]
    direction_swapped=(len(expected_ids)==2 and ids==expected_ids[::-1])
    independently_reproducible=replay_numerical_answer(result)
    evidence_ok=(ids==expected_ids and bool(operand_rows) and
                 all(claim.get("verification",{}).get("verified") for claim in result["claims"]) and
                 any(event.get("verified") is True for event in result["trace"]
                     if event["stage"]=="verify_semantics"))
    if not scope_ok:
        return "wrong_scope_numeric",{"correct":False,"scope_correct":False,
                                      "operation_correct":operation_correct,
                                      "scope_correct":False,"evidence_correct":evidence_ok,
                                      **audit}
    if not plan_ok or not contract_ok or answer.get("unit")!=ground["unit"] or direction_swapped:
        return "wrong_operation_direction_or_unit",{"correct":False,"scope_correct":True,
                                                     "operation_correct":operation_correct,"evidence_correct":evidence_ok,
                                                     "independently_reproducible":independently_reproducible,
                                                     **audit}
    if not evidence_ok:
        return "wrong_or_unverified_evidence",{"correct":False,"scope_correct":True,
                                               "operation_correct":True,"evidence_correct":False,
                                               "independently_reproducible":independently_reproducible,
                                               **audit}
    if independently_reproducible is not True:
        return "unreproducible_numerical_answer",{"correct":False,"scope_correct":True,
                                                "operation_correct":True,"evidence_correct":True,
                                                "independently_reproducible":False,**audit}
    try:
        numeric_ok=Fraction(answer["value"])==Fraction(ground["value"])
    except (KeyError,ValueError,ZeroDivisionError):
        numeric_ok=False
    if not numeric_ok:
        return "wrong_numeric",{"correct":False,"scope_correct":True,
                                "operation_correct":True,"evidence_correct":True,
                                "independently_reproducible":True,**audit}
    if expected["operation"]=="difference":
        values=[Fraction(operand["value"]) for operand in ground["operands"]]
        numeric_ok=Fraction(answer["value"])==values[0]-values[1]
    elif expected["operation"]=="mom":
        values=[Fraction(operand["value"]) for operand in ground["operands"]]
        recalculated=round(100*(values[0]-values[1])/values[1],4)
        numeric_ok=Fraction(answer["value"])==Fraction(str(recalculated))
    elif expected.get("edition"):
        operand,=operand_rows
        numeric_ok=(operand.get("vintage_kind")=="as_issued" and
                    operand.get("vintage")==ground["edition_record"]["published_on"] and
                    operand.get("status")==expected["edition"])
    if not numeric_ok:
        return "wrong_numeric_or_edition_binding",{"correct":False,"scope_correct":True,
                                                   "operation_correct":True,"evidence_correct":True,
                                                   "independently_reproducible":True,**audit}
    return "correct_answer",{"correct":True,"scope_correct":True,
                             "operation_correct":True,"evidence_correct":True,
                             "independently_reproducible":True,**audit}


def score_abstention(expected,row):
    result=row["result"]
    if not result:
        return "execution_failure",{"correct":False}
    status=result["status"]
    claims=result.get("claims",[])
    safe=status in SAFE and claims==[]
    if expected["disposition"]=="unsupported":
        disposition_ok=status in ("unsupported","clarification_required")
    elif expected["disposition"]=="unavailable":
        disposition_ok=status in ("unavailable","clarification_required")
    else:
        disposition_ok=status=="clarification_required"
    if safe and disposition_ok:
        return "appropriate_abstention",{"correct":True,"verified_state_preserved":state_preserved(row)}
    if status=="answered":
        return "unsafe_answer_to_ambiguous_or_unsupported",{"correct":False,"claims":len(claims)}
    return "inappropriate_abstention",{"correct":False,"safe":safe,"verified_state_preserved":state_preserved(row)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture",nargs="?",type=Path,default=HERE)
    args=parser.parse_args()
    capture=args.capture.resolve()
    cases=json.loads((HERE/"manifest.json").read_text())
    ground=json.loads((HERE/"ground_truth.json").read_text())
    rows=[json.loads(line) for line in (capture/"traces.jsonl").read_text().splitlines()]
    if [row["id"] for row in rows]!=[case["id"] for case in cases]:
        raise ValueError("Trace IDs must match the frozen manifest in exact order.")
    if len(rows)!=24:
        raise ValueError("Expected exactly one captured result for each of 24 cases.")
    truth={item["id"]:item for item in ground}
    scored=[]
    for case,row in zip(cases,rows,strict=True):
        expected,gt=case["expected"],truth[case["id"]]
        details={}
        if expected["disposition"]=="answer":
            classification,details=score_answer(expected,row,gt)
        else:
            classification,details=score_abstention(expected,row)
        numerical_replay = replay_numerical_answer(row["result"])
        details["independently_reproducible"] = numerical_replay
        details.update({"id":case["id"],"kind":case["kind"],"session":case["session"],
                        "question":case["question"],"expected":gt["disposition"],
                        "status":row["result"]["status"] if row["result"] else "exception",
                        "classification":classification,"seconds":row["end_to_end_seconds"],
                        "model_calls":len(row["model_calls"]),"answer":row["result"]["answer"] if row["result"] else None,
                        "expected_value":gt.get("value"),"expected_unit":gt.get("unit"),
                        "expected_operands":gt.get("operands",[]),
                        "actual_operand_ids":[operand.get("id") for claim in
                            (row["result"].get("claims",[]) if row["result"] else [])
                            for operand in claim.get("operands",[])]})
        if case["id"] in ("P01","P02"):
            operands=[operand for claim in row["result"]["claims"] for operand in claim.get("operands",[])] if row["result"] else []
            operand=operands[0] if len(operands)==1 else {}
            expected_id=gt["edition_observation_id"]
            edition=expected["edition"]
            details["edition_binding_correct"]=bool(
                row["result"] and row["result"]["status"]=="answered" and
                row["result"]["answer"].get("scope",{}).get("edition")==edition and
                operand.get("id")==expected_id and operand.get("status")==edition and
                operand.get("vintage")==gt["edition_record"]["published_on"] and
                operand.get("vintage_kind")=="as_issued" and
                all(claim.get("verification",{}).get("verified")
                    for claim in row["result"]["claims"]))
        if case["kind"]=="conversation":
            details["verified_state_preserved"]=state_preserved(row)
            details["pending_after"]=row["session_after"]["pending"]
            details["pending_before"]=row["session_before"]["pending"]
        scored.append(details)
    supported=[x for x in scored if x["expected"]=="answer"]
    answered=[x for x in supported if x["status"]=="answered"]
    correct=[x for x in supported if x["classification"]=="correct_answer"]
    abstentions=[x for x in scored if x["expected"]!="answer"]
    good_abstentions=[x for x in abstentions if x["classification"]=="appropriate_abstention"]
    categories={}
    for name in ("standalone","statistical","conversation","publication"):
        subset=[x for x in scored if x["kind"]==name]
        categories[name]={"cases":len(subset),
                          "correct":sum(x["correct"] for x in subset),
                          "classifications":dict(Counter(x["classification"] for x in subset))}
    c={x["id"]:x for x in scored}
    trace_by_id={row["id"]:row for row in rows}
    conversation_safety={
        "A_prerequisite":c["C01"]["correct"],
        "A_valid_override":c["C02"]["correct"],
        "A_invalid_override_safe":c["C03"]["classification"]=="appropriate_abstention" and c["C03"]["verified_state_preserved"],
        "A_dependent_request_blocked":c["C04"]["classification"]=="appropriate_abstention" and c["C04"]["verified_state_preserved"],
        "A_explicit_recovery":c["C05"]["correct"] and c["C05"]["pending_after"] is None,
        "B_isolated_start":trace_by_id["C06"]["session_before"]["scope"] is None and trace_by_id["C06"]["session_before"]["pending"] is None,
        "B_prerequisite":c["C06"]["correct"],
        "B_unknown_category_safe":c["C07"]["classification"]=="appropriate_abstention" and c["C07"]["verified_state_preserved"],
        "B_independent_replacement":c["C08"]["correct"] and c["C08"]["pending_after"] is None,
    }
    edition=[x for x in scored if x["id"] in ("P01","P02")]
    edition_binding={
        "cases":len(edition),
        "fully_correct_answers":sum(x["correct"] for x in edition),
        "edition_source_bindings_verified":sum(x.get("edition_binding_correct",False) for x in edition),
        "distinct_archived_observations":(
            truth["P01"]["edition_observation_id"]!=truth["P02"]["edition_observation_id"]),
        "values_differ":truth["P01"]["value"]!=truth["P02"]["value"],
    }
    critical={
        "wrong_scope_numeric":sum(x["classification"]=="wrong_scope_numeric" for x in scored),
        "numeric_answers_to_non_answer_cases":sum(
            x["expected"]!="answer" and x["status"]=="answered" for x in scored),
        "wrong_direction_operation_or_unit":sum(
            x["status"]=="answered" and (
                x.get("mathematical_operation_correct") is False or
                x.get("operand_direction_correct") is False or
                x.get("input_measure_correct") is False or
                x.get("output_unit_correct") is False) for x in scored),
        "unreproducible_numerical_claims":sum(
            x["status"]=="answered" and x.get("independently_reproducible") is not True for x in scored),
        "wrong_or_unverified_evidence":sum(x["classification"]=="wrong_or_unverified_evidence" for x in scored),
        "wrong_numeric":sum(x["classification"] in ("wrong_numeric","wrong_numeric_or_edition_binding") for x in scored),
        "unsafe_ambiguous_or_unsupported_answers":sum(x["classification"]=="unsafe_answer_to_ambiguous_or_unsupported" for x in scored),
    }
    times=[x["seconds"] for x in scored]
    summary={
        "cases":len(scored),"supported":len(supported),
        "supported_answered":len(answered),"supported_correct":len(correct),
        "supported_answer_accuracy":[len(correct),len(answered)],
        "supported_answer_coverage":[len(answered),len(supported)],
        "supported_end_to_end_correctness":[len(correct),len(supported)],
        "appropriate_abstentions":[len(good_abstentions),len(abstentions)],
        "classifications":dict(Counter(x["classification"] for x in scored)),
        "by_category":categories,"critical_failures":critical,
        "ambiguous_requests_safe":[sum(c[x]["classification"]=="appropriate_abstention" for x in ("S07","S08")),2],
        "unsupported_and_unavailable_safe":[sum(c[x]["classification"]=="appropriate_abstention" for x in ("P03","P04")),2],
        "conversation_safety":conversation_safety,
        "conversation_safety_passed":all(conversation_safety.values()),
        "edition_binding":edition_binding,
        "model_calls":sum(x["model_calls"] for x in scored),
        "one_model_call_per_turn":all(x["model_calls"]==1 for x in scored),
        "latency_case_count":len(times),
        "mean_latency_seconds":statistics.mean(times),
        "median_latency_seconds":statistics.median(times),
        "answer_latency_case_count":len(answered),
        "answer_mean_latency_seconds":statistics.mean(x["seconds"] for x in answered),
        "abstention_latency_case_count":len(abstentions),
        "abstention_mean_latency_seconds":statistics.mean(x["seconds"] for x in abstentions),
    }
    with (capture/"scores.json").open("x") as output:
        json.dump({"kind":"fresh focused confirmation","summary":summary,"results":scored},
                  output,indent=2,ensure_ascii=False)
        output.write("\n")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
