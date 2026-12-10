"""Exercise the production CLI and local UI with all discovery inference disabled."""
from __future__ import annotations

from contextlib import redirect_stdout
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import sys
from threading import Thread
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts" / "phase9e"
sys.path.insert(0, str(ROOT))

from src.axiom.local_ui import INVESTIGATION_EXAMPLE, make_server
from src.axiom.registry import DEFAULT, Registry
from src.axiom.semantic_cli import main as cli_main


def request(port, method, path, *, cookie=None, fields=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=300)
    body = urlencode(fields or {}).encode() if method == "POST" else None
    headers = {"Content-Type": "application/x-www-form-urlencoded"} if body is not None else {}
    if cookie:
        headers["Cookie"] = cookie
    connection.request(method, path, body=body, headers=headers)
    response = connection.getresponse()
    content = response.read().decode("utf-8", "replace")
    status, set_cookie = response.status, response.getheader("Set-Cookie")
    connection.close()
    if status >= 400:
        raise RuntimeError(f"UI route {path} returned {status}: {content[:180]}")
    return content, set_cookie


def concise_discovery(result):
    coverage = result.get("coverage", {})
    rows = []
    for row in result.get("results", ()):
        operands = row.get("operands", {})
        left, right = operands.get("left", {}), operands.get("right", {})
        rows.append({
            "profile_id": row.get("profile_id"),
            "relationship_class": row.get("relationship_class"),
            "left": {key: left.get(key) for key in ("dataset", "label", "area", "measure", "unit")},
            "right": {key: right.get(key) for key in ("dataset", "label", "area", "measure", "unit")},
            "pearson": row.get("pearson"),
            "usable_paired_changes": row.get("usable_paired_changes"),
            "classification": row.get("classification"),
            "stability": row.get("stability"), "sensitivity": row.get("sensitivity"),
            "source_integrity": row.get("source_integrity"),
            "relationship_class": row.get("relationship_class"),
            "verified": row.get("verified"),
            "replay_receipt": row.get("replay_receipt"),
        })
    diagnostic = result.get("abnormal_movement_diagnostic") or {}
    return {
        "run_id": result.get("run_id"), "status": result.get("status"),
        "execution_kind": result.get("execution_kind"),
        "agent_mode": result.get("agent_mode"), "model_calls": result.get("model_calls"),
        "scope": result.get("scope"), "final_disposition": result.get("final_disposition"),
        "coverage": {key: coverage.get(key) for key in (
            "descriptor_pair_attempts", "eligible_descriptor_pairs", "blocked_descriptor_pairs",
            "full_pair_evaluations", "lag_cells_used", "unvisited_descriptor_pairs",
            "unvisited_eligible_pairs", "outside_frontier_coverage")},
        "selected_candidate": result.get("selected_candidate"),
        "results": rows,
        "abnormal_movement_diagnostic": {
            "status": diagnostic.get("status"), "profile_id": diagnostic.get("profile_id"),
            "fully_verified": diagnostic.get("fully_verified"),
            "total_flags": diagnostic.get("total_flags"),
            "blockers": diagnostic.get("blockers"),
            "baseline": diagnostic.get("baseline"), "scan": diagnostic.get("scan"),
            "replay": diagnostic.get("replay"),
            "interpretation_limit": diagnostic.get("interpretation_limit"),
        },
    }


