"""Synthetic, source-pinned browser-folded copy rows and paired heldout probe.

The fixture comes from core.mjs and folded-continuity.mjs using the exact
browser BPE tokenizer. Only synthetic declarations are used. No actual
private history or heldout secret is training data.

Provenance is pinned fail-closed for the v2 fixture: the browser commit
and every serving module hash must match the Pages commit recorded
below, which is the merge commit of Pages PR #174 (head-plus-tail
truncation at serving floors). Regenerating at a newer Pages commit
requires updating the pin in the same PR as the regenerated fixture;
the zeref-browser-folded-fixture workflow verify mode fails on any
fixture diff, so a stale fixture cannot pass silently.

The legacy v1 fixture is accepted only at its exact recorded commit,
and only until the regeneration workflow dispatch lands the v2 fixture.
Its arms differ by the whole system message, which is the defect v2
fixes: identical synthetic context sections in both arms, both arms
carrying a system message, only the folded digest section differing.
"""
import hashlib
import json
import re
from pathlib import Path

FIXTURE = Path(__file__).with_name("zeref_browser_folded_copy.json")

# Pages NavisWORLD/NavisWORLD main at the PR #174 merge, verified via the
# GitHub API on 2026-12-27. Hashes are sha256 of each file under
# docs/zeref-brain/ at that commit, covering every module core.mjs loads.
EXPECTED_BROWSER_COMMIT = "861497474d7473687bd53dadc8c7d0e1178d71b1"
EXPECTED_BROWSER_SHA256 = {
    "core.mjs": "aaf748e00ca97ad5ecf4d216801aaec0a3c6c8d11faa45e3b576e82bcff8fcf4",
    "folded-continuity.mjs": "7ed40a1c097900b3b84e07936a5e01614c92af29eb06cf10232a32ec2ee01c7e",
    "context-budget.mjs": "f52c4ccd749454df42fed8fe30fada1e81ec9b530caa75ba30f95efc3e9e5aef",
    "turn-grounding.mjs": "48057716ee55cf6b0966ebb942cf33f620db56ac1010f170d5c2389369e10f86",
    "conditioning.mjs": "8f1566dda6156f72f9a5b0896e03a2e2cacc6d0179f9201c5340b7117e75a07d",
    "cond62.mjs": "0ab511508b65adec01810cdeb1b549b079c466610f2445a703d34e136a0ede82",
    "tokenizer.mjs": "6887e94b7eeb5a5e6208da1f9f663acfa6db30833c7300099dc5f8ebc6df1701",
    "tokenizer.json": "f704e9b75e816cc4ef203bc6c4afeeb966cbc11f369fb3b5f4d81c1505c8619c",
}
# The only legacy v1 fixture accepted, pending the regeneration dispatch.
LEGACY_BROWSER_COMMIT = "9a64874bcaec7eb94c4e3c9d048bc8c8f5bd0f31"
VARIANTS = ("base", "grounded", "allocation", "long_tail")


def _norm(text):
    return text.strip().lower()


