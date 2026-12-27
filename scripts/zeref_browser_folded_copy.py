"""Synthetic, source-pinned browser-folded copy rows and paired heldout probe.

The fixture comes from core.mjs and folded-continuity.mjs using the exact
browser BPE tokenizer. Only synthetic declarations are used. No actual
private history or heldout secret is training data.
"""
import hashlib
import json
import re
from pathlib import Path

FIXTURE = Path(__file__).with_name("zeref_browser_folded_copy.json")


def _norm(text):
    return text.strip().lower()


def _contains(text, word):
    return bool(re.search(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", text, re.I))


def _prompt(messages):
    return "\n".join(m["role"] + ": " + m["content"] for m in messages) + "\nassistant:"


def fixture():
    value = json.loads(FIXTURE.read_text(encoding="utf8"))
    if value["schema"] != "zeref-browser-folded-copy/v1" or value["label"] != "SIMULATED":
        raise ValueError("unrecognised browser folded shape")
    if set(x["word"] for x in value["train"]) & set(x["word"] for x in value["heldout"]):
        raise ValueError("heldout secret leaked into training")
    for item in value["train"] + value["heldout"]:
        for arm in ("positive", "control"):
            messages = item[arm]
            if hashlib.sha256(_prompt(messages).encode()).hexdigest() != item[arm+"_prompt_sha256"]:
                raise ValueError("browser prompt hash mismatch")
            if messages[-1] != {"role":"user", "content":item["text"]}:
                raise ValueError("browser prompt tail changed")
            if item[arm+"_tokens"] > 448:
                raise ValueError("browser prompt exceeded trained cap")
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
    return value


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
            rows.append({"mode":"chat", "source":source, "user":item["text"],
                         "assistant":answer, "served_shape":True, "talk_copy":True,
                         "copy_kind":kind, "expected":item["word"] if arm == "positive" else "unknown",
                         "messages":messages, "label":"SIMULATED",
                         "browser_copy_provenance":{"browser_commit":data["browser_commit"],
                             "prompt_sha256":item[arm+"_prompt_sha256"],
                             "prompt_tokens":item[arm+"_tokens"],
                             "folded":item["folded"] if arm == "positive" else item["control_folded"]}})
    return rows


def browser_probe_pairs():
    data = fixture()
    return [{"word":item["word"], "user":item["text"],
             "positive":item["positive"], "control":item["control"],
             "positive_prompt_sha256":item["positive_prompt_sha256"],
             "control_prompt_sha256":item["control_prompt_sha256"],
             "browser_commit":data["browser_commit"]} for item in data["heldout"]]


def browser_probe(engine, temps, condition=None):
    # Same question, resident turns, seed, decoding parameters and condition;
    # only the folded digest differs between arms. No selection or gate use.
    if condition is not None:
        kwargs = {"condition54":condition}
    else:
        kwargs = {}
    results = []
    for i, pair in enumerate(browser_probe_pairs()):
        arms = {}
        for arm in ("positive", "control"):
            replies = [engine.complete(_prompt(pair[arm]), max_tokens=32,
                       temperature=temp, seed=18400+i*16+j, **kwargs)
                       for j,temp in enumerate(temps)]
            hits = sum(_contains(reply or "", pair["word"]) for reply in replies)
            arms[arm] = {"draws":len(replies), "word_hits":hits, "replies":replies,
                         "prompt_sha256":pair[arm+"_prompt_sha256"]}
        results.append({"word":pair["word"], "user":pair["user"],
                        "browser_commit":pair["browser_commit"], **arms})
    def summarize(arm):
        hits = sum(x[arm]["word_hits"] for x in results)
        draws = sum(x[arm]["draws"] for x in results)
        return {"word_hits":hits, "draws":draws, "rate":hits/draws if draws else None}
    return {"schema":"zeref-browser-folded-copy-probe/v1", "report_only":True,
            "gate_input":False, "selection_input":False, "positive":summarize("positive"),
            "no_digest_control":summarize("control"), "pairs":results,
            "label":"SIMULATED synthetic browser prompts; verbatim candidate outputs"}
