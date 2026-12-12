"""Exercise Ask Axiom's factual UI route with human-authored intent fixtures.

Fixtures supply only typed request proposals. The real app resolves captured CPI
values, renders source-backed answers, and executes its production verifier. No
model, external request, or source-data write is used.
"""
import json
import re
from threading import Thread
from urllib.parse import parse_qs, urlencode
from urllib.request import Request, urlopen

import src.axiom.local_ui as local_ui
from src.axiom.factual import FIELDS
from src.axiom.registry import DEFAULT, Registry
from src.discovery.model import ModelCall


def _proposal(**fields):
    return {
        "operation": "lookup", "measure": "yoy",
        **dict.fromkeys(FIELDS), **fields,
    }


CASES = (
    {
        "question": "What was All India headline inflation in October 2026?",
        "payload": _proposal(period="October 2026"),
        "value": "6.09",
    },
    {
        "question": "What about final September 2026?",
        "payload": _proposal(measure=None, period="September 2026", edition="final"),
        "value": "5.54",
    },
    {
        "question": "What was All India Food and beverages inflation in October 2026?",
        "payload": _proposal(category="Food and beverages", period="October 2026"),
        "value": "8.51",
    },
    {
        "question": "What was Tamil Nadu headline inflation in October 2026?",
        "payload": _proposal(geography="Tamil Nadu", period="October 2026"),
        "value": "7.29",
    },
    {
        "question": "What was the CPI index for All India, General, October 2026?",
        "payload": _proposal(measure="index", geography="All India", category="General",
                              period="October 2026"),
        "value": "110.05",
    },
    {
        "question": "What was the CPI index for All India, General, September 2026 (final release)?",
        "payload": _proposal(measure="index", geography="All India", category="General",
                              period="September 2026", edition="final"),
        "value": "109.49",
    },
    {
        "question": "What was the CPI index for All India, Food and beverages, October 2026?",
        "payload": _proposal(measure="index", geography="All India", category="Food and beverages",
                              period="October 2026"),
        "value": "112.78",
    },
    {
        "question": "What was the CPI index for Tamil Nadu, General, October 2026?",
        "payload": _proposal(measure="index", geography="Tamil Nadu", category="General",
                              period="October 2026"),
        "value": "111.01",
    },
)
DECOMPOSITION_QUESTION = (
    "Explain Tomato CPI annual inflation in Kerala (Rural) from "
    "2026-09 to 2026-10 with qualified context."
)


class _IntentFixture:
    label = "offline human-authored factual intent fixture"

    def __init__(self, proposals):
        self.proposals = list(proposals)

    def propose(self, _prompt, _schema):
        return ModelCall(json.dumps(self.proposals.pop(0)), 0, 0, 0, 0)


def _capture_run(run_function, results, *args, **kwargs):
    result = run_function(*args, **kwargs)
    results.append(result)
    return result