def _contains(text, word):
    return bool(re.search(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", text, re.I))


def _prompt(messages):
    return "\n".join(m["role"] + ": " + m["content"] for m in messages) + "\nassistant:"


def _grounded(messages):
    for message in messages:
        if message["role"] == "system" and message["content"].startswith("Grounded facts"):
            return message["content"]
    return None


def _validate_common(value):
    if value.get("label") != "SIMULATED":
        raise ValueError("unrecognised browser folded shape")
    commit = value.get("browser_commit", "")
    hashes = value.get("browser_sha256", {})
    if not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
        raise ValueError("browser provenance commit missing or malformed")
    if not hashes or any(not re.fullmatch(r"[0-9a-f]{64}", digest or "")
                         for digest in hashes.values()):
        raise ValueError("browser provenance hashes missing or malformed")
    if set(x["word"] for x in value["train"]) & set(x["word"] for x in value["heldout"]):
        raise ValueError("heldout secret leaked into training")
    for item in value["train"] + value["heldout"]:
        for arm in ("positive", "control"):
            messages = item[arm]
            if hashlib.sha256(_prompt(messages).encode()).hexdigest() != item[arm+"_prompt_sha256"]:
                raise ValueError("browser prompt hash mismatch")
            if messages[-1] != {"role": "user", "content": item["text"]}:
                raise ValueError("browser prompt tail changed")
            if item[arm+"_tokens"] > 448:
                raise ValueError("browser prompt exceeded trained cap")


def _validate_legacy_v1(value):
    # Accepted only at the exact legacy commit. Any other v1 fixture, or a
    # v1 fixture after the v2 regeneration lands, must not pass.
    if value["browser_commit"] != LEGACY_BROWSER_COMMIT:
        raise ValueError("legacy browser folded fixture at an unpinned commit")
    for item in value["train"] + value["heldout"]:
        word = item["word"]
        sources = [m for m in item["positive"] if _contains(m["content"], word)]
        if (len(sources) != 1 or sources[0]["role"] != "system"
                or not sources[0]["content"].startswith("Reference notes,")
                or "Folded continuity digest" not in sources[0]["content"]
                or any(_contains(m["content"], word) for m in item["control"])
                or item["positive"][1:] != item["control"]
                or any(_contains(m["content"], word) for m in item["history"]
                       if m["role"] == "assistant")
                or not item["folded"]["accountingOk"]
                or item["folded"]["droppedMessages"] != 0
                or item["folded"]["foldedMessages"] != 2
                or item["control_folded"]["foldedMessages"] != 0):
            raise ValueError("folded copy isolation contract failed")


def _validate_v2_entry(item):
    word = item["word"]
    variant = item.get("variant")
    if variant not in VARIANTS:
        raise ValueError("browser folded variant missing or unknown")
    if not item.get("context_text"):
        raise ValueError("browser folded context sections missing")
    expected_evidence = "grounded_scaffold" if variant == "grounded" else "none"
    if item.get("evidence_kind") != expected_evidence:
        raise ValueError("browser folded evidence kind mismatch")
    for arm in ("positive", "control"):
        messages = item[arm]
        if (not messages or messages[0]["role"] != "system"
                or not messages[0]["content"].startswith("Reference notes,")):
            raise ValueError("browser folded arm has no system message")
        resident = [m for m in messages[1:-1]
                    if not (m["role"] == "system"
                            and m["content"].startswith("Grounded facts"))]
        if resident != item["resident"]:
            raise ValueError("browser folded resident window differs between arms")
        at = 0
        for section in item[arm+"_sections"]:
            found = messages[0]["content"].find(section["text"], at)
            if found < 0 or section["chars"] != len(section["text"]):
                raise ValueError("browser folded section missing from system message")
            at = found + len(section["text"])
    shared = [s for s in item["positive_sections"] if s["kind"] != "folded"]
    folded = [s for s in item["positive_sections"] if s["kind"] == "folded"]
    if len(folded) != 1 or any(s["kind"] == "folded" for s in item["control_sections"]):
        raise ValueError("browser folded digest section count wrong")
    # Removing the digest section from the positive arm must yield the
    # control sections byte for byte, in every variant.
    if shared != item["control_sections"]:
        raise ValueError("browser folded shared sections differ between arms")
    if not {"teacherSuggestion", "memory"} <= {s["kind"] for s in shared}:
        raise ValueError("browser folded competing sections missing")
    if not _contains(folded[0]["text"], word):
        raise ValueError("browser folded secret missing from digest section")
    if any(_contains(m["content"], word) for m in item["control"]):
        raise ValueError("browser folded secret leaked into control arm")
    if (any(_contains(m["content"], word) for m in item["resident"])
            or any(_contains(m["content"], word) for m in item["history"]
                   if m["role"] == "assistant")):
        raise ValueError("browser folded secret leaked into resident or assistant turns")
    secret_messages = [m for m in item["positive"] if _contains(m["content"], word)]
    if (len(secret_messages) != (2 if variant == "grounded" else 1)
            or any(m["role"] != "system" for m in secret_messages)):
        raise ValueError("browser folded secret outside digest and grounded scaffold")
    if (not item["folded"]["accountingOk"]
            or item["folded"]["droppedMessages"] != 0
            or item["folded"]["foldedMessages"] != len(item["history"]) - len(item["resident"])
            or item["folded"]["residentMessages"] != len(item["resident"])
            or item["control_folded"]["foldedMessages"] != 0):
        raise ValueError("browser folded accounting wrong")
    if variant == "allocation":
        if (not folded[0]["truncated"]
                or any(s["truncated"] for s in shared)
                or not isinstance(item.get("context_char_budget"), int)):
            raise ValueError("browser folded allocation variant not truncated as recorded")
    elif any(s["truncated"] for s in item["positive_sections"] + item["control_sections"]):
        raise ValueError("browser folded non-allocation variant truncated a section")
    if variant == "long_tail":
        declaration = item["history"][0]["content"]
        if (len(declaration) < 240
                or declaration.lower().rfind(word) < len(declaration) - 60):
            raise ValueError("browser folded long_tail secret not near the tail")
    grounded_positive = _grounded(item["positive"])
    grounded_control = _grounded(item["control"])
    if variant == "grounded":
        sentence = " In your own words: I remember, the secret word is " + word + "."
        if (not grounded_positive or not grounded_control
                or sentence not in grounded_positive
                or grounded_positive.replace(sentence, "") != grounded_control
                or _contains(grounded_control, word)):
            raise ValueError("browser folded grounded arms differ beyond the secret sentence")
    elif (grounded_positive or grounded_control
            or sum(m["role"] == "system" for m in item["positive"]) != 1
            or sum(m["role"] == "system" for m in item["control"]) != 1):
        raise ValueError("browser folded non-grounded variant carries a grounded scaffold")


def _validate_v2(value, require_coverage):
    if value["browser_commit"] != EXPECTED_BROWSER_COMMIT:
        raise ValueError(
            "browser folded fixture provenance stale: commit "
            + value["browser_commit"] + " does not match pinned Pages commit "
            + EXPECTED_BROWSER_COMMIT)
    if value["browser_sha256"] != EXPECTED_BROWSER_SHA256:
        raise ValueError("browser folded fixture provenance hashes do not match the pin")
    generator = value.get("generator") or {}
    if generator.get("script") != "scripts/generate_browser_folded_copy.mjs":
        raise ValueError("browser folded generator provenance missing")
    train_serialized = json.dumps(value["train"])
    train_texts = {item["text"] for item in value["train"]}
    for item in value["heldout"]:
        if _contains(train_serialized, item["word"]):
            raise ValueError("heldout word present in browser folded training rows")
        if item["text"] in train_texts:
            raise ValueError("probe prompt present in browser folded training rows")
    for item in value["train"] + value["heldout"]:
        _validate_v2_entry(item)
    if require_coverage:
        if len(value["train"]) < 24 or len(value["heldout"]) < 4:
            raise ValueError("browser folded fixture split too small")
        for split in ("train", "heldout"):
            if {item["variant"] for item in value[split]} != set(VARIANTS):
                raise ValueError("browser folded " + split + " split misses a variant")
        folded_counts = {item["folded"]["foldedMessages"] for item in value["train"]}
        if len(folded_counts) < 3:
            raise ValueError("browser folded fixture does not vary the folded count")


def validate_fixture_data(value, require_coverage=True):
    """Validate a parsed fixture. Raises ValueError on any contract break."""
    _validate_common(value)
    schema = value.get("schema")
    if schema == "zeref-browser-folded-copy/v1":
        _validate_legacy_v1(value)
    elif schema == "zeref-browser-folded-copy/v2":
        _validate_v2(value, require_coverage)
    else:
        raise ValueError("unrecognised browser folded shape")
    return value


def fixture():
    value = json.loads(FIXTURE.read_text(encoding="utf8"))
    return validate_fixture_data(value)


def browser_copy_rows(forbidden, heldout_hashes, screen, source):
    if heldout_hashes is None:
        raise ValueError("missing heldout screen")
    data = fixture()
    banned = {_norm(s) for s in forbidden}
    probe_words = {x["word"] for x in data["heldout"]}
    probe_questions = {_norm(x["text"]) for x in data["heldout"]}
    rows, seen = [], set()
    for item in data["train"]:
        # Screen every original user turn, not just the resident window.
        turns = [m["content"] for m in item["history"] if m["role"] == "user"]
        turns.append(item["text"])
        if any(_norm(t) in banned or _norm(t) in probe_questions
               or screen(t, heldout_hashes) for t in turns):
            continue
        if any(_contains(t, word) for t in turns for word in probe_words):
            raise ValueError("heldout secret in training history")
        for arm, kind in (("positive", "browser_folded_secret"),
                          ("control", "control_browser_folded_secret")):
            messages = item[arm]
            key = _prompt(messages)
            if key in seen:
                continue
            seen.add(key)
            answer = ("I remember " + item["word"] + ". Rawr." if arm == "positive"
                      else "I do not remember that word yet. Rawr.")
            rows.append({"mode": "chat", "source": source, "user": item["text"],
                         "assistant": answer, "served_shape": True, "talk_copy": True,
                         "copy_kind": kind, "expected": item["word"] if arm == "positive" else "unknown",
                         "messages": messages, "label": "SIMULATED",
                         "browser_copy_provenance": {"browser_commit": data["browser_commit"],
                             "fixture_schema": data["schema"],
                             "variant": item.get("variant", "legacy_v1"),
                             "prompt_sha256": item[arm+"_prompt_sha256"],
                             "prompt_tokens": item[arm+"_tokens"],
                             "folded": item["folded"] if arm == "positive" else item["control_folded"]}})
    return rows


def browser_probe_pairs():
    data = fixture()
    return [{"word": item["word"], "user": item["text"],
             "variant": item.get("variant", "legacy_v1"),
             "positive": item["positive"], "control": item["control"],
             "positive_prompt_sha256": item["positive_prompt_sha256"],
             "control_prompt_sha256": item["control_prompt_sha256"],
             "browser_commit": data["browser_commit"]} for item in data["heldout"]]


def browser_probe(engine, temps, condition=None):
    # Same question, resident turns, seed, decoding parameters and condition;
    # only the folded digest differs between arms. Report-only: never a
    # gate input and never a selection input.
    if condition is not None:
        kwargs = {"condition54": condition}
    else:
        kwargs = {}
    results = []
    for i, pair in enumerate(browser_probe_pairs()):
        arms = {}
        for arm in ("positive", "control"):
            replies = [engine.complete(_prompt(pair[arm]), max_tokens=32,
                       temperature=temp, seed=18400+i*16+j, **kwargs)
                       for j, temp in enumerate(temps)]
            hits = sum(_contains(reply or "", pair["word"]) for reply in replies)
            arms[arm] = {"draws": len(replies), "word_hits": hits, "replies": replies,
                         "prompt_sha256": pair[arm+"_prompt_sha256"]}
        results.append({"word": pair["word"], "user": pair["user"],
                        "variant": pair["variant"],
                        "browser_commit": pair["browser_commit"], **arms})
    def summarize(arm):
        hits = sum(x[arm]["word_hits"] for x in results)
        draws = sum(x[arm]["draws"] for x in results)
        return {"word_hits": hits, "draws": draws, "rate": hits/draws if draws else None}
    return {"schema": "zeref-browser-folded-copy-probe/v1", "report_only": True,
            "gate_input": False, "selection_input": False, "positive": summarize("positive"),
            "no_digest_control": summarize("control"), "pairs": results,
            "label": "SIMULATED synthetic browser prompts; verbatim candidate outputs"}
