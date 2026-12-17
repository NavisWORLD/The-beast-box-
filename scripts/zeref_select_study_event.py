#!/usr/bin/env python3
"""Select the newest complete, quality-checked TAUGHT event from a verified self-study ledger.

The whole append-only ledger is verified before any lesson is emitted. A
malformed line, broken previous-hash link, or digest mismatch fails closed.
"""
from __future__ import annotations

import hashlib
import json
import sys
from urllib.parse import urlparse

from zeref_study_quality import is_valid_narration


def canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def verified_entries(stream):
    entries = []
    previous = "genesis"
    for line_number, line in enumerate(stream, start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError("invalid JSON at ledger line %d" % line_number) from exc
        if not isinstance(entry, dict):
            raise ValueError("ledger entry is not an object at line %d" % line_number)
        if entry.get("prev") != previous:
            raise ValueError("previous-hash mismatch at ledger line %d" % line_number)
        payload = dict(entry)
        digest = payload.pop("hash", None)
        entry_id = payload.pop("id", None)
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("missing or malformed digest at ledger line %d" % line_number)
        try:
            int(digest, 16)
        except ValueError as exc:
            raise ValueError("non-hex digest at ledger line %d" % line_number) from exc
        expected = hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()
        if digest != expected or entry_id != digest[:16]:
            raise ValueError("digest verification failed at ledger line %d" % line_number)
        previous = digest
        entries.append(entry)
    return entries


def _valid_taught_entry(entry):
    row = entry.get("taught_row")
    if not isinstance(row, dict):
        return False
    question = entry.get("question")
    topic = entry.get("topic")
    answer = row.get("assistant")
    source_url = entry.get("source_url")
    if not isinstance(question, str) or not question.strip() or len(question) > 400:
        return False
    if not isinstance(topic, str) or not topic.strip() or len(topic) > 160:
        return False
    if (not isinstance(answer, str) or not 3 <= len(answer.split()) <= 25
            or not is_valid_narration(topic, answer)):
        return False
    if row.get("label") != "TAUGHT" or row.get("mode") != "chat":
        return False
    if row.get("source") != "zeref-self-study-taught":
        return False
    if row.get("user") != question or row.get("assistant") != answer:
        return False
    license_name = entry.get("license")
    if row.get("license") != license_name:
        return False
    if row.get("origin") != source_url or not isinstance(source_url, str):
        return False
    parsed = urlparse(source_url)
    if parsed.scheme != "https" or parsed.username or parsed.password:
        return False
    if license_name == "CC-BY-SA-4.0":
        if (parsed.hostname != "en.wikipedia.org"
                or not parsed.path.startswith("/wiki/")
                or entry.get("source") not in {
                    "Wikipedia", "DuckDuckGo instant answer (Wikipedia abstract)"
                }):
            return False
    elif license_name == "CC0-1.0":
        qid = parsed.path.removeprefix("/wiki/")
        if (parsed.hostname != "www.wikidata.org" or not qid.startswith("Q")
                or not qid[1:].isdigit() or qid[1:].startswith("0")
                or entry.get("source") != "Wikidata"):
            return False
    else:
        return False
    return entry.get("status") == "studied"


def select_event(entries):
    eligible = [entry for entry in entries if _valid_taught_entry(entry)]
    if not eligible:
        return None
    entry = eligible[-1]
    row = entry["taught_row"]
    return {
        "event_id": entry["hash"],
        "question": entry["question"],
        "narration": row["assistant"],
        "source": entry["source_url"],
        "license": entry["license"],
        "topic": entry["topic"],
        "confusion": entry.get("confusion_before"),
    }

def main() -> int:
    try:
        entries = verified_entries(sys.stdin)
        event = select_event(entries)
    except ValueError as exc:
        sys.stderr.write("self-study ledger rejected: %s\n" % exc)
        return 2
    if event is not None:
        sys.stdout.write(json.dumps(event, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
