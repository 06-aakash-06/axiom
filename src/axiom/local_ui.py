"""Read-only loopback interface for the Axiom review, using the real backend."""
from html import escape
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import sqlite3
import sys
from http.cookies import SimpleCookie
from secrets import token_urlsafe
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from uuid import uuid4

from src.axiom.bridge_ui import review_index, structured_form, studio
from src.axiom.impact import ClaimStore, impact
from src.axiom.factual import Session, run
from src.axiom.investigation_agent import bind_findings, confirm, encode, stage_question
from src.axiom.investigation_contracts import Budget, InvestigationSession
from src.axiom.investigation_tools import AvailableSources, InvestigationTools
from src.axiom.platform import DEMO
from src.axiom.registry import DEFAULT, Registry
from src.axiom.discovery_workflow import DiscoveryCoordinator, WorkflowLimits, attach_verified_receipt
from src.axiom.exploratory_graph import build_exploratory_graph
from src.axiom.graph_neighborhood import graph_neighborhood
from src.axiom.discovery_runtime import append_runtime_record, reserve_runtime_call
from src.axiom.semantic_store import (
    STORE as DEFAULT_SEMANTIC_STORE, graph_version as read_graph_version, reader,
)
from src.discovery.model import Ollama, local_discovery_provider

ROOT = Path(__file__).resolve().parents[2]
SEMANTIC_STORE = Path(os.environ.get("AXIOM_SEMANTIC_STORE", str(DEFAULT_SEMANTIC_STORE)))
PHASE10_STORE = ROOT / ".axiom" / "phase10" / "release-gate-v1" / "semantic.sqlite"
PHASE10_RUNS = ROOT / ".axiom" / "phase10" / "release-gate-v1" / "runs"
VIEWS={"/":"Ask Axiom","/semantic":"Semantic Studio","/investigation":"Scoped investigation","/discovery":"Discovery laboratory","/discovery/graph":"Exploratory graph","/graph":"Economic graph","/knowledge-review":"Knowledge review","/registry":"Knowledge registry","/impact":"Impact analysis"}



INVESTIGATION_EXAMPLE = ("Explain Tomato CPI annual inflation in Kerala (Rural) from "
                         "2026-09 to 2026-10 with qualified context.")


def _same_decomposition_identity(index_series, target_series):
    """Match the exact CPI item/scope while permitting the rate-to-index operation bridge."""
    return (
        index_series.dataset == target_series.dataset == "cpi"
        and index_series.code == target_series.code
        and index_series.geography == target_series.geography
        and index_series.population == target_series.population
        and index_series.frequency == target_series.frequency
        and index_series.base_year == target_series.base_year
        and index_series.measure == "index"
        and target_series.measure == "yoy"
        and target_series.unit == "percent_yoy"
    )


def knowledge_review_view():
    """Read-only local summary of Phase 10 claims awaiting a real human decision."""
    if not PHASE10_RUNS.is_dir() or not PHASE10_STORE.is_file():
        return "", {"status": "not_prepared", "message": "No isolated Phase 10 review workspace is available."}
    version = read_graph_version(path=PHASE10_STORE)
    items = []
    for result_path in sorted(PHASE10_RUNS.glob("*.json")):
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            items.append({"case_id": result_path.stem, "status": "unreadable_local_result"})
            continue
        compiler = result.get("compiler") or {}
        claim = compiler.get("claim") or {}
        claim_id = claim.get("claim_id")
        review_commands = {}
        if claim_id and version:
            for decision, reason in (
                ("publish", "Independently reviewed and approved the supported claim."),
                ("reject", "Independently reviewed and rejected the claim."),
                ("leave_unresolved", "Review is incomplete; preserve as unresolved."),
            ):
                review_commands[decision] = shlex.join([
                    sys.executable, "-m", "src.axiom.semantic_cli",
                    "--store", str(Path(PHASE10_STORE).resolve()), "review", claim_id,
                    "--decision", decision, "--reason", reason,
                    "--expected-graph-version", version["id"],
                ])
        items.append({
            "case_id": result.get("case_id", result_path.stem),
            "run_id": result.get("run_id"),
            "status": result.get("status"),
            "model_calls": result.get("model_calls"),
            "tool_calls": result.get("tool_calls"),
            "lexical_comparator_candidate_id": result.get("comparator_candidate_id"),
            "selection": (result.get("decision") or {}).get("selection"),
            "evidence_request": (result.get("decision") or {}).get("evidence_request"),
            "verdict": (result.get("decision") or {}).get("verdict"),
            "compiler_disposition": compiler.get("disposition"),
            "claim": claim,
            "evidence_integrity": compiler.get("evidence_integrity"),
            "semantic_sufficiency": compiler.get("semantic_sufficiency"),
            "current_isolated_graph_version": version.get("id") if version else None,
            "human_review_required": bool(claim_id),
            "published_automatically": False,
            "review_commands": review_commands,
        })
    return "", {
        "status": "ready" if items else "no_runs",
        "isolated_store": ".axiom/phase10/release-gate-v1/semantic.sqlite",
        "graph_version": version.get("id") if version else None,
        "human_review_required": any(item["human_review_required"] for item in items),
        "published_automatically": False,
        "runs": items,
    }


