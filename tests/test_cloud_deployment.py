import json
from http.client import HTTPConnection
import os
from threading import Thread
import unittest
from unittest.mock import patch

from src.axiom.local_ui import make_server


class CloudDeploymentTests(unittest.TestCase):
    def test_loopback_default_rejects_foreign_host_and_origin(self):
        with make_server(None) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
            try:
                conn.request("GET", "/ask", headers={"Host": "axiom.example.com"})
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 403)
            finally:
                conn.close()
                server.shutdown()

    def test_allowed_hosts_cors_token_and_rate_limit(self):
        env = {
            "AXIOM_ALLOWED_HOSTS": "axiom-backend.example.com",
            "AXIOM_ALLOWED_ORIGINS": "https://axiom.vercel.app",
            "AXIOM_DEMO_TOKEN": "secret-eval-token",
            "AXIOM_RATE_LIMIT_RPM": "1",
        }
        with patch.dict(os.environ, env, clear=False):
            with make_server(None) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    # Healthcheck stays open
                    conn.request("GET", "/health")
                    r = conn.getresponse()
                    self.assertEqual(r.status, 200)
                    self.assertEqual(json.loads(r.read()), {"status": "ready", "mode": "full"})

                    # CORS preflight
                    conn.request("OPTIONS", "/research/jobs", headers={
                        "Host": "axiom-backend.example.com",
                        "Origin": "https://axiom.vercel.app",
                    })
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 204)
                    self.assertEqual(r.getheader("Access-Control-Allow-Origin"), "https://axiom.vercel.app")

                    # Missing demo token -> 401
                    headers = {
                        "Host": "axiom-backend.example.com",
                        "Origin": "https://axiom.vercel.app",
                        "Content-Type": "application/json",
                        "X-Axiom-Research": "1",
                    }
                    conn.request("POST", "/research/jobs", json.dumps({"question": "invalid"}), headers)
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 401)

                    # Valid token, first request passes gate (400/422/202 depending on payload), second hits 429
                    headers["X-Axiom-Demo-Token"] = "secret-eval-token"
                    conn.request("POST", "/research/jobs", json.dumps({}), headers)
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 400)

                    conn.request("POST", "/research/jobs", json.dumps({}), headers)
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 429)
                finally:
                    conn.close()
                    server.shutdown()

    def test_cpi_only_mode_disables_non_cpi_routes_and_sets_token_cookie(self):
        env = {
            "AXIOM_CPI_ONLY": "1",
            "AXIOM_ALLOWED_HOSTS": "axiom-demo.onrender.com",
            "AXIOM_DEMO_TOKEN": "eval-cookie-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            with make_server(None) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    conn.request("GET", "/health")
                    r = conn.getresponse()
                    self.assertEqual(json.loads(r.read()), {"status": "ready", "mode": "cpi_only"})

                    # Root redirects to /ask
                    conn.request("GET", "/", headers={"Host": "axiom-demo.onrender.com"})
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 302)
                    self.assertEqual(r.getheader("Location"), "/ask")

                    # ?token= sets HttpOnly cookie and redirects cleanly
                    conn.request("GET", "/ask?token=eval-cookie-secret", headers={"Host": "axiom-demo.onrender.com"})
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 302)
                    self.assertIn("axiom_demo_token=eval-cookie-secret", r.getheader("Set-Cookie") or "")

                    # Non-CPI / workbench routes return 503 cleanly
                    for path in ("/demo", "/live", "/explore", "/workbench/run?id=x"):
                        conn.request("GET", path, headers={"Host": "axiom-demo.onrender.com"})
                        r = conn.getresponse()
                        r.read()
                        self.assertEqual(r.status, 503, path)
                finally:
                    conn.close()
                    server.shutdown()
