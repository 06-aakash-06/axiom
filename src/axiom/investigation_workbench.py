"""Evidence and execution adapters for the bounded Transport workbench."""

from dataclasses import asdict
from functools import cached_property
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from threading import Lock, Thread
from time import time
from uuid import uuid4

from scripts import complete_agentic_slice as runner
from scripts import final_agentic_fuel as fuel
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.investigation_control import interpret_accounting, interpret_sensitivity
from src.axiom.semantic_contracts import digest
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_ontology import Relation
from src.axiom.semantic_store import graph_version, lookup_term, reader
from src.discovery.fixtures import ROOT as DATA_ROOT


RECORDED = {
    runner.ARTIFACTS / "live-receipt.json":
        "aac8ba01eca064d3d6357e530df55d4cbc8ef5e177a215aeb60d168aef519843",
    runner.EXPERIMENT_RECEIPT:
        "b947b1c8263c463cac40d605376801babcafac59557033903697cdfd70c562f6",
}
RUN_ID = re.compile(r"[a-f0-9]{32}")
JOB_KINDS = {"live", "replay", "regression"}


def read_pinned(path):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != RECORDED[path]:
        raise ValueError(f"Historical receipt failed its pinned digest check ({path.name}).")
    return json.loads(raw)


def full_series(receipt, store):
    """Read the analysis outcome behind the compact tool receipt."""
    if not store or not store.is_file():
        raise ValueError("The underlying analysis store is unavailable.")
    with reader(store) as db:
        row = db.execute("SELECT plan, outcome, replay FROM investigation_plan WHERE id=?",
                         (receipt["plan_id"],)).fetchone()
    if row is None:
        raise ValueError("The underlying analysis outcome is absent from this store.")
    plan, outcome, replay = (json.loads(item) for item in row)
    lag = next(result for result in outcome["lag_results"] if result["lag_months"] == 0)
    if (plan["id"] != receipt["plan_id"] or not replay["fully_verified"] or replay != receipt["replay"]
            or lag["pearson"] != receipt["pearson"] or outcome["sensitivity"] != receipt["sensitivity"]
            or len(lag["paired_changes"]) != receipt["paired_changes"]
            or any(item not in lag["paired_changes"] for item in receipt["selected_paired_changes"])):
        raise ValueError("The analysis outcome does not match its verified tool receipt.")
    for side, subset in receipt["selected_operands"].items():
        if any(item not in outcome["operand_receipt"][side] for item in subset):
            raise ValueError("The analysis inputs do not match their verified tool receipt.")
    return {"plan": plan, "operands": outcome["operand_receipt"], "pairs": lag["paired_changes"]}


