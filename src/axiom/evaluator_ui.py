"""Server-rendered evaluator routes backed exclusively by public presentation records."""

from functools import lru_cache
import json
from pathlib import Path

from src.axiom.workstation_ui import disclosure, facts, friendly, receipt, shell, table, text

RECORDS = Path(__file__).with_name("evaluator_recordings")
GITHUB = "https://github.com/06-aakash-06/axiom"
PIN = GITHUB + "/blob/47a3d4ad6fa39ca9aee7102351e59e1f2ec57fea"
PUBLISHER = "https://www.mospi.gov.in/consumer-price-index"
SECTIONS = {
    "/": "Overview",
    "/benchmark": "Benchmark Explorer",
    "/intelligence": "Semantic Intelligence",
    "/investigations": "Investigations",
    "/ask": "Live Workspace",
    "/documentation": "Documentation",
}
QUESTIONS = (
    ("Rural headline inflation", "Retrieval",
     "Find the official year-on-year change for the rural population across India. A correct result uses the national Rural headline series and the publisher’s September rate.",
     "One observation supplies the published YoY field. The CPI index level in the receipt measures something different."),
    ("Urban vegetables and pulses", "Disambiguation",
     "Resolve the everyday phrase “veggies and pulses” to the relevant native subclasses. A correct result reports the rates separately and uses the Urban sector.",
     "The published rates come from five separate subclasses. The benchmark audit counts two scored slots for the requested commodity concepts."),
    ("Core inflation proxy", "Weighted calculation",
     "Estimate national core inflation using the parts of the basket that remain after excluding food and the specified household and transport fuels. This is a calculated proxy.",
     "Match the same 198 items across September 2025 and September 2026. In each month compute Σ(weight × index) ÷ Σ(weight), then take 100 × (current basket ÷ prior basket − 1)."),
    ("Highest inflation across states and UTs", "Ranking",
     "Compare September headline inflation across states and union territories using the Combined sector and the same publisher measure.",
     "The recorded candidate scope covers 36 geographies. Apply the recorded descending order and tie policy before returning the top five."),
    ("Rural food index above the national level", "Threshold",
     "Compare each state’s Rural food and beverages index with the All India Rural index for the same month. The strict comparison uses index points.",
     "The executor checks 28 states and the national reference. Each selected state must exceed the same recorded national cutoff."),
    ("Urban and rural inflation gap", "Comparison",
     "Pair Urban and Rural inflation within each national CPI division. The sign of the gap matters because it tells you which sector’s rate is higher.",
     "Subtract the Rural published YoY rate from the Urban rate for each matched division. The difference is in percentage points."),
    ("Tamil Nadu headline index history", "Time series",
     "Retrieve ten monthly Tamil Nadu headline index levels for the Combined sector. A correct answer preserves all ten periods and their order.",
     "Each result is a published index level. The display preserves the monthly sequence and the recorded vintage status."),
    ("Urban food items above 10% inflation", "Hierarchy filter",
     "Start at the food and beverages division and find individual items with Urban annual inflation strictly above 10%.",
     "The recorded native hierarchy expansion identifies 148 item candidates. The threshold is applied to item-level rates."),
    ("Subclasses by CPI division", "Hierarchy count",
     "Count distinct subclass codes under each of the 12 native divisions in the Current 2024-base catalogue.",
     "Recursive SQL follows publisher parent codes to enumerate subclasses. Each distinct subclass is counted once within its division."),
    ("Kerala fuel inflation and its impacts", "Hybrid research",
     "Track Kerala’s fuel proxy across six months and separately assess whether evidence supports the requested socioeconomic interpretation.",
     "The quantitative leg uses native group 04.5. The external research leg requires evidence aligned to Kerala and the requested dates."),
    ("Vegetables, spices and regional evidence", "Hybrid research",
     "Track vegetables and spices in both states and assess whether dated weather or market evidence explains the movements.",
     "Four native vegetable subclasses form a fixed-weight proxy per state. Spices use their published subclass rates. The basket matches each current month to the same month one year earlier."),
    ("Quarterly inflation and imputation", "Quarterly calculation",
     "Compare two divisions across three quarters and check whether the publisher flagged the underlying observations as imputed.",
     "Divide the mean of the three monthly indices by the mean for the same quarter one year earlier, subtract one, and multiply by 100. An unreported flag leaves imputation unknown."),
)
STAGES = (
    ("question", "Original question"), ("model", "Model interpretation"),
    ("grounding", "Semantic grounding"), ("plan", "Validated plan"),
    ("sql", "SQL compilation"), ("execution", "Execution and calculation"),
    ("research", "External research"), ("verification", "Independent verification"),
    ("answer", "Final answer"), ("implementation", "Technical implementation"),
)
MEASURES = {
    "published_yoy": "Published year-on-year inflation (%)",
    "index": "CPI index points (base 2024 = 100)",
    "metadata": "Native catalogue metadata",
    "percent_yoy": "Year-on-year change (%)",
    "percentage_point": "Percentage points",
    "index_point": "Index points (base 2024 = 100)",
}


def page_frame(path, title, body, *, kicker=None, lead=None, error=False, layout=None):
    return shell(path, title, body, error=error, layout=layout, primary_nav=SECTIONS,
                 kicker=kicker, lead=lead, extra_styles="/evaluator.css")


