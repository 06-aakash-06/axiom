"""Exercise the official read-only Streamable HTTP tools and preserve responses."""

from datetime import datetime, timezone
import hashlib
import json

from src.sources import RAW, put, save_json, session

URL = "https://mcp.mospi.gov.in/"
PROTO = "2025-03-26"


def run():
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": PROTO}

    def send(name, payload):
        response = session().post(URL, headers=headers, json={"jsonrpc": "2.0", **payload},
                                  timeout=(10, 45))
        path = RAW / f"infrastructure/mcp_live/{name}.body"
        put(path, response.content)
        save_json(path.with_suffix(".http.json"), {
            "url": URL, "request_json": payload, "status": response.status_code,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "content_type": response.headers.get("Content-Type"),
            "sha256": hashlib.sha256(response.content).hexdigest(),
        })
        response.raise_for_status()
        if response.headers.get("Mcp-Session-Id"):
            headers["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
        if response.content:
            text = response.text
            if "text/event-stream" in response.headers.get("Content-Type", ""):
                text = next(line[6:] for line in text.splitlines() if line.startswith("data: "))
            result = json.loads(text)
            save_json(path.with_suffix(".json"), result)
            return result

    send("initialize", {"id": 1, "method": "initialize", "params": {
        "protocolVersion": PROTO, "capabilities": {}, "clientInfo": {"name": "cpi-discovery", "version": "0.1"},
    }})
    send("initialized", {"method": "notifications/initialized"})
    send("tools", {"id": 2, "method": "tools/list"})
    send("resources", {"id": 3, "method": "resources/list"})
    send("prompts", {"id": 4, "method": "prompts/list"})
    filters = {"base_year": "2024", "series": "Current", "year": "2026", "month_code": "10",
               "state_code": "1", "sector_code": "3", "division_code": "0", "limit": "10", "page": "1"}
    for i, (name, tool, arguments) in enumerate([
        ("datasets", "list_datasets", {}),
        ("indicators", "get_indicators", {"dataset": "CPI"}),
        ("metadata", "get_metadata", {"dataset": "CPI", "base_year": "2024", "level": "Group"}),
        ("data", "get_data", {"dataset": "CPI", "filters": filters}),
        ("weights", "get_data", {"dataset": "CPI", "filters": {**filters, "viz_req": "true"}}),
    ], 5):
        send(name, {"id": i, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})


if __name__ == "__main__":
    run()
