"""Bounded coordinator using injected implementations of the frozen v1 protocols."""
from time import monotonic
from src.axiom.analytical_contracts import (
    BudgetExceeded, BudgetTracker, Coverage, Operation, ResearchResult, ResolutionStatus, derive_obligations,
)
from src.axiom.research_gate import CompletionGate
from src.axiom.research_claims import enforce_budget_ceiling, synthesize


def _ordered_composite_rows(rows):
    if not rows or not all(isinstance(row,dict) and 'geography' in row and 'period' in row for row in rows):
        return rows
    return tuple(sorted(rows, key=lambda row: (row['geography'], row['period'], row.get('sector',''),
        row.get('code',''), tuple(row.get('included_codes',())))))


class Coordinator:
    def __init__(self, analytics, external, gate=None, *, clock=monotonic, cancelled=lambda: False):
        self.analytics, self.external = analytics, external
        self.gate = gate or CompletionGate()
        self.clock, self.cancelled = clock, cancelled

    def run(self, plan, *, budget, emit):
        tracker = BudgetTracker(budget)
        start = self.clock()
        results, evidence, warnings, evidence_by_request = [], [], [], []
        steps = plan.parameters.analytical_steps if plan.operation == Operation.HYBRID else (plan,)

        def checkpoint():
            tracker.check_job_wall(self.clock() - start)
            if self.cancelled():
                raise InterruptedError('Research job cancelled.')

        def event(name, detail):
            tracker.record_trace_event()
            emit(name, detail)

        try:
            enforce_budget_ceiling(budget)
            if hasattr(self.analytics, 'begin_job'):
                self.analytics.begin_job(budget, cancelled=self.cancelled)
            tracker.check_scope(plan.scope)
            for step in steps:
                checkpoint()
                tracker.check_scope(step.scope)
                tracker.record_tool_invocation()
                event('Analytical tool started', {'operation': step.operation.value})
                if hasattr(self.analytics, 'execute_with_audit'):
                    result, audit = self.analytics.execute_with_audit(step, budget=budget)
                    event('SQL execution', {'queries': [
                        {'template': template, 'sql': sql, 'parameters': list(params)}
                        for template, sql, params in audit.queries], 'duration_ms': audit.duration_ms})
                else:
                    result = self.analytics.execute(step, budget=budget)
                if len(result.rows) > budget.max_rows:
                    raise BudgetExceeded('max_rows', budget.max_rows, len(result.rows))
                results.append(result)
                warnings.extend(result.warnings)
                event('Analytical tool completed', {'status': result.status.value, 'rows': len(result.rows)})
                checkpoint()
            if plan.external_requests and hasattr(self.external, 'begin_job'):
                self.external.begin_job(budget, cancelled=self.cancelled)
            for index, request in enumerate(plan.external_requests):
                checkpoint()
                tracker.record_tool_invocation()
                tracker.record_search()
                event('External research started', {'evidence_need': request.evidence_need})
                try:
                    search_with_reserve = getattr(self.external, 'search_with_reserve', None)
                    if search_with_reserve:
                        items = search_with_reserve(request, budget=budget,
                                                    remaining_requests=len(plan.external_requests) - index - 1)
                    else:
                        items = self.external.search(request, budget=budget)
                    if not isinstance(items, (list, tuple)):
                        raise ValueError('External research returned an invalid result collection.')
                    available = max(0, budget.max_fetched_docs * 3 - len(evidence))
                    if len(items) > available:
                        warnings.append('External evidence limit reached; remaining candidates were not evaluated.')
                        items = items[:available]
                    evidence_by_request.append(items)
                    evidence.extend(items)
                    warnings.extend(getattr(self.external, 'errors', ()))
                    if hasattr(self.external, 'errors'):
                        self.external.errors.clear()
                    event('External research completed', {'sources': len(items)})
                except BudgetExceeded:
                    raise
                except (OSError, ValueError, TimeoutError) as exc:
                    evidence_by_request.append([])
                    warnings.append(f'External research unavailable ({type(exc).__name__}).')
                checkpoint()
        except (BudgetExceeded, InterruptedError) as exc:
            warnings.append(str(exc))
        except Exception as exc:
            warnings.append(f'Tool execution stopped ({type(exc).__name__}).')
        fetcher = getattr(self.external, 'fetcher', None)
        def verify_pdf(document):
            from src.axiom.research_web import IsolatedFetcher, extract_pdf
            if type(fetcher) is not IsolatedFetcher:
                raise ValueError('PDF verification requires the isolated job fetcher.')
            return extract_pdf(document.body, min(fetcher.remaining(), budget.external_request_timeout_s),
                               cancelled=self.cancelled)

        report = synthesize(plan.external_requests, evidence_by_request,
                            getattr(self.external, 'documents', {}),
                            getattr(self.external, 'source_types', {}), pdf_extractor=verify_pdf)
        try:
            checkpoint()
            for item in report.decisions:
                event('Claim verification', {'claim_id': item.proposal.id,
                      'request_index': item.proposal.request_index, 'citation_id': item.proposal.citation_id,
                      'geography_required': bool(plan.external_requests[item.proposal.request_index].geography),
                      'period_required': bool(plan.external_requests[item.proposal.request_index].period_start or plan.external_requests[item.proposal.request_index].period_end),
                      'claim_class': item.proposal.claim_class.value,
                      'supported': item.supported, 'partial_period':item.partial_period,
                      'checks': dict(item.checks), 'unresolved': list(item.reasons)})
            for index, left, right in report.conflicts:
                event('Potential source conflict', {'request_index': index, 'citations': [left, right]})
            for gap in report.gaps:
                event('Evidence gap', {'reason': gap})
        except (BudgetExceeded, InterruptedError) as exc:
            warnings.append(str(exc))
            report = None
        decision = (self.gate.evaluate(plan, results, evidence, claim_report=report)
                    if isinstance(self.gate, CompletionGate) else self.gate.evaluate(plan, results, evidence))
        verifier = getattr(self.gate, 'receipt_verifier', None)
        if verifier is not None and getattr(verifier, 'last_queries', None):
            event('Verification SQL', {'queries': verifier.last_queries})
        if verifier is not None and getattr(verifier, 'last_sources', None):
            event('Verification sources', {'sources': verifier.last_sources})
        analytical_obligations = set().union(*(set(derive_obligations(s.operation,s.scope,s.parameters,s.external_requests))
                                               for s in steps)) - {'scoped_dated_external_citations','causal_restraint'}
        independently_verified = bool(verifier is not None and results and analytical_obligations and
                                      analytical_obligations <= set(decision.satisfied_obligations))
        vintage_warnings = tuple(w for w in warnings if 'release_status=' in w or 'release vintage' in w.lower())
        event('Analytical verification', {'independently_verified':independently_verified,
              'satisfied_obligations':list(decision.satisfied_obligations),
              'release_vintage_qualified':bool(vintage_warnings), 'vintage_warnings':list(vintage_warnings)})
        if warnings and decision.status == ResolutionStatus.ANSWERED:
            status = ResolutionStatus.PARTIAL
        else:
            status = decision.status
        rows = tuple(row for result in results for row in result.rows)
        if plan.operation == Operation.HYBRID:
            rows = _ordered_composite_rows(rows)
        receipts = tuple(receipt for result in results for receipt in result.receipts)
        coverage = None
        if results:
            coverage = Coverage(sum(r.coverage.expected for r in results), sum(r.coverage.present for r in results),
                                tuple(x for r in results for x in r.coverage.missing_keys),
                                sum(r.coverage.null_values for r in results),
                                tuple(x for r in results for x in r.coverage.duplicate_keys),
                                len(results) == (len(plan.parameters.analytical_steps) if plan.operation == Operation.HYBRID else 1)
                                and all(r.coverage.complete for r in results),
                                any(r.coverage.truncated for r in results))
        supported_ids = {d.proposal.citation_id for d in report.decisions if d.supported} if report else set()
        grounded = [item for item in evidence if item.id in supported_ids]
        # Quotes are presented as source passages, never promoted into causal claims.
        passages = list(dict.fromkeys(f'[{e.id}] {e.claim_class.value}: {e.excerpt}' for e in grounded))
        answer = ('Analytical results and source passages are available below.' if rows or passages
                  else 'No verified result was completed.')
        units = tuple(dict.fromkeys(result.units for result in results if result.rows and result.units))
        if units:
            answer += ' Units: ' + ', '.join(units) + '.'
        if independently_verified:
            answer += ' Analytical verification passed.'
            if vintage_warnings:
                answer += ' Release vintage remains unresolved for some observations.'
        if passages:
            answer += '\n' + '\n'.join(passages)
        if evidence:
            labels = {'observation': [], 'association': [], 'mechanism': [], 'causal': []}
            for item in evidence:
                labels[item.claim_class.value].append(item.id)
            answer += '\nCandidate source statements by class: ' + '; '.join(
                f'{label}: {", ".join(ids)}' for label, ids in labels.items() if ids)
            answer += '. Verified quotes are publisher-attributed statements, not independently established facts; associations and mechanisms do not establish causality.'
        if decision.unmet_obligations:
            answer += ' Some requested evidence or verification remains unresolved.'
        return ResearchResult('1', status, plan, answer, rows, coverage, receipts,
                              tuple(evidence), tuple(dict.fromkeys((*decision.unmet_obligations,
                                  *(report.gaps if report else ())))), tuple(warnings))