@lru_cache(maxsize=12)
def recording(number):
    return json.loads((RECORDS / f"Q{number}.json").read_text(encoding="utf-8"))


def route(path, *, cpi_only):
    if path == "/":
        return 200, overview(cpi_only)
    if path == "/benchmark":
        return 200, benchmark()
    if path.startswith("/benchmark/"):
        candidate = path.removeprefix("/benchmark/").lower()
        for number in range(1, 13):
            if candidate == f"q{number}":
                return 200, walkthrough(number)
        return 404, page_frame(path, "Question not found",
                               '<a href="/benchmark">Return to Benchmark Explorer</a>', error=True)
    if path == "/intelligence":
        return 200, intelligence(cpi_only)
    if path == "/investigations":
        return 200, investigations(cpi_only)
    if path == "/documentation":
        return 200, documentation()
    return None


def stats():
    return """<dl class="eval-stats">
      <div><dt>Numerical slots</dt><dd>96<span>/96</span></dd><small>100% accuracy and coverage</small></div>
      <div><dt>Analytical executions</dt><dd>12<span>/12</span></dd><small>8 answered · 4 partial</small></div>
      <div><dt>External claims supported</dt><dd>1<span>/17</span></dd><small>Q10 and Q11</small></div>
    </dl>"""


def layers(*, expanded=False):
    return f"""<div class="eval-flow{' expanded' if expanded else ''}" aria-label="Axiom architecture">
    <details{' open' if expanded else ''}><summary><span>Layer A</span><strong>Publisher evidence</strong>
    <small>Captures → normalized observations</small></summary>
    <p>Pinned sources carry the native identities, release editions and provenance needed to replay a result.</p>
    <a href="/benchmark/q1#verification">Inspect a publisher receipt →</a></details>
    <details open><summary><span>Layer B</span><strong>Semantic intelligence</strong>
    <small>Proposal → grounding → typed plan</small></summary>
    <p>The model proposes a bounded interpretation. The binder resolves economic terms into native codes,
    geographies, periods, measures and evidence obligations using catalogue rules and documented conventions.</p>
    <a href="/benchmark/q2#grounding">See vegetable and pulse bindings →</a></details>
    <details{' open' if expanded else ''}><summary><span>Layer C</span><strong>Verified analytics</strong>
    <small>Compilation → execution → verification</small></summary>
    <p>Application templates bind parameters into read-only SQL. Independent replay and evidence checks
    determine which obligations the result satisfies.</p>
    <a href="/benchmark/q3#sql">Inspect a weighted calculation →</a></details></div>"""


def overview(cpi_only):
    mode = ("Hosted CPI mode · live MoSPI CPI. Transport and Kerala are available as recorded studies."
            if cpi_only else "Full mode · live datasets depend on installed captures and configured providers.")
    body = f"""<section class="eval-hero">
    <div><p class="kicker">Official economic statistics</p>
    <h2>From economic question<br>to verifiable answer.</h2>
    <p>Ask about India’s official statistics. Follow Axiom from the model’s interpretation through native
    category codes, executable plans, source receipts and explicit evidence gaps.</p>
    <div class="actions"><a class="button" href="/benchmark">Explore the benchmark</a>
    <a class="button secondary" href="/ask">Open Live Workspace</a></div></div>
    <aside><p class="kicker">An example</p><blockquote>What was headline retail inflation across villages nationwide?</blockquote>
    <dl><div><dt>Economic term</dt><dd>Headline CPI</dd></div><div><dt>Native scope</dt><dd>All India · Rural · GENERAL</dd></div>
    <div><dt>Publisher measure</dt><dd>Year-on-year inflation</dd></div></dl>
    <a href="/benchmark/q1">Follow the original September 2026 question →</a></aside></section>
    <p class="eval-mode">{mode}</p>
    <section><div class="eval-section-head"><h2>One connected execution</h2>
    <a href="/intelligence">Explore the architecture →</a></div>{layers()}</section>
    <section><div class="eval-section-head"><h2>What the recorded run established</h2>
    <a href="/benchmark">All 12 walkthroughs →</a></div>{stats()}
    <p class="source-note">Fresh Qwen run <code>ab67a3f</code>. The 96.17/100 internal rubric belongs to the
    historical <code>04b1298</code> run. Numerical accuracy and claim support are measured separately.</p></section>
    <section class="eval-next"><h2>Follow the evidence or ask your own question</h2>
    <div class="workflow-links"><a href="/benchmark/q3"><strong>Inspect a calculation</strong>
    <span>See how a national core inflation proxy is built.</span></a>
    <a href="/investigations"><strong>Compare the investigations</strong>
    <span>Review Transport and Kerala, including where inference stops.</span></a>
    <a href="/ask"><strong>Run an independent question</strong>
    <span>Review a live interpretation or select a structured scope.</span></a></div></section>"""
    return page_frame("/", "Axiom overview", body, kicker="Evaluator guide")


def badge(status):
    css = "partial" if status == "partial" else "answered"
    return f'<span class="eval-badge {css}">{text(status.title())}</span>'


