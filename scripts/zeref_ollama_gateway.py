"""Optional owner-run gateway for public Zeref teaching, no hosted deployment.

The cloud key is read on the owner's host, never from the public Pages origin.
Only a separate gateway token is sent by the browser. Fixed upstream and
bounded single public lesson; no private chat, raw sensor data or user history.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import hmac
import json
import os
import re
import ssl
import threading
import time
import urllib.request
import urllib.error

ORIGIN = "https://navisworld.github.io"
UPSTREAM = "https://ollama.com"
MAX_BODY = 4096
MAX_REPLY = 65536
PRIVATE = re.compile(r"password|api[_ -]?key|bearer token|secret key|"
                     r"\b(?:ghp_|github_pat_|sk-)[a-z0-9_-]{8,}|"
                     r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|https?://|-----BEGIN", re.I)
MODEL = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,199}$")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def upstream(path, key, payload=None):
    if path not in ("/api/tags", "/api/chat"):
        raise ValueError("invalid upstream path")
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(UPSTREAM + path, data=body, headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=25) as response:
            data = response.read(MAX_REPLY + 1)
            if len(data) > MAX_REPLY:
                return 502, {}
            return response.status, json.loads(data)
    except urllib.error.HTTPError as exc:
        return exc.code if exc.code in (401, 402, 403, 404, 429) else 502, {}
    except (OSError, ValueError):
        return 502, {}


def handler_factory(cloud_key, gateway_token, allowed_models, call=upstream,
                    origin=ORIGIN, hourly=20, byok=False):
    if not allowed_models or not all(MODEL.fullmatch(m) for m in allowed_models):
        raise ValueError("An explicit model allowlist is required")
    if byok:
        if cloud_key or gateway_token:
            raise ValueError("BYOK mode does not accept a configured shared credential")
    else:
        if not re.fullmatch(r"[A-Za-z0-9_-]{24,256}", gateway_token) or not cloud_key:
            raise ValueError("A separate strong gateway token and cloud key are required")
        if hmac.compare_digest(cloud_key.encode(), gateway_token.encode()):
            raise ValueError("Use a gateway token different from the cloud key")
    recent = []
    catalog_recent = []
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(30)

        def log_message(self, *_):
            pass

        def reply(self, status, data=None, preflight=False):
            body = b"" if data is None else (json.dumps(data) + "\n").encode()
            self.send_response(status)
            if self.headers.get("Origin") == origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                if preflight:
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def authorized_key(self):
            if self.headers.get("Origin") != origin:
                self.reply(403, {"error": "Origin denied"})
                return None
            header = self.headers.get("Authorization", "")
            if byok:
                # The caller deliberately supplies a provider key to this
                # trusted host. Request-local only; never cached, logged,
                # exported or retained for future autonomous calls.
                match = re.fullmatch(r"Bearer ([\x21-\x7e]{16,512})", header)
                if match is None:
                    self.reply(401, {"error": "A valid BYOK bearer is required"})
                    return None
                return match.group(1)
            if not hmac.compare_digest(header.encode(), ("Bearer " + gateway_token).encode()):
                self.reply(401, {"error": "Gateway token required"})
                return None
            return cloud_key

        def do_OPTIONS(self):
            if self.headers.get("Origin") != origin or self.path not in ("/api/tags", "/api/chat"):
                return self.reply(403)
            method = self.headers.get("Access-Control-Request-Method")
            heads = {x.strip().lower() for x in self.headers.get(
                "Access-Control-Request-Headers", "").split(",") if x.strip()}
            if method not in ("GET", "POST") or not heads <= {"authorization", "content-type"}:
                return self.reply(403)
            return self.reply(204, preflight=True)

        def do_GET(self):
            key = self.authorized_key()
            if key is None:
                return
            if self.path != "/api/tags":
                return self.reply(404)
            # List only configured model tags. Actual upstream/account errors
            # stay visible; we never claim a model is accessible from a fixture.
            with lock:
                now = time.monotonic()
                catalog_recent[:] = [t for t in catalog_recent if now-t < 3600]
                if len(catalog_recent) >= hourly * 3:
                    return self.reply(429, {"error": "Gateway catalog limit"})
                catalog_recent.append(now)
            status, data = call("/api/tags", key)
            if status != 200:
                return self.reply(status, {"error": "Ollama model list unavailable"})
            models = data.get("models", []) if isinstance(data, dict) else []
            filtered = [{"name": m.get("name") or m.get("model")} for m in models
                        if isinstance(m, dict) and (m.get("name") or m.get("model")) in allowed_models]
            return self.reply(200, {"models": filtered})

        def do_POST(self):
            key = self.authorized_key()
            if key is None:
                return
            if self.path != "/api/chat":
                return self.reply(404)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_BODY:
                    return self.reply(413)
                data = json.loads(self.rfile.read(size))
                messages = data["messages"]
                model = data["model"]
                if not isinstance(model, str) or model not in allowed_models:
                    return self.reply(403, {"error": "Model not allowed"})
                if (not isinstance(messages, list) or len(messages) != 1 or
                        messages[0].get("role") != "user"):
                    return self.reply(400, {"error": "One public educational question only"})
                prompt = messages[0].get("content")
                if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 500 or PRIVATE.search(prompt) or key in prompt or (gateway_token and gateway_token in prompt):
                    return self.reply(400, {"error": "Question not eligible for public teaching"})
            except (ValueError, KeyError, AttributeError, TypeError):
                return self.reply(400)
            with lock:
                now = time.monotonic()
                recent[:] = [t for t in recent if now-t < 3600]
                if len(recent) >= hourly:
                    return self.reply(429, {"error": "Gateway hourly teaching limit"})
                recent.append(now)
            status, result = call("/api/chat", key, {
                "model": model, "stream": False, "options": {"num_predict": 128},
                "messages": [{"role": "system", "content":
                              "You are a factual teacher, not Zeref. Answer the public educational question briefly. Never request or repeat private information."},
                             {"role": "user", "content": prompt.strip()}]})
            if status != 200:
                return self.reply(status, {"error": "Ollama teacher unavailable"})
            message = result.get("message") if isinstance(result, dict) else None
            text = message.get("content") if isinstance(message, dict) else None
            if (not isinstance(text, str) or not 0 < len(text) <= 4000 or
                    PRIVATE.search(text) or key in text or (gateway_token and gateway_token in text)):
                return self.reply(502, {"error": "Teacher returned ineligible content"})
            return self.reply(200, {"message": {"role": "assistant", "content": text},
                                    "done": True, "role": "TEACHER_NOT_BEAST_VOICE"})

    return Handler


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", required=True, action="append")
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--byok", action="store_true", help="Explicitly allow caller-provided transient Ollama keys")
    p.add_argument("--hourly", type=int, default=20)
    p.add_argument("--cert", help="Owner-provisioned trusted TLS certificate")
    p.add_argument("--cert-key", help="TLS private key file (never the Ollama key)")
    a = p.parse_args()
    if (a.bind not in ("127.0.0.1", "localhost") or a.cert or a.cert_key) and not (a.cert and a.cert_key):
        p.error("Non-loopback requires both trusted TLS certificate files")
    if not 1 <= a.hourly <= 120:
        p.error("hourly call cap must be between 1 and 120")
    handler = handler_factory("" if a.byok else os.environ.get("OLLAMA_API_KEY", ""),
                              "" if a.byok else os.environ.get("ZEREF_GATEWAY_TOKEN", ""),
                              set(a.model), byok=a.byok, hourly=a.hourly)
    server = ThreadingHTTPServer((a.bind, a.port), handler)
    if a.cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(a.cert, a.cert_key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    print("Owner gateway listening; cloud credentials and prompts are not logged.")
    server.serve_forever()


if __name__ == "__main__":
    main()
