"""Read-only loopback interface for the Axiom review, using the real backend."""
from html import escape
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer
import argparse
import json
import os
from http.cookies import SimpleCookie
from secrets import token_urlsafe
from urllib.parse import parse_qs, quote, urlsplit

from src.axiom.impact import ClaimStore, impact
from src.axiom.factual import Session, run
from src.axiom.investigation_agent import confirm, encode, stage_question
from src.axiom.investigation_contracts import InvestigationSession
from src.axiom.platform import DEMO
from src.axiom.registry import DEFAULT, Registry
from src.axiom.discovery_workflow import DiscoveryCoordinator, attach_verified_receipt
from src.discovery.model import local_discovery_provider

VIEWS={"/":"Ask Axiom","/investigation":"Scoped investigation","/discovery":"Discovery laboratory","/registry":"Knowledge registry","/impact":"Impact analysis"}



INVESTIGATION_EXAMPLE = ("Explain Tomato CPI annual inflation in Kerala (Rural) from "
                         "2026-09 to 2026-10 with qualified context.")


def investigation_view(parameters, session):
    origin = parameters.get("from_discovery", [""])[0]
    form = ('<form method="post"><label for="scope">Scoped CPI question</label>'
            + f'<input id="scope" name="scope" maxlength="500" placeholder="{INVESTIGATION_EXAMPLE}">'
            + (f'<input type="hidden" name="from_discovery" value="{escape(origin)}">' if origin else "")
            + '<button>Preview scope</button></form>'
            + '<form method="post"><button name="reset" value="1">Reset investigation</button></form>')
    if "reset" in parameters:
        session.reset()
    elif "scope" in parameters:
        stage_question(session, parameters["scope"][0][:500])
    elif "confirm" in parameters:
        confirm(session, parameters["confirm"][0])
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
            findings = result.get("findings", ())
            verified = (result.get("status") == "complete" and bool(findings)
                        and all(bool(item.get("verified", item.get("verification", {}).get("verified", False)))
                                for item in findings))
            attach_verified_receipt(
                origin, receipt_id=str(result.get("run_id", "scoped-investigation")),
                kind="cpi_decomposition" if decomposition else "scoped_cpi_investigation",
                summary=f"status={result.get('status')}; findings={len(findings)}",
                verified=verified,
                provenance={"run_id": result.get("run_id"),
                            "termination": result.get("termination"),
                            "verified_findings": sum(bool(item.get("verified", item.get("verification", {}).get("verified", False)))
                                                      for item in findings)},
            )
        return form, {key: result[key] for key in (
            "status", "request", "completeness", "findings", "hypotheses", "sources", "termination")}
    return form, {"example": INVESTIGATION_EXAMPLE}