def benchmark():
    entries = []
    for number, (title, category, _, _) in enumerate(QUESTIONS, 1):
        record = recording(number)
        entries.append(f"""<li><a href="/benchmark/q{number}">
          <span class="question-id">Q{number:02d}</span><span><strong>{text(title)}</strong>
          <small>{text(record['question'])}</small></span>
          <span class="eval-category">{text(category)}</span>{badge(record['status'])}
          <span class="row-arrow" aria-hidden="true">→</span></a></li>""")
    body = (stats() + '<p class="eval-mode">Recorded execution · Groq / qwen/qwen3.8-27b · ab67a3f · automated scope confirmation</p>'
            '<p class="source-note">Separately, the historical <code>04b1298</code> run scored 96.17/100 '
            'on the internal rubric. This is an exposed benchmark. See the '
            '<a href="/documentation">methodology and held-out results</a>.</p>'
            '<section><div class="eval-section-head"><h2>Original evaluator questions</h2></div>'
            '<ol class="question-list">' + "".join(entries) + '</ol></section>')
    return page_frame("/benchmark", "Benchmark Explorer", body, kicker="Recorded benchmark",
                      lead="Choose a question and follow the exact recorded execution from interpretation to verification.")


def pretty(value):
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value).replace("_", " ")


def tabular(headers, rows):
    return '<div class="eval-table" tabindex="0" role="region" aria-label="Recorded data">' + table(
        headers, [[text(cell) for cell in row] for row in rows],
    ) + "</div>"


def model_panel(record):
    model = record["model"]
    calls = model["calls"]
    call_rows = [(item["model_identity"], item["provider"], item["elapsed_s"],
                  item["input_tokens"], item["output_tokens"], item.get("reasoning_tokens"))
                 for item in calls]
    proposals = [(pretty(item["operation"]), MEASURES.get(item["measure"], pretty(item["measure"])),
                  ", ".join(f'{pretty(key)} {value}' for key, value in item["candidate_counts"].items()))
                 for item in model["validated"]]
    return (
        "<p>The planner uses the original question and a bounded proposal schema to identify the requested "
        "operation, candidate economic concepts and potential ambiguities. Deterministic binding follows.</p>"
        + tabular(("Model", "Provider", "Latency (s)", "Input tokens", "Output tokens", "Reasoning tokens"), call_rows)
        + tabular(("Proposed operation", "Proposed measure", "Candidate counts"), proposals)
        + f'<p>Repair attempted: {"Yes" if model["repair_attempted"] else "No"}.</p>'
        '<p class="source-note">The recording retains the validated summary and call metadata. Full prompt, '
        'raw proposal fields, recognized concept strings and ambiguities are unavailable in the preserved trace. '
        'The confirmation payload contains the bound plan.</p>'
        + receipt("Recorded model call metadata", calls)
    )


def scope_facts(scope):
    return facts((("Geography", pretty(scope["geographies"]) or "Catalogue-wide"),
                  ("Population", pretty(scope["sectors"]) or "Catalogue-wide"),
                  ("Periods", pretty(scope["periods"]) or "Catalogue-wide"),
                  ("Publisher edition", f'{scope["series"]} · base {scope["base_year"]}')))


def grounding_panel(record):
    plan = record["plan"]
    scope = plan["scope"]
    nodes = {node["code"]: node for node in record["grounding"]["nodes"]}
    bound = [category["code"] for category in scope["categories"]]
    primary = [code for code in bound if nodes[code]["level"] != "item"][:12] or bound[:12]
    chains = []
    for code in primary:
        node = nodes[code]
        chain = []
        parent = node["parent"]
        while parent in nodes:
            ancestor = nodes[parent]
            chain.append(f'{ancestor["label"]} ({ancestor["code"]})')
            parent = ancestor["parent"]
        chain.reverse()
        chains.append(disclosure(
            f'{node["label"]} · {code}',
            facts((("Native code", code), ("Publisher level", pretty(node["level"])),
                   ("Native parent chain", " → ".join(chain) or "Publisher root"),
                   ("Plan field", "scope.categories"), ("Authority", "MoSPI Current CPI catalogue")))
            + '<a href="#plan">Follow this binding into PlanV1 →</a>',
        ))
    conventions = {convention["id"]: convention for step in (plan, *plan["parameters"].get("analytical_steps", []))
                   for convention in step["conventions"]}
    notes = "".join(f'<li><strong>{text(pretty(key.replace(".", " · ")))}</strong> '
                    f'<span>{text(item["description"])}</span></li>' for key, item in conventions.items())
    return (
        '<div class="binding-flow"><a href="#model">Model proposal</a><span aria-hidden="true">→</span>'
        '<a href="#native-bindings">Native bindings</a><span aria-hidden="true">→</span><a href="#plan">PlanV1 scope</a></div>'
        + scope_facts(scope)
        + f'<h3 id="native-bindings">Native category bindings · {len(bound)}</h3>'
        '<p class="source-note">Select a category to inspect native identity and its publisher parent chain. '
        'Hierarchy metadata comes from the same pinned CPI snapshot. A reviewed knowledge-graph traversal '
        'or version was not recorded for this benchmark question.</p>'
        + '<div class="node-list">' + "".join(chains) + "</div>"
        + (disclosure("All native nodes and publisher parent links", tabular(
            ("Code", "Label", "Level", "Parent"), [(item["code"], item["label"], pretty(item["level"]), item["parent"])
                                                  for item in nodes.values()]))
           if len(nodes) > len(primary) else "")
        + (f'<h3>Economic conventions</h3><ul class="eval-notes">{notes}</ul>' if notes else "")
        + receipt("Recorded deterministic binding events", record["grounding"]["binding_trace"])
    )


