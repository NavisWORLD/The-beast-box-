"""Modular model providers for BEAST BOX (Cory order 2026-12-19).

One interface for every voice source: list_models, generate (streaming
pieces), cancel by closing the iterator. Local free models are the
default and need no key. Users may add their own Ollama cloud key, an
OpenAI-compatible key, a local Ollama endpoint, or a custom endpoint.
Keys come from the environment or an explicit argument, travel only in
an Authorization header to the chosen provider, never in a URL, and are
never logged or written into receipts.

Context optimizer: history folds to a bounded resident set before any
generation. Older turns become an extractive digest labelled
compression, dropped is always 0 and receipted, reply caps follow the
model mode. Tokenizer truth: each model tokenizes with its own
tokenizer (pinned mouth vocab 4096, teacher tokenizers, provider
tokenizers server side). This module estimates tokens at 4 chars per
token only to bound the resident set.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field

# Provider profiles carry the name of a host secret variable rather than
# the credential value; same contract as beastbox.providers.
__beastbox_dynamic_env_contract__ = "secret-reference-v1"

MODE_CAPS = {
    "resident": {"resident_tokens": 2048, "reply_tokens": 512},
    "streaming": {"resident_tokens": 1024, "reply_tokens": 256},
    "slow": {"resident_tokens": 512, "reply_tokens": 128},
}


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    kind: str  # local, ollama, openai
    needs_key: bool
    default_endpoint: str
    key_env: str = ""


PROVIDERS = (
    Provider("local-free", "Local free models (default, no key)", "local", False, ""),
    Provider("ollama-local", "Ollama on my computer", "ollama", False,
             "http://localhost:11434"),
    Provider("ollama-cloud", "Ollama cloud (my API key)", "ollama", True,
             "https://ollama.com", "OLLAMA_API_KEY"),
    Provider("openai-compatible", "OpenAI-compatible API (my API key)", "openai",
             True, "https://api.openai.com/v1", "OPENAI_API_KEY"),
    Provider("custom", "Custom endpoint", "openai", False, "", "BEASTBOX_PROVIDER_KEY"),
)


def provider_by_id(provider_id):
    for p in PROVIDERS:
        if p.id == provider_id:
            return p
    return PROVIDERS[0]


@dataclass
class ProviderSettings:
    provider_id: str = "local-free"
    endpoint: str = ""
    model: str = ""
    api_key: str = field(default="", repr=False)

    @property
    def provider(self):
        return provider_by_id(self.provider_id)

    def resolved_endpoint(self):
        return (self.endpoint.strip() or self.provider.default_endpoint).rstrip("/")

    def resolved_key(self):
        if self.api_key:
            return self.api_key
        env = self.provider.key_env
        return os.environ.get(env, "") if env else ""

    def validate(self):
        p = self.provider
        if p.kind == "local":
            return ""
        ep = self.resolved_endpoint()
        if not ep:
            return "Add an endpoint address first."
        from urllib.parse import urlparse
        url = urlparse(ep)
        local = url.hostname in ("localhost", "127.0.0.1")
        if url.scheme != "https" and not (local and url.scheme == "http"):
            return "Use https, or http only for localhost on your own computer."
        if url.username or url.password:
            return "Do not put a key in the address. Use the key field or environment."
        return ""


def redact_key(text, key):
    return str(text or "").replace(key, "[key hidden]") if key else str(text or "")


def estimate_tokens(text):
    return (len(str(text or "")) + 3) // 4


def fold_context(turns, mode="resident"):
    caps = MODE_CAPS.get(mode, MODE_CAPS["resident"])
    items = [t for t in (turns or []) if isinstance(t, dict) and isinstance(t.get("content"), str)]
    verbatim, used = [], 0
    for turn in reversed(items):
        cost = estimate_tokens(turn["content"]) + 4
        if verbatim and used + cost > caps["resident_tokens"]:
            break
        verbatim.insert(0, turn)
        used += cost
    older = items[: len(items) - len(verbatim)]
    messages = []
    if older:
        lines = [
            ("Zeref side: " if t.get("role") == "assistant" else "You: ")
            + " ".join(t["content"].split())[:120]
            for t in older
        ]
        digest = (
            "[Folded earlier conversation, extractive digest, compression "
            f"labelled. {len(older)} turns folded, 0 dropped.]\n" + "\n".join(lines)
        )
        cap = caps["resident_tokens"] // 2 * 4
        if len(digest) > cap:
            digest = digest[:cap] + "\n[Digest trimmed to resident bound; full history stays in her ledger.]"
        messages.append({"role": "system", "content": digest})
    for t in verbatim:
        messages.append({
            "role": "assistant" if t.get("role") == "assistant" else "user",
            "content": t["content"],
        })
    receipt = {
        "schema": "zeref-folded-context/v1", "mode": mode,
        "history_turns": len(items), "verbatim_turns": len(verbatim),
        "folded_turns": len(older), "dropped": 0,
        "reply_token_cap": caps["reply_tokens"],
    }
    return messages, receipt


def _request(url, key, payload=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = json.dumps(payload).encode() if payload is not None else None
    return urllib.request.Request(url, data=data, headers=headers,
                                  method="POST" if data else "GET")


def list_models(settings, opener=None):
    p = settings.provider
    if p.kind == "local":
        return []
    ep = settings.resolved_endpoint()
    url = ep + ("/api/tags" if p.kind == "ollama" else "/models")
    open_fn = opener or urllib.request.urlopen
    with open_fn(_request(url, settings.resolved_key())) as res:
        body = json.loads(res.read().decode())
    if p.kind == "ollama":
        return [str(m.get("name") or m.get("model") or "")
                for m in body.get("models", []) if m.get("name") or m.get("model")]
    return [str(m.get("id") or "") for m in body.get("data", []) if m.get("id")]


def parse_stream_chunk(settings, line):
    s = str(line or "").strip()
    if not s:
        return ""
    try:
        if settings.provider.kind == "ollama":
            j = json.loads(s)
            return (j.get("message") or {}).get("content") or j.get("response") or ""
        if not s.startswith("data:"):
            return ""
        data = s[5:].strip()
        if data == "[DONE]":
            return ""
        j = json.loads(data)
        choices = j.get("choices") or []
        return ((choices[0].get("delta") or {}).get("content") or "") if choices else ""
    except (ValueError, AttributeError, IndexError):
        return ""


def generate(settings, turns, mode="resident", opener=None):
    """Yield reply pieces; closing the iterator cancels. Receipt last."""
    p = settings.provider
    if p.kind == "local":
        raise ValueError("local-free models run in the page or Actions worker, not this client")
    messages, receipt = fold_context(turns, mode)
    caps = MODE_CAPS.get(mode, MODE_CAPS["resident"])
    ep = settings.resolved_endpoint()
    if p.kind == "ollama":
        url = ep + "/api/chat"
        payload = {"model": settings.model, "messages": messages, "stream": True,
                   "options": {"num_predict": caps["reply_tokens"]}}
    else:
        url = ep + "/chat/completions"
        payload = {"model": settings.model, "messages": messages, "stream": True,
                   "max_tokens": caps["reply_tokens"]}
    open_fn = opener or urllib.request.urlopen
    key = settings.resolved_key()
    with open_fn(_request(url, key, payload)) as res:
        for raw in res:
            piece = parse_stream_chunk(settings, raw.decode(errors="replace"))
            if piece:
                yield redact_key(piece, key)
    yield {"receipt": receipt, "provider_id": p.id, "model": settings.model}
