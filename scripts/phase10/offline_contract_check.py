"""Exercise the compiler contract with a local fixture provider, never a model call.

This is a mechanical integration check only. Its fixture decisions are not semantic
evaluation, model evidence, human review, or publication authorization.
"""
from dataclasses import asdict
import json
from pathlib import Path
import shutil
import tempfile

from src.axiom.groq_provider import MODEL_ID
from src.axiom.semantic_compiler import (
    SemanticCompilerRun, build_candidate_frame,
)
from src.axiom.semantic_store import STORE
from src.discovery.model import ModelCall
from scripts.phase10.prepare import PHASE10_STORE


class _FixtureProvider:
    def __init__(self, stage="compiler_selection"):
        self.stage = stage
        self.model = "offline-contract-fixture"

    def for_stage(self, stage):
        return _FixtureProvider(stage)

    @staticmethod
    def _packet(prompt):
        marker = "Packet: " if "Packet: " in prompt else "Pair: "
        return json.loads(prompt.rsplit(marker, 1)[1])

    def propose(self, prompt, schema):
        if self.stage == "compiler_selection":
            rows = self._packet(prompt)["candidate_pairs"]
            chosen = next((row for row in rows
                           if any("paddy" in item.casefold() and "excluding" not in item.casefold()
                                  for item in (row[2], row[4]))), rows[0])
            response = {
                "action": "select", "candidate_id": chosen[0],
                "reason": "Select an exact paddy pair whose measures need checking.",
                "analyst_objective": "Determine whether the market price and crop statistic share a usable scope.",
            }
        elif self.stage == "compiler_evidence":
            candidate = self._packet(prompt)["candidate"]
            response = {
                "action": "inspect", "facet": "native_series",
                "term_handle": candidate["left"]["term_handle"],
                "counterexample_facet": "none",
                "reason": "Read each selected endpoint's exact series measure and unit.",
            }
        else:
            packet = self._packet(prompt)
            pair = packet["selected_pair"]
            acquired = packet["acquired_evidence"]
            citations = []
            for term in pair:
                handle = term["term_handle"]
                evidence = acquired[handle]["native_series"][0]["evidence_handle"]
                citations.append(evidence)
            response = {
                "decision": "distinct_from",
                "interpretation": "The selected descriptors measure different statistical quantities.",
                "basis_evidence_handles": [],
                "contrast_evidence_handles": citations,
                "uncertainty": "The descriptors alone do not establish an economic relationship.",
                "alternative_explanation": "Shared crop names may refer to distinct series scopes.",
                "downstream_action": "compare_only_after_scope_check",
            }
        if not _schema_shape(response, schema):
            raise AssertionError(f"Offline fixture does not satisfy the {self.stage} schema.")
        return ModelCall(
            response=json.dumps(response, ensure_ascii=False, separators=(",", ":")),
            input_tokens=0, output_tokens=0, elapsed_s=0.0, billed_usd=0.0,
            finish_reason="stop", done=True, thinking_tokens=0,
            model_identity=self.model, requested_output_tokens=0,
            requested_context_tokens=0, requested_thinking=False,
            provider_metadata={"provider": "offline_contract_fixture"},
        )


def _schema_shape(value, schema):
    from src.axiom.groq_provider import _matches_schema
    return _matches_schema(value, schema)


def run_check(*, source_store=PHASE10_STORE):
    source_store = Path(source_store)
    if not source_store.is_file():
        if Path(STORE).is_file():
            source_store = Path(STORE)
        else:
            raise FileNotFoundError("Restore an authorized local semantic store before this check.")
    with tempfile.TemporaryDirectory(prefix="axiom-phase10-contract-") as temporary:
        isolated_store = Path(temporary) / "semantic.sqlite"
        shutil.copy2(source_store, isolated_store)
        case = build_candidate_frame("boundary", path=isolated_store)
        result = SemanticCompilerRun(
            _FixtureProvider(), case, path=isolated_store, max_calls=3, max_tools=12,
        ).run()
        if result["status"] != "reviewable_candidate":
            raise AssertionError(
                f"Offline compiler contract failed at {result.get('failure_stage')}: "
                + str(result.get("failure") or result.get("compiler") or result["status"])
            )
        if not result["compiler"].get("evidence_integrity"):
            raise AssertionError("Run-scoped evidence integrity did not pass.")
        if result["model_calls"] != 3 or result["tool_calls"] < 2:
            raise AssertionError("The bounded contract path did not exercise all three stages and tools.")
        return {
            "fixture_provider_only": True,
            "network_or_model_calls": 0,
            "result": result["status"],
            "model_stages": result["model_calls"],
            "evidence_tool_calls": result["tool_calls"],
            "compiler_integrity": "pass",
            "human_review_required": True,
            "published": False,
            "semantic_evaluation_claim": False,
        }


if __name__ == "__main__":
    print(json.dumps(run_check(), indent=2))
