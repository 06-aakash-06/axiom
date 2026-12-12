"""Presentation for source-bound lookups, investigations and recorded evidence."""

from fractions import Fraction
import math
import json
from pathlib import Path

from src.axiom.bridge_ui import lookup_result
from src.axiom.investigation_agent import encode
from src.axiom.workstation_ui import disclosure, facts, friendly, receipt, table, text


UNITS = {
    "index_points": "index points",
    "index_point": "index points",
    "index": "index points",
    "percent_yoy": "%",
    "percentage_point": "percentage points",
    "percent": "%",
}
FUEL_RECORD = Path(__file__).resolve().parents[2] / "artifacts/submission/fuel-recorded-replay.json"


def _unit(value):
    return UNITS.get(value, str(value or "").replace("_", " "))


def _decimal(value):
    if isinstance(value, Fraction):
        return f"{float(value):.4f}"
    return value


def _number(value, unit):
    return f'<strong class="number">{text(value)}<small>{text(unit)}</small></strong>'


def _source(operand):
    source = operand.get("source") or {}
    url = source.get("url")
    title = (
        "MoSPI press release" if operand.get("kind") == "edition"
        else "MoSPI CPI data capture"
    )
    return f'<a href="{text(url)}">{title}</a>' if url else title


def overview(registry):
    indicator_rows = []
    release = ""
    for measure, label in (("yoy", "Annual inflation"), ("index", "Consumer price index")):
        result = lookup_result({"measure": [measure]}, registry)
        if result.get("status") != "answered":
            continue
        operand = result["claims"][0]["operands"][0]
        if not release:
            release = (f'<p class="source-note">{_source(operand)} · {text(operand.get("vintage"))} · '
                       f'{friendly(operand.get("status"))}</p>')
        value = result["answer"]["value"]
        unit = "%" if measure == "yoy" else "pts"
        indicator_rows.append(
            f'<div class="indicator">{_number(value, unit)}<span>{label}</span></div>'
        )
    indicators = (
        '<div class="indicators">' + "".join(indicator_rows) + '</div>' + release
        if indicator_rows else '<p class="help">Restore a verified CPI capture to display this release.</p>'
    )
    return (
        '<div class="overview-grid"><section class="desk">'
        '<p class="kicker">Explore</p><h2>Start with a CPI lookup</h2>'
        '<p class="lede">Choose a geography, price category and reference month to retrieve a verified observation.</p>'
        '<form action="/explore"><label for="reference-month">Reference month</label>'
        '<input id="reference-month" name="period" type="month" value="2026-10" required>'
        '<button>Open CPI lookup</button></form></section>'
        '<section><div class="indicator-head"><p class="kicker">October 2026 release</p>'
        '<h2>All India · General CPI</h2><p class="help">Combined population · Base year 2024</p></div>'
        f'{indicators}</section></div>'
        '<section class="block"><h2 class="section-line">Research workflows</h2><div class="workflow-links">'
        '<a href="/investigation"><strong>Investigate price movements →</strong>'
        '<span>Confirm an exact CPI scope and inspect the results and limitations.</span></a>'
        '<a href="/semantic"><strong>Explore economic knowledge →</strong>'
        '<span>Compare native concepts, exact series and their supporting evidence.</span></a>'
        '<a href="/knowledge-review"><strong>Review claim evidence →</strong>'
        '<span>Inspect local review candidates and the recorded fuel approval.</span></a>'
        '</div></section>'
    )


def factual_result(result):
    answer = result.get("answer")
    claims = result.get("claims") or ()
    verified = bool(claims) and all(item.get("verification", {}).get("verified") for item in claims)
    status = friendly(result.get("status", "unavailable"))
    if not verified or not isinstance(answer, dict) or answer.get("value") is None:
        if isinstance(answer, dict):
            body = "<pre>" + text(json.dumps(answer, indent=2, ensure_ascii=False)) + "</pre>"
        else:
            body = f"<p>{text(answer)}</p>"
        tone = "verified" if verified else "warning"
        label = "Verified" if verified else status
        return (f'<p class="status {tone}">{label}</p><h2>Answer</h2>{body}'
                + receipt("Investigation steps and source evidence", result))
    scope = answer.get("scope") or {}
    operands = [row for claim in claims for row in claim.get("operands", ())]
    primary = operands[0] if operands else {}
    category = primary.get("category") or scope.get("category")
    unit = _unit(answer.get("unit"))
    label = {"percent_yoy": "Annual inflation", "index_points": "Consumer price index",
             "index_point": "Consumer price index", "index": "Consumer price index"}.get(answer.get("unit"), "Answer")
    sources = []
    for item in operands:
        source = item.get("source") or {}
        context = " · ".join(text(val) for val in (
            item.get("vintage"), item.get("status"), source.get("section"),
            f'page {source["page"]}' if source.get("page") else None,
        ) if val)
        sources.append(f'<li>{_source(item)}<p class="source-note">{context}</p></li>')
    body = (
        '<p class="status verified">Verified · source replay</p>'
        f'<h2>{text(label)}</h2>{_number(answer["value"], unit)}'
        + facts((("Geography", scope.get("geography")), ("Population", scope.get("sector")),
                 ("Category", category), ("Reference month", scope.get("period")),
                 ("Comparison month", answer.get("comparison_period")), ("Base year", scope.get("base_year"))))
    )
    if sources:
        body += '<h3>Source evidence</h3><ul class="source-list">' + "".join(dict.fromkeys(sources)) + '</ul>'
    return body + receipt("Verification receipt and source identifiers", result)


