from __future__ import annotations

import io
import json
import unittest
from unittest.mock import Mock, patch

from adapter.adapter import Adapter, normalize_chat
from mcp.freeall_system import respond
from mission002.monitoraggio import snapshot
from mission003.monitor_hardware import collect, parse_gpu


class AdapterTests(unittest.TestCase):
    def test_normalizes_null_and_keeps_other_fields(self):
        data = {"messages": [{"role": "assistant", "content": None, "tool_calls": []},
                             {"role": "user", "content": "hello"}]}
        out = json.loads(normalize_chat(json.dumps(data).encode()))
        self.assertEqual(out["messages"][0]["content"], "")
        self.assertEqual(out["messages"][0]["tool_calls"], [])
        self.assertEqual(out["messages"][1]["content"], "hello")

    def test_rejects_bad_schema(self):
        with self.assertRaises(ValueError):
            normalize_chat(b'{"messages":[null]}')

    @staticmethod
    def handler(path, method, headers, body=b""):
        from email.message import Message
        h = Adapter.__new__(Adapter)
        h.path, h.command = path, method
        h.server = Mock(server_port=11435)
        h.headers = Message()
        h.headers["Host"] = "127.0.0.1:11435"
        for key, value in headers:
            h.headers[key] = value
        h.rfile, h.wfile = io.BytesIO(body), io.BytesIO()
        h.send_error, h.send_response, h.send_header, h.end_headers = Mock(), Mock(), Mock(), Mock()
        return h

    @patch("adapter.adapter.http.client.HTTPConnection")
    def test_refuses_unapproved_endpoint_and_origin(self, conn):
        h = self.handler("/api/pull", "POST", [])
        h.forward()
        h.send_error.assert_called_once_with(404, "Unsupported endpoint")
        h = self.handler("/api/chat", "POST", [("Origin", "https://example.test")])
        h.forward()
        h.send_error.assert_called_once_with(403, "Use a local server-side client")
        conn.assert_not_called()

    @patch("adapter.adapter.http.client.HTTPConnection")
    def test_refuses_ambiguous_length_and_excess(self, conn):
        h = self.handler("/api/chat", "POST", [("Content-Length", "1"), ("Content-Length", "2")])
        h.forward()
        h.send_error.assert_called_once_with(400, "Unsupported request framing")
        h = self.handler("/api/chat", "POST", [("Content-Type", "application/json"), ("Content-Length", "2097153")])
        h.forward()
        h.send_error.assert_called_once_with(413, "Request too large")
        conn.assert_not_called()

    @patch("adapter.adapter.http.client.HTTPConnection")
    def test_forward_normalized_body_and_stream(self, conn):
        body = b'{"messages":[{"role":"assistant","content":null}]}'
        h = self.handler("/api/chat", "POST",
                         [("Content-Type", "application/json"), ("Content-Length", str(len(body)))], body)
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.getheader.return_value = "application/x-ndjson"
        response.read1.side_effect = [b'{"done":true}\n', b'']
        h.forward()
        conn.assert_called_once_with("127.0.0.1", 11434, timeout=600)
        forwarded = conn.return_value.request.call_args.kwargs["body"]
        self.assertEqual(json.loads(forwarded)["messages"][0]["content"], "")
        self.assertEqual(h.wfile.getvalue(), b'{"done":true}\n')


class TelemetryTests(unittest.TestCase):
    def test_gpu_floats_and_missing_values(self):
        data = parse_gpu("0, Example GPU, 000.00, 8192, 64, 35.55, N/A\n")
        self.assertEqual(data[0]["temperature_c"], 35.55)
        self.assertIsNone(data[0]["utilization_pct"])

    @patch("mission003.monitor_hardware.run")
    def test_unavailable_hardware_safe(self, run):
        run.return_value = {"exit_code": -1}
        self.assertEqual(set(collect()["errors"]), {"windows_cim", "nvidia_smi"})

    @patch("mission002.monitoraggio.collect", return_value={"errors": {}})
    @patch("mission002.monitoraggio.run", return_value={"exit_code": 0, "stdout": "[]"})
    def test_acpi_temperature_not_claimed_as_cpu(self, *_):
        self.assertEqual(snapshot()["acpi_thermal_zones"], [])


class RpcTests(unittest.TestCase):
    @staticmethod
    def request(method, params=None):
        return json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})

    def test_list_safe_tools_only(self):
        result = respond(self.request("tools/list"))["result"]
        self.assertEqual({x["name"] for x in result["tools"]}, {"gpu_status", "system_status"})

    @patch("mcp.freeall_system.run")
    def test_arbitrary_operation_is_not_run(self, run):
        for name, args in [("run_python", {"code": "invalid"}), ("gpu_status", {"command": "invalid"})]:
            result = respond(self.request("tools/call", {"name": name, "arguments": args}))
            self.assertEqual(result["error"]["code"], -32602)
        run.assert_not_called()

    @patch("mcp.freeall_system.run")
    def test_no_notification_side_effect(self, run):
        self.assertIsNone(respond('{"jsonrpc":"2.0","method":"tools/call","params":{"name":"gpu_status"}}'))
        run.assert_not_called()

    @patch("mcp.freeall_system.run", return_value={"exit_code": 0, "stdout": "fixture", "stderr": ""})
    def test_diagnostics_result(self, run):
        result = respond(self.request("tools/call", {"name": "gpu_status"}))["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(run.call_args.args[0][0], "nvidia-smi")


if __name__ == "__main__":
    unittest.main()