def _verify_decomposition_route(server, port):
    base = f"http://127.0.0.1:{port}/investigation"
    with urlopen(base, timeout=10) as response:
        if response.status != 200:
            raise AssertionError("Scoped investigation route did not load.")
        cookie = response.headers.get("Set-Cookie", "").split(";", 1)[0]
    if not cookie.startswith("axiom_session="):
        raise AssertionError("Scoped investigation did not establish a local session.")

    def post(fields):
        request = Request(
            base,
            data=urlencode(fields).encode("utf-8"),
            headers={"Cookie": cookie},
            method="POST",
        )
        with urlopen(request, timeout=30) as response:
            if response.status != 200:
                raise AssertionError("Scoped investigation POST did not complete.")
            return response.read().decode("utf-8", "replace")

    preview = post({
        "action": "preview_decomposition",
        "decomposition_question": DECOMPOSITION_QUESTION,
    })
    token_match = re.search(
        r'name="decomposition_token" value="([a-f0-9]+)"', preview,
    )
    if not token_match or not all(value in preview for value in (
            "Kerala", "Rural", "2026-09", "2026-10")):
        raise AssertionError("CPI decomposition preview did not expose its exact scope.")

    completed = post({
        "action": "execute_decomposition",
        "decomposition_token": token_match.group(1),
    })
    session_key = cookie.split("=", 1)[1]
    session = server.axiom_sessions[session_key][1]
    result = session.current or {}
    findings = result.get("findings", {}).get("mathematical", ())
    replayed = any(item.get("verification") == "scope_and_operands_replayed"
                   for item in findings)
    trace = result.get("trace", ())
    tool_verifications = {item.verification for item in trace if item.success}
    if (result.get("status") != "complete" or not replayed
            or "calculation_replayed" not in tool_verifications
            or "result_replayed" not in tool_verifications
            or "complete" not in completed):
        raise AssertionError("CPI decomposition did not pass calculation and independent replay.")
    return {
        "status": "pass",
        "entry_point": "actual local UI POST /investigation preview and confirm",
        "scope": "CPI Tomato · Kerala · Rural · 2026-09 → 2026-10",
        "result_status": result["status"],
        "calculation_replayed": "calculation_replayed" in tool_verifications,
        "independent_result_replayed": "result_replayed" in tool_verifications,
        "scope_and_operands_replayed": replayed,
        "model_calls": result.get("model_calls", 0),
        "authority": result.get("authority"),
    }


def run():
    prior_provider, prior_run = local_ui.Ollama, local_ui.run
    results = []
    fixture = _IntentFixture(case["payload"] for case in CASES)
    local_ui.Ollama = lambda _model: fixture
    local_ui.run = lambda *args, **kwargs: _capture_run(
        prior_run, results, *args, **kwargs,
    )
    server = local_ui.make_server(Registry(DEFAULT), 0)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}/?"
        cookie = None
        route_checks = []
        for index, case in enumerate(CASES):
            headers = {"Cookie": cookie} if index == 1 and cookie else {}
            request = Request(base + urlencode({"q": case["question"]}), headers=headers)
            with urlopen(request, timeout=30) as response:
                body = response.read().decode("utf-8", "replace")
                status = response.status
                set_cookie = response.headers.get("Set-Cookie")
            if index == 0:
                cookie = (set_cookie or "").split(";", 1)[0]
            result = results[-1] if results else {}
            if not isinstance(result.get("answer"), dict):
                raise AssertionError(f"Ask Axiom factual UI check {index + 1} returned no typed fact.")
            claim = (result.get("claims") or [{}])[0]
            verified = claim.get("verification", {}).get("verified") is True
            value = str((result.get("answer") or {}).get("value", ""))
            measure = ((result.get("answer", {}).get("scope") or {}).get("measure"))
            expected_measure = case["payload"]["measure"] or "yoy"
            if not (status == 200 and "Numerical claims verified" in body
                    and case["value"] in body and value == case["value"] and verified
                    and measure == expected_measure):
                raise AssertionError(f"Ask Axiom factual UI check {index + 1} did not verify.")
            operands = claim.get("operands", ())
            route_checks.append({
                "question": case["question"], "value": value,
                "unit": result["answer"].get("unit"),
                "measure": measure,
                "independent_binding_verification": verified,
                "release_vintage": operands[0].get("vintage_kind") if operands else None,
            })
        decomposition = _verify_decomposition_route(server, server.server_address[1])
        return {
            "status": "pass",
            "entry_point": "actual local UI GET / factual route",
            "intent_provider": _IntentFixture.label,
            "retrieval": "production SQLite factual route",
            "route_checks": route_checks,
            "decomposition_route": decomposition,
            "historical_october_vintage": "provisional",
            "historical_september_vintage": "final",
            "official_live_request": False,
            "model_calls": 0,
            "data_writes": 0,
        }
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)
        local_ui.Ollama = prior_provider
        local_ui.run = prior_run


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