def plan_panel(plan):
    steps = plan["parameters"].get("analytical_steps", [])
    scope = plan["scope"]
    parameters = [(pretty(key), pretty(value)) for key, value in plan["parameters"].items()
                  if key not in {"analytical_steps", "evidence_needs"} and value is not None]
    categories = [category["code"] for category in scope["categories"]]
    overview = facts((("Operation", pretty(plan["operation"]).title()),
                      ("Measure", MEASURES.get(plan["measure"], pretty(plan["measure"]))),
                      ("Native categories", pretty(categories[:8]) + (f' · {len(categories)} total' if len(categories) > 8 else "")),
                      ("Population and geography", pretty(scope["sectors"] + scope["geographies"]) or "Catalogue-wide"),
                      ("Periods", pretty(scope["periods"]) or "Catalogue-wide"),
                      ("External requests", len(plan["external_requests"]))))
    step_summary = "".join(
        f'<li>{text(step["intent"])} · {friendly(step["operation"])} · {text(pretty(step["scope"]["geographies"]))}</li>'
        for step in steps
    )
    obligations = list(dict.fromkeys(obligation for step in (plan, *steps) for obligation in step["obligations"]))
    return (
        "<p>The binder turns the interpreted terms into a typed contract. The benchmark runner confirmed "
        "this scope automatically and submitted it for execution.</p>" + overview
        + (tabular(("Parameter", "Binding"), parameters) if parameters else "")
        + (f'<h3>Analytical steps</h3><ol>{step_summary}</ol>' if steps else "")
        + '<h3>Required checks</h3><ul class="eval-notes">'
        + "".join(f"<li>{friendly(obligation)}</li>" for obligation in obligations) + "</ul>"
        + '<p><a href="#grounding">Review source bindings</a> · <a href="#sql">Follow the compiled query</a></p>'
        + receipt("Actual PlanV1 JSON", plan)
    )


def sql_inspector(groups):
    panels = []
    for item in groups:
        statement = f'<pre>{text(item["sql"])}</pre>' if item["sql"] else "<p>SQL text unavailable for this receipt.</p>"
        params = (receipt("Recorded bound parameter sets", item["parameters"]) if item["parameters"]
                  else "<p>Bound parameters unavailable.</p>")
        panels.append(disclosure(f'{item["template"]} · {item["count"]} recorded', statement + params))
    return "".join(panels)


def sql_panel(record):
    return (
        '<div class="binding-flow"><a href="#plan">Typed scope</a><span aria-hidden="true">→</span>'
        '<a href="#compiled-statements">Compiler templates</a><span aria-hidden="true">→</span>'
        '<a href="#execution">Read-only result</a></div>'
        '<p>The compiler selects a template for each operation. Native categories, geography, sector '
        'and dates become bound parameters. Templates control joins, grouping and hierarchy expansion '
        'and can emit separate result-audit statements. The model supplies no unrestricted SQL.</p>'
        '<p class="source-note" id="compiled-statements">Exact recorded SQL variants are grouped by template and text. '
        'Each group shows up to three recorded parameter sets.</p>' + sql_inspector(record["sql"])
    )


def decimal_label(value):
    number = str(value)
    if "." not in number or len(number.split(".", 1)[1]) <= 4:
        return number
    return f"{float(number):.4f}"


def row_value(row):
    return next((row[key] for key in ("value", "difference", "distinct_count") if key in row), None)


def chart(record, label, unit):
    rows = [row for row in record["rows"] if row_value(row) is not None]
    scale = max((abs(float(row_value(row))) for row in rows), default=1) or 1
    bars = []
    for row in rows:
        value = float(row_value(row))
        bars.append(
            f'<div class="chart-row"><span>{text(label(row))}</span><div class="chart-track" aria-hidden="true">'
            f'<i class="{"negative" if value < 0 else ""}" style="--value:{abs(value) / scale:.4f}"></i></div>'
            f'<strong>{text(decimal_label(row_value(row)))}</strong></div>'
        )
    return f'<figure class="eval-chart"><figcaption>{text(unit)}</figcaption>{"".join(bars)}</figure>'