def investigation_view(parameters, session):
    origin = parameters.get("from_discovery", [""])[0]
    form = ('<form method="post"><label for="scope">Scoped CPI question</label>'
            + f'<input id="scope" name="scope" maxlength="500" placeholder="{INVESTIGATION_EXAMPLE}">'
            + (f'<input type="hidden" name="from_discovery" value="{escape(origin)}">' if origin else "")
            + '<button>Preview scope</button></form>'
            + '<form method="post"><button name="reset" value="1">Reset investigation</button></form>')
    action = parameters.get("action", [""])[0]
    if action == "preview_decomposition":
        question = parameters.get("decomposition_question", [""])[0][:500]
        staged = InvestigationSession()
        pending = stage_question(staged, question)
        session.decomposition_request = pending.request
        session.decomposition_token = pending.token
        session.decomposition_issues = pending.issues
    elif action == "execute_decomposition":
        token = parameters.get("decomposition_token", [""])[0]
        request = getattr(session, "decomposition_request", None)
        if not request or token != getattr(session, "decomposition_token", None):
            raise ValueError("Preview and confirm the exact decomposition scope first.")
        session.current = _run_verified_decomposition(request)
        session.decomposition_request = None
        session.decomposition_token = None
    elif "reset" in parameters:
        session.reset()
        session.decomposition_request = None
        session.decomposition_token = None
    elif "scope" in parameters:
        stage_question(session, parameters["scope"][0][:500])
    elif "confirm" in parameters:
        confirm(session, parameters["confirm"][0])
    decomposition_form = (
        '<section><h2>Verified CPI decomposition</h2>'
        '<form method="post"><input type="hidden" name="action" value="preview_decomposition">'
        '<label for="decomposition_question">CPI movement question</label>'
        f'<input id="decomposition_question" name="decomposition_question" maxlength="500" value="{escape(INVESTIGATION_EXAMPLE)}">'
        '<button>Preview exact scope</button></form>'
    )
    pending_request = getattr(session, "decomposition_request", None)
    pending_token = getattr(session, "decomposition_token", None)
    if pending_request:
        decomposition_form += ('<p>Confirm the exact scope before retrieving and replaying this decomposition.</p>'
                               '<pre>' + escape(json.dumps(pending_request, default=encode, indent=2)) + '</pre>'
                               '<form method="post"><input type="hidden" name="action" value="execute_decomposition">'
                               f'<input type="hidden" name="decomposition_token" value="{escape(pending_token or "")}">'
                               + (f'<input type="hidden" name="from_discovery" value="{escape(origin)}">' if origin else "")
                               + '<button>Run verified decomposition</button></form>')
    elif getattr(session, "decomposition_issues", ()):
        decomposition_form += '<p>Scope needs clarification: ' + escape("; ".join(session.decomposition_issues)) + '</p>'
    decomposition_form += '</section>'
    form += decomposition_form
    if session.pending:
        pending = session.pending
        if pending.token:
            form += ('<form method="post"><p>Review the proposed scope below before running.</p>'
                     + (f'<input type="hidden" name="from_discovery" value="{escape(origin)}">' if origin else "")
                     + f'<button name="confirm" value="{escape(pending.token)}">Confirm and run</button></form>')
            return form, {"status": "confirmation_required" if pending.request else "clarification_required",
                      "scope": pending.request, "issues": pending.issues}
    if session.current:
        result = session.current
        if origin:
            trace = result.get("trace", ())
            decomposition = any(
                getattr(item, "success", False) and str(getattr(item, "action", "")).startswith("decompose ")
                and getattr(item, "verification", "") == "calculation_replayed"
                for item in trace
            )
            findings = result.get("findings", {})
            finding_items = ([item for rows in findings.values() for item in rows]
                             if isinstance(findings, dict) else list(findings))
            verified = (result.get("status") == "complete" and bool(finding_items)
                        and all(item.get("verification") == "scope_and_operands_replayed"
                                for item in finding_items))
            attach_verified_receipt(
                origin, receipt_id=str(result.get("run_id", "scoped-investigation")),
                kind="cpi_decomposition" if decomposition else "scoped_cpi_investigation",
                summary=f"status={result.get('status')}; findings={len(finding_items)}",
                verified=verified,
                provenance={"run_id": result.get("run_id"),
                            "termination": result.get("termination"),
                            "verified_findings": sum(item.get("verification") == "scope_and_operands_replayed"
                                                      for item in finding_items)},
                path=SEMANTIC_STORE,
            )
        return form, {key: result[key] for key in (
            "status", "request", "completeness", "findings", "hypotheses", "sources", "termination")
            if key in result}
    return form, {"example": INVESTIGATION_EXAMPLE}


def _run_verified_decomposition(request):
    """Run existing CPI decomposition tools and independent replay without model inference."""
    tools = InvestigationTools(request, Budget(rounds=1, tools=48, workers=2, batch=2),
                               source_factory=AvailableSources)
    with ThreadPoolExecutor(max_workers=2) as executor:
        tools.execute(["discover"], executor)
        exact_target = tools.target
        choices = []
        for action in tools.actions():
            if not action.startswith("decompose "):
                continue
            candidate = tools.candidates().get(action.split()[1])
            if candidate and any(_same_decomposition_identity(tools.data.series(native), exact_target)
                                 for native in candidate.requests):
                choices.append(action)
        if not choices:
            return {"status": "blocked", "run_id": tools.run_id, "request": request,
                    "findings": {}, "trace": tuple(tools.trace),
                    "termination": "no_qualified_cpi_decomposition_candidate"}
        action = sorted(choices)[0]
        tools.execute([action], executor)
        calculation = tools.history.get(action)
        if calculation is None or not calculation.success or calculation.verification != "calculation_replayed":
            return {"status": "blocked", "run_id": tools.run_id, "request": request,
                    "findings": {}, "trace": tuple(tools.trace),
                    "termination": "decomposition_calculation_failed"}
        verify_action = f"verify {calculation.id}"
        tools.execute([verify_action], executor)
        replay = tools.history.get(verify_action)
        if replay is None or not replay.success or replay.verification != "result_replayed":
            return {"status": "blocked", "run_id": tools.run_id, "request": request,
                    "findings": {}, "trace": tuple(tools.trace),
                    "termination": "independent_decomposition_replay_failed"}
        findings, sources = bind_findings(tools, [calculation.id])
    return {"status": "complete", "run_id": tools.run_id, "request": request,
            "completeness": {"status": "complete", "verified_tool": calculation.id,
                             "replay_tool": replay.id},
            "findings": findings, "sources": sources, "trace": tuple(tools.trace),
            "model_calls": 0, "termination": "deterministic_calculation_and_independent_replay",
            "authority": "verified CPI decomposition; arithmetic, not causation"}