def structured_explore(form, result):
    if "answer" in result:
        body = factual_result(result)
    elif result.get("status") == "reset":
        body = '<h2>Conversation reset</h2><p class="help">Enter a new question or verify a structured lookup.</p>'
    else:
        body = (
            '<p class="kicker">Lookup result</p><h2>Ready for a lookup</h2>'
            '<p class="lede">The observation, release status and source evidence appear here after verification.</p>'
        )
    return f'<div class="work-grid"><section>{form}</section><section class="result-card">{body}</section></div>'


def scope_summary(request):
    target = request.target
    return facts((
        ("Native series", getattr(target, "code", None)),
        ("Geography", getattr(target, "geography", None)),
        ("Population", getattr(target, "population", None)),
        ("Comparison period", request.baseline),
        ("Reference period", getattr(target, "period", None)),
        ("Measure", _unit(getattr(target, "unit", None) or getattr(target, "measure", None))),
        ("Objective", str(request.objective).replace("_", " ")),
    )) + receipt("Exact request scope", request)


def _annual_rate_chart(item, request, series_label):
    values = (item.get("baseline_derived_rate"), item.get("reference_derived_rate"))
    if request is None or None in values:
        return ""
    values = tuple(float(value) for value in values)
    largest = max(1, *(abs(value) for value in values))
    step = 10 ** math.floor(math.log10(largest))
    minimum = min(0, math.floor(min(values) / step) * step)
    maximum = max(step, math.ceil(max(values) / step) * step)
    scale = maximum - minimum
    zero = 100 * -minimum / scale
    lines = []
    axis_labels = [(0, minimum)] if zero >= 11 else []
    axis_labels.append((zero, 0))
    if zero <= 89:
        axis_labels.append((100, maximum))
    ticks = "".join(
        f'<span style="left:{position:.5f}%">{value:g}%</span>' for position, value in axis_labels
    )
    for period, value in zip((request.baseline, request.target.period), values):
        left = min(zero, (value - minimum) * 100 / scale)
        width = 100 * abs(value) / scale
        lines.append(
            f'<div class="chart-row"><span>{text(period)}</span>'
            f'<span class="chart-track" aria-hidden="true"><i class="chart-zero" style="left:{zero:.5f}%"></i>'
            f'<i class="chart-bar" style="left:{left:.5f}%;width:{width:.5f}%"></i></span>'
            f'<strong>{value:.4f}%</strong></div>'
        )
    return (
        '<figure class="rate-chart"><figcaption><strong>Derived annual inflation</strong>'
        f'<span>{text(series_label)} · {text(request.target.geography)} · {text(request.target.population)}</span>'
        '</figcaption>' + "".join(lines)
        + f'<div class="chart-row" aria-hidden="true"><span></span><span class="chart-axis">{ticks}</span></div>'
        '</figure>'
    )


def _investigation_findings(result):
    groups = result.get("findings") or {}
    rows = []
    details = []
    charts = []
    sources = result.get("sources") or ()
    decomposition_labels = (
        ("current_index_effect", "Current-period index effect"),
        ("prior_year_index_effect", "Prior-year index effect"),
    )
    for group, items in groups.items():
        for item in items:
            series = item.get("series")
            native = getattr(series, "code", None)
            unit = _unit(item.get("unit"))
            if group == "mathematical":
                request = result.get("request")
                label = next((row["series"].label for row in sources
                              if request and row["series"].code == request.target.code), "CPI")
                charts.append(_annual_rate_chart(item, request, label))
                for key, label in decomposition_labels:
                    if key in item:
                        rows.append((label, text(_decimal(item[key])), text(unit)))
            elif item.get("value") is not None:
                label = str(item.get("operation", group)).replace("_", " ")
                if native:
                    label += f" · {native}"
                rows.append((text(label), text(_decimal(item["value"])), text(unit)))
            details.append(receipt(f"{group.capitalize()} finding · {item['result_id']}", item))
    body = "".join(charts)
    if rows:
        body += table(("Verified measure", "Value", "Unit"), rows, numeric=(1,))
    if sources:
        source_rows = []
        for row in sources:
            series = row["series"]
            source_url = getattr(row["source"], "url", None)
            period = text(row["period"])
            if source_url:
                period = f'<a href="{text(source_url)}">{period}</a>'
            source_rows.append((
                text(series.label), period, text(_decimal(row["value"])),
                text(_unit(series.unit)), friendly(row.get("publication_status")),
            ))
        body += '<h3>Source observations</h3>' + table(
            ("Native series", "Period", "Value", "Unit", "Release status"), source_rows, numeric=(2,),
        )
        details.append(receipt("Source locators and exact observations", sources))
    if result.get("limitations"):
        body += '<h3>Limitations</h3><ul>' + "".join(
            f"<li>{text(item)}</li>" for item in result["limitations"]
        ) + "</ul>"
    if result.get("hypotheses"):
        details.append(receipt("Hypotheses and remaining evidence", result["hypotheses"]))
    if result.get("gaps"):
        details.append(receipt("Unresolved evidence gaps", result["gaps"]))
    return body + "".join(details)