def result_table(record):
    rows = record["rows"]
    number = int(record["id"][1:])
    if number == 6:
        return tabular(("Division / period key", "Urban (%)", "Rural (%)", "Urban − Rural (pp)"), [
            (pretty(row["slice"]) if not isinstance(row["slice"], dict) else " · ".join(
                str(value) for value in row["slice"].values()), row["left_value"], row["right_value"], row["difference"])
            for row in rows])
    if number == 9:
        return tabular(("Division", "Native code", "Distinct subclasses"), [
            (row["root_label"], row["root_code"], row["distinct_count"]) for row in rows])
    if number == 12:
        return tabular(("Quarter", "Division", "Calculated YoY (%)"), [
            (row["quarter"], row["code"], decimal_label(row["value"])) for row in rows if "quarter" in row])
    if number in {3, 11}:
        return tabular(("Period", "Geography", "Series", "YoY (%)"), [
            (row["period"], row["geography"], row.get("category") or
             ("Core inflation proxy" if number == 3 else "Fresh vegetable basket"),
             decimal_label(row["value"])) for row in rows])
    fields = [("period", "Period"), ("geography", "Geography"), ("category", "Series"),
              ("cutoff_value", "Cutoff"), ("release_status", "Release status")]
    if number == 4:
        fields.insert(0, ("rank", "Rank"))
    fields = [(key, label) for key, label in fields if any(key in row for row in rows)]
    value_label = "Index points" if number in {5, 7} else "YoY (%)"
    return tabular(tuple(label for _, label in fields) + (value_label,), [
        tuple(row.get(key) for key, _ in fields) + (row_value(row),) for row in rows])


def monthly_operands(record):
    rows = []
    seen = set()
    for item in record["receipts"]:
        if item["kind"] != "observation":
            continue
        row = item["locator"]
        key = (row.get("period"), row.get("geography"), row.get("code"))
        if key in seen:
            continue
        seen.add(key)
        index = row.get("index_centi")
        rows.append((*key, f"{index / 100:.2f}" if index is not None else None,
                     row.get("imputation") or "Unreported", item["id"]))
    return tabular(("Period", "Geography", "Native code", "Index points", "Imputation", "Receipt"), sorted(rows))


def execution_panel(number, record):
    rows = record["rows"]
    explanation = f'<p>{text(QUESTIONS[number - 1][3])}</p>'
    if number in {3, 11}:
        weighted = [(row["geography"], row["period"], row["prior_period"], row["resolved_leaf_count"],
                     decimal_label(row["weight_sum"]), decimal_label(row["basket_index"]),
                     decimal_label(row["prior_basket_index"])) for row in rows if "basket_index" in row]
        weights = [(item["locator"].get("geography"), item["locator"].get("code"),
                    item["locator"].get("weight_text"), item["locator"].get("worksheet"), item["id"])
                   for item in record["receipts"] if item["kind"] == "weight"]
        return (explanation + tabular(("Geography", "Current", "Prior", "Members", "Weight sum",
                                       "Current basket", "Prior basket"), weighted)
                + disclosure("Publisher workbook weight operands", tabular(
                    ("Geography", "Native code", "Recorded weight", "Worksheet", "Receipt"), weights))
                + disclosure("Matched-month publisher observations" + (" · sample" if number == 3 else ""),
                             monthly_operands(record))
                + '<p><a href="#answer">See the resulting inflation rates →</a></p>')
    if number == 9:
        return explanation + "".join(disclosure(
            f'{row["root_code"]} · {row["root_label"]} · {row["distinct_count"]} subclasses',
            '<p class="eval-code-list">' + text(pretty(row["descendant_codes"])) + '</p>',
        ) for row in rows)
    if number == 12:
        flags = next(row for row in rows if "null_interpretation" in row)
        return (explanation + tabular(("Window", "Y", "N", "Unreported", "Absent"), [
            (label, counts["Y"], counts["N"], counts["NULL"], counts["absent"])
            for label, counts in (("Current months", flags["current"]), ("Prior months", flags["prior"]))])
            + f'<p>{text(flags["null_interpretation"])}</p>'
            + disclosure("Monthly index operands and imputation flags", monthly_operands(record)))
    if number in {4, 7, 10}:
        label = (lambda row: row["geography"]) if number == 4 else (lambda row: row["period"])
        unit = "Index points (base 2024 = 100)" if number == 7 else "Published year-on-year inflation (%)"
        return explanation + chart(record, label, unit)
    return explanation + result_table(record)


def external_panel(record):
    if not record["research_events"]:
        return "<p>External research was unnecessary for this question. The recorded analytical obligations use publisher data and catalogue metadata.</p>"
    claims = record["claims"]
    supported = sum(item["supported"] for item in claims)
    requests = record["plan"]["external_requests"]
    sources = {source["id"]: source for source in record["sources"]}
    request_list = "".join(
        f'<li>{friendly(item["evidence_need"])} · {text(item["geography"])} · '
        f'{text(item["period_start"])} to {text(item["period_end"])}</li>' for item in requests
    )
    claim_panels = []
    for item in claims:
        source = sources.get(item["citation_id"], {})
        source_link = (f'<p><a href="{text(source["canonical_url"])}">{text(source["publisher"])}</a></p>'
                       if source else '<p>Candidate metadata unavailable.</p>')
        checks = [(pretty(key), "Passed" if value else "Failed") for key, value in item["checks"].items()]
        claim_panels.append(disclosure(
            f'{item["claim_id"]} · {"Supported" if item["supported"] else "Unsupported"}'
            + (f' · {source["publisher"]}' if source else ""),
            source_link + facts((("Published", source.get("published_at") or "Unavailable"),
                                 ("Scope", source.get("scope")),
                                 ("Period alignment", "Partial" if item["partial_period"] else "See checks"),
                                 ("Claim class", pretty(item["claim_class"]))))
            + tabular(("Alignment or verification check", "Outcome"), checks)
            + (f'<p>{text(pretty(item["unresolved"]))}</p>' if item["unresolved"] else ""),
        ))
    source_panels = "".join(
        f'<li><a href="{text(source["canonical_url"])}">{text(source["publisher"])}</a> · '
        f'{text(source.get("published_at") or "undated")} · {text(source.get("scope"))}</li>'
        for source in sources.values()
    )
    return (
        f'<div class="eval-callout"><strong>{supported}/{len(claims)} external claims supported</strong>'
        '<p>Verification checks the candidate’s date, geography, period alignment and claim type. '
        'The observed price movements do not identify their causes.</p></div>'
        f'<h3>Recorded research requests</h3><ul class="eval-notes">{request_list}</ul>'
        + receipt("Actual external request contracts", requests)
        + f'<h3>Claim decisions</h3>{"".join(claim_panels)}'
        + disclosure(f"Candidate source metadata · {len(sources)} sources",
                     f'<ul class="eval-notes">{source_panels}</ul>')
        + '<p class="source-note">Source bodies and excerpts are omitted from this public recording.</p>'
    )


