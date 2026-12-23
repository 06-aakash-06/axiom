import json
from http.client import HTTPConnection
import os
from threading import Thread
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from src.axiom.local_ui import make_server


class CloudDeploymentTests(unittest.TestCase):
    def test_untrusted_forwarded_proto_does_not_set_secure_cookie(self):
        with patch.dict(os.environ, {'AXIOM_DEMO_TOKEN':'fixture-token','AXIOM_TRUST_FORWARDED_PROTO':'0'}, clear=False):
            with make_server(None) as server:
                thread=Thread(target=server.serve_forever,daemon=True); thread.start()
                port=server.server_address[1]; conn=HTTPConnection('127.0.0.1',port,timeout=5)
                try:
                    conn.request('POST','/auth','token=fixture-token',headers={
                        'Host':f'127.0.0.1:{port}','Content-Type':'application/x-www-form-urlencoded',
                        'X-Forwarded-Proto':'https'})
                    response=conn.getresponse();response.read()
                    self.assertEqual(response.status,302)
                    self.assertNotIn('Secure', response.getheader('Set-Cookie') or '')
                finally: conn.close(); server.shutdown()

    def test_concurrent_auth_limit_cannot_be_bypassed_by_forwarded_header(self):
        with patch.dict(os.environ, {'AXIOM_DEMO_TOKEN':'fixture-token','AXIOM_RATE_LIMIT_RPM':'3'}, clear=False):
            with make_server(None) as server:
                thread=Thread(target=server.serve_forever,daemon=True); thread.start()
                port=server.server_address[1]
                def attempt(i):
                    conn=HTTPConnection('127.0.0.1',port,timeout=10)
                    try:
                        conn.request('POST','/auth','token=wrong',headers={
                            'Host':f'127.0.0.1:{port}','Content-Type':'application/x-www-form-urlencoded',
                            'X-Forwarded-For':f'198.51.100.{i+1}'})
                        response=conn.getresponse(); response.read(); return response.status
                    finally: conn.close()
                try:
                    with ThreadPoolExecutor(max_workers=4) as pool:
                        statuses=list(pool.map(attempt,range(8)))
                    self.assertEqual(statuses.count(401),3)
                    self.assertEqual(statuses.count(429),5)
                finally: server.shutdown()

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
                    # Healthcheck stays open and reports non-sensitive build identity
                    conn.request("GET", "/health")
                    r = conn.getresponse()
                    self.assertEqual(r.status, 200)
                    health = json.loads(r.read())
                    self.assertEqual(health["status"], "ready")
                    self.assertEqual(health["mode"], "full")
                    self.assertTrue(health.get("build"))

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
            "AXIOM_TRUST_FORWARDED_PROTO": "1",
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
                    health = json.loads(r.read())
                    self.assertEqual(health["status"], "ready")
                    self.assertEqual(health["mode"], "cpi_only")
                    self.assertTrue(health.get("build"))

                    # Root joins the evaluator authentication flow
                    conn.request("GET", "/", headers={"Host": "axiom-demo.onrender.com"})
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 302)
                    self.assertEqual(r.getheader("Location"), "/auth")

                    # Unauthenticated /ask redirects to /auth (and ?token= is not accepted in URL)
                    for path in ("/ask", "/ask?token=eval-cookie-secret"):
                        conn.request("GET", path, headers={"Host": "axiom-demo.onrender.com"})
                        r = conn.getresponse()
                        r.read()
                        self.assertEqual(r.status, 302)
                        self.assertEqual(r.getheader("Location"), "/auth")
                        self.assertIsNone(r.getheader("Set-Cookie"))

                    # GET /auth renders password form
                    conn.request("GET", "/auth", headers={"Host": "axiom-demo.onrender.com"})
                    r = conn.getresponse()
                    auth_html = r.read().decode()
                    self.assertEqual(r.status, 200)
                    self.assertIn('action="/auth"', auth_html)

                    # Invalid POST /auth -> 401
                    conn.request("POST", "/auth", "token=wrong", headers={
                        "Host": "axiom-demo.onrender.com",
                        "Content-Type": "application/x-www-form-urlencoded",
                    })
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 401)

                    # Valid POST /auth over HTTP sets HttpOnly cookie (without Secure) and no-store
                    conn.request("POST", "/auth", "token=eval-cookie-secret", headers={
                        "Host": "axiom-demo.onrender.com",
                        "Content-Type": "application/x-www-form-urlencoded",
                    })
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 302)
                    self.assertEqual(r.getheader("Location"), "/")
                    self.assertEqual(r.getheader("Cache-Control"), "no-store")
                    cookie_hdr = r.getheader("Set-Cookie") or ""
                    self.assertIn("axiom_demo_token=eval-cookie-secret", cookie_hdr)
                    self.assertNotIn("Secure", cookie_hdr)

                    # Valid POST /auth over HTTPS (X-Forwarded-Proto: https) includes Secure
                    conn.request("POST", "/auth", "token=eval-cookie-secret", headers={
                        "Host": "axiom-demo.onrender.com",
                        "X-Forwarded-Proto": "https",
                        "Content-Type": "application/x-www-form-urlencoded",
                    })
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 302)
                    self.assertIn("Secure", r.getheader("Set-Cookie") or "")

                    # Authenticated GET /ask via cookie -> 200
                    conn.request("GET", "/ask", headers={
                        "Host": "axiom-demo.onrender.com",
                        "Cookie": "axiom_demo_token=eval-cookie-secret",
                    })
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 200)

                    # POST /auth rate limit triggers 429 after 10 attempts
                    codes = []
                    for _ in range(10):
                        conn.request("POST", "/auth", "token=wrong", headers={
                            "Host": "axiom-demo.onrender.com",
                            "Content-Type": "application/x-www-form-urlencoded",
                        })
                        r = conn.getresponse()
                        r.read()
                        codes.append(r.status)
                    self.assertIn(429, codes)

                    # Unauthorized API reads on jobs/catalogue/workbench must return 401
                    for path in ("/research/jobs?id=abc", "/research/catalogue?dataset=cpi&search=GENERAL"):
                        conn.request("GET", path, headers={"Host": "axiom-demo.onrender.com"})
                        r = conn.getresponse()
                        r.read()
                        self.assertEqual(r.status, 401, path)

                    # Non-CPI catalogue remains blocked even when authenticated
                    conn.request("GET", "/research/catalogue?dataset=kerala_des&search=carrot", headers={
                        "Host": "axiom-demo.onrender.com",
                        "Cookie": "axiom_demo_token=eval-cookie-secret",
                    })
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 422)

                    # Non-CPI / workbench routes return 503 cleanly
                    for path in ("/demo", "/live", "/explore", "/workbench/run?id=x"):
                        conn.request("GET", path, headers={"Host": "axiom-demo.onrender.com"})
                        r = conn.getresponse()
                        r.read()
                        self.assertEqual(r.status, 503, path)
                finally:
                    conn.close()
                    server.shutdown()

    def test_structured_request_size_budget_and_job_read_auth_isolation(self):
        env = {
            "AXIOM_ALLOWED_HOSTS": "axiom-demo.onrender.com",
            "AXIOM_DEMO_TOKEN": "eval-isolation-token",
        }
        with patch.dict(os.environ, env, clear=False):
            with make_server(None) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    # Unauthenticated workbench read fails with 401 when token is configured
                    conn.request("GET", "/workbench/run?id=missing", headers={
                        "Host": "axiom-demo.onrender.com",
                    })
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 401)

                    headers = {
                        "Host": "axiom-demo.onrender.com",
                        "Content-Type": "application/json",
                        "X-Axiom-Research": "1",
                        "X-Axiom-Demo-Token": "eval-isolation-token",
                    }
                    # Natural payload > 4096 bytes stays rejected
                    big_natural = json.dumps({"mode": "natural", "question": "a" * 5000})
                    conn.request("POST", "/research/jobs", big_natural, headers)
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 400)

                    # Oversized structured payload > 65536 bytes stays rejected
                    huge_structured = json.dumps({"mode": "structured", "question": "x", "plan": {"pad": "a" * 70000}})
                    conn.request("POST", "/research/jobs", huge_structured, headers)
                    r = conn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 400)

                    # Valid-sized structured payload > 4096 bytes passes the body-size gate (reaches schema/validation)
                    medium_structured = json.dumps({"mode": "structured", "question": "Weighted basket", "plan": {"pad": "a" * 16000}})
                    conn.request("POST", "/research/jobs", medium_structured, headers)
                    r = conn.getresponse()
                    body = json.loads(r.read())
                    # Should pass HTTP size gate and return 202 (job fails validation asynchronously) or 400 from schema, never size error
                    self.assertNotIn("Invalid research request size", str(body))
                finally:
                    conn.close()
                    server.shutdown()

    def test_health_build_sha_ignores_unknown_and_falls_back_to_render_commit(self):
        env = {
            "AXIOM_BUILD_SHA": "unknown",
            "RENDER_GIT_COMMIT": "662f3f2ef37cafe73386a22d8859b151d9efc599",
        }
        with patch.dict(os.environ, env, clear=False):
            with make_server(None) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    conn.request("GET", "/health")
                    r = conn.getresponse()
                    health = json.loads(r.read())
                    self.assertEqual(r.status, 200)
                    self.assertEqual(health["build"], "662f3f2ef37cafe73386a22d8859b151d9efc599")
                finally:
                    conn.close()
                    server.shutdown()
