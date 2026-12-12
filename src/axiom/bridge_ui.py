"""Loopback HTML controls for the Semantic Studio and structured CPI skills."""
from html import escape
import json
from secrets import compare_digest, token_urlsafe
from shlex import join as command_line
import sys
from urllib.parse import urlencode

from src.axiom import methodology
from src.axiom.data import Plan, catalogue
from src.axiom.factual import structured_lookup
from src.axiom.investigation_agent import encode
from src.axiom.semantic_bridge import (
    BOUNDARY_QUESTION, FUEL_QUESTION, PRIMARY_MODEL, budget, build_frame,
    investigate, saved_result, visible_menu,
)
from src.axiom.semantic_store import get_claim, graph_version, reader
from src.axiom.semantic_reuse import read_study
from src.discovery.fixtures import STORE as CPI_STORE


def _value(params, key, default=""):
    return params.get(key, [default])[0]


def _options(items, selected):
    return "".join(f'<option value="{escape(value)}"'
                   f'{" selected" if value == selected else ""}>{escape(label)}</option>'
                   for value, label in items)


def _select(key, title, items, selected):
    return (f'<label for="{key}">{title}</label><select id="{key}" name="{key}">'
            f'{_options(items, selected)}</select>')


def _input(key, title, value, length, kind="text"):
    return (f'<label for="{key}">{title}</label><input id="{key}" name="{key}" type="{kind}" '
            f'value="{escape(value)}" maxlength="{length}">')


def _details(title, payload):
    text = escape(json.dumps(payload, ensure_ascii=False, indent=2, default=encode))
    return f"<details><summary>{escape(title)}</summary><pre>{text}</pre></details>"


def structured_form(params, registry):
    geography = _value(params, "geography", "All India")
    category = _value(params, "category", "GENERAL")
    period = _value(params, "period", "2026-10")
    sector = _value(params, "sector", "Combined")
    measure = _value(params, "measure", "yoy")
    edition = _value(params, "edition", "latest:2026-11-12")
    if not CPI_STORE.is_file():
        return "<p>Restore a verified CPI capture to enable structured lookup.</p>", None
    scope = catalogue()
    categories = [(row[0], f"{row[1]} · {row[0]}") for row in scope["categories"]]
    form = (
        '<section><h2>Structured CPI lookup</h2><form method="post">'
        '<input type="hidden" name="action" value="structured_cpi">'
        + _select("geography", "Geography", [(name, name) for name in scope["geographies"]], geography)
        + _select("sector", "Population", [(name, name) for name in ("Combined", "Rural", "Urban")], sector)
        + _select("category", "Native category or item", categories, category)
        + _input("period", "Reference month", period, 7, "month")
        + _select("measure", "Statistic", [("index", "Index (points)"), ("yoy", "Annual inflation (%)")], measure)
        + _select("edition", "Publication edition", [
            ("latest:2026-11-12", "As issued through 12 November 2026"),
            ("", "Latest captured API snapshot"),
            ("provisional", "Archived provisional"), ("final", "Archived final"),
        ], edition)
        + '<button>Verify CPI lookup</button></form></section>'
    )
    result = None
    if _value(params, "action") == "structured_cpi":
        try:
            if geography not in scope["geographies"] or not any(code == category for code, _ in categories):
                raise ValueError("Choose a displayed geography and category.")
            plan = Plan("fact", period, geography, sector, category, measure, edition=edition or None)
            result = structured_lookup(plan, registry)
        except ValueError as error:
            result = {"status": "unavailable", "answer": str(error), "claims": []}
    return form, result


def _evidence_list(rows):
    parts = ['<h3>Source evidence</h3><ul>']
    for row in rows:
        content = dict(row["content"])
        url = content.get("url")
        publisher = escape(content.get("publisher", row["dataset"]))
        title = f'<a href="{escape(url)}">{publisher}</a>' if url else publisher
        text = [content.get("excerpt"), content.get("document_scope"), content.get("limit")]
        if row["authority"] == "economic_catalogue_series":
            descriptor = json.loads(content["descriptor"])
            geography = " / ".join(descriptor["area"]["path"])
            text += [" · ".join((descriptor["label"], geography, descriptor["frequency"],
                                 descriptor["measure"], descriptor["unit"], descriptor["population"]))]
        parts.append(f'<li><strong>{title}</strong> · {escape(row["authority"])}'
                     + (f' · {escape(row["locator"])}' if url else "")
                     + "".join(f"<p>{escape(item)}</p>" for item in text if item)
                     + "</li>")
    return "".join(parts) + "</ul>"