def verify_panel(record):
    coverage = record["coverage"]
    counts = record["receipt_counts"]
    outcomes = record["verification"]
    source_summaries = " · ".join(f'{count} {pretty(kind)}' for kind, count in counts.items())
    obligations = list(dict.fromkeys(obligation for outcome in outcomes
                                    for obligation in outcome.get("satisfied_obligations", [])))
    samples = [(
        item["id"], item.get("verification"), item["locator"].get("code"),
        item["locator"].get("period"), item.get("sha256"),
    ) for item in record["receipts"][:12]]
    return (
        '<p>Independent verification uses separate SQL and source replay to check the reported scope, '
        'native identities, coverage and arithmetic applicable to the plan.</p>'
        + facts((("Independent verification", "Passed" if all(
            outcome.get("independently_verified") for outcome in outcomes) else "See recorded outcome"),
                 ("Execution coverage", f'{coverage["present"]}/{coverage["expected"]} present'),
                 ("Recorded receipt counts", source_summaries or "No per-row receipts recorded"),
                 ("Completion decision", record["status"].title())))
        + '<h3>Satisfied obligations</h3><ul class="eval-notes">'
        + "".join(f'<li>{friendly(item)}</li>' for item in obligations) + "</ul>"
        + (disclosure("Sample source receipt index", tabular(
            ("Receipt", "Verification", "Code", "Period", "Source SHA-256"), samples)) if samples else "")
        + receipt(f'Sanitized receipt metadata · {len(record["receipts"])} preserved entries', record["receipts"])
        + receipt("Recorded coverage and verification outcomes", {"coverage": coverage, "outcomes": outcomes})
        + disclosure("Independent verification SQL", sql_inspector(record["verification_sql"]))
    )


def answer_panel(number, record):
    warnings = record["warnings"]
    unresolved = record["unresolved"]
    headline = ""
    if number in {1, 3}:
        value = decimal_label(record["rows"][0]["value"])
        headline = f'<p class="eval-result-number">{text(value)}<small>% YoY</small></p>'
    first_gap = ("Analytical verification passed. External obligations remain open." if number in {10, 11}
                 else "Analytical verification passed. Review the vintage or imputation qualification.")
    qualification = f'<p class="eval-mode">{text(first_gap)}</p>' if record["status"] == "partial" else ""
    notes = "".join(f'<li>{text(item)}</li>' for item in dict.fromkeys(warnings + unresolved))
    return (
        badge(record["status"]) + headline
        + f'<p class="recorded-answer">{text(record["answer"])}</p>'
        + qualification + result_table(record)
        + f'<p class="source-note">Deterministic answer rendering · <a href="{PUBLISHER}">MoSPI CPI</a> · '
          '<a href="#verification">Source and verification receipts</a>. '
          'Display rounds long calculated decimals to four places. Raw recorded rows preserve precision.</p>'
        + (disclosure("Reported warnings and unresolved obligations", f'<ul class="eval-notes">{notes}</ul>')
           if notes else "")
        + receipt("Exact recorded result rows", record["rows"])
    )


def source_link(filename, name):
    return f'<a href="{PIN}/src/axiom/{filename}">{text(name)}</a>'


def implementation_panel(record):
    links = (
        ("semantic_planner.py", "SemanticPlanner and proposal schema"),
        ("analytical_contracts.py", "PlanV1 and scope schema"),
        ("cpi_query_compiler.py", "compile_plan and SQL template contracts"),
        ("cpi_analytics.py", "CpiAnalyticalEngine and audit records"),
        ("quantitative_verifier.py", "QuantitativePlanVerifier"),
        ("research_coordinator.py", "Analytical job stages and completion"),
    )
    if record["research_events"]:
        links += (("research_claims.py", "ClaimVerifier and evidence rules"),)
    return (
        '<p>Source links point to the frozen public application baseline. The model call used the strict schema mode. '
        'Stage elapsed times are preserved as recorded and can restart at confirmation.</p>'
        '<ul class="eval-notes">' + "".join(f'<li>{source_link(file, label)}</li>' for file, label in links)
        + '</ul><p><a href="/documentation">Read the agent and tool implementation guide →</a></p>'
        + tabular(("Recorded stage", "Elapsed (ms)"),
                  [(item["stage"], item["elapsed_ms"]) for item in record["events"]])
    )