class Workbench:
    def __init__(self, *, runtime=None, reviewed_store=None):
        self.runtime = Path(runtime or os.environ.get(
            "AXIOM_WORKBENCH_RUNTIME", runner.REPO / ".axiom/workbench"))
        configured = reviewed_store or os.environ.get("AXIOM_WORKBENCH_REVIEWED_STORE")
        self.reviewed_store = Path(configured) if configured else None
        self.jobs = self.runtime / "runs"
        self.active = None
        self.lock = Lock()

    @cached_property
    def historical(self):
        report = read_pinned(runner.ARTIFACTS / "live-receipt.json")
        if report["graph_before"] != self.graph["after"]["id"] or report["graph_after"] != report["graph_before"]:
            raise ValueError("The completed investigation references a different historical graph.")
        if report["question"] != fuel.QUESTION:
            raise ValueError("The completed investigation references a different question.")
        return report

    @cached_property
    def matched(self):
        return read_pinned(runner.EXPERIMENT_RECEIPT)

    @cached_property
    def graph(self):
        record = fuel.read_json(fuel.RECORD)
        if digest(record) != fuel.RECORD_DIGEST:
            raise ValueError("The approved graph export does not match its published identity.")
        return record

    @cached_property
    def native_graph(self):
        """Use the historical SQLite version for structural and exact binding edges."""
        if not self.reviewed_store or not self.reviewed_store.is_file():
            return {"available": False, "reason": "Historical SQLite copy unavailable. The pinned approval export is available."}
        record = self.graph
        version = record["after"]
        catalogue = EconomicCatalogue()
        fuel.reviewed_path(record, self.reviewed_store, catalogue)
        nodes = {}
        edges = {}
        ontology = NativeSemanticGraph(graph_id=version["id"], path=self.reviewed_store,
                                       catalogue=catalogue).ontology

        def matching_edge(predicate):
            edge = next((item for item in ontology.edges if predicate(item)), None)
            if edge is None:
                raise ValueError("A required historical graph edge is absent from the reviewed store.")
            return edge

        def include(node_id):
            node = ontology.nodes[node_id]
            nodes[node_id] = asdict(node) | {"attributes": dict(node.attributes)}

        def include_edge(edge):
            include(edge.subject)
            include(edge.object)
            edges[edge.id] = asdict(edge) | {"id": edge.id}

        root, ppac = (term["id"] for term in record["terms"])
        hierarchy = [root]
        child = root
        while term := lookup_term(version["projection_id"], child, self.reviewed_store):
            if not term["parent_id"]:
                break
            edge = matching_edge(lambda item: item.subject == child and item.object == term["parent_id"]
                                 and item.relation == Relation.CLASSIFIED_UNDER)
            include_edge(edge)
            child = edge.object
            hierarchy.append(child)
        bindings = {}
        for key, endpoint in (("subject_binding", root), ("object_binding", ppac)):
            binding = json.loads(dict(json.loads(record["claim"]["scope"]))[key])
            native_id = "native-series:" + digest(
                (binding["dataset"], binding["series_id"], binding["capture_id"]))
            edge = matching_edge(lambda item: item.subject == endpoint and item.object == native_id
                                 and item.relation == Relation.HAS_NATIVE_SERIES)
            include_edge(edge)
            bindings[endpoint] = edge.id
        approved = matching_edge(lambda edge: edge.id == record["path"]["edge_ids"][0])
        include_edge(approved)
        with reader(self.reviewed_store) as db:
            projection = dict(db.execute(
                "SELECT * FROM projection WHERE id=?", (version["projection_id"],)).fetchone())
        return {"available": True, "nodes": nodes, "edges": edges, "hierarchy": hierarchy,
                "bindings": bindings, "projection": projection}

    def availability(self, *, model=True):
        checks = {}
        try:
            protocol = fuel.read_json(runner.STUDY / "protocol.json")
            catalogue = EconomicCatalogue()
            if catalogue.cpi_capture != protocol["captures"]["cpi"] or not catalogue.path.is_file():
                raise ValueError("The frozen full-data CPI and economic catalogue are required.")
            checks["Source catalogue"] = {"ready": True, "detail": "CPI capture found. Full pins are checked at run start."}
        except runner.ERRORS as error:
            checks["Source catalogue"] = {"ready": False, "detail": str(error)}
        try:
            if not self.reviewed_store or not self.reviewed_store.is_file():
                raise ValueError("Historical reviewed SQLite copy is missing.")
            if graph_version(path=self.reviewed_store)["id"] != self.graph["after"]["id"]:
                raise ValueError("Historical reviewed graph version differs.")
            checks["Reviewed graph"] = {"ready": True, "detail": "Historical version found. Path and approval are checked at run start."}
        except runner.ERRORS as error:
            checks["Reviewed graph"] = {"ready": False, "detail": str(error)}
        if model:
            try:
                version = fuel.model_version()
                checks["Local inference"] = {"ready": True, "detail": f"{fuel.PRIMARY_MODEL} · Ollama {version}"}
            except runner.ERRORS as error:
                checks["Local inference"] = {"ready": False, "detail": str(error)}
        return checks

    def get(self, identity):
        if not RUN_ID.fullmatch(identity):
            raise ValueError("Malformed run identity.")
        path = self.jobs / identity / "state.json"
        if not path.is_file():
            raise FileNotFoundError("Run identity was not found.")
        job = fuel.read_json(path)
        with self.lock:
            active = self.active
        if job["status"] == "running" and identity != active:
            # An open lock in another workbench process may still own this run.
            with (self.runtime / "execution.lock").open("a+") as lease:
                try:
                    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    lease.seek(0)
                    owner = lease.read().strip()
                    if owner and identity != owner:
                        job = fuel.read_json(path)
                        if job["status"] == "running":
                            job |= {"status": "interrupted", "error": "This run no longer owns the execution lease."}
                else:
                    # The worker may have finalized between the first read and acquiring the lease.
                    job = fuel.read_json(path)
                    if job["status"] == "running":
                        job |= {"status": "interrupted", "error": "Execution ended before a final receipt was saved."}
        return job

    def report(self, identity):
        return fuel.read_json(self.jobs / identity / "execution" / "receipt.json")

    def start(self, kind, objective):
        if kind not in JOB_KINDS:
            raise ValueError("Unsupported operation.")
        if objective != "transport":
            raise ValueError("This workbench executes the September–October 2026 All India Combined Transport objective only.")
        with self.lock:
            self.runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
            lease = (self.runtime / "execution.lock").open("a")
            try:
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lease.close()
                raise RuntimeError("An investigation or replay is already running in this runtime.") from None
            identity = uuid4().hex
            lease.seek(0)
            lease.truncate()
            lease.write(identity)
            lease.flush()
            folder = self.jobs / identity
            try:
                folder.mkdir(mode=0o700, parents=True)
                job = {"id": identity, "kind": kind, "status": "running", "events": [], "started_at": time()}
                self._save(folder, job)
                self.active = identity
                worker = Thread(target=self._execute, args=(folder, job, lease), daemon=True)
                worker.start()
            except BaseException:
                self.active = None
                lease.close()
                raise
        return identity

    @staticmethod
    def _save(folder, job):
        staged = folder / "state.tmp"
        staged.write_text(json.dumps(fuel.json_ready(job), ensure_ascii=False), encoding="utf-8")
        staged.replace(folder / "state.json")

    def _execute(self, folder, job, lease):
        def emit(kind, payload):
            job["events"].append({"kind": kind, "at": time(), "payload": payload})
            self._save(folder, job)

        try:
            operation = job["kind"]
            if operation == "regression":
                _ = self.matched
                result = runner.saved_regression()
                job["result"] = result
                status = "complete"
            else:
                checks = self.availability(model=operation == "live")
                emit("availability", checks)
                missing = [name for name, check in checks.items() if not check["ready"]]
                if missing:
                    job["status"] = "unavailable"
                    raise ValueError("Unavailable prerequisites: " + ", ".join(missing))
                work = folder / "execution"
                if operation == "live":
                    result = runner.live(work, self.reviewed_store, emit=emit)
                    job["has_report"] = True
                    principal = result.get("principal", {})
                    status = ("failed" if result.get("principal_failure") else
                              principal.get("completion_gate", {}).get("disposition") or "partial")
                    job["result"] = {"accepted": result["accepted"], "local_submissions":
                                     result["inference"]["local_submissions_reserved"],
                                     "principal_failure": result.get("principal_failure")}
                else:
                    job["result"] = self._replay(work, emit)
                    status = "complete"
            job["status"] = status
            emit("completion", {"status": status, "result": job["result"]})
        except Exception as error:
            if job["status"] != "unavailable":
                job["status"] = "failed"
            job["error"] = f"{type(error).__name__}: {error}"
            emit(job["status"], {"error": job["error"]})
        finally:
            with self.lock:
                self.active = None
                lease.close()

    def _replay(self, work, emit):
        emit("preflight", {"status": "checking capture pins, source documents and graph"})
        report, execute, validated, store, expected = runner.prepare(work, self.reviewed_store)
        emit("graph_validation", {"graph_version": report["graph_before"], "citations": validated["citations"]})
        historical = self.historical["principal"]["receipts"]
        current = {}
        for operation in ("transport_accounting", "national_association", "city_context"):
            emit("tool_invocation", {"tool": operation})
            current[operation] = (fuel.graph_city(validated, store, expected)
                                  if operation == "city_context" else execute(operation))
            emit("tool_result", {"tool": operation, "status": current[operation]["status"]})
        accounting = current["transport_accounting"]
        association = current["national_association"]
        city = current["city_context"]
        def numerical_finding(receipt):
            return {key: value for key, value in receipt["findings"]["mathematical"][0].items()
                    if key != "result_id"}

        if (not interpret_accounting(accounting).arithmetically_consistent
                or numerical_finding(accounting) != numerical_finding(historical["transport_accounting"])
                or accounting["sources"] != historical["transport_accounting"]["sources"]
                or association["selected_operands"] != historical["national_association"]["selected_operands"]
                or full_series(association, store)["pairs"] !=
                full_series(historical["national_association"], self.reviewed_store)["pairs"]
                or interpret_sensitivity(association, near_zero=runner.NEAR_ZERO) !=
                interpret_sensitivity(historical["national_association"], near_zero=runner.NEAR_ZERO)
                or fuel.json_ready(city) != historical["city_context"]
                or graph_version(path=store)["id"] != report["graph_before"]):
            raise ValueError("A fresh deterministic result differs from the pinned historical result.")
        for tool, receipt in current.items():
            emit("verification", {"tool": tool, "status": "matches historical receipt"})
            fuel.save(work / f"{tool}.json", receipt)
        return {"local_submissions": 0, "graph_version": report["graph_before"],
                "verified_operations": list(current)}