def _reader_study_panel(run_id, status, path):
    study = read_study(path, run_id)
    command = [sys.executable, "-m", "scripts.semantic_bridge", "--store", str(path.resolve()),
               "reader-study"]
    parts = ["<h3>Independent reader</h3>"]
    if study["plan"]:
        parts += [f'<p>{escape(study["plan"]["config"]["question"])}</p>',
                  f'<p>Frozen reader digest <code>{escape(study["plan"]["sha256"])}</code></p>']
        if not study["before"] and status in {"draft", "unresolved"}:
            stage = "before"
        elif study["before"] and not study["after"] and status == "published":
            stage = "after"
        else:
            stage = None
    else:
        stage = "freeze" if status == "draft" else None
    if stage:
        calls = 0 if stage == "freeze" else 1
        parts.append(f'<p>{stage.capitalize()} · {calls} local calls</p><pre>'
                     + escape(command_line([*command, stage, run_id])) + "</pre>")
    if not study["after"] and study["before"] and status != "published":
        parts.append("<p>The post-publication reader requires a published claim.</p>")
    for stage in ("before", "after"):
        value = study[stage]
        if value:
            outcome = (value.get("result") or {}).get("status", "failed")
            parts.append(f'<p>{stage.capitalize()} · {escape(outcome)}</p>')
            if value.get("downstream"):
                parts.append(_details("Downstream native source replay", value["downstream"]))
            parts.append(_details(f"{stage.capitalize()} reader paths and source receipts", value))
    return "".join(parts)


def _result_panel(result, path):
    disposition = result["disposition"].replace("_", " ")
    html = [f'<section><h2>{escape(disposition.capitalize())}</h2>']
    if result.get("reason"):
        html.append(f'<p>{escape(result["reason"])}</p>')
    if result.get("receipts"):
        html.append('<p>Recorded local model output and deterministic tool receipts.</p>')
    if result.get("decision"):
        verdict = result["decision"]
        html.append(f'<h3>{escape(verdict["relation"].replace("_", " "))}</h3>'
                    f'<p>{escape(verdict["interpretation"])}</p>'
                    f'<p><strong>Uncertainty</strong> {escape(verdict["uncertainty"])}</p>'
                    f'<p><strong>Alternative</strong> {escape(verdict["alternative"])}</p>'
                    f'<p><strong>Next action</strong> {escape(verdict["next_action"].replace("_", " "))}</p>')
    if result.get("reasoning") == "typed_scope" and result.get("original_decision"):
        html.append(_details("Original model decision", result["original_decision"]))
    if result.get("claim"):
        claim_id = result["claim"]["claim_id"]
        claim = get_claim(claim_id, path)
        link = urlencode({"root": claim["subject_id"], "version": "active"})
        with reader(path) as db:
            event = db.execute("SELECT status,reason FROM claim_status_event WHERE claim_id=? "
                               "ORDER BY sequence DESC LIMIT 1", (claim_id,)).fetchone()
        status = event[0] if event else claim["status"]
        html.append(f'<p><strong>Graph status</strong> {escape(status)} · '
                    f'<a href="/graph?{link}">Explore connected graph</a></p>')
        html.append(f'<p><strong>Review version</strong> <code>{escape(result["graph_version"])}</code></p>'
                    f'<p><strong>Claim/evidence digest</strong> <code>{escape(result["review_digest"])}</code></p>')
        if event:
            html.append(f'<p><strong>Latest review reason</strong> {escape(event["reason"])}</p>')
        scope = dict(json.loads(claim["scope"]))
        if scope:
            html.append(_details("Typed claim and limits", scope))
        if status in {"draft", "unresolved"}:
            command = [sys.executable, "-m", "src.axiom.semantic_cli", "--store", str(path.resolve()),
                       "review", claim_id, "--decision", "DECISION", "--reason", "INDEPENDENT_REASON",
                       "--expected-graph-version", result["graph_version"]]
            html.append('<details><summary>Protected human review command</summary>'
                        '<p>Supply an actual independent reason and choose publish, reject or leave_unresolved.</p>'
                        f'<pre>{escape(command_line(command))}</pre></details>')
        if scope.get("authority_scope") == "exact native measurement distinction":
            html.append(_reader_study_panel(result["run_id"], status, path))
    if result.get("evidence"):
        html.append(_evidence_list(result["evidence"]))
    html.append(_details("Execution timeline and receipts", result))
    return "".join(html) + "</section>"