def walkthrough(number):
    record = recording(number)
    title, category, summary, _ = QUESTIONS[number - 1]
    timeline = "".join(f'<a href="#{key}"><span>{index:02d}</span>{label}</a>'
                       for index, (key, label) in enumerate(STAGES, 1))
    question = (f'<blockquote>{text(record["question"])}</blockquote><p>{text(summary)}</p>'
                '<p class="source-note">Official consumer price statistics · recorded benchmark prompt</p>')
    panels = (question, model_panel(record), grounding_panel(record), plan_panel(record["plan"]),
              sql_panel(record), execution_panel(number, record), external_panel(record),
              verify_panel(record), answer_panel(number, record), implementation_panel(record))
    sections = []
    for index, ((key, label), panel) in enumerate(zip(STAGES, panels), 1):
        next_stage = (f'<a class="eval-stage-next" href="#{STAGES[index][0]}">Next · {STAGES[index][1]} →</a>'
                      if index < len(STAGES) else '<a class="eval-stage-next" href="#question">Back to the question ↑</a>')
        content = (disclosure("Open source links and recorded event log", panel)
                   if key == "implementation" else panel)
        sections.append(f'<section class="eval-stage" id="{key}" tabindex="-1"><header>'
                        f'<span>{index:02d}</span><h2>{label}</h2></header>{content}{next_stage}</section>')
    prev = f'<a href="/benchmark/q{number - 1}">← Q{number - 1}</a>' if number > 1 else ""
    following = f'<a href="/benchmark/q{number + 1}">Q{number + 1} →</a>' if number < len(QUESTIONS) else ""
    pagination = f'<nav class="eval-pagination" aria-label="Question navigation">{prev}<a href="/benchmark">All questions</a>{following}</nav>'
    body = (
        f'<article class="eval-walkthrough" data-question="{record["id"]}">'
        f'<nav class="eval-crumb" aria-label="Breadcrumb"><a href="/">Overview</a> / '
        f'<a href="/benchmark">Benchmark Explorer</a> / <span aria-current="page">{record["id"]}</span></nav>'
        f'<div class="eval-record-strip"><span>Recorded execution · {text(category)} · ab67a3f</span>'
        f'{badge(record["status"])}<a href="#answer">See final answer ↓</a></div>'
        f'{pagination}<div class="eval-walk-grid"><aside class="eval-timeline"><p class="kicker">Execution timeline</p>'
        f'<nav aria-label="Execution timeline">{timeline}</nav></aside>'
        f'<div class="eval-stage-list">{"".join(sections)}{pagination}</div></div></article>'
    )
    return page_frame(f"/benchmark/q{number}", title, body, kicker=f"Benchmark question {number} of 12")


def report_link(filename, label):
    return f'<a href="{PIN}/docs/final/{filename}">{text(label)}</a>'


def intelligence(cpi_only):
    graph_link = ('<a href="/graph">Open the live graph inspector →</a>' if not cpi_only else
                  '<p class="source-note">The live reviewed graph inspector requires authorized full mode.</p>')
    body = layers(expanded=True) + f"""
    <section><div class="eval-section-head"><h2>How Layer B binds a question</h2></div>
    <dl class="eval-principles">
      <div><dt>Semantic catalogue</dt><dd>Matches economic terms to native identities and scope.
      “Headline” and “villages nationwide” bind to GENERAL, All India and Rural.
      <a href="/benchmark/q1#grounding">Inspect Q1 →</a></dd></div>
      <div><dt>Native publisher hierarchy</dt><dd>MoSPI parent codes connect division, group, class, subclass and item.
      The hierarchy supplies descendants for filters and counts.
      <a href="/benchmark/q9#execution">Inspect Q9 →</a></dd></div>
      <div><dt>Curated economic conventions</dt><dd>Versioned rules govern terms such as published year-on-year
      inflation, the scope of “core” and missing imputation flags.
      <a href="/benchmark/q3#grounding">Inspect Q3 →</a></dd></div>
      <div><dt>Typed analytical plan</dt><dd>PlanV1 records exact scope, measure, operation, parameters and
      verification obligations. The compiler controls the SQL templates.
      <a href="/benchmark/q11#plan">Inspect Q11 →</a></dd></div>
      <div><dt>Reviewed knowledge relationships</dt><dd>Versioned cross-source relationships support bounded
      source navigation. Transport uses a reviewed edge from MoSPI Petrol to PPAC retail Petrol.
      <a href="/investigations#transport">See the recorded traversal →</a></dd></div>
    </dl>{graph_link}</section>"""
    return page_frame("/intelligence", "Semantic Intelligence", body, kicker="Platform architecture",
                      lead="Layer B connects a model’s proposal to the publisher identities, economic conventions and typed contracts that constrain execution.")


