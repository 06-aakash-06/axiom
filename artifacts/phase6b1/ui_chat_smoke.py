"""Exercise real loopback UI cookie isolation, pending intent and reset with local Qwen."""
from html import unescape
from http.cookiejar import CookieJar
import json
import re
from threading import Thread
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, build_opener

from src.axiom.local_ui import make_server
from src.axiom.registry import DEFAULT, Registry


def browser():
    return build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))


def turn(client, root, **params):
    with client.open(root + "?" + urlencode(params), timeout=30) as result:
        if result.status != 200:
            raise AssertionError(f"Unexpected HTTP {result.status}")
        page = result.read().decode()
    summary = re.search(r"<h2>Answer</h2><p>(.*?)</p><pre>(.*?)</pre>", page, re.DOTALL)
    if not summary:
        return page
    status, answer = map(unescape, summary.groups())
    return status, json.loads(answer) if answer.startswith("{") else answer


def main():
    with make_server(Registry(DEFAULT)) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            root = f"http://127.0.0.1:{server.server_address[1]}/"
            chat, isolated = browser(), browser()
            status, initial = turn(chat, root, q="Give the combined rice CPI index in Assam in June 2026.")
            assert status.startswith("Answered") and initial["scope"]["sector"] == "Combined"
            status, clarification = turn(chat, root, q="What about suburban?")
            assert "No numerical claim" in status and "sector" in clarification
            status, clarification = turn(chat, root, q="And in September 2026?")
            assert "No numerical claim" in status and "sector" in clarification
            status, repaired = turn(chat, root, q="Urban instead, please.")
            assert status.startswith("Answered") and repaired["scope"]["sector"] == "Urban"
            assert repaired["scope"]["period"] == "2026-09"
            status, _ = turn(isolated, root, q="And in September 2026?")
            assert "No numerical claim" in status
            assert "&quot;reset&quot;" in turn(chat, root, reset="1")
            status, _ = turn(chat, root, q="What about urban?")
            assert "No numerical claim" in status
        finally:
            server.shutdown()
            worker.join()
    print("PASS HTTP scope, invalid override, blocked dependent turn, correction, cookie isolation and reset")


if __name__ == "__main__":
    main()