def discovery_view(parameters, state):
    state = state if state is not None else {}
    action = parameters.get("action", [""])[0]
    if action == "preview":
        question = parameters.get("question", [""])[0][:500]
        scope = parameters.get("scope", [""])[0].strip() or None
        mode = parameters.get("mode", ["retrospective"])[0]
        state["result"] = None
        state["preview"] = DiscoveryCoordinator().preview(question, scope=scope, mode=mode)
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
        model_name = os.environ.get("AXIOM_DISCOVERY_MODEL")
        provider = local_discovery_provider(model_name) if model_name else None
        state["result"] = DiscoveryCoordinator(provider=provider).execute(run_id, scope=scope)
    elif action == "reset":
        state.clear()

    preview = state.get("preview")
    result = state.get("result")
    question = (result or preview or {}).get("question", "")
    mode = (result or preview or {}).get("mode", "retrospective")
    form = (
        '<form method="post"><input type="hidden" name="action" value="preview">'
        '<label for="question">Economic question</label>'
        f'<input id="question" name="question" maxlength="500" value="{escape(question)}" '
        'placeholder="Compare tomato prices and CPI movement in Kerala">'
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
            scope_input = '<label for="confirmed-scope">Enter an exact scope to investigate</label><input id="confirmed-scope" name="scope" required maxlength="120">'
        form += (
            '<form method="post"><input type="hidden" name="action" value="execute">'
            f'<input type="hidden" name="preview_run_id" value="{escape(preview["run_id"])}">'
            f'{scope_input}<button>Confirm scope and execute</button></form>'
        )
    form += '<form method="post"><input type="hidden" name="action" value="reset"><button>Reset discovery</button></form>'
    return form, {"preview": preview, "result": result}


def view(path,parameters,registry,session=None):
    if path=="/discovery":
        return discovery_view(parameters, session)
    if path=="/investigation":
        return investigation_view(parameters, session if session is not None else InvestigationSession())
    if path=="/":
        question=parameters.get("q",[""])[0]
        run_link = parameters.get("from_discovery", [""])[0]
        form=('<form><label for="q">Statistical question</label><input id="q" name="q" maxlength="500" value="'+escape(question)+'">'
              + (f'<input type="hidden" name="from_discovery" value="{escape(run_link)}">' if run_link else "")
              + '<button>Investigate</button></form>')
        form += '<form><button name="reset" value="1">Reset conversation</button></form>'
        if session and parameters.get("reset")==["1"]:
            session.reset()
            return form,{"status":"reset"}
        if question:
            result=run(question[:500],registry,session=session)
            if run_link:
                claims=result.get("claims",())
                verified=bool(claims) and all(bool(item.get("verification",{}).get("verified")) for item in claims)
                attach_verified_receipt(
                    run_link, receipt_id=str(result.get("run_id", "factual-run")),
                    kind="factual_retrieval",
                    summary=f"status={result.get('status')}; verified_claims={sum(bool(item.get('verification',{}).get('verified')) for item in claims)}",
                    verified=verified,
                    provenance={"run_id":result.get("run_id"),"claim_count":len(claims),
                                "termination":result.get("termination")},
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
            semantic_label = ("model hypothesis recorded" if hypothesis else
                              "no model hypothesis; semantic disposition remains unresolved")
            panel.append(f'<section><h2>Investigation result</h2><p>{escape(run.get("status",""))} · '
                         f'{escape(str(run.get("final_disposition","")))}</p>'
                         f'<p>{escape(execution_label)} · {escape(semantic_label)} · '
                         f'{run.get("model_calls",0)} model calls</p>'
                         f'<p>Confirmed scope: {escape(" / ".join(map(str,run.get("scope",())[1:])))}</p>'
                         f'<p>{cov.get("full_pair_evaluations",0)} pair evaluations · '
                         f'{cov.get("unvisited_descriptor_pairs",0)} unvisited enumerated opportunities · '
                         f'{cov.get("outside_frontier_coverage","unknown")} outside the frontier</p>')
            panel.append('<table><thead><tr><th>Relationship</th><th>Profile and relation</th><th>Association</th><th>Replay</th></tr></thead><tbody>')
            for row in run.get("results", ()):
                operands=row.get("operands",{})
                left,right=operands.get("left",{}),operands.get("right",{})
                label=(f'{left.get("dataset", "")}: {left.get("label", "")} ↔ '
                       f'{right.get("dataset", "")}: {right.get("label", "")}')
                association=(f'r={row.get("pearson"):.4f}, n={row.get("usable_paired_changes")}'
                             if row.get("pearson") is not None else row.get("status", "blocked"))
                receipt=row.get("replay_receipt",{})
                panel.append(f'<tr><td>{escape(label)}</td><td>{escape(row.get("profile_id",""))} · '
                             f'{escape(row.get("relationship_class",""))} · {escape(row.get("classification",""))}</td>'
                             f'<td>{escape(association)}</td><td>{escape(str(receipt.get("status","not_run")))} · '
                             f'captured artifact {escape(str(receipt.get("source_verified",False)))}</td></tr>')
            panel.append('</tbody></table>')
            links=run.get("application_links",{})
            panel.append(f'<p><a href="/?q={quote(run.get("question", ""))}&amp;from_discovery={quote(run["run_id"])}">Run factual CPI retrieval</a> · '
                         f'<a href="/investigation?from_discovery={quote(run["run_id"])}">Open scoped CPI investigation</a></p>')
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
    if path=="/" and "answer" in result:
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
            'input{box-sizing:border-box;width:83%;padding:.6rem}label{display:block}button{padding:.6rem}'
            'pre{padding:1rem;background:#eaf0f9;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}</style>'
            f'<nav aria-label="Views">{nav}</nav><main><h1>{VIEWS[path]}</h1><p>Review namespace: {registry.namespace}</p>'
            f'{form}{panel}</main></html>')


def make_server(registry,port=0):
    sessions={}
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.render()

        def do_POST(self):
            if urlsplit(self.path).path not in {"/investigation", "/discovery"}:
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
                    sessions[key]=(Session(), InvestigationSession(), {})
                factual, investigation, discovery = sessions[key]
                parameters = form if form is not None else parse_qs(url.query)
                if url.path == "/investigation":
                    body = page(url.path, parameters, registry, investigation).encode()
                elif url.path == "/discovery":
                    body = page(url.path, parameters, registry, discovery).encode()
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
    return TCPServer(("127.0.0.1",port),Handler)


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
