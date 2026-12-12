"""Bounded dependency-aware execution for independent, read-only CPI investigations."""

from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import StrEnum
from threading import Barrier, BrokenBarrierError, Event
from time import monotonic_ns
import re

from src.axiom.data import Plan, QueryError


class TaskKind(StrEnum):
    FACTUAL_LOOKUP = "factual_lookup"
    VERIFIED_COMPARISON = "verified_comparison"


class TaskStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class InvestigationTask:
    task_id: str
    kind: TaskKind
    plan: Plan
    depends_on: tuple[str, ...] = ()
    read_only: bool = True

    def __post_init__(self):
        if not isinstance(self.task_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", self.task_id):
            raise QueryError("Task IDs must contain 1-64 letters, numbers, underscores or hyphens.")
        if not isinstance(self.kind, TaskKind) or not isinstance(self.plan, Plan):
            raise QueryError("Tasks require a typed task kind and CPI plan.")
        if (not isinstance(self.depends_on, tuple) or len(self.depends_on) > 16
                or any(not isinstance(item, str) or not item for item in self.depends_on)
                or len(set(self.depends_on)) != len(self.depends_on)):
            raise QueryError("Task dependencies must be a bounded tuple of distinct task IDs.")
        if self.read_only is not True:
            raise QueryError("Parallel investigation workers cannot write authoritative graph state.")
        if self.kind == TaskKind.FACTUAL_LOOKUP and (self.plan.operation != "fact" or self.depends_on):
            raise QueryError("Factual lookup tasks must be independent published-value reads.")
        if self.kind == TaskKind.VERIFIED_COMPARISON and (
                self.plan.operation != "comparison" or len(self.depends_on) != 2
                or not self.plan.other_geography and not self.plan.other_sector):
            raise QueryError("Verified comparisons require two dependencies and one explicit geography or sector contrast.")

    @classmethod
    def from_payload(cls, payload):
        if not isinstance(payload, dict) or set(payload) - {"task_id", "kind", "plan", "depends_on", "read_only"}:
            raise QueryError("Task payload contains unknown fields.")
        raw_plan = payload.get("plan")
        if not isinstance(raw_plan, dict) or set(raw_plan) - set(Plan.__dataclass_fields__):
            raise QueryError("Provide a typed CPI plan with known fields only.")
        dependencies = payload.get("depends_on", [])
        if not isinstance(dependencies, list):
            raise QueryError("depends_on must be an array.")
        try:
            return cls(payload["task_id"], TaskKind(payload["kind"]), Plan(**raw_plan),
                       tuple(dependencies), payload.get("read_only", True))
        except (KeyError, TypeError, ValueError) as error:
            raise QueryError(f"Invalid task contract: {error}") from error


@dataclass(frozen=True)
class ReadOnlyContext:
    source_root: str
    source_snapshot_sha256: str
    graph_version: str | None = None


@dataclass(frozen=True)
class TaskReceipt:
    task_id: str
    kind: str
    status: str
    depends_on: tuple[str, ...]
    scope: dict | None
    source_snapshot_sha256: str
    graph_version: str | None
    started_at: str
    ended_at: str
    start_ns: int
    end_ns: int
    elapsed_ms: float
    verified: bool
    output: dict | None = None
    error: str | None = None


class InvestigationOrchestrator:
    """Run typed read-only tasks in topological waves and verify each receipt."""

    def __init__(self, *, max_workers=4, timeout_seconds=10.0, worker=None):
        if type(max_workers) is not int or not 1 <= max_workers <= 8:
            raise QueryError("Use between one and eight investigation workers.")
        if not isinstance(timeout_seconds, (int, float)) or not 0.01 <= timeout_seconds <= 30:
            raise QueryError("Task timeout must be between 0.01 and 30 seconds.")
        self.max_workers = max_workers
        self.timeout_seconds = float(timeout_seconds)
        self.worker = worker or self._verified_worker

    def run(self, tasks, *, serial=False):
        tasks = tuple(tasks)
        by_id = self._validate(tasks)
        from src.axiom.contracts import snapshot_digest
        from src.discovery.fixtures import ROOT

        context = ReadOnlyContext(str(ROOT), snapshot_digest(), None)
        workers = 1 if serial else self.max_workers
        all_start = monotonic_ns()
        all_started_at = _now()
        receipts = {}
        pending = dict(by_id)
        timed_out = False
        while pending:
            ready = [task for task in pending.values() if set(task.depends_on) <= set(receipts)]
            if not ready:
                raise QueryError("Task graph did not make progress; a dependency cycle is present.")
            runnable = []
            for task in sorted(ready, key=lambda item: item.task_id):
                failed_dependencies = [dep for dep in task.depends_on if receipts[dep].status != TaskStatus.SUCCEEDED]
                if failed_dependencies:
                    receipts[task.task_id] = self._terminal_receipt(
                        task, context, TaskStatus.BLOCKED,
                        "Dependency did not produce a verified result: " + ", ".join(failed_dependencies))
                    pending.pop(task.task_id)
                else:
                    runnable.append(task)
            for offset in range(0, len(runnable), workers):
                batch = runnable[offset:offset + workers]
                gate = Barrier(len(batch)) if len(batch) > 1 else None
                stop_events = {task.task_id: Event() for task in batch}
                executor = ThreadPoolExecutor(max_workers=len(batch), thread_name_prefix="axiom-investigation")
                futures = {
                    executor.submit(self._run_one, task, context,
                                    {dep: receipts[dep] for dep in task.depends_on},
                                    stop_events[task.task_id], gate): task
                    for task in batch
                }
                done, not_done = wait(futures, timeout=self.timeout_seconds)
                for future in done:
                    task = futures[future]
                    try:
                        receipts[task.task_id] = future.result()
                    except BaseException as error:
                        receipts[task.task_id] = self._terminal_receipt(
                            task, context, TaskStatus.FAILED, _error_text(error))
                if not_done:
                    timed_out = True
                    if gate:
                        gate.abort()
                    for future in not_done:
                        task = futures[future]
                        stop_events[task.task_id].set()
                        future.cancel()
                        receipts[task.task_id] = self._terminal_receipt(
                            task, context, TaskStatus.TIMED_OUT,
                            f"Worker exceeded {self.timeout_seconds:.3f}s; cancellation was requested.")
                executor.shutdown(wait=not bool(not_done), cancel_futures=True)
                for task in batch:
                    pending.pop(task.task_id, None)
        all_end = monotonic_ns()
        ordered = [receipts[task.task_id] for task in tasks]
        statuses = {receipt.status for receipt in ordered}
        return {
            "status": "succeeded" if statuses == {TaskStatus.SUCCEEDED}
                      else "partial" if TaskStatus.SUCCEEDED in statuses else "failed",
            "context": asdict(context),
            "execution_mode": "serial" if serial else "parallel",
            "worker_limit": workers,
            "started_at": all_started_at,
            "ended_at": _now(),
            "elapsed_ms": (all_end - all_start) / 1_000_000,
            "overlap_pairs": _overlap_pairs(ordered),
            "authoritative_graph_writes": 0,
            "timed_out": timed_out,
            "receipts": [asdict(receipt) for receipt in ordered],
        }

    @staticmethod
    def _validate(tasks):
        if not tasks or len(tasks) > 32 or any(not isinstance(task, InvestigationTask) for task in tasks):
            raise QueryError("Provide between one and 32 typed investigation tasks.")
        by_id = {task.task_id: task for task in tasks}
        if len(by_id) != len(tasks):
            raise QueryError("Task IDs must be unique.")
        for task in tasks:
            missing = set(task.depends_on) - set(by_id)
            if missing or task.task_id in task.depends_on:
                raise QueryError(f"Task {task.task_id} has an unknown or self dependency.")
        visited, visiting = set(), set()

        def visit(task_id):
            if task_id in visiting:
                raise QueryError("Task dependencies must form an acyclic graph.")
            if task_id in visited:
                return
            visiting.add(task_id)
            for dependency in by_id[task_id].depends_on:
                visit(dependency)
            visiting.remove(task_id)
            visited.add(task_id)

        for task_id in by_id:
            visit(task_id)
        return by_id

    def _run_one(self, task, context, dependencies, stop_event, gate):
        start_ns, started_at = monotonic_ns(), _now()
        try:
            if gate:
                gate.wait(timeout=self.timeout_seconds)
            start_ns, started_at = monotonic_ns(), _now()
            if stop_event.is_set():
                return self._receipt(task, context, TaskStatus.CANCELLED, started_at, start_ns,
                                     output=None, verified=False, error="Cancellation requested before execution.")
            output = self.worker(task, context, dependencies, stop_event)
            if stop_event.is_set():
                return self._receipt(task, context, TaskStatus.CANCELLED, started_at, start_ns,
                                     output=None, verified=False, error="Cancellation requested during execution.")
            if (not isinstance(output, dict) or not isinstance(output.get("verification"), dict)
                    or output["verification"].get("verified") is not True):
                raise QueryError("Worker returned no passing verification receipt.")
            return self._receipt(task, context, TaskStatus.SUCCEEDED, started_at, start_ns,
                                 output=output, verified=True)
        except BrokenBarrierError:
            status, message = TaskStatus.CANCELLED, "The start barrier was cancelled."
        except BaseException as error:
            status, message = TaskStatus.FAILED, _error_text(error)
        return self._receipt(task, context, status, started_at, start_ns,
                             output=None, verified=False, error=message)

    def _verified_worker(self, task, context, dependencies, stop_event):
        if stop_event.is_set():
            raise QueryError("Cancellation requested before source access.")
        from src.axiom.registry import Registry
        from src.axiom.runtime import execute_plan
        from src.axiom.verifier import verify_record

        registry = Registry()
        if task.kind == TaskKind.FACTUAL_LOOKUP:
            record = execute_plan(task.plan, registry)
            verdict = verify_record(record, registry)
            if stop_event.is_set():
                raise QueryError("Cancellation requested after source replay.")
            if record.get("snapshot_sha256") != context.source_snapshot_sha256 or not verdict.get("verified"):
                raise QueryError(verdict.get("error", "Source or numerical verification failed."))
            from src.axiom.runtime import claim_metadata
            if record.get("claim") != claim_metadata(task.plan):
                raise QueryError("Worker output does not match the typed task scope.")
            return {"record": record, "verification": verdict,
                    "evidence_references": _record_evidence(record)}
        if len(dependencies) != 2 or any(
                receipt.status != TaskStatus.SUCCEEDED or not receipt.verified or not receipt.output
                or receipt.kind != TaskKind.FACTUAL_LOOKUP.value for receipt in dependencies.values()):
            raise QueryError("Comparison aggregation requires two verified factual lookup receipts.")
        from src.axiom.verified_aggregation import aggregate_verified_facts
        records = [dependencies[task_id].output["record"] for task_id in task.depends_on]
        record, verdict, _ = aggregate_verified_facts(task.plan, records, registry)
        if stop_event.is_set():
            raise QueryError("Cancellation requested after fact aggregation.")
        if record.get("snapshot_sha256") != context.source_snapshot_sha256:
            raise QueryError("Aggregated facts do not use the shared read-only snapshot.")
        return {"record": record, "verification": verdict,
                "evidence_references": _record_evidence(record),
                "aggregation": {"dependency_task_ids": list(task.depends_on),
                                **record["result"], "unit": record["claim"]["unit"]}}

    @staticmethod
    def _receipt(task, context, status, started_at, start_ns, *, output, verified, error=None):
        end_ns = monotonic_ns()
        return TaskReceipt(task.task_id, task.kind.value, status.value, task.depends_on,
                           output["record"]["claim"] if output and "record" in output else None,
                           context.source_snapshot_sha256, context.graph_version, started_at, _now(),
                           start_ns, end_ns, (end_ns - start_ns) / 1_000_000,
                           verified, output, error)

    @classmethod
    def _terminal_receipt(cls, task, context, status, error):
        now = _now()
        stamp = monotonic_ns()
        return TaskReceipt(task.task_id, task.kind.value, status.value, task.depends_on, None,
                           context.source_snapshot_sha256, context.graph_version, now, now,
                           stamp, stamp, 0.0, False, None, error)


def _record_evidence(record):
    refs = [{"kind": item["kind"], "id": item.get("id"), "period": item.get("period"),
             "source": item.get("source"), "status": item.get("status"), "vintage": item.get("vintage")}
            for item in record["operands"]]
    refs.extend({"kind": "document", **item} for item in record["documents"])
    return refs


def _overlap_pairs(receipts):
    successes = [receipt for receipt in receipts if receipt.status == TaskStatus.SUCCEEDED]
    return [[left.task_id, right.task_id] for index, left in enumerate(successes)
            for right in successes[index + 1:]
            if left.start_ns < right.end_ns and right.start_ns < left.end_ns]


def _error_text(error):
    message = " ".join(str(error).split())
    return f"{type(error).__name__}: {message[:1000]}"


def _now():
    return datetime.now(timezone.utc).isoformat()
