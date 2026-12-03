"""Run the FREEALL2 local dashboard and its fixed sample mission."""
from __future__ import annotations

import argparse
import html
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
from threading import Lock
from urllib.parse import parse_qs

SAMPLE = Path(__file__).resolve().parent / "examples" / "demo" / "mission.json"
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,127}:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
MAX_REPLY = 256 * 1024


def make_report():
    with SAMPLE.open(encoding="utf-8") as file:
        tasks = json.load(file)
    pending = [row["task"] for row in tasks if row["status"] == "todo"]
    return {
        "missione": "Inventario attivita demo",
        "totale": len(tasks),
        "completate": len(tasks) - len(pending),
        "da_fare": pending,
        "modalita": "offline",
    }


def is_local_model_id(model):
    return (
        MODEL_ID.fullmatch(model) is not None
        and not any(part in {"", ".", ".."} for part in model.split(":")[0].split("/"))
        and model.split(":")[-1].lower() != "latest"
        and "cloud" not in model.lower()
    )


def ollama_json(method, path, body=None, timeout=3):
    request = None if body is None else json.dumps(body).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        conn.request(method, path, body=request, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read(MAX_REPLY + 1)
        if response.status != 200 or len(data) > MAX_REPLY:
            raise ValueError(f"Ollama: risposta non utilizzabile (HTTP {response.status}).")
        parsed = json.loads(data)
        if not isinstance(parsed, dict):
            raise ValueError("Ollama: risposta non valida.")
        return parsed
    finally:
        conn.close()


def validate_installed_model(model):
    if not is_local_model_id(model):
        raise ValueError("Indica un tag locale esplicito, non latest e non cloud.")
    models = ollama_json("GET", "/api/tags").get("models")
    if not isinstance(models, list):
        raise ValueError("Ollama: lista modelli non valida.")
    for item in models:
        if isinstance(item, dict) and model == item.get("name"):
            details = item.get("details")
            if (isinstance(details, dict) and details.get("format") == "gguf"
                    and isinstance(item.get("size"), int) and item["size"] > 0
                    and not item.get("remote_host") and not item.get("remote_model")):
                return
    raise ValueError("Il tag indicato non corrisponde a un modello GGUF locale installato.")


def add_summary(report, model):
    validate_installed_model(model)
    result = ollama_json("POST", "/api/chat", {
        "model": model, "stream": False, "keep_alive": 0,
        "options": {"num_ctx": 2048, "num_predict": 128, "temperature": 0},
        "messages": [
            {"role": "system", "content": "Riassumi i dati demo in italiano, in due frasi. Non inventare dati."},
            {"role": "user", "content": json.dumps(report, ensure_ascii=False)},
        ],
    }, timeout=90)
    message = result.get("message")
    summary = message.get("content") if isinstance(message, dict) else None
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Ollama non ha restituito un riepilogo testuale.")
    return {**report, "modalita": "ollama", "modello": model, "riepilogo": summary.strip()[:4000]}


class Dashboard(ThreadingHTTPServer):
    def __init__(self, port, model=None):
        self.model = model
        self.nonce = secrets.token_urlsafe(24)
        self.model_lock = Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def log_message(self, _format, *_args):
        return

    def send_page(self, status, content, mime="text/html; charset=utf-8", download=False):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="freeall2-demo.json"')
        self.end_headers()
        self.wfile.write(data)

    def check_host(self):
        if self.headers.get_all("Host") != [self.server.host]:
            self.send_page(403, "Host non consentito.", "text/plain; charset=utf-8")
            return False
        return True

    def render(self, report=None, error="", status=200):
        model = self.server.model
        model_badge = (f"Ollama locale: {html.escape(model)}" if model else
                       "Modalita offline. Non serve un modello.")
        optional = '<button name="action" value="model">Demo con Ollama</button>' if model else ""
        output = ""
        if report is not None:
            output = f"<h2>Report</h2><pre>{html.escape(json.dumps(report, indent=2, ensure_ascii=False))}</pre>"
        if error:
            output += f'<p role="alert">{html.escape(error)}</p>'
        self.send_page(status, f"""<!doctype html>
<html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>FREEALL2 · Demo locale</title>
<style>
:root{{color-scheme:dark}} body{{margin:3rem auto;max-width:45rem;padding:0 1rem;background:#111522;color:#edf1fb;font:1rem/1.6 system-ui}}
h1{{line-height:1.15;font-size:2.5rem}} p{{color:#c2cce2}} button{{font:inherit;padding:.45rem .8rem;margin:.25rem;border-radius:.5rem;border:1px solid #798fb7;background:#243451;color:white;cursor:pointer}}
button:focus-visible{{outline:3px solid #b1dbff}} pre{{white-space:pre-wrap;overflow-wrap:anywhere;padding:1rem;background:#20283a;border-radius:.5rem}}
</style>
<main><h1>FREEALL2</h1><p>{model_badge}</p>
<p>La missione legge solo il file di esempio incluso nel repo. Non esegue comandi e non tocca i tuoi documenti.</p>
<form action="/demo" method="post"><input type="hidden" name="nonce" value="{self.server.nonce}">
<button name="action" value="offline">Esegui demo offline</button>
<button name="action" value="json">Scarica report offline</button>{optional}</form>
{output}</main></html>""")

    def do_GET(self):
        if not self.check_host():
            return
        if self.path != "/":
            self.send_page(404, "Non trovato.", "text/plain; charset=utf-8")
            return
        self.render()

    def do_POST(self):
        if not self.check_host():
            return
        origin = self.headers.get_all("Origin", [])
        if origin not in ([], [self.server.origin]):
            self.send_page(403, "Origine non consentita.", "text/plain; charset=utf-8")
            return
        lengths = self.headers.get_all("Content-Length", [])
        if (self.path != "/demo" or self.headers.get("Transfer-Encoding") is not None
                or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,4}", lengths[0])
                or not 1 <= int(lengths[0]) <= 512
                or self.headers.get_content_type() != "application/x-www-form-urlencoded"):
            self.send_page(400, "Richiesta non valida.", "text/plain; charset=utf-8")
            return
        try:
            form = parse_qs(self.rfile.read(int(lengths[0])).decode("ascii"),
                            strict_parsing=True, max_num_fields=2)
        except (ValueError, OSError):
            self.send_page(400, "Modulo non valido.", "text/plain; charset=utf-8")
            return
        submitted = form.get("nonce", [])
        if (len(submitted) != 1 or not submitted[0].isascii()
                or not secrets.compare_digest(submitted[0], self.server.nonce)):
            self.send_page(403, "Ricarica la dashboard e riprova.", "text/plain; charset=utf-8")
            return
        action = form.get("action")
        if action not in (["offline"], ["json"], ["model"]):
            self.send_page(400, "Azione sconosciuta.", "text/plain; charset=utf-8")
            return
        report = make_report()
        if action == ["json"]:
            self.send_page(200, json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           "application/json; charset=utf-8", download=True)
            return
        if action == ["model"]:
            if not self.server.model:
                self.render(report, "Nessun modello configurato.", status=400)
                return
            if not self.server.model_lock.acquire(blocking=False):
                self.render(report, "Una richiesta al modello e gia in corso.", status=429)
                return
            try:
                report = add_summary(report, self.server.model)
            except (OSError, ValueError, http.client.HTTPException):
                self.render(report, "Ollama non ha completato la prova locale. Nessun fallback cloud.", status=502)
                return
            finally:
                self.server.model_lock.release()
        self.render(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--demo-only", action="store_true", help="Print the offline report; do not start a server.")
    options.add_argument("--model", help="Exact installed local Ollama GGUF tag.")
    args = parser.parse_args()
    if args.demo_only:
        print(json.dumps(make_report(), indent=2))
        return 0
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.model:
        try:
            validate_installed_model(args.model)
        except (OSError, ValueError, http.client.HTTPException):
            parser.exit(2, "Ollama locale non disponibile o tag GGUF non valido. Vedi README.\n")
    try:
        with Dashboard(args.port, args.model) as dashboard:
            print(f"Apri {dashboard.origin} nel browser. Ctrl+C per fermare.", flush=True)
            dashboard.serve_forever()
    except KeyboardInterrupt:
        return 0
    except OSError:
        parser.exit(2, "Porta locale non disponibile. Riprova con un'altra porta.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
