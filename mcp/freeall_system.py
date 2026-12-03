"""Read-only local hardware diagnostics over stdio JSON-RPC."""
from __future__ import annotations

import json
import sys
import uuid

from mission003.monitor_hardware import CPU, GPU, run


COMMANDS = {
    "gpu_status": (GPU, "Read NVIDIA GPU status using nvidia-smi."),
    "system_status": (CPU, "Read CPU, RAM and Windows information."),
}
PROTOCOLS = {"2024-11-05", "2025-03-26"}


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def handle(method, params):
    if not isinstance(params, dict):
        raise RpcError(-32602, "params must be an object")
    if method == "initialize":
        requested = params.get("protocolVersion")
        return {
            "protocolVersion": requested if isinstance(requested, str) and requested in PROTOCOLS else "2025-03-26",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "freeall2-system", "version": "0.1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [
            {
                "name": name,
                "description": desc,
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            }
            for name, (_, desc) in COMMANDS.items()
        ]}
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or name not in COMMANDS or not isinstance(arguments, dict) or arguments:
            raise RpcError(-32602, "unknown tool or unsupported arguments")
        payload = {"run_id": str(uuid.uuid4()), **run(COMMANDS[name][0])}
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
            "isError": payload["exit_code"] != 0,
        }
    raise RpcError(-32601, "method not found")


def respond(line):
    try:
        req = json.loads(line)
    except ValueError:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    if "id" not in req:
        return None  # Ignore notifications; they must never execute tools.
    response = {"jsonrpc": "2.0", "id": req["id"]}
    try:
        response["result"] = handle(req["method"], req.get("params", {}))
    except RpcError as exc:
        response["error"] = {"code": exc.code, "message": str(exc)}
    return response


def main():
    for line in sys.stdin:
        response = respond(line)
        if response is not None:
            print(json.dumps(response, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