def discovery_view(parameters, state):
    state = state if state is not None else {}
    action = parameters.get("action", [""])[0]
    if action == "preview":
        question = parameters.get("question", [""])[0][:500]
        scope = parameters.get("scope", [""])[0].strip() or None
        mode = parameters.get("mode", ["retrospective"])[0]
        state["result"] = None
        state["preview"] = DiscoveryCoordinator(path=SEMANTIC_STORE).preview(
            question, scope=scope, mode=mode,
        )
    elif action == "execute":
        preview = state.get("preview")
        run_id = parameters.get("preview_run_id", [""])[0]
        if not preview or preview.get("run_id") != run_id:
            raise ValueError("Preview this question in the current session before execution.")
        scope_value = parameters.get("scope", [""])[0]
        try:
            scope = json.loads(scope_value)
        except json.JSONDecodeError:
            scope = scope_value
        catalogue_wide = preview.get("survey_kind") == "catalogue_wide"
        model_name = None if catalogue_wide else os.environ.get("AXIOM_DISCOVERY_MODEL")
        provider = local_discovery_provider(model_name) if model_name else None
        call_limit = int(os.environ.get("AXIOM_DISCOVERY_MAX_MODEL_CALLS", "6"))
        if not 0 <= call_limit <= 6:
            raise ValueError("AXIOM_DISCOVERY_MAX_MODEL_CALLS must be between zero and six.")
        result = DiscoveryCoordinator(
            path=SEMANTIC_STORE, provider=provider,
            limits=WorkflowLimits(max_model_calls=call_limit),
        ).execute(run_id, scope=scope)
        result["agent_mode"] = (
            "deterministic_comparator" if result.get("survey_kind") == "catalogue_wide" else
            "model_assisted_live" if result.get("model_calls", 0) > 0 else
            "deterministic_fallback_after_model_failure" if result.get("model_failed") else
            "deterministic_fallback"
        )
        result["model_identity"] = model_name if result.get("survey_kind") != "catalogue_wide" else None
        state["result"] = result
    elif action == "reset":
        state.clear()

    preview = state.get("preview")
    result = state.get("result")
    if result and result.get("run_id"):
        try:
            with reader(SEMANTIC_STORE) as db:
                result["existing_route_receipts"] = [
                    json.loads(row["payload"]) for row in db.execute(
                        "SELECT payload FROM run_event WHERE run_id=? AND kind='existing_route_receipt' ORDER BY sequence",
                        (result["run_id"],),
                    )
                ]
        except sqlite3.OperationalError as error:
            if str(error) != "no such table: run_event":
                raise
            result["existing_route_receipts"] = []
    question = (result or preview or {}).get("question", "")
    mode = (result or preview or {}).get("mode", "retrospective")
    form = (
        '<form method="post"><input type="hidden" name="action" value="preview">'
        '<label for="question">Economic question</label>'
        f'<input id="question" name="question" maxlength="500" value="{escape(question)}" '
        'placeholder="Explore Kerala&#39;s economy and identify interesting relationships worth investigating">'
        '<p>Leave the product unspecified for a bounded catalogue-wide survey. Its current selector is deterministic and makes zero model calls.</p>'
        '<label for="scope">Optional exact geographic scope</label>'
        '<input id="scope" name="scope" maxlength="120" placeholder="Choose after preview if needed">'
        '<label for="mode">Investigation mode</label><select id="mode" name="mode">'
        f'<option value="retrospective"{" selected" if mode == "retrospective" else ""}>Retrospective survey</option>'
        f'<option value="focused"{" selected" if mode == "focused" else ""}>Pre-outcome focused test</option>'
        '</select><button>Preview scope and coverage</button></form>'
    )
    if preview and preview.get("run_id"):
        options = preview.get("available_scopes", ())
        if options:
            choices = "".join(
                f'<option value="{escape(json.dumps(option))}"'
                f'{" selected" if option == preview.get("selected_scope") else ""}>'
                f'{escape(" / ".join(map(str, option[1:])))} · {escape(str(option[0]))}</option>'
                for option in options
            )
            scope_input = f'<label for="confirmed-scope">Confirm exact scope</label><select id="confirmed-scope" name="scope" required>{choices}</select>'
        else:
            suggested_scope = escape(" / ".join(map(str, preview.get("selected_scope") or ())))
            scope_input = (f'<label for="confirmed-scope">Confirm exact scope</label>'
                           f'<input id="confirmed-scope" name="scope" value="{suggested_scope}" '
                           'required maxlength="120">')
        form += (
            '<form method="post"><input type="hidden" name="action" value="execute">'
            f'<input type="hidden" name="preview_run_id" value="{escape(preview["run_id"])}">'
            f'{scope_input}<button>Confirm scope and execute</button></form>'
        )
    form += '<form method="post"><input type="hidden" name="action" value="reset"><button>Reset discovery</button></form>'
    return form, {"preview": preview, "result": result}


class _MeteredFactualProvider:
    """Preserve loopback factual responses before parsing when a phase ledger is configured."""
    def __init__(self, model, ledger):
        self.model = model
        self.ledger = ledger
        think = False if model.split(":", 1)[0].casefold() == "qwen3" else None
        self.provider = Ollama(model, num_ctx=4096, num_predict=180, temperature=0,
                               seed=719, timeout=120, think=think)

    def propose(self, prompt, schema):
        run_id = "run:factual-" + uuid4().hex
        prompt_sha = sha256(prompt.encode()).hexdigest()
        ordinal, status = reserve_runtime_call(
            self.ledger, run_id=run_id, action="factual_retrieval", model=self.model,
            output_tokens=180, prompt_sha256=prompt_sha,
        )
        if ordinal is None:
            raise ValueError(f"Local inference reservation failed: {status}")
        try:
            call = self.provider.propose(prompt, schema)
            append_runtime_record(self.ledger, {"event": "response", "run_id": run_id,
                                                "ordinal": ordinal, "action": "factual_retrieval",
                                                "model": self.model, "call": asdict(call),
                                                "prompt_sha256": prompt_sha})
        except Exception as error:
            append_runtime_record(self.ledger, {"event": "provider_error", "run_id": run_id,
                                                "ordinal": ordinal, "action": "factual_retrieval",
                                                "model": self.model,
                                                "error": f"{type(error).__name__}: {str(error)[:180]}"})
            raise
        if (call.finish_reason not in {"stop", "end_turn", "completed"} or call.done is not True
                or call.model_identity != self.model or call.requested_output_tokens != 180
                or call.requested_context_tokens != 4096):
            raise ValueError("Factual model completion telemetry failed the integration gate.")
        return call