def investigations(cpi_only):
    transport_live = ("" if cpi_only else
                      '<a class="button" href="/live">Run live Transport</a><a class="button secondary" href="/demo?stage=findings">Open recorded workbench</a>')
    kerala_live = "" if cpi_only else '<a class="button" href="/ask">Open full-mode Live Workspace</a>'
    return page_frame("/investigations", "Investigations", f"""
    <p class="eval-mode">Published summaries of recorded results · live Transport and Kerala require authorized full mode.</p>
    <div class="eval-investigations">
    <section class="eval-stage" id="transport"><header><span>A</span><h2>Transport CPI and petrol prices</h2></header>
    <p>Did wholesale petrol explain the rise in September–October 2026 national Transport CPI inflation?</p>
    <div class="eval-callout"><strong>+0.8374 percentage points</strong>
    <p>Index-implied annual inflation rose from 5.0069% to 5.8443%. The accounting split was +0.1880 points
    from the current-index term and +0.6494 points from the prior-year base term.</p></div>
    {tabular(("Diagnostic", "Recorded outcome"), (
        ("Association", "National WPI Petrol and CPI Petrol monthly changes: r = +0.04544 across 21 pairs"),
        ("Sensitivity", "Exclude June 2026: r = −0.03246 across 20 pairs"),
        ("Completion", "10/10 controller obligations resolved"),
    ))}
    <h3>Model-selected path</h3><ol class="eval-notes">
    <li>Selected national association for wholesale petrol and Transport YoY.</li>
    <li>Used reviewed edge <code>Pb996adc6c1ef</code> from MoSPI CPI Petrol to PPAC retail Petrol for publisher navigation.</li>
    <li>Selected Transport inflation accounting as follow-up.</li>
    <li>Emphasized the arithmetic result and retained the price-input lineage gap.</li>
    <li>Withheld use of the November Chennai quote as an October national CPI input and withheld causal attribution.</li></ol>
    <p class="source-note">Frozen <code>04b1298</code> acceptance · local Ministral · 5 model calls · 49.74 seconds.</p>
    {disclosure("Reviewed graph version and evidence boundary", '''<p><code>graph:b2ceaa2aa958445392ef0d4cf2f10aed9d88c54d709a4bc48caa35f80213fa3a</code></p>
    <p>The human-reviewed <code>documented_price_source</code> edge connects publisher concepts. MoSPI’s first-release FAQ documents PPAC as a fuel source.
    The PPAC quote’s city and date leave exact national CPI input lineage unverified.</p>''')}
    <div class="actions">{transport_live}{report_link("TRANSPORT-REPORT.md", "Transport evidence report →")}</div>
    </section>
    <section class="eval-stage" id="kerala"><header><span>B</span><h2>Kerala carrot price alignment</h2></header>
    <p>How closely did monthly changes in Kerala CPI Carrot and Kerala DES #86 Carrot move together?</p>
    <div class="eval-callout"><strong>r = 0.9728</strong><p>Pearson correlation across 21 aligned changes,
    February 2025–October 2026. Omitting June 2025 gives r = 0.9696 across 20 pairs.</p></div>
    {tabular(("Publisher", "Native measure", "Scope"), (
        ("MoSPI", "Carrot CPI index points", "Kerala · Combined · Current"),
        ("Kerala DES #86", "Carrot price in INR/kg", "Kerala statewide essential price"),
    ))}
    <ol class="eval-notes"><li>Bind both native monthly Carrot series and pin their captures.</li>
    <li>Replay 22 observations per publisher against the captured source bytes.</li>
    <li>Compute 100 × (current ÷ previous − 1) within each series and align the calendar months.</li>
    <li>Independently replay Pearson correlation and rerun with the most influential month removed.</li></ol>
    <p>This association measures retrospective co-movement. Exact CPI microdata lineage and causal mechanisms
    remain unverified. This recorded structured investigation used zero model calls.</p>
    <p class="source-note">Publisher observations from Kerala DES #86 remain in the authorized bundle.</p>
    <div class="actions">{kerala_live}{report_link("KERALA-REPORT.md", "Kerala provenance and results →")}</div>
    </section></div>""", kicker="Recorded research cases",
    lead="Compare a model-guided investigation of a national price movement with a model-free cross-publisher association.")


def documentation():
    rows = (
        ("Agents and tools", "Component-level control flow, model configuration, schemas and runtime limits.",
         report_link("AGENTS.md", "Agent implementation guide")),
        ("Benchmark methodology", "Historical and fresh metrics, audit conventions, held-out results and known limitations.",
         report_link("BENCHMARK-REPORT.md", "Benchmark and acceptance report")),
        ("Transport and Kerala", "Investigation decisions, source alignment, arithmetic and sensitivity.",
         '<a href="/investigations">Investigations</a>'),
        ("Source and setup", "Public source code, release history, setup instructions and data access boundaries.",
         f'<a href="{GITHUB}">Axiom on GitHub</a>'),
        ("Evaluator delivery", "Walkthrough order, hosted access, scope boundaries and demo runbook.",
         f'<a href="{GITHUB}/blob/main/docs/release/EVALUATOR-INDEX.md">Evaluator delivery index</a>'),
    )
    entries = "".join(f'<div><dt>{label}</dt><dd>{description} {link} →</dd></div>'
                      for label, description, link in rows)
    return page_frame("/documentation", "Documentation",
                      f'<dl class="eval-principles">{entries}</dl>', kicker="Technical reference",
                      lead="Jump from the evaluator interface into the implementation, evidence methodology and release materials.")
