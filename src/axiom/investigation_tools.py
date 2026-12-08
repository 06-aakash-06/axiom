"""Phase 6D tools behind scoped handles and verified observation dependencies."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from itertools import combinations
from subprocess import SubprocessError
from threading import local
from time import perf_counter_ns
from secrets import token_hex

from src.axiom.data import QueryError, shift
from src.axiom.dataset_qualification import Status, qualify
from src.axiom.datasets import CoverageError, FrozenDatasets, Request
from src.axiom.graph import CatalogueGraph, GraphQuery, Obligation
from src.axiom.investigation_contracts import Budget, Purpose, resolve_native
from src.axiom.semantic_evidence import (
    AnnualChangeRequest, ComparatorRequest, ComparisonRequest, annual_change, comparator_effect,
    observed_relationship, verify_annual_change, verify_comparator, verify_observed_relationship,
)
from src.axiom.semantic_ontology import series_id


TOOL_ERRORS = (QueryError, OSError, SubprocessError, ValueError, KeyError)


class AvailableSources(FrozenDatasets):
    """Report an unavailable local capture at the affected scope."""

    def retrieve(self, request):
        try:
            return super().retrieve(request)
        except FileNotFoundError as error:
            raise CoverageError(f"The frozen {request.dataset} capture is unavailable.") from error


class VerifiedOperands(FrozenDatasets):
    """Calculation adapter with access only to already verified observations."""

    def __init__(self, observations):
        self.observations = observations

    def retrieve(self, request):
        self.series(request)
        if request not in self.observations:
            raise CoverageError("The calculation requires a verified observation dependency.")
        return self.observations[request]


@dataclass(frozen=True)
class ToolCall:
    id: str
    action: str
    dependencies: tuple[str, ...]
    start_ns: int
    end_ns: int
    success: bool
    verification: str
    result: object = None
    error: str | None = None


class InvestigationTools:
    def __init__(self, request, budget: Budget, *, source_factory=AvailableSources):
        self.request = request
        self.budget = budget
        self.source_factory = source_factory
        self.data = source_factory()
        self.target = resolve_native(self.data, request)
        self.graph = None
        self.discovery = None
        self.trace = []
        self.history = {}
        self.observations = {}
        self.movements = {}
        self.local = local()
        self.started = perf_counter_ns()
        self.run_id = token_hex(6)
        self._record("resolve", (), lambda: (self.target, "native_identity"))

    def call_id(self, index):
        return f"t{index}-{self.run_id}"

    @property
    def graph_query(self):
        r = self.request
        return GraphQuery(
            r.target, (r.baseline, r.target.period), max_depth=8 if r.target.dataset == "cpi" else 0,
            comparators=r.target.dataset == "cpi", vintage=r.vintage, start=r.concept,
        )

    def _record(self, action, dependencies, execute):
        if len(self.trace) >= self.budget.tools:
            raise QueryError("Tool budget exhausted.")
        call = self._execute(self.call_id(len(self.trace)), action, dependencies, execute)
        self.trace.append(call)
        return call

    def _execute(self, identity, action, dependencies, execute):
        start = perf_counter_ns() - self.started
        try:
            result, verification = execute()
        except TOOL_ERRORS as error:
            return ToolCall(identity, action, dependencies, start, perf_counter_ns() - self.started,
                            False, "failed", error=str(error))
        return ToolCall(identity, action, dependencies, start, perf_counter_ns() - self.started,
                        True, verification, result)

    def _discover(self):
        r = self.request
        self.graph = CatalogueGraph(r.target, self.data)
        self.discovery = self.graph.query(self.graph_query)
        return self.discovery, "qualified"

    def candidates(self):
        return {} if self.discovery is None else {
            f"c{i}": candidate for i, candidate in enumerate(self.discovery.candidates)
        }

    def allowed(self, candidate):
        return (candidate.permitted_use == "direct_native_calculation"
                or (self.request.purpose == Purpose.CONTEXT
                    and candidate.permitted_use == "contextual_same_series_calculation"))

    def gaps(self):
        candidates = self.candidates()
        gaps = {
            key: [finding.reason for finding in candidate.qualification.findings
                  if finding.status in {Status.INCOMPATIBLE, Status.INSUFFICIENT, Status.UNKNOWN}]
            for key, candidate in candidates.items() if not self.allowed(candidate)
        }
        for key, reasons in gaps.items():
            if not reasons:
                reasons.append("Requested evidence purpose excludes contextual retrieval.")
        if self.discovery is None:
            gaps["discovery"] = ["Scoped evidence discovery has not completed."]
        elif not any(self.allowed(c) and c.requests and c.requests[0].dataset != "cpi"
                     and c.series != series_id(self.request.target) for c in candidates.values()):
            gaps["complementary"] = ["No qualified complementary series is available for this scope and purpose."]
        if self.discovery is not None:
            for hypothesis in self.discovery.hypotheses:
                gaps[hypothesis.path[-1].edge.id] = list(hypothesis.missing_evidence)
        if self.request.mechanism:
            gaps["mechanism"] = ["Channel-specific exposure, timing and controls are needed for causal assessment."]
        if self.request.constraints:
            gaps["constraints"] = list(self.request.constraints)
        failures = {call.id: [call.error] for call in self.trace if not call.success}
        return {**gaps, **failures}

    def _candidate(self, key, obligation):
        candidate = self.candidates().get(key)
        if candidate is None or candidate.obligation != obligation or not self.allowed(candidate):
            raise QueryError("Select a qualified candidate for the requested tool and evidence purpose.")
        return candidate

    def _source(self, native):
        if not hasattr(self.local, "data"):
            self.local.data = self.source_factory()
        source = self.local.data
        observation = source.retrieve(native)
        if (observation.series != source.series(native) or observation.period != native.period
                or observation.observed != observation.expected or not source.verify(native, observation)):
            raise QueryError("The observation failed source verification.")
        return observation, "source_replayed"

    def _fetch(self, pending, executor):
        # Reserve calculation slots before dispatching any implicit dependency.
        requests = list(dict.fromkeys(
            native for entries in pending for native in entries if native not in self.observations
        ))
        if len(requests) + len(pending) + len(self.trace) > self.budget.tools:
            raise QueryError("Tool budget cannot accommodate the verified observation dependencies.")
        futures = []
        for i, native in enumerate(requests):
            identity = self.call_id(len(self.trace) + i)
            futures.append((native, executor.submit(
                self._execute, identity, f"retrieve {series_id(native)} {native.period}",
                (self.history["discover"].id,), lambda native=native: self._source(native),
            )))
        for native, future in futures:
            call = future.result()
            self.trace.append(call)
            self.observations[native] = call

    def _prepare(self, action):
        tool, _, key = action.partition(" ")
        if tool == "decompose":
            candidate = self._candidate(key, Obligation.COMPARATORS)
            base = {native.period: native for native in candidate.requests}
            return candidate.requests, ComparatorRequest(
                base[self.request.baseline], base[self.request.target.period], self.request.vintage)
        if tool not in {"observe", "compare", "annual"}:
            raise QueryError("Unknown tool or invalid arguments.")
        candidate = self._candidate(key, Obligation.MOVEMENT)
        baseline, reference = candidate.requests
        if tool == "observe":
            return candidate.requests, None
        if tool == "compare":
            operation = "difference" if reference.unit == "percent_yoy" else "percent_change"
            return candidate.requests, ComparisonRequest(reference, baseline, operation)
        if reference.frequency != "monthly":
            raise QueryError("Annual comparison requires monthly requests.")
        operands = candidate.requests
        if reference.unit != "percent_yoy":
            lags = tuple(replace(native, period=shift(native.period, -12)) for native in operands)
            operands = tuple(dict.fromkeys((*operands, *lags)))
            assessed = qualify(reference, self.request.target, tuple(r.period for r in operands),
                               datasets=self.data, evidence_obligation=True,
                               vintage_policy=self.request.vintage, contextual_mapping=True)
            if assessed.status not in {Status.DIRECT, Status.CONTEXT}:
                raise QueryError("; ".join(f.reason for f in assessed.findings
                                          if f.status in {Status.INSUFFICIENT, Status.UNKNOWN, Status.INCOMPATIBLE}))
        return operands, AnnualChangeRequest(reference, baseline)

    def _calculate(self, spec, requests):
        calls = [self.observations[native] for native in requests]
        if not all(call.success for call in calls):
            raise CoverageError("At least one verified observation dependency is unavailable.")
        data = VerifiedOperands(dict(zip(requests, (call.result for call in calls), strict=True)))
        if spec is None:
            return tuple(call.result for call in calls), "source_replayed"
        if isinstance(spec, ComparatorRequest):
            result = comparator_effect(spec, data)
            verified = verify_comparator(spec, result, data)
        elif isinstance(spec, ComparisonRequest):
            result = data.compare(spec.reference, spec.baseline, spec.operation)
            verified = data.verify_comparison(spec.reference, spec.baseline, result)
        else:
            result = annual_change(spec, data)
            verified = verify_annual_change(spec, result, data)
        if not verified:
            raise QueryError("The calculation failed verification.")
        return result, "calculation_replayed"

    def _relate(self, left, right):
        if left == right or any(ref not in self.movements for ref in (left, right)):
            raise QueryError("Select two distinct verified same-family movement results.")
        a, b = (self.movements[ref] for ref in (left, right))
        data = VerifiedOperands({r: c.result for r, c in self.observations.items() if c.success})
        result = observed_relationship(a, b, data)
        if not verify_observed_relationship(a, b, result, data):
            raise QueryError("The observed relationship failed verification.")
        return result, "calculation_replayed"

    def _reverify(self, call_id):
        call = next((row for row in self.history.values()
                     if row.id == call_id and row.success
                     and row.verification in {"source_replayed", "calculation_replayed"}), None)
        if call is None:
            raise QueryError("Select a verified result in this investigation for replay.")
        if call.action.startswith("relate "):
            replayed, _ = self._relate(*call.dependencies)
        else:
            requests, spec = self._prepare(call.action)
            # Check each source binding again before replaying the exact calculation.
            if not all(self.data.verify(native, self.observations[native].result) for native in requests):
                raise QueryError("Source verification failed during replay.")
            replayed, _ = self._calculate(spec, requests)
        if replayed != call.result:
            raise QueryError("The result changed during verification.")
        return {"result_id": call_id, "replayed": True}, "result_replayed"

    def actions(self):
        available = ["discover", "gaps"]
        for key, candidate in self.candidates().items():
            if not self.allowed(candidate):
                continue
            if candidate.obligation == Obligation.COMPARATORS:
                available.append(f"decompose {key}")
                continue
            available.extend((f"compare {key}", f"observe {key}"))
            if candidate.requests[0].frequency == "monthly":
                available.append(f"annual {key}")
        for a, b in combinations(self.movements, 2):
            left, right = self.movements[a], self.movements[b]
            if (type(left) is type(right)
                    and getattr(left, "operation", None) == getattr(right, "operation", None)
                    and self.data.series(left.reference) != self.data.series(right.reference)):
                available.append(self._relation_action(a, b))
        if self.history:
            latest = next((row for row in reversed(self.history.values()) if row.success
                           and row.verification in {"source_replayed", "calculation_replayed"}), None)
            if latest is not None:
                available.append(f"verify {latest.id}")
        return [action for action in available if action not in self.history]

    @staticmethod
    def _relation_action(left, right):
        return "relate " + " ".join(sorted((left, right), key=lambda id_: int(id_.split("-", 1)[0][1:])))

    def execute(self, actions, executor: ThreadPoolExecutor):
        if (not isinstance(actions, list) or not 1 <= len(actions) <= self.budget.batch
                or any(not isinstance(action, str) or len(action) > 80 for action in actions)):
            raise QueryError("Invalid structured tool batch.")
        prepared = {}
        for action in actions:
            parts = action.split()
            action = " ".join(parts)
            if len(parts) == 3 and parts[0] == "relate" and all(ref in self.movements for ref in parts[1:]):
                action = self._relation_action(*parts[1:])
            if action in self.history or action in prepared:
                continue
            if len(self.trace) >= self.budget.tools:
                break
            if action == "discover":
                self.history[action] = self._record(action, (self.call_id(0),), self._discover)
            elif action == "gaps":
                dependencies = tuple(c.id for c in self.trace)
                self.history[action] = self._record(action, dependencies, lambda: (self.gaps(), "scoped_gaps"))
            elif len(parts) == 2 and parts[0] == "verify":
                call_id = parts[1]
                deps = tuple(row.id for row in self.history.values() if row.id == call_id)
                self.history[action] = self._record(action, deps, lambda: self._reverify(call_id))
            elif action.startswith("relate "):
                left, right = (parts[1:] if len(parts) == 3 else ("", ""))
                deps = tuple(ref for ref in (left, right) if ref in self.movements)
                self.history[action] = self._record(action, deps, lambda: self._relate(left, right))
            else:
                try:
                    prepared[action] = self._prepare(action)
                except TOOL_ERRORS as error:
                    def invalid():
                        raise QueryError(str(error))
                    deps = (self.history["discover"].id,) if "discover" in self.history else (self.call_id(0),)
                    self.history[action] = self._record(action, deps, invalid)
        if not prepared:
            return
        try:
            self._fetch([row[0] for row in prepared.values()], executor)
        except QueryError as error:
            if len(self.trace) < self.budget.tools:
                def exhausted():
                    raise QueryError(str(error))
                self._record("budget", (), exhausted)
            raise
        for action, (requests, spec) in prepared.items():
            deps = tuple(self.observations[native].id for native in requests)
            call = self._record(action, deps, lambda: self._calculate(spec, requests))
            self.history[action] = call
            if call.success and isinstance(spec, (ComparisonRequest, AnnualChangeRequest)):
                self.movements[call.id] = spec