def studio(params, state, *, path):
    if not path.is_file() or not graph_version(path=path):
        return '<p>Project a verified source capture to initialize Semantic Studio.</p>'
    state = state if state is not None else {}
    question = _value(params, "question", FUEL_QUESTION)
    mode = _value(params, "mode", "evidence")
    left = _value(params, "left")
    right = _value(params, "right")
    action = _value(params, "action")
    out = [
        '<p><a href="/semantic">Fuel source case</a> · '
        f'<a href="/semantic?{urlencode({"question": BOUNDARY_QUESTION})}">Paddy scope control</a></p>',
        '<form method="post"><input type="hidden" name="action" value="preview">',
        _input("question", "Economic question", question, 350),
        _select("mode", "Execution mode", [
            ("evidence", "Evidence workspace · 0 calls"),
            ("guided", "Guided · choose evidence and evaluate"),
            ("methodology", "Methodology · source-inspection handoff"),
            ("autonomous", "Autonomous · model selects candidate"),
            ("autonomous_typed", "Autonomous · typed scope reasoning"),
        ], mode),
        '<details><summary>Supply a publisher pair from Knowledge Explorer</summary>',
        _input("left", "First exact native term ID", left, 90),
        _input("right", "Second exact native term ID", right, 90),
        '</details><button>Preview exact scope</button></form>',
    ]
    try:
        if action == "preview":
            typed = mode == "autonomous_typed"
            frame = build_frame(question, "autonomous" if typed else mode, path=path,
                                endpoints=(left, right) if left or right else (), typed_reasoning=typed)
            token = token_urlsafe(24)
            state["pending"] = (token, frame)
            estimate = {"evidence": 0, "guided": 2, "methodology": 2, "autonomous": 3}[frame["mode"]]
            limits = budget(path)
            remaining = [(key, value["limit"] - value["submitted_or_reserved"]) for key, value in limits.items()
                         if key in {"primary", "runtime", "control", "fallback"}]
            available = [(key, f"{key} · {left} calls available") for key, left in remaining if left >= estimate]
            allocation = "" if not estimate else _select("allocation", "Inference allowance", available, "")
            can_run = bool(available or not estimate)
            out += ["<h2>Confirmed scope preview</h2><ul>"]
            for option in visible_menu(frame):
                labels = " ↔ ".join(f'{term["publisher"]} · {term["label"]}' for term in option["terms"])
                description = []
                for term in option["terms"]:
                    if "geography" in term:
                        facets = [term["geography"], term["level"].replace("_", " "), term["measure"],
                                  term["unit"], term["grain"], *term["evidence"]]
                        description.append(" · ".join(facets))
                scope = "".join(f'<div>{escape(item)}</div>' for item in description)
                out.append(f'<li>{escape(option["candidate"])} · {escape(labels)}{scope}</li>')
            out += [f'</ul><p>Maximum {estimate} loopback model calls. API spend ₹0.</p>']
            if can_run:
                out += ['<form method="post"><input type="hidden" name="action" value="execute">',
                        f'<input type="hidden" name="token" value="{escape(token)}">',
                        allocation,
                        '<button>Confirm and run</button></form>']
            else:
                out += ['<p>The available inference allowance is below this workflow’s maximum. '
                        'Select the evidence workspace for a model-free investigation.</p>']
        elif action == "execute":
            pending = state.get("pending")
            if not pending or not compare_digest(_value(params, "token"), pending[0]):
                raise ValueError("Preview this workflow in the current browser session before confirming.")
            del state["pending"]
            result = investigate(pending[1], path=path, allocation=_value(params, "allocation") or None,
                                 model=PRIMARY_MODEL)
            out.append(_result_panel(result, path))
        elif _value(params, "run_id"):
            result = saved_result(_value(params, "run_id"), path)
            if result:
                out.append(_result_panel(result, path))
            else:
                raise ValueError("That recorded run is unavailable.")
    except (OSError, ValueError, KeyError) as error:
        out.append(f'<p role="alert">{escape(str(error))}</p>')
    out.append(_details("Official methodology collection", methodology.passages()))
    return "".join(out)


def review_index(path):
    if not path.is_file():
        return ""
    graph = graph_version(path=path)
    if not graph:
        return ""
    with reader(path) as db:
        runs = db.execute("SELECT id,status FROM semantic_run WHERE mode='semantic_bridge' "
                          "ORDER BY started_at DESC LIMIT 20").fetchall()
    links = "".join(
        f'<li><a href="/semantic?{urlencode({"run_id": run["id"]})}">'
        f'{escape(run["status"].replace("_", " "))}</a></li>' for run in runs
    )
    return (f'<h2>Semantic Studio runs</h2><p>Active graph <code>{escape(graph["id"])}</code></p>'
            f'<ul>{links}</ul>' if links else "")
