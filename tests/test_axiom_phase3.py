"""Scope, approval lifecycle, official source replay and failure handling."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.phase3.freeze import OUT, verify
from src.axiom.cli import ask,proposals
from src.axiom.data import QueryError,interpret
from src.axiom.graph import traverse
from src.axiom.investigate import investigation,public_case
from src.axiom.registry import Registry,RegistryError,fingerprint,rule_key
from src.axiom.verifier import verify_record
from src.discovery.model import ModelCall


class Runtime(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"ledger"
        self.registry=Registry(self.path,sandbox=True)
        self.spec=proposals()
        self.registry.stage(self.spec)

    def vote(self,i,decision="approve"):
        spec=self.spec[i]
        return self.registry.decide(rule_key(spec),decision,fingerprint(spec),"test namespace only")

    def test_hash_and_namespace_approval_gate(self):
        with self.assertRaises(RegistryError):
            self.registry.resolve("yoy")
        with self.assertRaises(RegistryError):
            self.registry.decide(rule_key(self.spec[1]),"approve","not the hash","review")
        self.vote(1)
        with self.assertRaises(RegistryError):
            Registry(self.path).resolve("yoy")
        event_file=self.path.read_text().replace("test namespace only","modified review")
        self.path.write_text(event_file)
        with self.assertRaises(RegistryError):
            self.registry.resolve("yoy")

    def test_rejection_is_terminal_and_experiment_stays_labelled(self):
        self.vote(1,"reject")
        with self.assertRaises(RegistryError):
            self.vote(1)
        experiment,tag=self.registry.resolve("yoy",experimental=True)
        self.assertEqual((experiment["version"],tag["mode"]),(2,"experimental"))
        with self.assertRaises(RegistryError):
            self.registry.resolve("yoy")

    def test_reviewed_linked_rule_and_restore_change_runtime(self):
        q="Validate linked All India Combined headline inflation for January 2022"
        self.vote(0)
        self.assertEqual(ask(q,self.registry)["status"],"abstain")
        self.vote(1)
        record=ask(q,self.registry)["evidence"]
        self.assertTrue(verify_record(record,self.registry)["verified"])
        self.vote(0,"restore")
        self.assertFalse(verify_record(record,self.registry)["verified"])
        self.assertEqual(ask(q,self.registry)["status"],"abstain")

    def test_unverified_legacy_period_keeps_published_value(self):
        self.vote(1)
        q="Validate linked All India Combined headline inflation for April 2020"
        self.assertEqual(ask(q,self.registry)["status"],"abstain")
        self.assertEqual(ask("What was linked All India Combined headline inflation for April 2020?",
                             self.registry)["status"],"verified")

    def test_grounded_new_query_and_mapping(self):
        a=ask("What was the Bihar Urban CPI index in June 2026?",self.registry)
        self.assertEqual(a["evidence"]["result"]["published"],"104.800000")
        b=ask("What was food inflation in October 2026?",self.registry)
        c=ask("What was Food and beverages inflation in October 2026?",self.registry)
        self.assertEqual(b["evidence"]["result"]["published"],"8.940000")
        self.assertEqual(c["evidence"]["result"]["published"],"8.510000")

    def test_abstain_on_unavailable_as_issued_pair_and_cross_base(self):
        for q in ["Compare provisional and final All India headline inflation in October 2026",
                  "Compare base 2012 CPI and base 2024 in October 2026"]:
            self.assertEqual(ask(q,self.registry)["status"],"abstain")
        with self.assertRaises(QueryError):
            interpret("Compare October and September 2026 headline inflation")

    def test_experimental_replay_requires_explicit_flag(self):
        result=ask("What was the Food and beverages contribution to headline inflation in October 2026?",
                   self.registry,experimental=True)
        self.assertEqual(result["evidence"]["rule"]["mode"],"experimental")
        self.assertFalse(verify_record(result["evidence"],self.registry)["verified"])
        self.assertTrue(verify_record(result["evidence"],self.registry,allow_experimental=True)["verified"])

    def test_tampering_uses_independent_source_and_arithmetic(self):
        self.vote(2)
        q="What was the Food and beverages contribution to headline inflation in October 2026?"
        record=ask(q,self.registry)["evidence"]
        changes=[("result","contribution","9"),("rule","key","axiom:cpi-division-contribution@9"),
                 ("claim","unit","percent_yoy"),("operands",0,record["operands"][13])]
        for outer,key,val in changes:
            with self.subTest(outer=outer):
                modified=deepcopy(record)
                modified[outer][key]=val
                self.assertFalse(verify_record(modified,self.registry)["verified"])
        altered=deepcopy(record)
        altered["documents"].pop()
        self.assertFalse(verify_record(altered,self.registry)["verified"])
        swapped=deepcopy(record)
        swapped["operands"][0],swapped["operands"][13]=swapped["operands"][13],swapped["operands"][0]
        self.assertFalse(verify_record(swapped,self.registry)["verified"])

    def test_causal_traversal_carries_gaps(self):
        result=traverse("crude_oil","headline_inflation")
        self.assertEqual(len(result["path"]),3)
        self.assertIsNone(result["estimate"])
        self.assertTrue(result["missing_evidence"])


class Audit(unittest.TestCase):
    def test_frozen_results_and_precision(self):
        self.assertEqual(verify()["counts"]["evaluation"],450)
        r=json.loads((OUT/"scope_results.json").read_text())
        self.assertEqual(r["precision_check"]["phase2_and_exact_disagreements"],0)
        self.assertEqual(r["evaluation"]["learned"]["evaluation"]["false_accepts"],0)
        self.assertEqual(r["evaluation"]["static_current_only"]["evaluation"]["incorrect_abstentions"],108)
        self.assertEqual(json.loads((OUT/"weight_stress.json").read_text())["primary_policy"]["false_accepts"],24)

    def test_invalid_agent_action_cannot_mutate_registry(self):
        class ScriptedInvalidProvider:
            def propose(self,prompt,schema):
                return ModelCall('{"next":"execute_sql","reason":"arbitrary"}',1,1,0,0)
        case=public_case(json.loads((OUT/"scope_evaluation.json").read_text())[0])
        result=investigation({**case,"evaluation_id":"scripted-invalid-test"}, {},ScriptedInvalidProvider())
        self.assertEqual(result["invalid"],2)
        self.assertEqual(result["decision"]["outcome"],"budget_or_provider_stop")