def _execution_trace(result):
    trace = result.get("trace") or ()
    if not trace:
        return ""
    rows = []
    for event in trace:
        event = event if isinstance(event, dict) else encode(event)
        rows.append((
            friendly(event.get("action")), "Completed" if event.get("success") else "Unresolved",
            friendly(event.get("verification")),
        ))
    return disclosure(
        "Deterministic worker trace" if result.get("model_calls") == 0 else "Worker trace",
        table(("Action", "Outcome", "Verification"), rows) + receipt("Exact execution trace", trace),
    )


def investigation_report(form, result):
    status = result.get("status")
    if status in {"confirmation_required", "clarification_required"}:
        scope = result.get("scope")
        body = '<h2>Review the proposed scope</h2>' if scope else '<h2>Clarify the question</h2>'
        if scope:
            body += scope_summary(scope)
        if result.get("issues"):
            body += '<ul>' + "".join(f"<li>{text(issue)}</li>" for issue in result["issues"]) + "</ul>"
    elif status:
        tone = "verified" if status == "complete" else "warning"
        body = f'<p class="status {tone}">{friendly(status)}</p><h2>Investigation findings</h2>'
        change = next((item["derived_rate_change"] for item in result.get("findings", {}).get("mathematical", ())
                       if item.get("derived_rate_change") is not None), None)
        if change is not None:
            body += _number(_decimal(change), "pp") + '<p>Change in derived annual inflation</p>'
        if result.get("request"):
            body += scope_summary(result["request"])
        if result.get("authority"):
            body += f'<p class="help">{text(result["authority"])}</p>'
        body += _investigation_findings(result)
        if result.get("termination"):
            body += f'<p class="help">Outcome · {friendly(result["termination"])}</p>'
        body += _execution_trace(result)
        if result.get("model_rounds"):
            body += receipt("Model decisions and failures", result["model_rounds"])
        if "model_calls" in result:
            body += f'<p class="help">{text(result["model_calls"])} model calls</p>'
        body += receipt("Full investigation report", result)
    else:
        body = (
            '<p class="kicker">Investigation workflow</p><h2>From scope to evidence</h2>'
            '<ol class="trace"><li>Preview scope</li><li>Confirm</li><li>Inspect findings</li></ol>'
            '<p class="lede">Specify the CPI item, geography, population and two months. '
            'The verified decomposition runs a deterministic calculation and an independent replay.</p>'
        )
    cli = disclosure(
        "Terminal workflows",
        '<p>Use the investigation CLI for persistent follow-ups and dependency-aware, read-only task batches.</p>'
        '<pre>python -m scripts.investigation --help</pre>'
        '<pre>python -m scripts.investigation batch --help</pre>'
        '<p>Use the economic mechanisms CLI for qualified multi-source investigations.</p>'
        '<pre>python -m scripts.economic_mechanisms --help</pre>',
    )
    return (
        '<div class="work-grid"><section class="desk"><h2>Research question</h2>'
        f'{form}</section><section class="result-card">{body}</section></div><div class="block">{cli}</div>'
    )


def recorded_fuel():
    if not FUEL_RECORD.is_file():
        return ""
    record = json.loads(FUEL_RECORD.read_text(encoding="utf-8"))
    observation = record["expected_observation"]
    claim = record["claim"]
    return (
        '<section class="result-card block"><p class="status">Recorded replay · historical human approval</p>'
        '<h2>Fuel source navigation</h2>'
        f'<p>{text(claim["rationale"])}</p>'
        + facts((("Publisher observation", f'{float(Fraction(observation["value"])):.2f} {observation["unit"]}'),
                 ("Location", observation["city"]), ("Observation date", observation["period"])))
        + f'<p><a href="{text(observation["source"])}">PPAC daily retail price source</a></p>'
        + disclosure(
            "Replay command and decision record",
            '<p>The compact reviewer command replays the recorded approval and source observation. '
            'The replay uses zero model calls and creates zero human decisions.</p>'
            '<pre>python -m scripts.recorded_fuel_replay</pre>'
            + receipt("Historical decision, source locators and graph version",
                      {key: record[key] for key in ("decision", "expected_observation", "path")}),
        ) + '</section>'
    )