def view(path,parameters,registry,session=None):
    if path=="/semantic":
        if SEMANTIC_STORE.resolve() == DEFAULT_SEMANTIC_STORE.resolve():
            return '<p>Set <code>AXIOM_SEMANTIC_STORE</code> to an isolated projection to open Semantic Studio.</p>', {}
        return studio(parameters, session, path=SEMANTIC_STORE), {}
    if path=="/knowledge-review":
        form, result = knowledge_review_view()
        index = (review_index(SEMANTIC_STORE) if SEMANTIC_STORE.resolve() !=
                 DEFAULT_SEMANTIC_STORE.resolve() else "")
        return index + form, result
    if path=="/discovery":
        return discovery_view(parameters, session)
    if path=="/discovery/graph":
        return "", build_exploratory_graph(
            run_id=parameters.get("run_id", [None])[0], path=SEMANTIC_STORE,
        )
    if path=="/graph":
        requested_version = parameters.get("version", [""])[0]
        version = (read_graph_version(requested_version, SEMANTIC_STORE)
                   if requested_version and requested_version != "active"
                   else read_graph_version(path=SEMANTIC_STORE))
        projection = parameters.get("projection", [""])[0]
        projection = projection or (version["projection_id"] if version else "")
        root = parameters.get("root", [""])[0].strip()
        depth = int(parameters.get("depth", ["3"])[0])
        limit = int(parameters.get("limit", ["40"])[0])
        cursor = parameters.get("cursor", [None])[0]
        statuses = parameters.get("status")
        if not version:
            result = {"status": "no_graph_version", "projection_id": projection}
        elif not root:
            result = {"status": "choose_entity", "projection_id": projection,
                      "graph_version_id": version["id"]}
        else:
            result = graph_neighborhood(
                root, projection_id=projection, graph_version_id=version["id"],
                depth=depth, node_limit=limit, statuses=statuses, cursor=cursor,
                path=SEMANTIC_STORE,
            )
        from src.axiom.graph_neighborhood import STATUSES
        selected_statuses = set(statuses or ())
        status_options = "".join(
            f'<option value="{escape(status)}"'
            f'{" selected" if status in selected_statuses else ""}>{escape(status)}</option>'
            for status in sorted(STATUSES)
        )
        shown_version = version["id"] if version else requested_version
        form=('<form method="get"><label for="root">Entity ID or native alias</label>'
              f'<input id="root" name="root" value="{escape(root)}" required maxlength="240">'
              f'<label for="projection">Projection ID</label><input id="projection" name="projection" value="{escape(projection)}" readonly>'
              f'<label for="version">Graph version ID or active</label><input id="version" name="version" value="{escape(shown_version)}" required maxlength="180">'
              f'<label for="depth">Depth (0–3)</label><input id="depth" name="depth" type="number" min="0" max="3" value="{depth}">'
              f'<label for="limit">Node limit (4–40)</label><input id="limit" name="limit" type="number" min="4" max="40" value="{limit}">'
              '<label for="status">Optional authority/status filter</label>'
              f'<select id="status" name="status" multiple size="5">{status_options}</select>'
              '<p>With no filter, this view uses the selected version’s current snapshot.</p>'
              '<button>Traverse graph</button></form>')
        if result.get("next_cursor"):
            query_items = [
                ("root", root), ("projection", projection), ("version", version["id"]),
                ("depth", depth), ("limit", limit), ("cursor", result["next_cursor"]),
            ] + [("status", item) for item in (statuses or ())]
            continuation = urlencode(query_items)
            form += f'<p><a href="/graph?{escape(continuation)}">Continue this neighbourhood</a></p>'
        return form, result
    if path=="/investigation":
        return investigation_view(parameters, session if session is not None else InvestigationSession())
    if path=="/":
        structured, lookup = structured_form(parameters, registry)
        if lookup is not None:
            return structured, lookup
        question=parameters.get("q",[""])[0]
        run_link = parameters.get("from_discovery", [""])[0]
        form=('<form><label for="q">Statistical question</label><input id="q" name="q" maxlength="500" value="'+escape(question)+'">'
              + (f'<input type="hidden" name="from_discovery" value="{escape(run_link)}">' if run_link else "")
              + '<button>Investigate</button></form>')
        form = structured + "<h2>Natural-language CPI</h2>" + form
        form += '<form><button name="reset" value="1">Reset conversation</button></form>'
        if session and parameters.get("reset")==["1"]:
            session.reset()
            return form,{"status":"reset"}
        if question:
            model_name = os.environ.get("AXIOM_FACTUAL_MODEL", "qwen2.5:7b-instruct-q4_K_M")
            ledger = os.environ.get("AXIOM_PHASE9E_RUNTIME_LEDGER")
            provider = _MeteredFactualProvider(model_name, ledger) if ledger else Ollama(model_name)
            result=run(question[:500],registry,session=session,provider=provider)
            if run_link:
                claims=result.get("claims",())
                verified=bool(claims) and all(bool(item.get("verification",{}).get("verified")) for item in claims)
                attach_verified_receipt(
                    run_link, receipt_id=str(result.get("run_id") or "factual-" + uuid4().hex),
                    kind="factual_retrieval",
                    summary=f"status={result.get('status')}; verified_claims={sum(bool(item.get('verification',{}).get('verified')) for item in claims)}",
                    verified=verified,
                    provenance={"run_id":result.get("run_id"),"claim_count":len(claims),
                                "termination":result.get("termination")},
                    path=SEMANTIC_STORE,
                )
            return form,result
        return form,{"example":"What was onion inflation in Tamil Nadu in October 2026?"}
    if path=="/registry":
        events,specs,status,active=registry.state()
        return '<p>Local review and rollback are available in the CLI.</p>', {
            "namespace":registry.namespace,"active":active,"states":status,"rules":specs,
            "decisions":[e for e in events if e["event"]!="stage"]}
    if path=="/impact":
        event="demo-publication-event.json" if parameters.get("event")==["publication"] else "demo-rule-event.json"
        nav='<p><a href="/impact">Rule change</a> · <a href="/impact?event=publication">Publication revision</a></p>'
        if not registry.sandbox:
            return nav,{"message":"Select the sandbox CLI flag for the reproducible impact events."}
        return nav,impact(ClaimStore(DEMO/"claims.jsonl"),registry,json.loads((DEMO/event).read_text()))
    saved=json.loads((DEMO/"impact_demo.json").read_text())
    return "",{k:saved[k] for k in ("phase2_hypothesis_trace","phase3_refinement_reexecution","real_counterexample_and_proposal","before_repair","after_repair")}


