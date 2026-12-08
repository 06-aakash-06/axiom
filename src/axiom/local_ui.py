"""Read-only loopback interface for the Axiom review, using the real backend."""
from html import escape
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer
import argparse
import json
from http.cookies import SimpleCookie
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit

from src.axiom.impact import ClaimStore, impact
from src.axiom.factual import Session, run
from src.axiom.investigation_agent import confirm, encode, stage_question
from src.axiom.investigation_contracts import InvestigationSession
from src.axiom.platform import DEMO
from src.axiom.registry import DEFAULT, Registry

VIEWS={"/":"Ask Axiom","/investigation":"Scoped investigation","/discovery":"Discovery laboratory","/registry":"Knowledge registry","/impact":"Impact analysis"}



INVESTIGATION_EXAMPLE = ("Explain Tomato CPI annual inflation in Kerala (Rural) from "
                         "2026-09 to 2026-10 with qualified context.")


def investigation_view(parameters, session):
    form = ('<form method="post"><label for="scope">Scoped CPI question</label>'
            f'<input id="scope" name="scope" maxlength="500" placeholder="{INVESTIGATION_EXAMPLE}">'
            '<button>Preview scope</button></form>'
            '<form method="post"><button name="reset" value="1">Reset investigation</button></form>')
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
                     f'<button name="confirm" value="{escape(pending.token)}">Confirm and run</button></form>')
        return form, {"status": "confirmation_required" if pending.request else "clarification_required",
                      "scope": pending.request, "issues": pending.issues}
    if session.current:
        result = session.current
        return form, {key: result[key] for key in (
            "status", "request", "completeness", "findings", "hypotheses", "sources", "termination")}
    return form, {"example": INVESTIGATION_EXAMPLE}


def view(path,parameters,registry,session=None):
    if path=="/investigation":
        return investigation_view(parameters, session if session is not None else InvestigationSession())
    if path=="/":
        question=parameters.get("q",[""])[0]
        form='<form><label for="q">Statistical question</label><input id="q" name="q" maxlength="500" value="'+escape(question)+'"><button>Investigate</button></form>'
        form += '<form><button name="reset" value="1">Reset conversation</button></form>'
        if session and parameters.get("reset")==["1"]:
            session.reset()
            return form,{"status":"reset"}
        if question:
            return form,run(question[:500],registry,session=session)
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
            if self.path != "/investigation":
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
                    sessions[key]=(Session(), InvestigationSession())
                factual, investigation = sessions[key]
                if url.path == "/investigation":
                    body = page(url.path, form or {}, registry, investigation).encode()
                else:
                    body = page(url.path, parse_qs(url.query), registry, factual).encode()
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
