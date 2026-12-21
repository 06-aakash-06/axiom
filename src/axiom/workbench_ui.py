"""Three-panel investigation views over recorded and freshly executed evidence."""

from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
from urllib.parse import urlencode, urlparse

from scripts import complete_agentic_slice as runner
from scripts import final_agentic_fuel as fuel
from src.axiom.investigation_control import interpret_sensitivity
from src.axiom.investigation_workbench import DATA_ROOT, full_series
from src.axiom.semantic_ontology import Kind, Relation
from src.axiom.workstation_ui import disclosure, facts, friendly, receipt, shell, table, text


STAGES = {
    "objective": "Research objective",
    "sources": "Official sources",
    "storage": "Ingestion & storage",
    "ontology": "Semantic construction",
    "graph": "Knowledge graph",
    "trace": "Models & agents",
    "tools": "Tools & analysis",
    "controller": "Verification & control",
    "findings": "Findings & limits",
}
ROLE = {
    "planner": "Planner",
    "graph-knowledge": "Knowledge selector",
    "follow-up": "Follow-up selector",
    "verified-explanation": "Explainer",
    "negative-control": "Separate negative control",
}
TRACE = {
    "plan": "Plan the investigation",
    "national_association": "Compute and replay national association",
    "select_knowledge": "Select a publisher basis",
    "city_context": "Verify the Chennai quote",
    "propose_follow_up": "Choose the next action",
    "select_follow_up_tool": "Dispatch the selected action",
    "transport_accounting": "Decompose and verify Transport inflation",
    "completion_check": "Check the remaining obligations",
    "prioritize_explanation": "Prioritize the explanation",
    "render_verified_explanation": "Render verified findings",
}
MODEL_ACTIONS = {
    "plan": "planner", "select_knowledge": "graph-knowledge", "propose_follow_up": "follow-up",
    "prioritize_explanation": "verified-explanation",
}
TOOL_MODULES = {
    "national_association": "discovery_statistics.run_investigation / discovery_verification.replay_analysis",
    "transport_accounting": "investigation_agent.run_verified_decomposition",
    "city_context": "graph_reader.execute_reader_source_inspection / FrozenDatasets.verify",
}
STYLE = Path(__file__).with_name("workbench.css").read_text(encoding="utf-8")


def number(value, places=4, signed=False):
    return format(float(Fraction(value)), f"{'+' if signed else ''}.{places}f")


def card(title, content, note=""):
    return (f'<section class="wb-card"><h3>{text(title)}</h3>'
            f'{f"<p class=wb-note>{text(note)}</p>" if note else ""}{content}</section>')


def metrics(items):
    return '<div class="wb-metrics">' + "".join(
        f'<div><strong>{text(value)}</strong><span>{text(label)}</span></div>'
        for label, value in items) + '</div>'


def public_link(url):
    if url and urlparse(url).scheme == "https":
        return f'<p><a href="{text(url)}" target="_blank" rel="noopener noreferrer">Open publisher source ↗</a></p>'
    return ""


def module(name):
    return f'<p class="wb-code"><code>{text(name)}</code></p>'