def page(path,params,registry,session=None):
    form,result=view(path,params,registry,session)
    nav=" ".join(f'<a href="{url}">{title}</a>' for url,title in VIEWS.items())
    content=escape(json.dumps(result,ensure_ascii=False,indent=2,default=encode))
    if path=="/knowledge-review":
        sections=[]
        sections.append('<p><strong>READ ONLY · ISOLATED PHASE 10 STORE</strong> · '
                        'This page never approves or publishes a relationship. An operator must score the evidence and make a real CLI decision.</p>')
        sections.append(f'<p>Current isolated graph version: {escape(str(result.get("graph_version") or "unavailable"))}</p>')
        for item in result.get("runs", ()):
            selection=item.get("selection") or {}
            request=item.get("evidence_request") or {}
            verdict=item.get("verdict") or {}
            claim=item.get("claim") or {}
            sections.append(f'<section><h2>{escape(str(item.get("case_id")))} · {escape(str(item.get("status")))}</h2>')
            sections.append(f'<p>{item.get("model_calls",0)} model calls · {item.get("tool_calls",0)} evidence-tool calls · '
                            f'compiler {escape(str(item.get("compiler_disposition") or "not reached"))}</p>')
            sections.append('<h3>Explorer decisions</h3><ul>')
            for label,value in (("Candidate choice",selection),("Evidence request",request),("Final verdict",verdict)):
                if value:
                    sections.append(f'<li><strong>{label}</strong><pre>{escape(json.dumps(value,ensure_ascii=False,indent=2))}</pre></li>')
            sections.append('</ul>')
            if claim:
                sections.append('<h3>Compiled candidate · not published</h3>')
                sections.append(f'<p>Claim ID: <code>{escape(str(claim.get("claim_id")))}</code> · '
                                f'Current status: {escape(str(claim.get("status","draft")))}</p>')
                sections.append(f'<p>Evidence integrity: {escape(str(item.get("evidence_integrity") or "unavailable"))}</p>')
                sections.append(f'<p>Semantic sufficiency: {escape(str(item.get("semantic_sufficiency") or "awaiting independent review"))}</p>')
                sections.append('<details><summary>Exact claim, obligations and evidence handles</summary><pre>'
                                + escape(json.dumps(claim,ensure_ascii=False,indent=2))+'</pre></details>')
                sections.append('<h3>Human decision commands</h3><p>Run only after independent scoring and source-evidence review.</p>')
                for decision,command in (item.get("review_commands") or {}).items():
                    sections.append(f'<p><strong>{escape(decision)}</strong><pre>{escape(command)}</pre></p>')
            else:
                sections.append('<p>No reviewable claim was compiled for this run.</p>')
            sections.append('</section>')
        if not result.get("runs"):
            sections.append('<p>No Phase 10 run is recorded in the private local workspace.</p>')
        sections.append('<details><summary>Machine-readable review state</summary><pre>'+content+'</pre></details>')
        return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                f'<title>Axiom · {VIEWS[path]}</title><style>body{{font:16px system-ui;max-width:70rem;margin:auto;padding:2rem;color:#182238;background:#fbfcff}}'
                'nav{display:flex;gap:1rem;flex-wrap:wrap}a{color:#16488b}section{border-top:1px solid #ccd5e1;margin-top:2rem;padding-top:1rem}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eaf0f9;padding:1rem}code{overflow-wrap:anywhere}</style>'
                f'<nav aria-label="Views">{nav}</nav><main><h1>{VIEWS[path]}</h1>{form}{"".join(sections)}</main></html>')
    if path=="/graph":
        edges=result.get("edges",())
        paths=result.get("paths",())
        node_rows="".join(
            '<tr><td>'+escape(str(node.get("kind","")))+'</td><td>'
            +escape(str(node.get("label",node.get("id",""))))+'</td><td>'
            +escape(str(node.get("id","")))+'</td></tr>'
            for node in result.get("nodes",())
        )
        edge_rows="".join(
            '<tr><td>'+escape(str(edge.get("source","")))+'</td><td>'
            +escape(str(edge.get("relation","")))+'</td><td>'
            +escape(str(edge.get("target","")))+'</td><td>'
            +escape(str(edge.get("status","")))+'</td><td>'
            +escape(str(edge.get("authority","")))+'</td></tr>'
            for edge in edges
        )
        path_rows="".join(
            '<li><strong>'+escape(str(item.get("path_id","")))+'</strong> '
            +escape(' → '.join(map(str,item.get("node_ids",()))))
            +' · evidence '+escape(', '.join(map(str,item.get("evidence_ids",()))))+'</li>'
            for item in paths
        )
        panel=(f'<p>{escape(str(result.get("view",result.get("status",""))))} · '
               f'projection {escape(str(result.get("projection_id","")))} · '
               f'graph {escape(str(result.get("graph_version_id","")))} · '
               f'{len(result.get("nodes",()))} connected nodes · {len(edges)} connected edges</p>'
               '<h2>Entities</h2><table><thead><tr><th>Type</th><th>Label</th><th>Canonical ID</th></tr></thead>'
               '<tbody>'+node_rows+'</tbody></table><h2>Relationships</h2>'
               '<table><thead><tr><th>From</th><th>Relationship</th><th>To</th><th>Status</th><th>Authority</th></tr></thead>'
               '<tbody>'+edge_rows+'</tbody></table><h2>Ordered evidence paths</h2><ol>'+path_rows+'</ol>'
               '<details><summary>Coverage, gaps and graph references</summary><pre>'+content+'</pre></details>')
        return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                f'<title>Axiom · {VIEWS[path]}</title><style>body{{font:16px system-ui;max-width:70rem;margin:auto;padding:2rem;color:#182238}}'
                'nav{display:flex;gap:1rem;flex-wrap:wrap}label{display:block}input{padding:.5rem;margin:.2rem 0 1rem}table{border-collapse:collapse;width:100%;margin:1rem 0}td,th{border:1px solid #ccd5e1;padding:.4rem;text-align:left;vertical-align:top}a{color:#16488b}pre{overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}</style>'
                f'<nav aria-label="Views">{nav}</nav><main><h1>{VIEWS[path]}</h1>{form}{panel}</main></html>')
    if path=="/discovery/graph":
        nodes=result.get("nodes", ())
        edges=result.get("edges", ())
        node_rows="".join(
            '<tr><td>' + escape(str(item.get("kind", ""))) + '</td><td>'
            + escape(str(item.get("id", ""))) + '</td><td>'
            + escape(str(item.get("status", ""))) + '</td><td>'
            + escape(str(item.get("authority", ""))) + '</td><td>'
            + escape(str(item.get("label") or item.get("statement") or item.get("relation") or ""))
            + '</td></tr>' for item in nodes
        )
        edge_rows="".join(
            '<tr><td>' + escape(str(item.get("source", ""))) + '</td><td>'
            + escape(str(item.get("relation", ""))) + '</td><td>'
            + escape(str(item.get("target", ""))) + '</td><td>'
            + escape(str(item.get("authority", ""))) + '</td></tr>' for item in edges
        )
        panel=(f'<p>READ ONLY · projection {escape(str(result.get("projection_id")))} · '
               f'{len(nodes)} nodes · {len(edges)} edges · truncated={result.get("truncated")}</p>'
               '<p>Replayed associations remain exploratory statistical relationships. They do not alter '
               'semantic mappings, causal claims or human publication state.</p>'
               '<h2>Nodes</h2><table><thead><tr><th>Type</th><th>Identity</th><th>Status</th>'
               '<th>Authority</th><th>Description</th></tr></thead><tbody>'+node_rows+'</tbody></table>'
               '<h2>Edges</h2><table><thead><tr><th>From</th><th>Relation</th><th>To</th>'
               '<th>Authority</th></tr></thead><tbody>'+edge_rows+'</tbody></table>')
        return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                f'<title>Axiom · {VIEWS[path]}</title><style>body{{font:16px system-ui;max-width:70rem;margin:auto;padding:2rem;color:#182238}}'
                'nav{display:flex;gap:1rem;flex-wrap:wrap}table{border-collapse:collapse;width:100%;margin:1rem 0}td,th{border:1px solid #ccd5e1;padding:.4rem;text-align:left;vertical-align:top}a{color:#16488b}</style>'
                f'<nav aria-label="Views">{nav}</nav><main><h1>{VIEWS[path]}</h1>{panel}</main></html>')
    if path=="/discovery":
        preview=result.get("preview") if isinstance(result,dict) else None
        run=result.get("result") if isinstance(result,dict) else None
        panel=[]
        if preview:
            cov=preview.get("coverage",{})
            panel.append(f'<section><h2>Scope preview</h2><p>METADATA PREVIEW · no numeric values read · '
                         f'{escape(preview.get("status",""))} · '
                         f'{cov.get("attempted_pairs",0)} descriptor pairs attempted · '
                         f'{cov.get("eligible_pairs",0)} eligible · {cov.get("blocked_pairs",0)} blocked</p>')
            if preview.get("survey_kind") == "catalogue_wide":
                panel.append(
                    '<p><strong>CATALOGUE-WIDE · DETERMINISTIC SEED SELECTION · 0 MODEL CALLS</strong></p>'
                    f'<p>{cov.get("catalogue_term_count",0)} native terms in the pinned projection · '
                    f'{cov.get("catalogue_candidate_frame_term_count",0)} terms in the bounded descriptor candidate frame · '
                    f'{cov.get("seed_count",0)} graph seeds selected · '
                    f'{cov.get("additional_graph_neighbours",0)} accepted graph neighbours added · '
                    f'{cov.get("unvisited_graph_seed_frame_terms",0)} candidate-frame terms not traversed from graph seeds · '
                    f'{cov.get("descriptor_pair_opportunities",0)} profile-qualified pair opportunities · '
                    f'{cov.get("unvisited_pair_opportunities",0)} pair opportunities unvisited by the 24-attempt cap · '
                    f'{cov.get("unvisited_catalogue_terms",0)} catalogue terms outside the sampled frame '
                    '(pair eligibility there is unknown)</p>'
                )
            if preview.get("clarification_required"):
                panel.append('<p>Several geographies match. Choose one scope before running.</p>')
            panel.append('<table><thead><tr><th>Native pair</th><th>Profile</th><th>Scope</th><th>History</th><th>Qualification</th></tr></thead><tbody>')
            for candidate in preview.get("candidates", ()):
                left,right=candidate["left"],candidate["right"]
                label=(f'{left["dataset"]}: {left["label"]} ({left["measure"]}, {left["unit"]})'
                       f' ↔ {right["dataset"]}: {right["label"]} ({right["measure"]}, {right["unit"]})')
                geo=" / ".join(map(str,left["area"][1:]))
                history=f'{candidate["common_period_count"]} levels · {candidate["common_start"]}–{candidate["common_end"]}'
                qualification="eligible" if candidate["status"] == "eligible" else "; ".join(candidate["blockers"])
                panel.append(f'<tr><td>{escape(label)}</td><td>{escape(candidate["profile_id"])}</td>'
                             f'<td>{escape(geo)}</td><td>{escape(history)}</td><td>{escape(qualification)}</td></tr>')
            panel.append('</tbody></table><details><summary>Coverage denominator and truncation</summary><pre>'+content+'</pre></details></section>')
        if run:
            cov=run.get("coverage",{})
            origins = {
                "live_local_pinned_sources": "LIVE · local execution over pinned source captures",
                "fixture_catalogue": "FIXTURE · execution over an injected catalogue",
                "metadata_preview": "METADATA PREVIEW · no numeric values read",
            }
            origin = origins.get(run.get("execution_kind"),
                                 str(run.get("execution_kind", "execution origin unavailable")))
            execution_label = (f"RECORDED · saved result reused; origin: {origin}"
                               if run.get("execution_reused") else origin)
            hypothesis = run.get("initial_hypothesis")
            mode_labels = {"model_assisted_live": "LIVE MODEL-ASSISTED",
                           "deterministic_comparator": "DETERMINISTIC CATALOGUE COMPARATOR",
                           "deterministic_fallback": "DETERMINISTIC FALLBACK",
                           "deterministic_fallback_after_model_failure": "MODEL FAILED · DETERMINISTIC FALLBACK"}
            agent_label = mode_labels.get(run.get("agent_mode"), "RECORDED EXECUTION")
            if run.get("model_identity"):
                agent_label += " · " + str(run["model_identity"])
            semantic_label = (
                "exploratory statistical findings only; no semantic claim proposed"
                if run.get("survey_kind") == "catalogue_wide" else
                "exploratory hypothesis; not an authoritative fact" if hypothesis else
                "no validated model hypothesis; disposition unresolved"
            )
            disposition = run.get("final_disposition") or (
                "exploratory statistical report; no semantic or causal authority"
                if run.get("survey_kind") == "catalogue_wide" else ""
            )
            unvisited_descriptor_count = (
                cov.get("unvisited_enumerated_pair_opportunities", 0)
                if run.get("survey_kind") == "catalogue_wide" else
                cov.get("unvisited_descriptor_pairs", 0)
            )
            unvisited_descriptor_label = (
                "profile-qualified pair opportunities unvisited by the attempt cap"
                if run.get("survey_kind") == "catalogue_wide" else
                "descriptor opportunities unvisited"
            )
            panel.append(f'<section><h2>Investigation result</h2><p>{escape(run.get("status",""))} · '
                         f'{escape(str(disposition))}</p>'
                         f'<p>{escape(execution_label)} · {escape(agent_label)} · {escape(semantic_label)} · '
                         f'{run.get("model_calls",0)} model calls</p>'
                         f'<p>Human-reviewed concepts and claims alone carry publication authority.</p>'
                         f'<p>Confirmed scope: {escape(" / ".join(map(str,run.get("scope",())[1:])))}</p>'
                         f'<p>{cov.get("full_pair_evaluations",0)}/{cov.get("full_pair_limit",12)} pair evaluations · '
                         f'{cov.get("lag_cells_used",0)}/{cov.get("lag_cell_limit",36)} lag cells · '
                         f'{cov.get("unvisited_eligible_pairs",0)} eligible pairs left unvisited · '
                         f'{unvisited_descriptor_count} {unvisited_descriptor_label} · '
                         f'{cov.get("outside_frontier_coverage","unknown")} outside the frontier</p>')
            if run.get("survey_kind") == "catalogue_wide":
                panel.append(
                    '<p><strong>CATALOGUE-WIDE DETERMINISTIC COMPARATOR · 0 MODEL CALLS · '
                    'NO MODEL-OWNED SELECTION</strong></p>'
                    f'<p>{cov.get("catalogue_term_count",0)} catalogue terms · '
                    f'{cov.get("catalogue_candidate_frame_term_count",0)} descriptor-frame terms · '
                    f'{cov.get("seed_count",0)} graph seeds · {cov.get("additional_graph_neighbours",0)} accepted graph neighbours · '
                    f'{cov.get("descriptor_pair_opportunities",0)} profile-qualified opportunities · '
                    f'{cov.get("descriptor_pair_attempts",0)} attempted pairs · '
                    f'{cov.get("eligible_descriptor_pairs",0)} eligible · '
                    f'{cov.get("blocked_descriptor_pairs",0)} blocked · '
                    f'{cov.get("unvisited_enumerated_pair_opportunities",0)} opportunities unvisited by the attempt cap · '
                    f'{cov.get("unvisited_eligible_pairs",0)} eligible pairs unvisited · '
                    f'{cov.get("full_pair_evaluations",0)}/{cov.get("full_pair_limit",12)} evaluations · '
                    f'{cov.get("lag_cells_used",0)}/{cov.get("lag_cell_limit",36)} lag cells</p>'
                    f'<p>Native endpoint balance: '
                    f'{cov.get("enumeration_endpoint_exposure",{}).get("unique_native_endpoints",0)} unique endpoints across attempts, '
                    f'max {cov.get("enumeration_endpoint_exposure",{}).get("maximum_attempt_exposure",0)} attempts per endpoint; '
                    f'{cov.get("selection_endpoint_exposure",{}).get("unique_native_endpoints",0)} unique endpoints across selected pairs, '
                    f'max {cov.get("selection_endpoint_exposure",{}).get("maximum_pair_exposure",0)} selected pairs per endpoint.</p>'
                    '<p>Scope is fixed; findings are retrospective descriptive associations. Coefficients imply neither causation, semantic mapping, nor a validated trigger.</p>'
                )
            panel.append('<table><thead><tr><th>Relationship and exact bindings</th><th>Profile, signed association and stability</th><th>Lag alignment and support</th><th>Replay and graph</th></tr></thead><tbody>')
            for row in run.get("results", ()):
                operands=row.get("operands",{})
                left,right=operands.get("left",{}),operands.get("right",{})
                label=(f'{left.get("dataset", "")}: {left.get("label", "")} ↔ '
                       f'{right.get("dataset", "")}: {right.get("label", "")}')
                association=(f'r={row.get("pearson"):.4f}, n={row.get("usable_paired_changes")}'
                             if row.get("pearson") is not None else row.get("status", "blocked"))
                sensitivity=row.get("sensitivity") or {}
                if sensitivity.get("pearson") is not None:
                    association += (f'; leave-one-out r={sensitivity["pearson"]:.4f} '
                                    f'({sensitivity.get("excluded_month", "date unavailable")})')
                if row.get("stability"):
                    association += f'; {row["stability"]}'
                if row.get("classification"):
                    association += f'; {row["classification"]}'
                lag_rows=[]
                for lag in row.get("lag_results", ()):
                    lag_value=lag.get("pearson")
                    lag_text=(f'r={lag_value:+.4f}' if lag_value is not None
                              else str(lag.get("status", "blocked")))
                    lag_rows.append(f'left[t] ↔ right[t{int(lag.get("lag_months",0)):+d}]: '
                                    f'{lag_text}, n={lag.get("usable_paired_changes",0)}')
                lag_summary=("; ".join(lag_rows) if lag_rows else "No verified lag result")
                if row.get("lag_results"):
                    lag_summary += '; right-relative: +k pairs left change at t with right change at t+k'
                receipt=row.get("replay_receipt",{})
                native=row.get("native_bindings",{})
                identity=(f'left {native.get("left",{}).get("series_id","")} · '
                          f'capture {native.get("left",{}).get("capture_id","")} · '
                          f'right {native.get("right",{}).get("series_id","")} · '
                          f'capture {native.get("right",{}).get("capture_id","")}')
                endpoint_trace = row.get("selection_endpoint_exposure", {}).get("endpoints", ())
                endpoint_text = "; ".join(
                    f'{entry.get("dataset", "")}: {str(entry.get("series_id", ""))[:12]} '
                    f'{entry.get("exposure_before", 0)}→{entry.get("exposure_after", 0)}'
                    for entry in endpoint_trace
                )
                graph_link=""
                if row.get("graph_root") and row.get("graph_version_id"):
                    graph_url=(f'/graph?root={quote(row["graph_root"],safe="")}'
                               f'&amp;projection={quote(row.get("graph_projection_id", ""),safe="")}'
                               f'&amp;version={quote(row["graph_version_id"],safe="")}')
                    graph_link=f'<a href="{graph_url}">Open versioned graph neighbourhood</a>'
                replay_text=(f'{receipt.get("status","not_run")} · '
                             f'captured artifact {receipt.get("source_verified",False)} · '
                             f'source verified {receipt.get("source_verified",False)} · '
                             f'fully verified {receipt.get("fully_verified",False)}')
                panel.append(f'<tr><td>{escape(label)}<br><small>{escape(identity)}</small><br>'
                             f'<small>Selection endpoint exposure: {escape(endpoint_text or "not recorded")}</small></td>'
                             f'<td>{escape(row.get("profile_id",""))} · '
                             f'{escape(row.get("relationship_class",""))}<br>{escape(association)}</td>'
                             f'<td>{escape(lag_summary)}</td><td>{escape(replay_text)}<br>{graph_link}</td></tr>')
            panel.append('</tbody></table>')
            if run.get("abnormal_movement_diagnostic"):
                anomaly=run["abnormal_movement_diagnostic"]
                panel.append('<section><h3>Robust abnormal-movement diagnostic</h3>'
                             f'<p>{escape(str(anomaly.get("status")))} · '
                             f'{escape(str(anomaly.get("case", anomaly.get("reason", ""))))} · '
                             f'baseline {escape(str(anomaly.get("baseline_window", "")))} · '
                             f'scan {escape(str(anomaly.get("scan_window", "")))}</p>'
                             f'<p>Replay: {escape(str((anomaly.get("replay") or {}).get("status", "not_run")))} · '
                             f'predictive authority {escape(str(anomaly.get("predictive_authority", False)))} · '
                             f'causal authority {escape(str(anomaly.get("causal_authority", False)))}</p>'
                             f'<pre>{escape(json.dumps(anomaly,ensure_ascii=False,indent=2))}</pre></section>')
            if run.get("followup_opportunities"):
                panel.append('<section><h3>Suggested follow-up investigations</h3>'
                             '<p>Deterministic comparator suggestions; no model owns this selection.</p>'
                             '<table><thead><tr><th>Native pair</th><th>Profile and history</th><th>Reason</th></tr></thead><tbody>')
                for item in run["followup_opportunities"]:
                    left,right=item.get("left",{}),item.get("right",{})
                    pair=(f'{left.get("dataset","")}: {left.get("label","")} ↔ '
                          f'{right.get("dataset","")}: {right.get("label","")}')
                    history=f'{item.get("common_period_count",0)} common levels · {item.get("common_start")}–{item.get("common_end")}'
                    endpoint_trace = item.get("selection_endpoint_exposure", {}).get("endpoints", ())
                    endpoint_text = "; ".join(
                        f'{entry.get("dataset", "")}: {str(entry.get("series_id", ""))[:12]} '
                        f'{entry.get("exposure_before", 0)}→{entry.get("exposure_after", 0)}'
                        for entry in endpoint_trace
                    )
                    panel.append(f'<tr><td>{escape(pair)}</td><td>{escape(item.get("profile_id", ""))} · {escape(history)}</td>'
                                 f'<td>{escape(item.get("selection_rationale", ""))}<br>'
                                 f'<small>Endpoint exposure: {escape(endpoint_text or "not recorded")}</small></td></tr>')
                panel.append('</tbody></table></section>')
            links=run.get("application_links",{})
            panel.append(f'<p><a href="/?q={quote(run.get("question", ""))}&amp;from_discovery={quote(run["run_id"])}">Run factual CPI retrieval</a> · '
                         f'<a href="/investigation?from_discovery={quote(run["run_id"])}">Open scoped CPI investigation and decomposition</a> · '
                         f'<a href="/discovery/graph?run_id={quote(run["run_id"])}">Read-only exploratory graph</a></p>')
            if run.get("existing_route_receipts"):
                panel.append('<h3>Verified application receipts</h3><ul>')
                for receipt in run["existing_route_receipts"]:
                    label=(f'{receipt.get("kind")} · verified={receipt.get("verified")} · {receipt.get("summary")}')
                    panel.append('<li>'+escape(label)+'</li>')
                panel.append('</ul>')
            if run.get("delivered_evidence"):
                panel.append('<h3>Evidence delivered after criticism</h3>')
                for evidence in run["delivered_evidence"]:
                    panel.append(f'<details><summary>{escape(evidence.get("source",""))} · '
                                 f'{escape(evidence.get("locator",""))} · '
                                 f'{escape(evidence.get("applicability",{}).get("status",""))}</summary>'
                                 f'<p>{escape(evidence.get("excerpt",""))}</p></details>')
            panel.append('<details><summary>Agent decisions and provenance</summary><pre>'+content+'</pre></details></section>')
        if not preview and not run:
            panel.append('<p>Enter an economic question to preview exact native scope and bounded coverage.</p>')
        panel_html="".join(panel)
        return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                f'<title>Axiom · {VIEWS[path]}</title><style>'
                'body{font:16px system-ui;max-width:70rem;margin:auto;padding:2rem;color:#182238;background:#fbfcff}'
                'nav{display:flex;gap:1rem;flex-wrap:wrap}a{color:#16488b}input,select{box-sizing:border-box;width:83%;padding:.6rem;margin:.25rem 0 1rem}'
                'label{display:block}button{padding:.6rem;margin-bottom:1rem}table{border-collapse:collapse;width:100%;margin:1rem 0;background:white}'
                'th,td{text-align:left;vertical-align:top;border:1px solid #ccd5e1;padding:.45rem}pre{padding:1rem;background:#eaf0f9;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}'
                'section{margin-top:1.5rem}</style><nav aria-label="Views">'+nav+'</nav><main>'
                f'<h1>{VIEWS[path]}</h1><p>Review namespace: {registry.namespace}</p>{form}{panel_html}</main></html>')
    if path=="/semantic":
        panel = ""
    elif path=="/" and "answer" in result:
        answer=result["answer"]
        summary=escape(answer if isinstance(answer,str) else json.dumps(answer,ensure_ascii=False,indent=2))
        verdict=("Numerical claims verified" if result.get("claims") and
                 all(c["verification"]["verified"] for c in result["claims"]) else "No numerical claim")
        panel=(f'<h2>Answer</h2><p>{escape(result["status"].replace("_"," ").capitalize())} · {verdict}</p>'
               f'<pre>{summary}</pre><details><summary>Investigation steps and source evidence</summary><pre>{content}</pre></details>')
    else:
        panel=f"<pre>{content}</pre>"
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Axiom · {VIEWS[path]}</title><style>'
            'body{font:16px system-ui;max-width:61rem;margin:auto;padding:2rem;color:#182238;background:#fbfcff}'
            'nav{display:flex;gap:1rem;flex-wrap:wrap}a{color:#16488b}h1{margin-bottom:.4rem}'
            'input,select{box-sizing:border-box;width:100%;max-width:42rem;padding:.6rem;margin:.25rem 0 .75rem}'
            'label{display:block}button{padding:.6rem}code{overflow-wrap:anywhere}summary{cursor:pointer}'
            'pre{padding:1rem;background:#eaf0f9;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}</style>'
            f'<nav aria-label="Views">{nav}</nav><main><h1>{VIEWS[path]}</h1><p>Review namespace: {registry.namespace}</p>'
            f'{form}{panel}</main></html>')


