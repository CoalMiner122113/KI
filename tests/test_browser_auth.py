import json
import threading
import unittest
from contextlib import nullcontext
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

from ki.server import Handler


class BrowserAuthTests(unittest.TestCase):
    def test_inference_preserves_backend_error_message(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.client = "fixture-client"
            server.key = "fixture-operator"
            server.hub = SimpleNamespace()
            server.queue = SimpleNamespace(slot=lambda *args, **kwargs: nullcontext())
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            self.addCleanup(worker.join)
            request = Request(f"http://127.0.0.1:{server.server_port}/v1/chat/completions",
                              data=b'{"model":"fixture-model","stream":true}',
                              headers={"Authorization": "Bearer fixture-client"})
            detail = {"error": {"message": "Request exceeds the available context size"}}
            backend_error = HTTPError("http://localhost/", 400, "Bad Request", {},
                                      BytesIO(json.dumps(detail).encode()))
            try:
                with (patch.dict("ki.server.models", {"fixture-model": None}),
                      patch("ki.server.upstream", side_effect=backend_error),
                      self.assertRaises(HTTPError) as failure):
                    build_opener().open(request, timeout=4)
                with failure.exception as response:
                    self.assertEqual(response.code, 400)
                    self.assertEqual(json.load(response), detail)
            finally:
                server.shutdown()

    def test_browser_session_is_shared_but_client_key_remains_inference_only(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        server.key = "fixture-operator"
        server.client = "fixture-client"
        server.hub = SimpleNamespace(config=lambda name, default: default,
                                     service=SimpleNamespace(status=lambda: {"state": "stopped"}))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        jar = CookieJar()
        browser = build_opener(HTTPCookieProcessor(jar))

        def request(path, method="GET", **headers):
            return browser.open(Request(base + path, method=method, headers=headers), timeout=4)

        with request("/api/v1/auth/session") as response:
            self.assertEqual(json.load(response), {"authenticated": False})
        with self.assertRaises(HTTPError) as unauthorized:
            request("/api/v1/auth/session", "POST", Authorization="Bearer fixture-client")
        self.assertEqual(unauthorized.exception.code, 401)
        unauthorized.exception.close()
        with request("/v1/models", Authorization="Bearer fixture-client") as response:
            self.assertEqual(json.load(response)["object"], "list")
        with request("/api/v1/auth/session", "POST", Authorization="Bearer fixture-operator") as response:
            cookie = response.headers["Set-Cookie"]
            self.assertIn("HttpOnly", cookie)
            self.assertIn("SameSite=Strict", cookie)
            self.assertNotIn("fixture-operator", cookie)
        with request("/api/v1/creator/location") as response:
            self.assertIn("root", json.load(response))
        with request("/api/v1/auth/session") as response:
            self.assertEqual(json.load(response), {"authenticated": True})
        with self.assertRaises(HTTPError) as cross_site:
            request("/api/v1/creator/location", **{"Sec-Fetch-Site": "same-site"})
        self.assertEqual(cross_site.exception.code, 401)
        cross_site.exception.close()
        with self.assertRaises(HTTPError) as inference:
            request("/v1/models")
        self.assertEqual(inference.exception.code, 401)
        inference.exception.close()
        with request("/api/v1/auth/lock", "POST") as response:
            self.assertIn("Max-Age=0", response.headers["Set-Cookie"])
        with request("/api/v1/auth/session") as response:
            self.assertEqual(json.load(response), {"authenticated": False})
