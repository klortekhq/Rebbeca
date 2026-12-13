import json
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from rebbeca.local_llm import LocalInferenceAdapter


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.respond()

    def do_POST(self):
        self.server.prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.respond()

    def respond(self):
        self.server.paths.append(self.path)
        if self.path.startswith("/redirect/"):
            self.send_response(303)
            self.send_header("Location", "/fixture-result")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"model":"local-default"}')


class LocalTransportTests(unittest.TestCase):
    def setUp(self):
        self.server = self.enterContext(HTTPServer(("127.0.0.1", 0), FixtureHandler))
        self.server.paths = []
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        worker = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01})
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)

    def test_offline_uses_direct_transport_and_keeps_completion_contract(self):
        with patch("urllib.request._opener", None), patch("urllib.request.getproxies", return_value={}) as proxies:
            client = LocalInferenceAdapter(endpoint=self.base)
            self.assertEqual(client.health()["status"], 200)
            self.assertEqual(client.complete("synthetic input")["model"], "local-default")
        proxies.assert_not_called()
        self.assertEqual(self.server.paths, ["/health", "/v1/chat/completions"])
        self.assertEqual(self.server.prompt["messages"], [{"role": "user", "content": "synthetic input"}])
        self.assertEqual(self.server.prompt["temperature"], 0.2)

    def test_completion_can_request_greedy_sampling(self):
        client = LocalInferenceAdapter(endpoint=self.base)
        client.complete("synthetic input", temperature=0.0)
        self.assertEqual(self.server.prompt["temperature"], 0.0)

    def test_offline_does_not_follow_redirects_for_either_operation(self):
        client = LocalInferenceAdapter(endpoint=self.base + "/redirect")
        with self.assertRaises(urllib.error.HTTPError) as health:
            client.health()
        with self.assertRaises(urllib.error.HTTPError) as completion:
            client.complete("synthetic input")
        self.assertEqual((health.exception.code, completion.exception.code), (303, 303))
        health.exception.close()
        completion.exception.close()
        self.assertEqual(self.server.paths, ["/redirect/health", "/redirect/v1/chat/completions"])

    def test_offline_requires_an_http_endpoint_without_embedded_credentials(self):
        for endpoint in ("file://localhost", "http://user@localhost", "http://localhost?x=y"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                LocalInferenceAdapter(endpoint=endpoint)