def make_server(registry,port=0):
    sessions={}
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.render()

        def do_POST(self):
            if urlsplit(self.path).path not in {"/", "/semantic", "/investigation", "/discovery", "/graph"}:
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("Invalid form length.")
                form = parse_qs(self.rfile.read(length).decode(), keep_blank_values=True)
            except ValueError:
                self.send_error(400)
                return
            self.render(form)

        def render(self, form=None):
            url=urlsplit(self.path)
            if url.path not in VIEWS:
                self.send_error(404)
                return
            try:
                cookies=SimpleCookie()
                cookies.load(self.headers.get("Cookie",""))
                cookie=cookies.get("axiom_session")
                key=cookie.value if cookie and cookie.value in sessions else token_urlsafe(24)
                if key not in sessions:
                    if len(sessions)>=128:
                        sessions.pop(next(iter(sessions)))
                    sessions[key]=(Session(), InvestigationSession(), {}, {})
                factual, investigation, discovery, semantic_state = sessions[key]
                parameters = form if form is not None else parse_qs(url.query)
                if form is None and url.path in {"/", "/semantic"}:
                    parameters.pop("action", None)
                if url.path == "/semantic":
                    body = page(url.path, parameters, registry, semantic_state).encode()
                elif url.path == "/investigation":
                    body = page(url.path, parameters, registry, investigation).encode()
                elif url.path == "/discovery":
                    body = page(url.path, parameters, registry, discovery).encode()
                elif url.path == "/graph":
                    body = page(url.path, parameters, registry).encode()
                else:
                    body = page(url.path, parameters, registry, factual).encode()
            except (OSError,ValueError,KeyError) as error:
                self.send_error(422,explain=str(error))
                return
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Set-Cookie",f"axiom_session={key}; HttpOnly; SameSite=Strict; Path=/")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = TCPServer(("127.0.0.1",port),Handler)
    server.axiom_sessions = sessions
    return server


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sandbox",action="store_true")
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    registry=Registry(DEMO/"sandbox_reviews.jsonl" if args.sandbox else DEFAULT,sandbox=args.sandbox)
    with make_server(registry,args.port) as server:
        print(f"Axiom listening on http://127.0.0.1:{server.server_address[1]}",flush=True)
        server.serve_forever()


if __name__=="__main__":
    main()
