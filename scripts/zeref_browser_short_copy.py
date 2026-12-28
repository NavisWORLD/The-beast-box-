"""Train-only synthetic short-note corrective, never a teacher or heldout row."""
import hashlib
import json
from pathlib import Path

FIXTURE = Path(__file__).with_name("zeref_browser_short_copy.json")
EXPECTED_SHA256 = "7e47eb485dfa7305bb568d683603069c8a86c00d1dbcb52d1ed68062d02fe517"
EXPECTED_BROWSER_COMMIT = "b70ec1558b2f35fa97b27413082f338013311902"
DIAGNOSTIC_WORDS = {"marigold", "lavender", "opal", "prism", "moth", "cobalt"}


def prompt(messages):
    return "\n".join(m["role"] + ": " + m["content"] for m in messages) + "\nassistant:"


def rows_for_pool(forbidden, heldout_hashes, screen, source):
    if not heldout_hashes:
        # Existing no-oracle probe fixtures may run, but no new teaching
        # row can enter their pool. A real load of the oracle fails closed.
        return []
    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED_SHA256:
        raise ValueError("short-copy fixture hash mismatch")
    data = json.loads(raw)
    if (data["schema"] != "zeref-browser-short-copy/v1" or data["label"] != "SIMULATED"
            or data["browser_commit"] != EXPECTED_BROWSER_COMMIT
            or len(data["pairs"]) != 16):
        raise ValueError("short-copy fixture provenance mismatch")
    banned = {s.strip().lower() for s in forbidden}
    rows, codes, queries, prompts = [], set(), set(), set()
    for item in data["pairs"]:
        code, query, note = item["code"], item["query"], item["note"]
        qnorm = query.strip().lower()
        if code in codes or qnorm in queries or code in DIAGNOSTIC_WORDS:
            raise ValueError("duplicate or scored short-copy teaching")
        codes.add(code)
        queries.add(qnorm)
        a, b = item["positive"], item["control"]
        if (len(note) >= 40 or code not in note or "SIMULATED" not in note
                or len(a) != 2 or len(b) != 2
                or a[-1] != {"role": "user", "content": query} or b[-1] != a[-1]
                or a[0]["role"] != "system" or b[0]["role"] != "system"
                or a[0]["content"].replace("\n" + note, "") != b[0]["content"]
                or prompt(a).count(code) != 1 or code in prompt(b)
                or item["positive_answer"] != "The example identifier is " + code + "."
                or item["control_answer"] != "No identifier was provided."):
            raise ValueError("short-copy paired isolation failed")
        if qnorm in banned or screen(query, heldout_hashes):
            continue
        for arm, kind in (("positive", "browser_short_note"), ("control", "control_browser_short_note")):
            messages = item[arm]
            p = prompt(messages)
            if (p in prompts or hashlib.sha256(p.encode()).hexdigest() != item[arm+"_prompt_sha256"]
                    or item[arm+"_tokens"] > 448):
                raise ValueError("short-copy prompt hash, duplicate or token cap")
            prompts.add(p)
            rows.append({"mode":"chat", "source":source, "user":query,
                "assistant":item[arm+"_answer"], "served_shape":True, "talk_copy":True,
                "copy_kind":kind, "expected":code if arm=="positive" else "unknown",
                "messages":messages, "label":"SIMULATED",
                "browser_copy_provenance":{"browser_commit":data["browser_commit"],
                    "fixture_schema":data["schema"], "variant":"short_note",
                    "prompt_sha256":item[arm+"_prompt_sha256"],
                    "prompt_tokens":item[arm+"_tokens"]}})
    return rows
