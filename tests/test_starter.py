import contextlib
import http.client
import json
import re
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from starter import Dashboard, add_summary, is_local_model_id, make_report


class StarterTest(unittest.TestCase):
    @contextlib.contextmanager
    def dashboard(self, model=None):
        with Dashboard(0, model) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .03})
            thread.start()
            try:
                yield server
            finally:
                server.shutdown()
                thread.join()

    def request(self, server, method="GET", path="/", body=None, headers=None):
        connection = http.client.HTTPConnection(server.host, timeout=5)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read().decode("utf-8")
        finally:
            connection.close()

    def post(self, server, action, nonce=None, origin=None):
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if origin is not None:
            headers["Origin"] = origin
        return self.request(server, "POST", "/demo",
                            urlencode({"action": action, "nonce": server.nonce if nonce is None else nonce}),
                            headers)

    def test_fixed_report(self):
        self.assertEqual(make_report()["totale"], 3)
        self.assertEqual(make_report()["completate"], 2)
        self.assertEqual(make_report()["da_fare"], ["Verifica il risultato"])

    @patch("starter.ollama_json", side_effect=AssertionError("offline must not call Ollama"))
    def test_dashboard_offline_and_download(self, upstream):
        with self.dashboard() as server:
            status, headers, body = self.request(server)
            self.assertEqual(status, 200)
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertNotIn("Demo con Ollama", body)
            nonce = re.search(r'name="nonce" value="([^"]+)"', body).group(1)
            status, _, body = self.post(server, "offline", nonce, server.origin)
            self.assertEqual(status, 200)
            self.assertIn("Verifica il risultato", body)
            status, headers, body = self.post(server, "json", nonce)
            self.assertEqual(status, 200)
            self.assertIn("attachment", headers["Content-Disposition"])
            self.assertEqual(json.loads(body), make_report())
            self.assertEqual(self.post(server, "model", nonce)[0], 400)
        upstream.assert_not_called()

    def test_host_origin_and_form_checks(self):
        with self.dashboard() as server:
            self.assertEqual(self.request(server, headers={"Host": "invalid.example"})[0], 403)
            self.assertEqual(self.request(server, path="/README.md")[0], 404)
            self.assertEqual(self.post(server, "offline", origin="http://localhost:9000")[0], 403)
            self.assertEqual(self.post(server, "offline", nonce="wrong")[0], 403)
            self.assertEqual(self.post(server, "offline", nonce="é")[0], 403)
            self.assertEqual(self.post(server, "arbitrary")[0], 400)
            self.assertEqual(self.request(server, "POST", "/demo", "x" * 800,
                {"Content-Type": "application/x-www-form-urlencoded"})[0], 400)

    @patch("starter.ollama_json")
    def test_pinned_local_tag_only(self, upstream):
        for model in ["example", "example:latest", "example:cloud", "../example:1", "http://host/example:1"]:
            self.assertFalse(is_local_model_id(model))
        self.assertTrue(is_local_model_id("namespace/example:1"))
        upstream.return_value = {"models": [{"name": "example:1", "size": 1,
                                             "details": {"format": "gguf"}, "remote_host": "ignored"}]}
        with self.assertRaises(ValueError):
            add_summary(make_report(), "example:1")
        self.assertEqual(upstream.call_count, 1)

    @patch("starter.ollama_json")
    def test_ollama_output_is_text_not_markup(self, upstream):
        upstream.side_effect = [
            {"models": [{"name": "example:1", "size": 4096, "details": {"format": "gguf"}}]},
            {"message": {"content": "<script>sample</script>"}},
        ]
        with self.dashboard("example:1") as server:
            status, _, body = self.post(server, "model")
        self.assertEqual(status, 200)
        self.assertIn("&lt;script&gt;sample&lt;/script&gt;", body)
        self.assertNotIn("<script>", body)
        self.assertEqual(upstream.call_args_list[1].args[:2], ("POST", "/api/chat"))
        payload = upstream.call_args_list[1].args[2]
        self.assertEqual(payload["keep_alive"], 0)
        self.assertFalse(payload["stream"])

    @patch("starter.ollama_json", side_effect=OSError("model server unavailable"))
    def test_model_failure_leaves_offline_report(self, upstream):
        with self.dashboard("example:1") as server:
            status, _, body = self.post(server, "model")
        self.assertEqual(status, 502)
        self.assertIn("Nessun fallback cloud", body)
        self.assertIn("Verifica il risultato", body)
        self.assertEqual(upstream.call_count, 1)


if __name__ == "__main__":
    unittest.main()