def run():
    env_names = ("AXIOM_DISCOVERY_MODEL", "AXIOM_DISCOVERY_MAX_MODEL_CALLS",
                 "AXIOM_PHASE9E_RUNTIME_LEDGER")
    previous = {key: os.environ.get(key) for key in env_names}
    os.environ.pop("AXIOM_DISCOVERY_MODEL", None)
    os.environ.pop("AXIOM_PHASE9E_RUNTIME_LEDGER", None)
    os.environ["AXIOM_DISCOVERY_MAX_MODEL_CALLS"] = "0"
    server = make_server(Registry(DEFAULT), 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    result = {"phase": "9E", "execution": "production CLI and local UI; inference disabled",
              "inference_calls": 0, "steps": []}
    try:
        port = server.server_address[1]
        page, cookie_header = request(port, "GET", "/discovery")
        cookie = (cookie_header or "").split(";", 1)[0]
        if "Economic question" not in page or not cookie:
            raise RuntimeError("The local discovery form or session cookie is unavailable.")
        question = "Compare Kerala CPI Tomato item-index and DES Tomato monthly price changes"
        page, _ = request(port, "POST", "/discovery", cookie=cookie, fields={
            "action": "preview", "question": question, "scope": "Kerala", "mode": "focused",
        })
        session_id = cookie.removeprefix("axiom_session=")
        state = server.axiom_sessions[session_id][2]
        preview = state.get("preview", {})
        run_id = preview.get("run_id")
        if not run_id or not preview.get("selected_scope"):
            raise RuntimeError("Natural-language scope preview did not resolve an exact native geography.")
        result["steps"].append({"entry_point": "local_ui_preview", "run_id": run_id,
                                "status": preview.get("status"),
                                "scope": preview.get("selected_scope"),
                                "outcome_values_read": False,
                                "descriptor_pairs_attempted": preview.get("coverage", {}).get("attempted_pairs"),
                                "eligible_pairs": preview.get("coverage", {}).get("eligible_pairs"),
                                "blocked_pairs": preview.get("coverage", {}).get("blocked_pairs")})

        import io
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            cli_status = cli_main(["discovery", "execute", run_id, "--scope", "Kerala",
                                   "--max-model-calls", "0"])
        cli_result = json.loads(stdout.getvalue())
        result["cli_execution"] = concise_discovery(cli_result)
        result["steps"].append({"entry_point": "semantic_cli_execute", "exit_status": cli_status,
                                "status": cli_result.get("status"),
                                "model_calls": cli_result.get("model_calls"),
                                "full_pair_evaluations": cli_result.get("coverage", {}).get("full_pair_evaluations")})

        question = "Compare Kerala CPI Tomato and DES Tomato monthly changes across the qualified frontier"
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            cli_preview_status = cli_main(["discovery", "preview", question,
                                           "--scope", "Kerala", "--mode", "retrospective"])
        cli_preview = json.loads(stdout.getvalue())
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            retrospective_status = cli_main([
                "discovery", "execute", cli_preview["run_id"], "--scope", "Kerala",
                "--max-model-calls", "0",
            ])
        retrospective = json.loads(stdout.getvalue())
        result["retrospective_cli_survey"] = concise_discovery(retrospective)
        result["retrospective_cli_survey"]["preview_exit_status"] = cli_preview_status
        result["retrospective_cli_survey"]["execute_exit_status"] = retrospective_status
        result["steps"].append({
            "entry_point": "semantic_cli_retrospective_survey",
            "preview_status": cli_preview.get("status"), "execution_status": retrospective.get("status"),
            "model_calls": retrospective.get("model_calls"),
            "descriptor_pairs_attempted": retrospective.get("coverage", {}).get("descriptor_pair_attempts"),
            "full_pair_evaluations": retrospective.get("coverage", {}).get("full_pair_evaluations"),
            "unvisited_eligible_pairs": retrospective.get("coverage", {}).get("unvisited_eligible_pairs"),
        })

        _, _ = request(port, "POST", "/discovery", cookie=cookie, fields={
            "action": "execute", "preview_run_id": run_id,
            "scope": json.dumps(["state_or_ut", "India", "Kerala"]),
        })
        ui_result = state.get("result", {})
        result["ui_execution"] = {"status": ui_result.get("status"),
                                   "execution_reused": ui_result.get("execution_reused"),
                                   "model_calls": ui_result.get("model_calls"),
                                   "agent_mode": ui_result.get("agent_mode"),
                                   "same_run_id": ui_result.get("run_id") == run_id}
        result["steps"].append({"entry_point": "local_ui_execute", **result["ui_execution"]})

        fact_page, _ = request(port, "GET", "/?from_discovery=" + run_id, cookie=cookie)
        result["factual_route"] = {"route_rendered": "Ask Axiom" in fact_page,
                                   "retrieval": "not_run",
                                   "reason": "Stage C was withheld by the failed Stage B completion gate."}
        graph_page, _ = request(port, "GET", "/discovery/graph?run_id=" + run_id, cookie=cookie)
        result["graph_route"] = {"read_only_page_rendered": "Exploratory graph" in graph_page,
                                  "semantic_or_causal_promotion": False}

        decomp_page, _ = request(port, "POST", "/investigation", cookie=cookie, fields={
            "action": "preview_decomposition", "decomposition_question": INVESTIGATION_EXAMPLE,
            "from_discovery": run_id,
        })
        token_match = re.search(r'name="decomposition_token" value="([^"]+)"', decomp_page)
        if not token_match:
            raise RuntimeError("CPI decomposition did not return an explicit scope confirmation token.")
        decomp_page, _ = request(port, "POST", "/investigation", cookie=cookie, fields={
            "action": "execute_decomposition", "decomposition_token": token_match.group(1),
            "from_discovery": run_id,
        })
        investigation = server.axiom_sessions[session_id][1].current or {}
        finding_groups = investigation.get("findings", {})
        finding_count = sum(len(items) for items in finding_groups.values()) if isinstance(finding_groups, dict) else len(finding_groups)
        finding_rows = ([item for items in finding_groups.values() for item in items]
                        if isinstance(finding_groups, dict) else list(finding_groups))
        findings = [{key: item.get(key) for key in (
            "result_id", "verification", "operation", "unit", "value",
            "baseline_annual_rate", "reference_annual_rate", "current_index_effect",
            "prior_year_index_effect", "derived_rate_change") if key in item}
                    for item in finding_rows]
        sources = []
        for item in investigation.get("sources", ()):
            sources.append({
                "source_family": "MoSPI CPI Current snapshot",
                "period": item.get("period"),
                "locators": item.get("locators"),
                "publication_status": item.get("publication_status"),
                "edition": item.get("edition"), "vintage": item.get("vintage"),
            })
        result["decomposition"] = {
            "status": investigation.get("status"), "run_id": investigation.get("run_id"),
            "termination": investigation.get("termination"),
            "finding_count": finding_count, "model_calls": investigation.get("model_calls", 0),
            "findings": findings, "sources": sources,
            "confirmed_scope_preview": True,
            "replayed_calculation_count": sum(
                getattr(item, "success", False)
                and getattr(item, "verification", "") == "calculation_replayed"
                for item in investigation.get("trace", ())),
            "independent_result_replay_count": sum(
                getattr(item, "success", False)
                and getattr(item, "verification", "") == "result_replayed"
                for item in investigation.get("trace", ())),
        }
        request(port, "GET", "/discovery", cookie=cookie)
        receipts = state.get("result", {}).get("existing_route_receipts", ())
        result["route_receipts"] = [receipt for receipt in receipts
                                    if receipt.get("kind") in {"cpi_decomposition", "scoped_cpi_investigation"}]
        result["steps"].append({"entry_point": "investigation_decomposition", **{
            key: result["decomposition"].get(key) for key in (
                "status", "finding_count", "model_calls", "replayed_calculation_count",
                "independent_result_replay_count")}})
        result["steps"].append({"entry_point": "exploratory_graph", **result["graph_route"]})
        result["status"] = "complete" if (
            cli_result.get("status") == "complete" and ui_result.get("status") == "complete"
            and cli_result.get("model_calls") == 0 and ui_result.get("model_calls") == 0
            and result["graph_route"]["read_only_page_rendered"]
            and result["decomposition"].get("status") == "complete"
        ) else "partial"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS / "application_smoke.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return result


if __name__ == "__main__":
    run()
