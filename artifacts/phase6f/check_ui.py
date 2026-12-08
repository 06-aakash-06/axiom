"""Loopback HTTP smoke of the confirmation flow using a scripted proposal provider."""
from http.cookiejar import CookieJar
import json
import re
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, build_opener

from src.axiom.investigation_agent import confirm
from src.axiom.local_ui import make_server
from src.axiom.platform import DEMO
from src.axiom.registry import Registry
from src.discovery.model import ModelCall


class ScriptedProvider:
    def propose(self, prompt, _schema):
        context = json.loads(prompt.split(" Context: ", 1)[1])
        first = ("discover" if not context["candidates"] else
                 "compare c0" if not context["prior_results"] else
                 "report " + context["prior_results"][0][0])
        return ModelCall(json.dumps({"plan": "establish_movement", "first": first,
                                     "parallel": [], "findings": []}), 0, 0, 0, 0)


def main():
    registry = Registry(DEMO / "sandbox_reviews.jsonl", sandbox=True)
    with make_server(registry) as server, patch(
        "src.axiom.local_ui.confirm", side_effect=lambda session, token: confirm(
            session, token, provider=ScriptedProvider())
    ) as confirmed:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}"
            client = build_opener(HTTPCookieProcessor(CookieJar()))
            other = build_opener(HTTPCookieProcessor(CookieJar()))

            def post(opener, **fields):
                with opener.open(url + "/investigation", urlencode(fields).encode(), timeout=20) as response:
                    return response.read().decode()

            pending = post(client, scope="Explain Tomato CPI index in Kerala (Rural) from 2026-09 to 2026-10.")
            assert "confirmation_required" in pending and confirmed.call_count == 0
            token = re.search(r'name="confirm" value="([^"]+)"', pending)[1]
            try:
                post(other, confirm=token)
            except HTTPError as error:
                assert error.code == 422
            else:
                raise AssertionError("A different cookie accepted this confirmation.")
            with client.open(url + "/investigation?confirm=" + token) as response:
                assert "confirmation_required" in response.read().decode()
            assert confirmed.call_count == 1
            result = post(client, confirm=token)
            assert all(term in result for term in ("supported_findings", "scope_and_operands_replayed", "observation_ids"))
            reset = post(client, reset=1)
            assert "scope_and_operands_replayed" not in reset and "confirmation_required" not in reset
            with client.open(url + "/") as response:
                assert "Ask Axiom" in response.read().decode()
            print("PASS HTTP preview, POST confirmation, cookie isolation, GET safety, verified render, reset, factual landing")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
