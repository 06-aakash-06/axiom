"""Check the public routes against real frozen evidence and a read-only sandbox."""
import json
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener
from threading import Thread
from sys import argv

from src.axiom.local_ui import VIEWS, make_server
from src.axiom.platform import DEMO
from src.axiom.registry import Registry


def smoke(port=8765):
    fact="What was All India headline inflation in October 2026?"
    endpoints = {
        "/": VIEWS["/"],
        "/?"+urlencode({"q":fact}): "6.090000",
        "/discovery": "relative:12:100",
        "/registry": "axiom:cpi-rate-reconciliation@3",
        "/impact": "no_longer_supported",
        "/impact?event=publication": "historical_claim_preserved",
    }
    client=build_opener(ProxyHandler({}))
    for path,expected in endpoints.items():
        with client.open(f"http://127.0.0.1:{port}{path}",timeout=30) as response:
            if response.status!=200 or expected not in response.read().decode():
                raise AssertionError(f"Missing backend result for {path}")
        print("OK",path)
    saved=json.loads((DEMO/"impact_demo.json").read_text())
    assert saved["after_repair"]["claims"][0]["verification"]["verified"]
    assert saved["multi_step"]["composition_verification"]["verified"]
    assert saved["mechanism"]["graph"]["estimate"] is None


if __name__=="__main__":
    if len(argv)>1:
        smoke(int(argv[1]))
    else:
        registry=Registry(DEMO/"sandbox_reviews.jsonl",sandbox=True)
        with make_server(registry) as server:
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                smoke(server.server_address[1])
            finally:
                server.shutdown()
                worker.join()
