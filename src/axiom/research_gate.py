"""Conservative, deterministic completion checks for the shared research contract."""
from typing import Protocol, Sequence
from src.axiom.analytical_contracts import (
    GateDecision, Operation, PlanV1, ResolutionStatus, ToolResult, ToolStatus, derive_obligations,
)
from src.axiom.research_claims import ClaimReport


class ReceiptVerifier(Protocol):
    """Trusted independent verifier: return only obligations proven from receipts."""
    def verify(self, plan: PlanV1, results: Sequence[ToolResult]) -> set[str]: ...


class CompletionGate:
    def __init__(self, receipt_verifier=None):
        # The verifier is a trusted integration adapter, never a model or tool result.
        self.receipt_verifier = receipt_verifier

    def evaluate(self, plan, tool_results, evidence, *, claim_report=None):
        required = derive_obligations(plan.operation, plan.scope, plan.parameters, plan.external_requests)
        if plan.operation == Operation.HYBRID:
            required = tuple(dict.fromkeys((*required, *(obligation
                for step in plan.parameters.analytical_steps
                for obligation in derive_obligations(step.operation, step.scope, step.parameters, step.external_requests)))))
        satisfied = {'causal_restraint'}
        expected = len(plan.parameters.analytical_steps) if plan.operation == Operation.HYBRID else 1
        steps = plan.parameters.analytical_steps if plan.operation == Operation.HYBRID else (plan,)
        def ready(step, result):
            coverage = result.coverage
            if coverage.truncated or coverage.duplicate_keys:
                return False
            if step.operation == Operation.IMPUTATION_AUDIT:
                # An absence can be a requested audit outcome, but the trusted
                # verifier must establish it from complete publisher partitions.
                return (result.status in {ToolStatus.OK, ToolStatus.PARTIAL}
                        and len(set(coverage.missing_keys)) == len(coverage.missing_keys)
                        and coverage.expected == coverage.present + len(coverage.missing_keys))
            return (result.status == ToolStatus.OK and coverage.complete
                    and coverage.expected == coverage.present and not coverage.missing_keys
                    and not coverage.null_values)
        complete = len(tool_results) == expected and all(ready(step, r) for step, r in zip(steps, tool_results))
        # Receipt labels are declarations, not evidence of independent replay.
        # A separately injected verifier must validate the full operand set.
        if complete and self.receipt_verifier is not None:
            checked = self.receipt_verifier.verify(plan, tool_results)
            analytical = {'native_scope_bound', 'complete_relevant_coverage', 'back_series_national_general_only',
                          'publisher_source_replay', 'full_universe_checked', 'centi_unit_exact_comparison',
                          'independent_arithmetic_replay', 'distinct_native_code_count', 'matched_period_weights',
                          'six_matched_months_if_ratio', 'audit_imputation_flags_y_n_null_absent'}
            satisfied.update(set(checked).intersection(required, analytical))
        citation_ids = {item.id for item in evidence}
        valid_claim_report = (type(claim_report) is ClaimReport and claim_report.complete
                              and claim_report.request_count == len(plan.external_requests)
                              and all(0 <= item.proposal.request_index < len(plan.external_requests)
                                      and item.proposal.citation_id in citation_ids
                                      for item in claim_report.decisions))
        if plan.external_requests and valid_claim_report:
            satisfied.add('scoped_dated_external_citations')
            satisfied.add('claim_grounding_independently_verified')
        # Operation-specific obligations require a future explicit executor attestation;
        # a successful status or a model assertion is not proof of those checks.
        if plan.operation == Operation.HYBRID and plan.parameters.evidence_needs and not plan.external_requests:
            required = (*required, 'external_request_missing')
        if plan.operation == Operation.HYBRID and any(
            not any(req.evidence_need == need for req in plan.external_requests)
            for need in plan.parameters.evidence_needs
        ):
            required = (*required, 'external_need_unmapped')
        # Matching metadata alone is insufficient; the separate claim report
        # must establish support for every bounded source-attributed claim.
        if plan.external_requests:
            required = (*required, 'claim_grounding_independently_verified')
        unmet = tuple(x for x in required if x not in satisfied)
        has_work = any(r.rows or r.receipts for r in tool_results) or bool(evidence)
        status = ResolutionStatus.ANSWERED if not unmet else (ResolutionStatus.PARTIAL if has_work else ResolutionStatus.FAILED)
        return GateDecision(status, tuple(x for x in required if x in satisfied), unmet,
                            tuple(f'Unmet obligation: {x}' for x in unmet))
