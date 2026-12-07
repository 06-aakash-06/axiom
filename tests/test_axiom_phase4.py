"""Integrated planner, provenance and review regression tests."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.phase4.demo import LINKED
from src.axiom.capabilities import describe
from src.axiom.cli import proposals
from src.axiom.contracts import metadata
from src.axiom.data import Plan, QueryError, inputs
from src.axiom.impact import ClaimStore, impact
from src.axiom.planner import run
from src.axiom.registry import Registry, fingerprint, rule_key
from src.axiom.runtime import execute_plan
from src.axiom.verifier import verify_record


class Integration(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.registry=Registry(Path(self.temp.name)/"reviews.jsonl",sandbox=True)
        self.store=ClaimStore(Path(self.temp.name)/"claims.jsonl")
        self.specs=proposals()
        self.registry.stage(self.specs)

    def decide(self,i,action="approve"):
        spec=self.specs[i]
        self.registry.decide(rule_key(spec),action,fingerprint(spec),"test sandbox owner")

    def test_active_scope_and_historical_review(self):
        self.assertFalse(describe(self.registry,"yoy","Back")["available"])
        self.decide(0)
        self.assertEqual(run(LINKED,self.registry)["status"],"partial")
        self.decide(1)
        self.assertTrue(describe(self.registry,"yoy","Back")["available"])
        claim=run(LINKED,self.registry)["claims"][0]
        self.assertTrue(verify_record(claim,self.registry)["verified"])
        self.store.add(LINKED,[claim],self.registry)
        self.decide(0,"restore")
        event={"kind":"rule","old":rule_key(self.specs[1]),"new":rule_key(self.specs[0])}
        self.assertFalse(verify_record(claim,self.registry)["verified"])
        self.assertTrue(verify_record(claim,self.registry,mode="historical")["verified"])
        self.assertEqual(impact(self.store,self.registry,event,revalidate=False)["claims"][0]["status"],"requires_revalidation")
        self.assertEqual(impact(self.store,self.registry,event)["claims"][0]["status"],"no_longer_supported")
        forged=deepcopy(claim)
        forged["rule"]["event"]="0"*64
        self.assertFalse(verify_record(forged,self.registry,mode="historical")["verified"])

    def test_operand_compatibility(self):
        plan=Plan("yoy","2026-10")
        rows,_=inputs(plan)
        for field,value in (("period","2025-11"),("geography","Tamil Nadu"),
                            ("category","01"),("vintage_kind","publication"),("series","Back")):
            with self.subTest(field=field):
                changed=deepcopy(rows)
                changed[1][field]=value
                with self.assertRaises(QueryError):
                    metadata(plan,changed)

    def test_missing_final_cannot_fall_back_to_snapshot(self):
        question="What was the final All India headline inflation for October 2026?"
        answer=run(question,self.registry)
        self.assertEqual(answer["status"],"abstained")
        self.assertEqual(answer["claims"],[])
        self.assertEqual(answer["operation"],"availability")
        self.assertIsNone(answer["available_editions"]["final"])
        self.assertEqual([x["event"] for x in answer["trace"]],["select","tool_failure","select","complete"])
        self.assertNotIn("available_editions",run(question,self.registry,budget=1))

    def test_publication_impact_preserves_as_issued(self):
        p=Plan("fact","2026-08",edition="latest:2026-09-14")
        pinned=execute_plan(p,self.registry)
        self.store.add("August original vintage",[pinned],self.registry)
        self.store.add("August then latest",[pinned],self.registry,follow_latest=True)
        event={"kind":"publication","context":{"operation":"fact","period":"2026-08","edition":"final"}}
        a,b=impact(self.store,self.registry,event)["claims"]
        self.assertEqual(a["status"],"historical_claim_preserved")
        self.assertTrue(a["historical_replay"]["verified"])
        self.assertEqual(b["status"],"revalidated_with_changed_result")
        self.assertEqual((b["original_result"]["published"],b["revalidated"]["result"]["published"]),
                         ("4.820000","4.830000"))
        self.assertEqual(len(self.store.read()),2)

    def test_single_owner_runtime_and_numeric_tampering(self):
        q="Compare Tamil Nadu and All India headline inflation in October 2026"
        self.assertEqual(run(q,self.registry)["status"],"abstained")
        i=next(i for i,spec in enumerate(self.specs) if spec["operation"]=="comparison")
        self.decide(i)
        claim=run(q,self.registry)["claims"][0]
        self.assertEqual(claim["result"]["first_minus_second"],"1.200000")
        for change in ("operand","document","number"):
            with self.subTest(change=change):
                tampered=deepcopy(claim)
                if change=="operand":
                    tampered["operands"].reverse()
                elif change=="document":
                    tampered["documents"]=[]
                else:
                    tampered["result"]["first_minus_second"]="1.900000"
                self.assertFalse(verify_record(tampered,self.registry)["verified"])

    def test_decomposition_summary_is_independently_replayed(self):
        from scripts.phase4.demo import GAP
        from src.axiom.verifier import verify_composition
        for i,spec in enumerate(self.specs):
            if spec["operation"] in ("contribution","comparison"):
                self.decide(i)
        output=run(GAP,self.registry)
        self.assertEqual(len(output["claims"]),25)
        self.assertTrue(verify_composition(output,self.registry)["verified"])
        output["answer"]["rounding_residual_pp"]=0
        self.assertFalse(verify_composition(output,self.registry)["verified"])
