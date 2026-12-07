"""Exercise loopback cookie routing using a scripted provider."""
from functools import partial
from http.cookiejar import CookieJar
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, build_opener

from src.axiom.factual import run
from src.axiom.local_ui import make_server
from src.axiom.registry import DEFAULT, Registry
from test_factual_phase6b import Model, proposal

with make_server(Registry(DEFAULT)) as server:
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}/?"
    a, b = [build_opener(HTTPCookieProcessor(CookieJar())) for _ in range(2)]

    def ask(client, params, payload):
        with patch("src.axiom.local_ui.run", partial(run, provider=Model(payload))):
            with client.open(base + urlencode(params), timeout=10) as response:
                return response.read().decode()

    try:
        assert "104.31" in ask(a, {"q": "Tamil Nadu onion inflation in October 2026"},
                                 proposal(period="October 2026"))
        followup = {"q": "What about Kerala?"}
        assert "120.01" in ask(a, followup, proposal(measure=None))
        assert "Specify the reference month" in ask(b, followup, proposal(measure=None))
        assert "reset" in ask(a, {"reset": "1"}, proposal())
        assert "Specify the reference month" in ask(a, followup, proposal(measure=None))
        print("PASS: 5/5 HTTP checks with scripted planner.")
    finally:
        server.shutdown()
        thread.join()