class View:
    def __init__(self, book, mode, stage, job=None):
        self.book = book
        self.mode = mode
        self.stage = stage
        self.job = job
        self.report = (book.historical if mode == "demo" else
                       book.report(job["id"]) if job and job.get("has_report") else {})
        self.result = self.report.get("principal", {})
        self.receipts = self.result.get("receipts", {})
        self.templates = {}
        self.initial = None
        self.record = book.graph
        self.store = book.reviewed_store if mode == "demo" else (
            book.jobs / job["id"] / "execution" / "reviewed-copy.sqlite" if job else None)

    def link(self, stage, label=None, fragment=""):
        params = {"stage": stage}
        if self.job:
            params["run"] = self.job["id"]
        url = f"/{self.mode}?{urlencode(params)}{fragment}"
        current = ' aria-current="step"' if stage == self.stage and not fragment else ''
        return f'<a href="{text(url)}"{current}>{text(label or STAGES[stage])}</a>'

    def inspect(self, title, payload, *, label=None, summary="", detail="", cls="", attrs=""):
        key = f"ev-{len(self.templates) + 1}"
        self.templates[key] = (
            f'<h3>{text(title)}</h3>{f"<p>{text(summary)}</p>" if summary else ""}'
            f'{detail}{receipt("Evidence record", payload)}')
        if self.initial is None:
            self.initial = key
        return (f'<button type="button" class="wb-pick {cls}" data-evidence="{key}" {attrs}>'
                f'{text(label or title)}</button>')

    def op(self, kind, label):
        return f'<button type="button" data-operation="{kind}" class="wb-action">{text(label)}</button>'

    def status(self, mode):
        if self.job:
            return " · " + self.job["status"].replace("_", " ")
        return "" if mode == "demo" else " · Ready to configure"

    def render(self):
        stage_index = list(STAGES).index(self.stage)
        stage_states = {}
        if self.mode == "live":
            if self.job:
                stage_states["trace"] = self.job["status"]
            if self.result.get("completion_gate"):
                stage_states["controller"] = self.result["completion_gate"]["disposition"]
            if self.result.get("explanation"):
                stage_states["findings"] = "available"
        elif self.job:
            stage_states["controller"] = self.job["status"]
        nav = "".join(
            f'<li>{self.link(stage, label + (" · " + stage_states[stage] if stage_states.get(stage) else ""))}</li>'
            for stage, label in STAGES.items()
        )
        renderer = getattr(self, self.stage)
        content = renderer()
        report_only = {"trace", "tools", "controller", "findings"}
        if self.mode == "live" and self.stage in report_only and not self.report:
            content = self.live_panel() if self.stage != "trace" else content
        back = self.link(list(STAGES)[stage_index - 1], "← Previous") if stage_index else ""
        forward = self.link(list(STAGES)[stage_index + 1], "Next →") if stage_index < len(STAGES) - 1 else ""
        default = self.templates.get(self.initial, '<p>Select a source, graph relationship or execution event to see its evidence.</p>')
        templates = "".join(f'<template id="{key}">{value}</template>' for key, value in self.templates.items())
        badge = "Historical run" if self.mode == "demo" else "Fresh execution" + self.status(self.mode)
        source = ("Pinned historical evidence" if self.mode == "demo" else
                  "Current run evidence" if self.report else "Execution status")
        return (
            f'<style>{STYLE}</style><script src="/workbench.js" defer></script>'
            '<div class="wb-frame">'
            f'<aside class="wb-sidebar"><div class="wb-mode">{text(badge)}</div>'
            f'<nav aria-label="Investigation pipeline"><ol>{nav}</ol></nav></aside>'
            '<div class="wb-main"><div class="wb-stage-header">'
            f'<h2>{text(STAGES[self.stage])}</h2>'
            f'{self.link("objective", "Case overview") if self.stage != "objective" else ""}</div>'
            f'<div class="wb-content">{content}</div>'
            f'<div class="wb-stage-footer">{back}<span></span>{forward}</div></div>'
            '<aside class="wb-inspector" aria-label="Evidence inspector"><div class="wb-aside-head">'
            f'<h2>Evidence inspector</h2><span>{text(source)}</span></div>'
            f'<div id="wb-evidence" tabindex="-1" aria-live="polite">{default}</div></aside>{templates}</div>'
        )

    def objective(self):
        accounting = self.receipts.get("transport_accounting")
        rates = ""
        if accounting:
            values = accounting["findings"]["mathematical"][0]
            rates = metrics([
                ("September 2026", number(values["baseline_derived_rate"]) + "%"),
                ("October 2026", number(values["reference_derived_rate"]) + "%"),
                ("Annual rate change", number(values["derived_rate_change"], signed=True) + " pp"),
            ]) + '<p class="wb-note">Annual inflation derived from four verified Transport index observations.</p>'
            rates += self.inspect("Verified Transport accounting", {"finding": values, "scope": accounting["request"],
                                                                    "run_id": accounting["run_id"]},
                                  detail=module(TOOL_MODULES["transport_accounting"]))
        story = (
            f'<p class="wb-question">{text(fuel.QUESTION)}</p>{rates}'
            '<div class="wb-scope"><span>All India · Combined</span><span>September–October 2026</span>'
            '<span>Transport division and Petrol item series</span><span>Chennai daily context</span></div>'
        )
        if self.mode == "live":
            return story + self.live_panel()
        return story + card(
            "Recorded investigation",
            '<p>Follow official observations through ontology, reviewed graph navigation, four local model '
            'decisions, deterministic tools and the completion gate. The separate negative control is retained '
            'with its own refusal.</p>'
            '<div class="wb-actions">' + self.link("sources", "Begin with official sources →") +
            '<a href="/live">Open Live Demo</a></div>',
            "Opening Demo reads historical receipts and makes zero model calls.",
        )

    def sources(self):
        cards = (self.report.get("public_cards") or self.book.historical["public_cards"])
        registry = [
            ("MoSPI CPI", "cpi", "National consumer prices and the Transport division."),
            ("Office of the Economic Adviser · WPI", "wpi", "National wholesale Petrol index."),
            ("Petroleum Planning & Analysis Cell", "ppac", "Daily metro retail prices for Petrol."),
            ("MoSPI CPI fuel methodology", "mospi_faq32", "Publisher sourcing for retail fuel under CPI base 2024."),
            ("MoSPI CPI weighting methodology", "weighting_method", "Aggregation rules for higher-level CPI."),
            ("RBI oil and inflation research", "mechanism_research", "A documented general mechanism under policy constraints."),
        ]
        association = self.receipts.get("national_association", {})
        accounting = self.receipts.get("transport_accounting", {})
        by_key = {
            "cpi": {"cpi_scope": cards["national_cpi"], "observations": accounting.get("sources", [])},
            "wpi": {"wpi_scope": cards["national_wpi"],
                    "binding": association.get("bindings", {}).get("left"),
                    "observations": association.get("selected_operands", {}).get("left", [])},
            "ppac": cards["ppac_metro_table"],
        }
        source_tiles = []
        for name, key, description in registry:
            raw = by_key.get(key) or cards[key]
            detail = public_link(raw.get("url"))
            if key == "cpi" and accounting:
                detail += public_link(accounting["sources"][0]["source"]["url"])
            if key == "wpi" and association:
                detail += public_link(association["selected_operands"]["left"][0]["source_url"])
            source_tiles.append(f'<div>{self.inspect(name, raw, summary=description, detail=detail)}'
                                f'<p>{text(description)}</p></div>')
        operands = self.operand_table(accounting)
        return card("Publisher catalogue", f'<div class="wb-tiles">{"".join(source_tiles)}</div>') + (
            card("Transport index operands", operands, "Monthly observations · All India Combined · CPI base 2024")
            if operands else "")

    def operand_table(self, accounting):
        rows = []
        for item in sorted(accounting.get("sources", ()), key=lambda row: row["period"]):
            source = item["source"]
            button = self.inspect(f"Transport index · {item['period']}", item,
                                  label=item["period"], detail=facts([
                                      ("Value", number(item["value"], 2)), ("Native code", item["series"]["code"]),
                                      ("Edition", item["edition"]), ("Status", item["publication_status"]),
                                      ("Vintage", item["vintage"]), ("Locator", " · ".join(item["locators"])),
                                      ("Capture SHA-256", source["digest"]),
                                  ]) + public_link(source["url"]))
            rows.append((button, text(item["publication_status"]), number(item["value"], 2)))
        return table(("Reference month", "Publication status", "Index"), rows, numeric=(2,)) if rows else ""

    def storage(self):
        protocol = fuel.read_json(runner.STUDY / "protocol.json")
        manifest = runner.REPO / "artifacts/phase9b/wpi-bulk-manifest.json"
        wpi_manifest = fuel.read_json(manifest)
        quality = DATA_ROOT / "data/processed/quality.json"
        report = fuel.read_json(quality) if quality.is_file() else {}
        manifest_digest = fuel.file_hash(manifest)
        association = self.book.historical["principal"]["receipts"]["national_association"]
        wpi_paths = {Path(row["source_path"]).name for row in association["selected_operands"]["left"]}
        selected = [item for item in wpi_manifest["captures"] if Path(item["path"]).name in wpi_paths]
        steps = [
            ("Capture bytes", "Official API pages and PDFs are archived with the requested URL and SHA-256.",
             {"pins": protocol["captures"], "wpi_manifest_sha256": manifest_digest,
              "manifest_entries": len(wpi_manifest["captures"]), "selected_wpi_capture_entries": selected},
             "src/sources.py · scripts/phase9b/acquire.py"),
            ("Parse & normalize", "Native codes, row ordinals and integer centi-units survive normalization.",
             {"database": "data/processed/cpi.sqlite", "observation_tables": ["category", "source_page", "observation"],
              "stored_as": "integer centi-units for CPI"}, "scripts/prepare.py · src/axiom/economic_store.py"),
            ("Check editions & quality", "Edition, reference month and publication status are carried as separate fields.",
             {key: report[key] for key in ("table_rows", "duplicate_keys", "missing_parents", "release_status")
              if key in report} or {"quality_artifact": "Unavailable in the configured runtime"},
             "src/releases.py · scripts/prepare.py"),
            ("Bind & verify at query time", "The catalogue binds a native selector. Verification reopens the source and replays the result.",
             {"capture_pins": protocol["captures"], "catalogue": "data/processed/economic.sqlite"},
             "economic_catalogue.EconomicCatalogue · verifier.verify_record"),
        ]
        body = "".join(
            f'<li>{self.inspect(title, raw, detail=module(code))}<p>{text(summary)}</p></li>'
            for title, summary, raw, code in steps
        )
        return card("From published bytes to queryable observations", f'<ol class="wb-process">{body}</ol>',
                    "Capture and preparation are historical. Retrieval and verification run against isolated local data.")

    def ontology(self):
        record = self.record
        scope = dict(json.loads(record["claim"]["scope"]))
        cpi = json.loads(scope["subject_binding"])
        ppac = json.loads(scope["object_binding"])
        wpi = fuel.read_json(runner.STUDY / "protocol.json")["association"]["left"]
        historical = self.book.historical
        history = historical["mechanism"]["native_hierarchy_evidence"]["category_path"]
        native_graph = self.historical_neighbourhood()
        projection = native_graph.get("projection")
        hierarchy = []
        for code, label in history:
            native = {"native_code": code, "label": label, "dataset": "cpi"}
            node = next((node for node in native_graph.get("nodes", {}).values()
                         if node["attributes"].get("native_code") == code), None)
            hierarchy.append(f'<li>{self.inspect(label, node or native, label=f"{code} · {label}")}</li>')
        cpi_button = self.inspect("CPI Petrol exact binding", cpi, detail=facts([
            ("Publisher", "MoSPI"), ("Scope", "All India Combined, monthly consumer index")]))
        wpi_button = self.inspect("WPI Petrol comparator", wpi | historical["principal"]["receipts"][
            "national_association"]["bindings"]["left"], detail=facts([
                ("Publisher", "Office of the Economic Adviser"), ("Scope", "All India, monthly wholesale index")]))
        ppac_button = self.inspect("PPAC Petrol exact binding", ppac, detail=facts([
            ("Publisher", "PPAC"), ("Scope", "Chennai, daily INR/litre retail quote")]))
        types = {"entity_types": [item.value for item in Kind],
                 "relationship_types": [item.value for item in Relation], "projection": projection}
        return (
            card("Native metadata → projection → exact series",
                 f'<p>Publisher hierarchy supplies typed terms and parent links. A capture-pinned selector binds each term '
                 f'to an exact series, with geography, unit, frequency and edition.</p>'
                 f'{self.inspect("Ontology vocabulary and projection", types, detail=module("semantic_projection.project · semantic_ontology.Ontology"))}'
                 f'<ol class="wb-hierarchy">{"".join(hierarchy)}</ol>') +
            card("Three Petrol measurements", table(("Measurement", "Statistical scope"), (
                (cpi_button, "National Combined · monthly · consumer index"),
                (wpi_button, "National · monthly · wholesale index"),
                (ppac_button, "Chennai · daily · retail price in INR/litre"),
            ))) +
            card("Model enrichment and publication",
                 '<p>Models can propose a typed claim with explicit evidence and scope. Semantic validation checks '
                 'those references and applicability. The corrected fuel claim acquired publisher-navigation '
                 'authority through a separate historical human approval.</p>' + self.link("graph", "Inspect the reviewed claim →"))
        )

    def historical_neighbourhood(self):
        try:
            return self.book.native_graph
        except runner.ERRORS as error:
            return {"available": False, "reason": str(error)}

    def graph(self):
        record = self.record
        approved = {"path": record["path"], "claim": record["claim"], "review": record["decision"],
                    "predecessor": record["predecessor"], "amendment_attribution": record["amendment_attribution"],
                    "historical_graph_before": record["before"], "historical_graph_after": record["after"]}
        edge = self.inspect("Reviewed publisher route", approved, label="documented_price_source →",
                            cls="wb-reviewed", detail=facts([
                                ("Authority", "Historical human approval · publisher navigation"),
                                ("Graph version", record["after"]["id"]), ("Path", record["path"]["path_id"]),
                                ("Edge", record["path"]["edge_ids"][0]), ("Claim", record["claim"]["id"]),
                                ("Predecessor", record["claim"]["predecessor"]),
                                ("Review digest", record["decision"]["review_digest"]),
                                ("Supporting references", len(record["evidence"])),
                            ]) + module("semantic_governance.review_claim · graph_reader.validate_reader_response"))
        native = self.historical_neighbourhood()
        if native["available"]:
            nodes, edges = native["nodes"], native["edges"]
            hierarchy = []
            levels = native["hierarchy"]
            for lower, upper in zip(levels, levels[1:]):
                actual = next(item for item in edges.values() if item["subject"] == lower and item["object"] == upper)
                node = nodes[upper]
                hierarchy.append(self.inspect("Publisher hierarchy edge", actual, label="↑ classified_under",
                                              cls="wb-edge"))
                hierarchy.append(self.inspect(node["label"], node, label=f'{node["label"]} · {node["attributes"]["native_code"]}',
                                              cls="wb-node"))
            ends = [self.inspect(title, nodes[term["id"]], cls="wb-node wb-pivot") for title, term in
                    zip(("CPI Petrol item", "PPAC Petrol term"), record["terms"])]
            bindings = []
            for title, term in zip(("National monthly CPI index", "Chennai daily retail price"), record["terms"]):
                actual = edges[native["bindings"][term["id"]]]
                target = nodes[actual["object"]]
                relation = self.inspect("Exact native binding edge", actual, label="↓ has_native_series", cls="wb-edge")
                bindings.append(f'<div>{relation}{self.inspect(title, target, cls="wb-node")}</div>')
            viz = (
                f'<div class="wb-graph" aria-label="Historical Petrol graph neighbourhood">'
                f'<div class="wb-publisher-route">{ends[0]}{edge}{ends[1]}</div>'
                f'<div class="wb-graph-bindings">{"".join(bindings)}</div>'
                f'<div class="wb-graph-tree"><span>CPI publisher hierarchy from the item</span>{"".join(hierarchy)}</div></div>'
            )
        else:
            ends = [self.inspect(title, term, cls="wb-node wb-pivot") for title, term in
                    zip(("CPI Petrol item", "PPAC Petrol term"), record["terms"])]
            viz = (f'<p role="status">{text(native["reason"])}</p><div class="wb-publisher-route">'
                   f'{ends[0]}{edge}{ends[1]}</div>')
        evidence = "".join('<li>' + self.inspect(
            f"Evidence {index}", item, label=f"{index:02} · {item['dataset']} · {item['authority']}",
            detail=facts([("Locator", item["locator"]), ("Capture", item["capture_id"]), ("Digest", item["digest"])]),
        ) + '</li>' for index, item in enumerate(record["evidence"], 1))
        approval = self.inspect("Historical human approval", record["decision"],
                                detail=facts([("Recorded decision", record["decision"]["decision"]),
                                              ("Decision sequence", record["decision"]["sequence"])]))
        predecessor = self.inspect("Predecessor claim", record["predecessor"])
        return (
            card("Petrol publisher navigation", viz, "Select any node or directed relationship to inspect its record.") +
            card("Governance & source evidence",
                 f'<div class="wb-actions">{approval}{predecessor}</div><ul class="wb-evidence-list">{evidence}</ul>',
                 "The approved scope identifies whom to consult for retail sourcing. Exact CPI input lineage remains unverified.")
        )

    def trace(self):
        if not self.report:
            return self.live_panel()
        attempts = {item["slot"]: item for item in self.report.get("inference", {}).get("attempts", ())}
        rows = []
        for event in self.report["trace"]:
            action, owner = event["action"], event["owner"]
            slot = MODEL_ACTIONS.get(action)
            provider = attempts.get(slot, {}).get("provider_receipt") or {}
            raw = attempts.get(slot) or {
                "event": event, "receipt_summary": self.result.get("summaries", {}).get(action),
                "controller": self.result.get("completion_gate") if owner == "controller" else None,
            }
            title = ROLE[slot] if slot else TRACE.get(action, action.replace("_", " ").capitalize())
            detail = module(TOOL_MODULES[action]) if action in TOOL_MODULES else ""
            if action in TOOL_MODULES:
                section = {"national_association": "#association", "city_context": "#city",
                           "transport_accounting": "#accounting"}[action]
                detail += self.link("tools", "Open verified tool receipt →", section)
            if slot:
                detail += self.model_details(raw, provider)
            button = self.inspect(title, raw, detail=detail)
            decision = event.get("decision")
            summary = (" · ".join(str(value).replace("_", " ") for value in decision.values())
                       if decision else event.get("status") or event.get("tool") or (
                           "Finish permitted" if event.get("finish_allowed") else ""))
            rows.append(f'<li><span class="wb-owner">{text(owner)}</span><div>{button}'
                        f'{f"<p>{friendly(summary)}</p>" if summary else ""}</div></li>')
        negative = attempts.get("negative-control")
        if negative:
            title = self.inspect(ROLE["negative-control"], negative,
                                 detail=self.model_details(negative, negative.get("provider_receipt") or {}))
            rows.append(f'<li><span class="wb-owner">model</span><div>{title}<p>Separate scope and causality control</p></div></li>')
        publisher = self.inspect("Historical human review", self.record["decision"])
        summary = facts([("Local model", self.report.get("model_identity")),
                         ("Submissions", self.report.get("inference", {}).get("local_submissions_reserved"))])
        return (
            card("One model, bounded roles", summary + '<ol class="wb-trace">' + "".join(rows) + '</ol>',
                 "The same local model selected structured actions. Deterministic tools verified results and the controller applied the completion policy.") +
            card("Authority from outside the run", publisher,
                 "The PPAC relationship was approved in a separate historical human decision.")
            + (self.job_panel() if self.mode == "live" else "")
        )

    def model_details(self, raw, provider):
        return (facts([
            ("Model", provider.get("model_identity")), ("Request SHA-256", raw.get("request_sha256")),
            ("Input tokens", provider.get("input_tokens")), ("Output tokens", provider.get("output_tokens")),
            ("Provider elapsed (s)", provider.get("elapsed_s")), ("Role elapsed (s)", raw.get("role_elapsed_seconds")),
            ("Provider status", provider.get("status")),
        ]) + (receipt("Retained prompt and schema", {"prompt": raw["prompt"], "schema": raw["schema"]})
              if "prompt" in raw else "<p>The prompt was unavailable for this invocation.</p>") +
                receipt("Structured decision and original response", {"decision": raw.get("decision"),
                                                                   "response": provider.get("response")}))

    def tools(self):
        navigation = '<nav aria-label="Tool sections" class="wb-tool-nav"><a href="#association">Association</a>' \
                     '<a href="#city">Publisher & quote</a><a href="#accounting">Transport accounting</a></nav>'
        return navigation + self.association() + self.city() + self.accounting()

    def association(self):
        result = self.receipts.get("national_association")
        if not result:
            return '<section id="association">' + card("National Petrol association", "<p>Verified association receipt unavailable for this run.</p>") + '</section>'
        sensitivity = result["sensitivity"]
        math = metrics((("All paired months", f'{number(result["pearson"], 6, True)} · n={result["paired_changes"]}'),
                        (f'Without {sensitivity["excluded_month"]}',
                         f'{number(sensitivity["pearson"], 6, True)} · n={sensitivity["observations_after"]}')))
        finding = asdict(interpret_sensitivity(result, near_zero=runner.NEAR_ZERO))
        interpretation = ("The sign reverses." if finding["sign_relation"] == "reverses" else
                          f'The deterministic sign check returned {finding["sign_relation"].replace("_", " ")}.')
        if finding["near_zero_in_both"]:
            interpretation += f' Both magnitudes are near zero under the declared |r| ≤ {finding["near_zero_absolute_max"]:.2f} criterion.'
        interpretation += " This is a descriptive comparison of monthly changes with some unknown vintage statuses."
        verify = self.inspect("Association verification", result, detail=facts([
            ("Analysis profile", result["qualification"]["profile_id"]),
            ("Plan", result["plan_id"]), ("Replay status", result["replay"]["status"]),
            ("Source checks", len(result["replay"]["source_checks"])),
            ("Sensitivity selection", sensitivity["selection_rule"]),
        ]) + module(TOOL_MODULES["national_association"]))
        try:
            dataset = full_series(result, self.store)
            chart = self.scatter(dataset, sensitivity["excluded_month"])
            detail = self.inspect("Frozen analysis plan", dataset["plan"])
            left, right = (dataset["operands"][side] for side in ("left", "right"))
            rows = [(self.inspect(f"Petrol index inputs · {x['period']}", {"wpi": x, "cpi": y},
                                  label=x["period"], detail=public_link(x["source_url"]) + public_link(y["source_url"])),
                     number(x["value"], 2), number(y["value"], 2))
                    for x, y in zip(left, right, strict=True)]
            chart += detail + disclosure("Monthly index observations", table(("Period", "WPI Petrol", "CPI Petrol"), rows, (1, 2)))
        except runner.ERRORS as error:
            chart = f'<p role="status">Detailed chart unavailable. {text(error)}</p>'
        return '<section id="association">' + card("National Petrol association", math +
            f'<p>{text(interpretation)}</p>{verify}{chart}', "Pearson correlation of same-month WPI and CPI Petrol percentage changes.") + '</section>'

    def scatter(self, dataset, excluded):
        pairs = dataset["pairs"]
        operand_map = {side: {item["period"]: item for item in rows}
                       for side, rows in dataset["operands"].items()}
        coordinates = [(100 * float(Fraction(x)), 100 * float(Fraction(y))) for _, _, x, y in pairs]
        x_abs = max(abs(x) for x, _ in coordinates) or 1
        y_abs = max(abs(y) for _, y in coordinates) or 1
        buttons = []
        change_rows = []
        for (month, right_month, x, y), (x_value, y_value) in zip(pairs, coordinates, strict=True):
            position = f'left:{50 + 44 * x_value / x_abs:.3f}%;bottom:{50 + 44 * y_value / y_abs:.3f}%'
            highlight = " wb-point-selected" if month == excluded else ""
            detail = facts([("WPI Petrol MoM", f"{x_value:+.3f}%"), ("CPI Petrol MoM", f"{y_value:+.3f}%")])
            evidence = {"left_period": month, "right_period": right_month, "left_change_exact": x,
                        "right_change_exact": y, "wpi_operand": operand_map["left"][month],
                        "cpi_operand": operand_map["right"][right_month]}
            buttons.append(self.inspect(f"Monthly change pair · {month}", evidence, label=month,
                                        cls="wb-point" + highlight, detail=detail,
                                        attrs=f'style="{position}" title="{text(month)}"'))
            key = f"ev-{len(self.templates)}"
            selection = f'<button class="wb-pick" type="button" data-evidence="{key}">{text(month)}</button>'
            change_rows.append((selection, f"{x_value:+.3f}%", f"{y_value:+.3f}%"))
        return (
            '<div class="wb-scatter-frame"><p class="wb-axis-label">CPI Petrol MoM (%) ↑</p>'
            f'<div class="wb-scatter" aria-label="Scatter plot of {len(pairs)} verified monthly changes">'
            f'<span class="wb-ymax">{y_abs:.1f}</span><span class="wb-ymin">−{y_abs:.1f}</span>'
            f'{"".join(buttons)}</div><div class="wb-xlabels"><span>−{x_abs:.1f}</span><span>0</span><span>{x_abs:.1f}</span></div>'
            f'<div class="wb-chart-foot"><span>WPI Petrol MoM (%) →</span><span class="wb-legend">{text(excluded)} · sensitivity exclusion</span></div></div>'
            + disclosure("Paired monthly changes", table(("Period", "WPI MoM", "CPI MoM"), change_rows, (1, 2)))
        )

    def city(self):
        item = self.receipts.get("city_context")
        if not item:
            return '<section id="city">' + card("Publisher & Chennai quote", "<p>Verified city receipt unavailable for this run.</p>") + '</section>'
        city = item if "value" in item else item["observation"] | item["request"]
        locator = item.get("source") or item["observation"]["source"]["url"]
        learned = ("The model selected the reviewed route to PPAC." if item["route"] == "reviewed_graph"
                   else "The city observation came from direct source retrieval.")
        quote = self.inspect("Verified PPAC observation", item, detail=public_link(locator) + module(TOOL_MODULES["city_context"]))
        recorded = ""
        if self.mode == "demo":
            comparison = self.book.matched["arms"]["public"]["receipts"]["city_context"]
            recorded = '<p>The earlier public-only arm retrieved the same quote.</p>' + self.inspect(
                "Matched public-only receipt", comparison) + self.link("graph", "Inspect the approved route")
        return '<section id="city">' + card("Publisher & Chennai quote",
            metrics((("PPAC retail Petrol", "₹" + number(city["value"], 2) + "/L"),
                     ("Reference date", city["period"]))) +
            f'<p>{text(learned)} This daily Chennai price provides context for a national monthly question.</p>'
            f'<div class="wb-actions">{quote}</div>{recorded}') + '</section>'

    def accounting(self):
        result = self.receipts.get("transport_accounting")
        if not result:
            return '<section id="accounting">' + card("Transport accounting", "<p>Verified accounting receipt unavailable for this run.</p>") + '</section>'
        values = result["findings"]["mathematical"][0]
        current = Fraction(values["current_index_effect"])
        base = Fraction(values["prior_year_index_effect"])
        size = abs(current) + abs(base)
        figures = (
            '<div class="wb-decomp" aria-label="Magnitude of the accounting terms">'
            f'<span style="flex:{float(abs(current) / size) if size else 1:.7f}"></span>'
            f'<span style="flex:{float(abs(base) / size) if size else 1:.7f}"></span></div>'
        )
        stats = metrics((("Current index", number(current, signed=True) + " pp"),
                         ("Prior-year base", number(base, signed=True) + " pp"),
                         ("Total YoY change", number(values["derived_rate_change"], signed=True) + " pp")))
        raw = self.inspect("Accounting replay and exact fractions", result,
                           detail=facts([("Convention", values["convention"]), ("Verification", values["verification"])])
                           + module(TOOL_MODULES["transport_accounting"]))
        formula = disclosure("Numerator-first formula",
            '<p>Let A and B be the September current and prior-year indices. Let C and D be the October equivalents.</p>'
            '<p>September = 100(A/B − 1). October = 100(C/D − 1). Current-index term = 100(C − A)/B. '
            'Prior-year comparison term = 100C(1/D − 1/B).</p>'
            f'<p><code>{text(current)} + {text(base)} = {text(values["derived_rate_change"])}</code></p>'
            + self.operand_table(result))
        return '<section id="accounting">' + card("Transport accounting", figures + stats +
            f'<p>Annual rates rise from {number(values["baseline_derived_rate"])}% to '
            f'{number(values["reference_derived_rate"])}%. These terms reconcile the division’s own rate change.</p>'
            + raw + formula) + '</section>'

    def controller(self):
        gate = self.result.get("completion_gate", {})
        admitted = gate.get("evidence", {})
        targets = {
            "scoped_concepts": ("ontology", ""), "publisher_sourcing": ("graph", ""),
            "city_observation": ("tools", "#city"), "association": ("tools", "#association"),
            "sensitivity": ("tools", "#association"), "division_accounting": ("tools", "#accounting"),
            "documented_mechanism": ("findings", "#mechanism"), "exact_lineage_boundary": ("findings", "#scope"),
            "basket_contribution_boundary": ("findings", "#scope"), "causal_boundary": ("findings", "#scope"),
        }
        table_rows = []
        for item in runner.OBLIGATIONS:
            resolution = admitted.get(item.key)
            target, fragment = targets[item.key]
            status = resolution["resolution"] if resolution else (
                "outstanding" if item.key in gate.get("outstanding", ()) else "unassessed")
            control = self.inspect(item.key.replace("_", " ").capitalize(), resolution or {
                "state": status, "admissible_tool": item.action,
            }, detail=self.link(target, "Open supporting evidence →", fragment))
            table_rows.append((control, friendly(status), self.link(target, "View →", fragment) if resolution else "—"))
        states = metrics((("Resolved obligations", f"{len(admitted)}/{len(runner.OBLIGATIONS)}"),
                          ("Controller outcome", (gate.get("disposition") or "Unassessed").capitalize())))
        detail = self.inspect("Completion gate receipt", gate, detail=module("investigation_control.assess_finish"))
        content = card("Evidence required to finish", states + detail +
                       table(("Obligation", "Resolution", "Evidence"), table_rows),
                       "The controller admits verified evidence and determines which actions remain available.")
        if self.mode != "demo":
            return content
        regression = card("Challenge the earlier finish requests",
                          '<p>Both matched arms requested finish and claimed the sensitivity retained its sign. '
                          'Run the current controller against those earlier decisions.</p><div class="wb-actions">'
                          + self.op("regression", "Run controller regression")
                          + self.op("replay", "Replay tool verification") + '</div>'
                          '<p class="wb-note">Both checks run locally with zero model calls.</p>')
        if self.job and self.job["kind"] == "regression" and self.job.get("result"):
            arms = self.job["result"]["arms"]
            rows = []
            for name, arm in arms.items():
                pending = ", ".join(item.replace("_", " ") for item in arm["completion_gate"]["outstanding"])
                rows.append((self.inspect("Graph-enabled arm" if name == "graph" else "Public-only arm", arm),
                             "Rejected" if arm["finish_rejected"] else "Admitted", text(pending),
                             "Sign reversed" if arm["model_pattern_contradicted"] else "No contradiction"))
            regression += card("Fresh controller result", table(("Prior arm", "Finish", "Outstanding", "Sensitivity"), rows))
        return regression + self.job_panel() + content

    def findings(self):
        if not self.result.get("explanation"):
            reason = (self.report.get("principal_failure") or self.result.get("completion_reason") or
                      "This run has no verified final explanation.")
            return card("Current run outcome", f'<p role="status">{text(reason)}</p>' +
                        self.link("controller", "Inspect completion evidence →"))
        lines = "".join(f"<li>{text(line)}</li>" for line in self.result["explanation"])
        documents = self.report["mechanism"]["documents"]
        method = self.inspect("General oil-price transmission mechanism", documents["rbi_oil"],
                              detail=public_link(documents["rbi_oil"]["url"]))
        scope = self.inspect("Causal attribution boundary", self.report["causal_guard"])
        weighting = self.inspect("CPI aggregation methodology", documents["mospi_weights"],
                                 detail=public_link(documents["mospi_weights"]["url"]))
        negative = self.report.get("negative_control", {})
        refusal = self.inspect("Separate negative-control result", negative, detail=facts([
            ("Controller", negative.get("completion_gate", {}).get("disposition")),
            ("Input join executed", negative.get("input_join_executed")),
            ("Causal estimate", negative.get("verification", {}).get("causal_estimate")),
        ]))
        takeaway = ("The prior-year comparison term accounts for most of the Transport rate increase. The Petrol "
                    "association is weak and sensitive to one month. The evidence leaves exact CPI input lineage, "
                    "Petrol’s basket contribution and October event causality unresolved."
                    if self.mode == "demo" else self.result["explanation"][0])
        return (
            card("What the evidence supports", f'<p class="wb-conclusion">{takeaway}</p>'
                 f'<div class="wb-actions">{self.link("tools", "Open analytical receipts →")}'
                 f'{self.link("graph", "Open publisher evidence →")}</div>'
                 + disclosure("Full verified explanation", f'<ul class="wb-explanation">{lines}</ul>'),
                 "One targeted, repeated investigation. The historical result was scored by its implementer.") +
            '<section id="mechanism">' + card("A documented mechanism",
                 "<p>RBI research documents possible fuel-cost transmission through freight and downstream prices. "
                 "The analyst-curated mechanism overlay remains pending review. Event attribution needs dated "
                 "exposure, downstream timing, controls and a credible counterfactual.</p>" + method) + '</section>' +
            '<section id="scope">' + card("Limits and the negative control",
                 f'<p>{text(negative.get("explanation", "No negative-control explanation was recorded for this run."))}</p>'
                 f'<div class="wb-actions">{scope}{weighting}{refusal}</div>') + '</section>'
        )

    def job_panel(self):
        if not self.job:
            return '<div id="wb-job" aria-live="polite"></div>'
        job = self.job
        failure = job.get("error") or (job.get("result") or {}).get("principal_failure")
        events = "".join(
            f'<details><summary>{friendly(event["kind"])}</summary>{receipt("Event data", event["payload"])}</details>'
            for event in job["events"]
        )
        evidence = ""
        if job.get("has_report") and self.stage != "trace":
            evidence = self.link("trace", "Open model and tool evidence →")
        verified = (job.get("result") or {}).get("verified_operations")
        if verified:
            evidence += '<p>Fresh results matched the pinned historical receipts · zero model calls.</p>'
            for item in verified:
                raw = fuel.read_json(self.book.jobs / job["id"] / "execution" / f"{item}.json")
                evidence += self.inspect(item.replace("_", " ").capitalize() + " verification", raw,
                                         detail=module(TOOL_MODULES[item]))
        return (
            f'<section id="wb-job" class="wb-card wb-job" data-run="{job["id"]}" data-status="{text(job["status"])}">'
            f'<h3>Execution {text(job["status"])}</h3><p class="wb-code">Run {job["id"]}</p>'
            f'{f"<p role=alert>{text(failure)}</p>" if failure else ""}{evidence}'
            '<ol class="wb-events" aria-label="Backend events"></ol>'
            f'{disclosure("Backend event log", "<div class=wb-event-records>" + events + "</div>") if events else ""}</section>'
        )

    def live_panel(self):
        if self.job:
            return self.job_panel() + '<p><a href="/live">Return to live launch controls</a></p>'
        checks = self.book.availability()
        rows = tuple((text(name), "Available" if check["ready"] else "Unavailable", text(check["detail"]))
                     for name, check in checks.items())
        action = (self.op("live", "Run Transport investigation") if all(check["ready"] for check in checks.values())
                  else '<p role="status">Live Demo is unavailable. Resolve the prerequisites above and reload this page.</p>')
        return card("Run the supported investigation",
                    '<p>The runner accepts this fixed Transport case and can reserve up to five local model submissions. '
                    'Refresh a run URL to resume viewing its progress. Closing the browser leaves the run active. '
                    'Stopping the launcher interrupts the current run.</p>'
                    + table(("Prerequisite", "Status", "Check"), rows)
                    + f'<div class="wb-actions">{action}<a href="/demo">Open recorded Demo</a></div>' + self.job_panel())


def page(path, params, book):
    mode = path.lstrip("/")
    stage = params.get("stage", ["objective"])[0]
    identity = params.get("run", [""])[0]
    if stage not in STAGES:
        raise ValueError("Unknown investigation stage.")
    job = book.get(identity) if identity else None
    if job and ((job["kind"] == "live") != (mode == "live")):
        raise ValueError("The run belongs to the other execution mode.")
    view = View(book, mode, stage, job)
    title = "Transport investigation" if mode == "demo" else "Live Transport investigation"
    return shell(path, title, view.render(), layout="workbench")
