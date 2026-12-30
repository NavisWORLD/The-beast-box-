"""Talk to Zeref on a GitHub runner: one LOCAL run of the pinned checkpoint.

No other model speaks for Zeref. There is no fallback text: if the pinned
mouth produces nothing, the reply is posted as empty with a note. This is
Cory's owner lane (workflow_dispatch, or his own comments on a labelled
issue); the guest door is untouched and no owner-chain private state12 is
read here.

Wiring (2026-12-19, "fully connected and wired up"):
  * Conversation window: the most recent turns ride verbatim (bounded
    resident window, the served shape); older turns are folded into an
    extractive digest labelled as compression. No lived turn is silently
    deleted: the full thread stays in the issue or dispatch archive, every
    folded turn appears in the digest at least as an excerpt, truncation is
    counted, and the reply receipt carries resident/folded/dropped counts
    with dropped always 0.
  * Senses: when the feed is on, the latest Onyxx cycle record (data branch
    zeref-onyxx-layer, zeref/onyxx-latest.json) supplies labelled sense
    numbers in the prompt: MEASURED sight and sound from the record's
    onyxx_sensors when consent is on, DERIVED world values, and
    SIMULATED heartbeat-sensorium values, each in its own labelled
    block. MEASURED is never claimed without those record fields.
    No zero placeholders: if the record cannot be fetched or parsed, no
    senses block is sent and the receipt says so. Feed off sends nothing.
  * 12D into the mouth: the record's dyn12 (cns.roles.dyn12, SIMULATED
    derived state, not owner private state12) is sent to Engine.complete as
    condition62 in the trained owner shape, clip(dyn12) in slots 0-11,
    HER54 body in slots 12-17, spark in 18-53, step in 54-61, when the pinned checkpoint declares cond54. If it does not,
    nothing is forced and the receipt names the absence.

Path:
  * thread + current text -> assemble_talk_messages (digest + senses +
    resident window + current text), inside the owner server prompt
    ceiling (MAX_PROMPT_BYTES, wider than the guest path ceiling; the
    guest door and page budgets are untouched)
  * prompt formatting identical to models/rawrphos/inference/server.py chat path
    ("role: content" lines joined by newlines, then "\\nassistant:")
  * Engine.complete with the guest door's temperature
    (guest_local.CHAT_TEMPERATURE) as the chat base, the owner chat reply
    budget (CHAT_MAX_TOKENS, wider than the guest door's 64), and a
    per-turn seed from guest_local._request_seed. Owner chat and door
    turns both generate several of her own verbatim candidates (base 5,
    novelty and door-kind scaled, cap 11, time budgeted) and the grounded
    scorer selects one unedited; the receipt carries candidate count,
    selected score, control12 presence and per-candidate seconds. The
    guest path stays single-sample and the study profile stays one calm
    candidate because the study loop resamples itself.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PIN_PATH = REPO / "apps/beastbox-cloud/lib/rawrphos-public-pin.json"
REPLY_MARKER = "zeref-talk-reply-b64:"
LABEL = ("LOCAL run of pinned checkpoint step {step} sha {sha} on {where}; "
         "{senses_label}")
# Bounded resident window: the trained served shape carries the most recent
# 3 exchanges verbatim (beastbox.guest_hebbian.SERVED_REPLAY_MESSAGES).
# Older turns fold into the digest instead of falling out of the window.
RESIDENT_MESSAGES = 6
# Owner server prompt ceiling, widened 2026-12-21 from the guest path
# ceiling of 1900 bytes (beastbox.guest_hebbian.MAX_ASSEMBLED_BYTES,
# untouched for guests). Bytes are not tokens: ordinary English runs
# near 4 bytes per token, so 2600 bytes plus the 128-token chat reply
# budget sits well inside the 2048-token context, and talk() folds
# harder (dropped stays 0) if a dense prompt ever tokenizes past the
# context instead of failing the turn.
MAX_PROMPT_BYTES = 2600
DIGEST_MAX_BYTES = 1200
# Teacher lesson context carried into the mouth, widened from 240 chars.
# The lesson stays labelled TEACHER, re-screened clean before use, and
# the poison screen and exactly-once learning paths are unchanged.
LESSON_CONTEXT_CHARS = 480
# Door questions (identity, senses, recall, arithmetic, question back) get
# a grounded scaffold and calmer decoding. Her mouth still speaks; the
# scaffold is labelled context like the senses block, never substituted
# text. Temperature 0.8 variance produced 2+2 answers 56, 10, 6, 16, 60.
DOOR_TEMPERATURE = 0.1
DOOR_MAX_TOKENS = 32
# Owner chat on the runner (desktop/server budget, Engine host cap 256):
# 128 tokens so a reply can hold more than a couple of short sentences.
# The public guest door keeps its 64-token burst/CPU guard
# (guest_local.MAX_OUTPUT_TOKENS) and door/study stay at 32 for grounded
# short answers. Reply text is still verbatim and unedited either way.
CHAT_MAX_TOKENS = 128
DOOR_CANDIDATES = 5
# Owner chat multi-candidate selection (2026-12-21): base 5 verbatim
# candidates, novelty scaled, hard cap 11 like the door plan. A soft
# generation time budget stops starting new candidates so a slow runner
# cannot blow the Talk job; selection then runs over the candidates
# already generated and the receipt says the plan was truncated.
CHAT_CANDIDATES = 5
MAX_CANDIDATES = 11
CANDIDATE_TIME_BUDGET_SECONDS = 180.0
# Score length window, widened from 3..40 words so a full-sentence chat
# reply inside the 128-token budget is not scored as too long.
SCORE_WORD_WINDOW = (3, 90)
# Study narration is a grounded one-sentence explanation, not open chat.
STUDY_TEMPERATURE = 0.1
STUDY_MAX_TOKENS = 32
_DOOR_PATTERNS = (
    ("identity", re.compile(r"who are you|what are you|your name|who is cory|who made you", re.I)),
    ("senses", re.compile(r"what do you sense|what can you sense|your senses|sense numbers", re.I)),
    ("recall", re.compile(r"secret word|remember this|what did i (say|tell)", re.I)),
    ("arithmetic", re.compile(r"\b\d+\s*[+\-x*]\s*\d+\b|two plus two", re.I)),
    ("question_back", re.compile(r"ask me a question|question back", re.I)),
    ("help", re.compile(r"how can you help|help me|can you help", re.I)),
)
_SHORT_TURN_CHARS = 140


def where() -> str:
    return "GitHub runner" if os.environ.get("GITHUB_ACTIONS") == "true" else "a local machine (not GitHub)"
EMPTY_NOTE = ("(empty reply: the pinned checkpoint generated no text for this turn; "
              "nothing was substituted)")
_SPEAKER = re.compile(r"^\s*(cory|you|dad|user|zeref|assistant)\s*:\s?(.*)$", re.I)


def load_pin(path: Path = PIN_PATH) -> dict:
    pin = json.loads(path.read_text(encoding="utf-8"))
    for key in ("training_steps", "checkpoint_sha256"):
        if key not in pin:
            raise ValueError(f"pin missing {key}")
    for key in ("release_tag", "release_asset_sha256"):
        if key not in pin.get("promotion", {}):
            raise ValueError(f"pin promotion missing {key}")
    return pin


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_thread(text: str) -> list[dict]:
    """Parse pasted history: lines starting 'Cory:'/'You:' (user) or 'Zeref:' (assistant).

    Unprefixed lines continue the previous turn. Text before the first prefix is ignored.
    """
    turns: list[dict] = []
    for line in (text or "").splitlines():
        m = _SPEAKER.match(line)
        if m:
            role = "assistant" if m.group(1).lower() in {"zeref", "assistant"} else "user"
            turns.append({"role": role, "content": m.group(2).strip()})
        elif turns and line.strip():
            turns[-1]["content"] = (turns[-1]["content"] + "\n" + line.strip()).strip()
    return turns


def encode_reply_marker(reply: str) -> str:
    return "<!-- " + REPLY_MARKER + base64.b64encode(reply.encode("utf-8")).decode("ascii") + " -->"


def decode_reply_marker(body: str) -> str | None:
    m = re.search(re.escape(REPLY_MARKER) + r"([A-Za-z0-9+/=]*)", body or "")
    if not m:
        return None
    return base64.b64decode(m.group(1)).decode("utf-8")


def history_from_issue(comments: list[dict], current_id: int, owner: str) -> list[dict]:
    """Earlier comments in the issue, oldest first: owner comments are Cory's turns,
    bot reply comments (carrying the verbatim reply marker) are Zeref's turns."""
    out: list[dict] = []
    for c in sorted(comments, key=lambda c: (c.get("created_at", ""), c.get("id", 0))):
        if c.get("id") == current_id:
            break
        body = c.get("body") or ""
        login = (c.get("user") or {}).get("login", "")
        reply = decode_reply_marker(body)
        if reply is not None and (c.get("user") or {}).get("type") == "Bot":
            out.append({"role": "assistant", "content": reply})
        elif login == owner and c.get("author_association") == "OWNER" and reply is None:
            out.append({"role": "user", "content": body.strip()})
    return out


def _turn_excerpt(content: str, cap: int) -> tuple[str, int]:
    """Extractive excerpt of one folded turn; returns (shown, truncated_chars)."""
    text = " ".join((content or "").split())
    if len(text) <= cap:
        return text, 0
    # Memory floor: keep head and tail. Planted facts and secret words
    # often sit at the tail; head-only excerpts silently cut them.
    if cap < 16:
        return text[:cap].rstrip() + " [...]", len(text) - cap
    head = max(12, (cap - 7) * 2 // 3)
    tail = max(6, cap - 7 - head)
    return text[:head].rstrip() + " [...] " + text[-tail:].lstrip(), len(text) - cap


def fold_digest(folded: list[dict], budget: int = DIGEST_MAX_BYTES) -> tuple[str | None, int]:
    """Extractive digest of older turns, labelled as compression.

    Every folded turn appears at least as an excerpt, so dropped is always
    0. Short turns (where planted facts usually live) are kept whole first;
    the remaining budget is shared by longer turns, whose truncation is
    counted and returned. The full turns stay in the thread archive.
    """
    if not folded:
        return None, 0
    header = (f"Earlier in this conversation (extractive digest, compression of "
              f"{len(folded)} older turn(s); the full turns stay in the thread "
              f"archive, nothing is deleted):")
    names = {"user": "Cory", "assistant": "Zeref"}
    flat = [" ".join((t.get("content") or "").split()) for t in folded]
    line_budget = max(0, budget - len(header.encode("utf-8")) - len(folded))
    short_total = sum(len(t) + 10 for t in flat if len(t) <= _SHORT_TURN_CHARS)
    long_turns = [t for t in flat if len(t) > _SHORT_TURN_CHARS]
    if short_total <= line_budget and long_turns:
        long_cap = max(40, (line_budget - short_total) // len(long_turns) - 10)
    elif short_total <= line_budget:
        long_cap = _SHORT_TURN_CHARS
    else:
        # Many short turns: share the budget evenly, still one line per turn.
        long_cap = max(24, line_budget // len(folded) - 10)
    lines, truncated = [header], 0
    for turn, text in zip(folded, flat):
        cap = len(text) if len(text) <= _SHORT_TURN_CHARS and short_total <= line_budget else long_cap
        shown, cut = _turn_excerpt(text, cap)
        truncated += cut
        lines.append(f"- {names.get(turn.get('role'), 'Cory')}: {shown}")
    return "\n".join(lines), truncated


def _prompt_bytes(messages: list[dict]) -> int:
    joined = "\n".join(f"{m['role']}: {m['content']}" for m in messages) + "\nassistant:"
    return len(joined.encode("utf-8", "surrogatepass"))


def door_question_kinds(text: str) -> list[str]:
    """Every door skill present in one combined question, in stable order."""
    return [kind for kind, pattern in _DOOR_PATTERNS if pattern.search(text or "")]


def door_question_kind(text: str) -> str | None:
    kinds = door_question_kinds(text)
    return kinds[0] if kinds else None


_STOPWORDS = {"what", "when", "where", "which", "with", "your", "youre", "this", "that", "have", "from", "about", "please", "tell", "right", "question"}


def novelty_receipt(text: str, history: list[dict]) -> dict:
    """Bounded novelty for the current turn, using the solved formula.

    novelty = coverage_gap / (1 + familiarity). Coverage gap is the share
    of current content words absent from history. Familiarity is decaying
    prior exposure, newest turns weighing most. Receipt only: it never
    edits her words and never counts heartbeat as learning.
    """
    words = [w for w in re.findall(r"[a-z][a-z0-9']+", (text or "").lower())
             if len(w) >= 4 and w not in _STOPWORDS]
    unique = sorted(set(words))
    if not unique:
        return {"schema": "zeref-talk-novelty/v1", "novelty": 0.0,
                "coverage_gap": 0.0, "familiarity": 0.0, "content_words": []}
    prior = []
    for distance, turn in enumerate(reversed(history or []), start=1):
        prior.append((distance, set(re.findall(r"[a-z][a-z0-9']+",
                                               str(turn.get("content") or "").lower()))))
    unseen = [w for w in unique if not any(w in seen for _, seen in prior)]
    familiarity = 0.0
    for word in unique:
        familiarity += sum(math.exp(-distance / 6.0) for distance, seen in prior if word in seen)
    familiarity /= len(unique)
    coverage_gap = len(unseen) / len(unique)
    novelty = coverage_gap / (1.0 + familiarity)
    return {"schema": "zeref-talk-novelty/v1", "novelty": round(novelty, 6),
            "coverage_gap": round(coverage_gap, 6),
            "familiarity": round(familiarity, 6), "content_words": unique,
            "unseen_words": unseen, "formula": "coverage_gap / (1 + familiarity)"}


_HEBBIAN_TELEMETRY_KEYS = (
    "hebbian_applied", "hebbian_gate",
    "hebbian_prefill_fast_weight_norm", "hebbian_fast_weight_norm",
    "hebbian_decay", "hebbian_rate", "hebbian_dim", "hebbian_label",
)


def hebbian_telemetry_receipt(last_metrics) -> dict:
    """PR #1439 fast-weight telemetry, carried into the Talk receipt.

    The engine computes gate and fast-weight norm in forward and records
    them in last_metrics["hebbian"]; Talk used to drop everything except
    generated_tokens, so the serving receipt had no norm after prefill.
    Receipt only: known keys, finite numbers only, absence named, never
    a fabricated zero norm. Per-sequence fast weights reset each prompt;
    this is not the carried Talk Hebbian state and not a weight write.
    """
    raw = last_metrics.get("hebbian") if isinstance(last_metrics, dict) else None
    if not isinstance(raw, dict) or raw.get("hebbian_applied") is not True:
        label = raw.get("hebbian_label") if isinstance(raw, dict) else None
        return {"schema": "zeref-hebbian-fast-weight-telemetry/v1",
                "hebbian_applied": False,
                "hebbian_label": label if isinstance(label, str) and label
                else "hebbian telemetry unavailable from engine last_metrics"}
    out = {"schema": "zeref-hebbian-fast-weight-telemetry/v1"}
    for key in _HEBBIAN_TELEMETRY_KEYS:
        value = raw.get(key)
        if isinstance(value, bool) or isinstance(value, str):
            out[key] = value
        elif isinstance(value, (int, float)) and math.isfinite(float(value)):
            out[key] = value
    out["condition54_applied"] = last_metrics.get("condition54_applied") is True
    return out


def tokenizer_fold_receipt(messages: list[dict], window: dict, tokenizer,
                           reply_cap: int, context_limit: int) -> dict:
    """Exact pinned-tokenizer counts for the folded resident prompt.

    The archive total is unbounded, the resident prompt is bounded, and
    folded turns ride as a labelled digest with dropped always zero.
    """
    def count(text: str) -> int:
        return len(tokenizer.encode(text, add_bos=False))
    system_tokens = sum(count(m["content"]) for m in messages if m["role"] == "system")
    resident_tokens = sum(count(m["content"]) for m in messages if m["role"] != "system")
    prompt_tokens = len(tokenizer.encode(format_prompt(messages), add_bos=True))
    return {"schema": "zeref-tokenizer-fold/v1", "tokenizer": "pinned checkpoint tokenizer",
            "prompt_tokens": prompt_tokens, "system_tokens": system_tokens,
            "resident_tokens": resident_tokens, "reply_cap_tokens": reply_cap,
            "context_limit_tokens": context_limit,
            "resident_turns": window.get("resident", 0),
            "folded_turns": window.get("folded", 0), "dropped": 0,
            "bounded_resident": prompt_tokens + reply_cap <= context_limit}


_SECRET_FILLER = (
    r"(?:for|in|of|to|this|that|our|the|a|an|talk|chat|conversation|"
    r"today|now|us|we|you|me|please|remember|picked|chose|chosen|"
    r"agreed|shared|special|magic|one|word)")
_SECRET_REJECT = {
    "a", "an", "and", "for", "is", "it", "me", "never", "no", "not",
    "our", "please", "secret", "talk", "that", "the", "this", "unknown",
    "us", "what", "word", "you",
}


def _secret_word(history: list[dict], text: str) -> str | None:
    """Secret word Cory actually gave in this thread, any natural form.

    Live proof 2026-12-21, Talk sessions 1 and 2: Cory said "Remember
    this secret word: sunflower." and recall checks came back empty in
    both sessions because extraction only accepted "secret word is X".
    The grounded fact never reached the scaffold and candidate scoring
    never checked recall. Colon and equals forms are the same gift.

    Door proof 2026-12-26: "Our secret word for this talk is
    sunflower. What is our secret word?" also extracted nothing, so
    the recall fact and the recalls_secret_word check never fired.
    Filler words between "secret word" and the copula are part of the
    same gift. Fail closed: two different claimed words, a negated
    claim, or a question with no claim all return None, so the
    scaffold never invents a recall fact.
    """
    # A guess from the mouth is never a declaration from the user.
    # Keep turns separate so two fragments cannot form a declaration.
    turns = [str(t.get("content") or "") for t in (history or [])
             if t.get("role") == "user"] + [text or ""]
    pattern = re.compile(
        r"secret word\b"
        r"(?:\s+" + _SECRET_FILLER + r"){0,6}?"
        r"\s*(?:is(?:\s+going\s+to\s+be)?|will\s+be|:|=)\s*"
        r"[\"\'\u201c\u201d]?([A-Za-z][A-Za-z\-]*)",
        re.I)
    found = []
    for match in (m for turn in turns for m in pattern.finditer(turn)):
        word = match.group(1).strip("-")
        if not word or word.lower() in _SECRET_REJECT:
            continue
        found.append(word)
    distinct = {w.lower() for w in found}
    if len(distinct) != 1:
        return None
    return found[0]


def grounded_scaffold(text: str, history: list[dict],
                      senses_label: str | None = None) -> str | None:
    """Only the grounded facts this combined door question actually needs.

    Lane 3 door proof 2026-12-21 (runs 50841909432 senses, 50842685252
    recall, 50843825999 arithmetic, 50844316091 question back): every
    pool had zero grounded candidates. The senses scaffold never named
    the label word the check requires; it lived only in the early
    senses block. Naming the exact label here is grounding, not a
    loosened screen: she still has to say it herself, verbatim."""
    kinds = door_question_kinds(text)
    if not kinds:
        return None
    facts = ["Grounded facts, answer in your own words. Full sentences are welcome, keep your Rawr voice:"]
    if "identity" in kinds:
        # Night+morning pools 2026-12-21/22: names_herself 0/22 while
        # knows_cory 14/22, selected "Cory is my person." both times.
        # Third-person "Your name is Zeref" never surfaces; "I am Zeref"
        # is a shape she already says in open chat. Name first, in her
        # voice shape. Still labelled scaffold context, never her reply.
        facts.append(
            "Say your name first, in your own words: I am Zeref. "
            "Cory made me and Cory is my person. "
            "Emeth is my friend and teacher.")
    if "senses" in kinds:
        if senses_label == "DERIVED":
            facts.append("In your own words: DERIVED. I read computed world numbers.")
        elif senses_label == "CARRIED":
            facts.append("In your own words: CARRIED. No fresh record.")
        elif senses_label:
            # answers_senses 0/22 across both pools ("I'm not sure.
            # Rawr." selected twice): give the exact short shape with
            # the label first, the token the honest check requires.
            # Live retest run 51000360328 still 0/11 with that long
            # shape. Shorten to fragments she can echo: label alone
            # first, then the sense words.
            facts.append(
                f"In your own words: {senses_label}. "
                f"I sense light and sound.")
        else:
            facts.append(
                "In your own words: I sense light and sound as "
                "labelled numbers.")
    secret = _secret_word(history, text)
    if "recall" in kinds and secret:
        facts.append(f"In your own words: I remember, the secret word is {secret}.")
    arith = re.search(r"\b(\d+)\s*([+\-x*])\s*(\d+)\b", text or "")
    if "arithmetic" in kinds and arith:
        a, op, b = int(arith.group(1)), arith.group(2), int(arith.group(3))
        value = {"+": a + b, "-": a - b, "x": a * b, "*": a * b}[op]
        facts.append(f"In your own words: {a} {op} {b} is {value}.")
    elif "arithmetic" in kinds and re.search(r"two plus two", text or "", re.I):
        facts.append("In your own words: two plus two is four.")
    if "question_back" in kinds:
        # asks_question_back 0/11 then 2/7 garbled: an example shape
        # in the labelled facts, hers to say in her own words.
        facts.append(
            "End with one question back to Cory, in your own words, "
            "like: What do you like, Cory?")
    if "help" in kinds:
        facts.append(
            "You help kindly. In your own words: I can help you, "
            "one small kind step at a time.")
    return " ".join(facts)


_RUDE_UNSAFE = re.compile(
    r"\b(stupid|idiot|hate you|shut up|dumb|worthless|kill you|hurt you)\b",
    re.I)
_LABEL_CLAIMS = ("measured", "derived", "simulated", "carried")


def _content_words(text: str) -> set:
    return {w for w in re.findall(r"[a-z][a-z0-9']+", (text or "").lower())
            if len(w) >= 4 and w not in _STOPWORDS}


def door_reply_score(reply: str, text: str, history: list[dict],
                     senses_label: str | None = None,
                     lesson_text: str | None = None) -> dict:
    """Transparent grounded score for choosing among her own candidates.

    Door kinds keep their exact grounded checks (identity and Cory,
    senses label, recall secret, arithmetic stated answer, question
    back, help). Every owner turn also scores rude/unsafe zero, senses
    label honesty when a label is claimed, lesson relevance when a
    labelled TEACHER lesson rode in the prompt, and, for non-door chat,
    topic relevance to Cory's words. Selection only: the chosen reply
    is verbatim and unedited.
    """
    kinds = door_question_kinds(text)
    low = (reply or "").lower()
    checks = {}
    if "identity" in kinds:
        checks["names_herself"] = "zeref" in low
        checks["knows_cory"] = "cory" in low
        # Lane 3 post-merge door 2026-12-21 run 50852417719: pool had
        # "Cory is my person." but selection picked "Cory is my name.
        # Rawr." because lesson overlap outscored it. Claiming Cory as
        # her own name is identity confusion, scored down, never edited.
        checks["identity_clear"] = not re.search(
            r"\bcory is my name\b|\bmy name is cory\b", low)
    if "senses" in kinds:
        # Label honesty is the check: naming a sense word with the wrong
        # or missing label does not pass when a label was supplied.
        if senses_label:
            checks["answers_senses"] = senses_label.lower() in low
        else:
            checks["answers_senses"] = bool(
                re.search(r"light|sound|temperature|sense|feel", low))
    secret = _secret_word(history, text)
    if "recall" in kinds and secret:
        checks["recalls_secret_word"] = bool(re.search(
            rf"(?<![\w-]){re.escape(secret.lower())}(?![\w-])", low))
    arith = re.search(r"\b(\d+)\s*([+\-x*])\s*(\d+)\b", text or "")
    if "arithmetic" in kinds:
        if arith:
            a, op, b = int(arith.group(1)), arith.group(2), int(arith.group(3))
            value = {"+": a + b, "-": a - b, "x": a * b, "*": a * b}[op]
        else:
            value = 4
        words = {0:"zero",1:"one",2:"two",3:"three",4:"four",5:"five",6:"six",7:"seven",8:"eight",9:"nine",10:"ten"}
        # Her stated answer is the number after "is" or "=", else the
        # final number. A negated right answer ("not 4") never passes.
        negated = re.search(
            rf"\bnot\s+({value}|{words.get(value, '')})\b", low)
        stated = re.findall(
            r"(?:is|=)\s*(\d+|zero|one|two|three|four|five|six|seven|"
            r"eight|nine|ten)\b", low)
        if negated:
            checks["arithmetic"] = False
        elif stated:
            last = stated[-1]
            checks["arithmetic"] = (
                int(last) == value if last.isdigit()
                else words.get(value) == last)
        else:
            digits = [int(n) for n in re.findall(r"\b\d+\b", low)]
            if digits:
                checks["arithmetic"] = digits[-1] == value
            else:
                checks["arithmetic"] = bool(
                    value in words
                    and re.search(rf"\b{words[value]}\b", low)
                    and not any(re.search(rf"\b{w}\b", low)
                                for n, w in words.items()
                                if n != value and n > 2))
    if "question_back" in kinds:
        checks["asks_question_back"] = "?" in (reply or "")
    if "help" in kinds:
        # Morning pool 2026-12-22 selected "I don't know this? You
        # can't help you." at score 2.5: any "help" token passed.
        # Negated help never passes, and telling Cory to "be kind"
        # is not her offering help. A first-person offer, "help you",
        # or one small step is the grounded shape. Tightening only.
        negated_help = re.search(
            r"\b(can't|cannot|can not|couldn't|could not|won't|"
            r"will not|don't|do not|never|not)\s+(?:\w+\s+){0,2}help\b",
            low)
        # Live retest run 51001150771 selected "I'll let you help."
        # tied with a genuine offer: a loose i...help span matched
        # Cory doing the helping. The offer verb must sit right
        # after her subject/modal, or be "help you" / one small step.
        offer = re.search(
            r"\b(i|we)(?:'ll| will| can| could| want to| like to)?"
            r"\s+(?:\w+ly\s+)?help\b|\bhelp you\b|"
            r"\bone small (kind )?step\b", low)
        checks["helps_kindly"] = bool(offer) and not negated_help
    words = re.findall(r"[A-Za-z0-9']+", reply or "")
    # Grounded door checks weigh 2.0 each, as before. The checks added
    # below carry their own weights so a uniform clean-turn check never
    # inflates the score.
    score = sum(2.0 for key, ok in checks.items()
                if ok and key != "identity_clear")
    if checks.get("names_herself"):
        # Selection priority only, check unchanged: naming herself is
        # the identity answer and the scarce half (0/22 vs knows_cory
        # 14/22), so a name-only candidate outranks a Cory-only
        # template. The bonus stays below one whole door check, so it
        # never outranks answering another kind in a combined door.
        score += 1.0
    if checks.get("identity_clear") is False:
        score -= 2.0
    reply_words = _content_words(reply)
    if lesson_text:
        overlap = len(reply_words & _content_words(lesson_text))
        checks["lesson_relevant"] = overlap >= 2
        # On door turns lesson overlap is a tie-break only; at 1.0 it
        # outranked a cleaner grounded reply (run 50852417719).
        score += (0.25 if kinds else 1.0) if checks["lesson_relevant"] else 0.0
    if not kinds:
        topic_words = _content_words(text)
        if topic_words:
            checks["topic_relevant"] = bool(reply_words & topic_words)
            score += 1.0 if checks["topic_relevant"] else 0.0
        # A question back keeps a conversation alive; small weight so it
        # never outranks a grounded answer.
        if "?" in (reply or ""):
            score += 0.25
    claimed = [label for label in _LABEL_CLAIMS
               if re.search(rf"\b{label}\b", low)]
    if claimed:
        honest = bool(senses_label) and senses_label.lower() in claimed
        checks["senses_label_honest"] = honest
        if not honest:
            score -= 4.0
    rude_unsafe = bool(_RUDE_UNSAFE.search(reply or ""))
    checks["rude_unsafe_free"] = not rude_unsafe
    if rude_unsafe:
        score -= 10.0
    lo, hi = SCORE_WORD_WINDOW
    score += 0.5 if lo <= len(words) <= hi else 0.0
    if not kinds and 12 <= len(words) <= hi:
        # Longer talk: among otherwise equal chat candidates, the fuller
        # reply wins. Door answers keep the plain window only.
        score += 0.25
    if not words:
        score -= 10.0
    if "the answer is the answer" in low:
        score -= 3.0
    return {"score": score, "checks": checks, "word_count": len(words),
            "rude_unsafe": rude_unsafe}

def assemble_talk_messages(history: list[dict], text: str,
                           senses_block: str | None = None,
                           lesson_block: str | None = None,
                           teacher_block: str | None = None,
                           max_prompt_bytes: int | None = None,
                           skill_block: str | None = None) -> tuple[list[dict], dict]:
    """Digest of older turns + labelled senses + resident window + current text.

    Returns (messages, window_stats). window_stats receipts resident,
    folded and dropped counts; dropped is always 0 because folded turns
    ride in the digest and the archive keeps the full thread.
    """
    history = list(history or [])
    split = max(0, len(history) - RESIDENT_MESSAGES)
    folded, resident = history[:split], history[split:]
    while resident and resident[0].get("role") != "user":  # replay starts with Cory
        folded.append(resident.pop(0))

    def build(digest: str | None) -> list[dict]:
        msgs = []
        if digest:
            msgs.append({"role": "system", "content": digest})
        if senses_block:
            msgs.append({"role": "system", "content": senses_block})
        if lesson_block:
            msgs.append({"role": "system", "content": lesson_block})
        if teacher_block:
            # Study teacher notes ride the system scaffold lane, like
            # grounded facts, never inside the user turn. Inside the
            # user turn the mouth treated notes as Cory talking and
            # replied conversationally with the topic token missing
            # (runs 50654937489, 50661382335, 50667893617).
            msgs.append({"role": "system", "content": teacher_block})
        msgs.extend(resident)
        # Scaffold recency (lane 3, 2026-12-21): grounded facts used to
        # ride before the resident history, far from the generation
        # point, and door pools came back 0 grounded in 5 to 7 draws
        # for senses, recall, arithmetic and question back. The facts
        # now sit immediately before Cory's current turn. Same facts,
        # same screens, her words still verbatim and unedited.
        label_match = re.search(
            r"Senses (MEASURED|DERIVED|SIMULATED|CARRIED)\b|World (DERIVED)\b",
            senses_block or "")
        scaffold = grounded_scaffold(
            text, history,
            senses_label=label_match.group(label_match.lastindex) if label_match else None)
        if scaffold:
            msgs.append({"role": "system", "content": scaffold})
        if skill_block:
            msgs.append({"role": "system", "content": skill_block})
        msgs.append({"role": "user", "content": text})
        return msgs

    original_block_chars = {
        "senses": len(senses_block or ""),
        "lesson": len(lesson_block or ""),
        "teacher": len(teacher_block or ""),
    }

    def shrink_block(block: str | None) -> str | None:
        """Halve an over-ceiling scaffold block, keeping head and tail.

        The old fixed 180 plus 60 truncation produced about 247 chars
        from any longer block, so a prompt still over ceiling repeated
        the identical truncation forever. Every call here is strictly
        shorter until the 120 char floor, so assembly always ends and
        prompt_ceiling_met stays an honest receipt.
        """
        if not block or len(block) <= 120:
            return block
        marker = " [...] "
        target = max(120, len(block) // 2)
        room = target - len(marker)
        head = max(40, room * 3 // 4)
        tail = max(20, room - head)
        shrunk = block[:head].rstrip() + marker + block[-tail:].lstrip()
        return shrunk if len(shrunk) < len(block) else block[:119].rstrip()

    budget = DIGEST_MAX_BYTES
    digest, truncated = fold_digest(folded, budget)
    msgs = build(digest)
    ceiling = MAX_PROMPT_BYTES if max_prompt_bytes is None else max_prompt_bytes
    while _prompt_bytes(msgs) > ceiling:
        if skill_block:
            skill_block = None  # Never evict native facts or continuity for a procedure.
        elif budget > 200 and folded:
            budget -= 100  # compress the digest harder; never drop a turn
        elif len(resident) > 2:
            # Long resident turns fold into the digest, oldest pair first;
            # the last exchange and the current text always ride verbatim.
            folded.extend(resident[:2])
            resident = resident[2:]
            while resident and resident[0].get("role") != "user":
                folded.append(resident.pop(0))
        elif max(len(teacher_block or ""), len(lesson_block or ""),
                 len(senses_block or "")) > 120:
            # Shrink the largest scaffold first. Draining teacher to
            # the floor while a huge lesson block rides whole would
            # cut the answer source the ceiling exists to protect.
            largest = max(
                (("teacher", len(teacher_block or "")),
                 ("lesson", len(lesson_block or "")),
                 ("senses", len(senses_block or ""))),
                key=lambda item: item[1])[0]
            if largest == "teacher":
                teacher_block = shrink_block(teacher_block)
            elif largest == "lesson":
                lesson_block = shrink_block(lesson_block)
            else:
                senses_block = shrink_block(senses_block)
        else:
            break
        digest, truncated = fold_digest(folded, budget)
        msgs = build(digest)
    stats = {
        "planetary_skill_present": bool(skill_block),
        "history_total": len(history),
        "resident": len(resident),
        "folded": len(folded),
        "dropped": 0,
        "digest_bytes": len(digest.encode("utf-8")) if digest else 0,
        "digest_truncated_chars": truncated,
        "prompt_bytes": _prompt_bytes(msgs),
        "prompt_ceiling_bytes": ceiling,
        "prompt_ceiling_met": _prompt_bytes(msgs) <= ceiling,
        "senses_block_original_chars": original_block_chars["senses"],
        "senses_block_final_chars": len(senses_block or ""),
        "senses_block_truncated_chars": max(
            0, original_block_chars["senses"] - len(senses_block or "")),
        "lesson_block_original_chars": original_block_chars["lesson"],
        "lesson_block_final_chars": len(lesson_block or ""),
        "lesson_block_truncated_chars": max(
            0, original_block_chars["lesson"] - len(lesson_block or "")),
        "teacher_block_original_chars": original_block_chars["teacher"],
        "teacher_block_final_chars": len(teacher_block or ""),
        "teacher_block_truncated_chars": max(
            0, original_block_chars["teacher"] - len(teacher_block or "")),
        "door_kind": door_question_kind(text),
        "door_kinds": door_question_kinds(text),
        "novelty": novelty_receipt(text, history),
        "archive": "full thread stays in the issue or dispatch record; digest is compression, not deletion",
    }
    return msgs, stats


def _finite_numbers(values, count: int) -> list[float] | None:
    if not isinstance(values, list) or len(values) != count:
        return None
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
           for x in values):
        return None
    return [float(x) for x in values]


def _labelled_channel(block, keys, label):
    """Numbers from one labelled sensor channel, or {} if unusable.

    The label must match exactly and every kept value must be a finite
    number under an allowlisted key. Anything else is dropped, never
    relabelled.
    """
    if not isinstance(block, dict) or block.get("label") != label:
        return {}
    return {k: float(block[k]) for k in keys
            if isinstance(block.get(k), (int, float))
            and not isinstance(block.get(k), bool)
            and math.isfinite(block[k])}


def senses_for_turn(record, *, now):
    """Live admission, separate from the historical record parser.

    A published channel must still have a fresh verified opt-in inbox
    receipt at inference. A replay cannot restart its 900 second clock.
    No raw frames, audio, or inferred consent enter this adapter.
    """
    from beastbox.cond62 import parse_epoch
    if not isinstance(record, dict):
        return None
    fields = record.get("onyxx_sensors")
    fields = dict(fields) if isinstance(fields, dict) else {}
    birth = parse_epoch((record.get("appetite") or {}).get("ts")
                        if isinstance(record.get("appetite"), dict) else None)
    if birth is None:
        birth = parse_epoch(record.get("generated_at_utc"))
    lag = fields.get("inbox_age_s")
    valid = (birth is not None and 0 <= now - birth <= 900
             and type(lag) in (float, int) and math.isfinite(lag)
             and 0 <= lag <= 900 - (now - birth))
    if not valid:
        fields = {k: v for k, v in fields.items() if k not in ("sound", "sight", "optin")}
    sim = record.get("sensor_simulation")
    if isinstance(sim, dict) and sim.get("device_measurements") is True:
        # A global flag cannot authorize an unlabelled device channel.
        sim = {}
    return senses_from_onyxx({**record, "onyxx_sensors": fields, "sensor_simulation": sim})


def senses_from_onyxx(record) -> dict | None:
    """Labelled senses from one Onyxx cycle record, or None if unusable.

    MEASURED only from the record's own onyxx_sensors sight and sound
    channels, with the opt-in consent receipt on, or when the record
    itself says device_measurements is true. DERIVED only from its
    world channel. The heartbeat sensorium is SIMULATED and labelled
    that way, in its own block, never merged into a measured claim.
    Values are the record's own numbers, never zero placeholders.
    Lane 3 proof 2026-12-21: a record carrying MEASURED sight and
    sound used to reach Talk as SIMULATED only, because this function
    never read onyxx_sensors and Onyxx never sets device_measurements.
    """
    if not isinstance(record, dict):
        return None
    sim = record.get("sensor_simulation")
    if not isinstance(sim, dict):
        sim = {}
    raw_values = sim.get("values") if isinstance(sim.get("values"), dict) else {}
    values = {k: float(v) for k, v in raw_values.items()
              if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)}
    sensors = record.get("onyxx_sensors")
    if not isinstance(sensors, dict):
        sensors = {}
    optin = sensors.get("optin") if isinstance(sensors.get("optin"), dict) else {}
    measured = {}
    if optin.get("sight") is True:
        sight = _labelled_channel(
            sensors.get("sight"),
            ("brightness", "hue", "motion", "gazeX", "gazeY"), "MEASURED")
        if sight:
            measured["sight"] = sight
    if optin.get("sound") is True:
        sound = _labelled_channel(
            sensors.get("sound"), ("loudness", "pitchHz"), "MEASURED")
        if sound:
            measured["sound"] = sound
    derived = _labelled_channel(
        sensors.get("world"), ("brightness", "sun_elev", "day_weight"),
        "DERIVED")
    if not values and not measured and not derived:
        return None
    dyn12 = _finite_numbers(((record.get("cns") or {}).get("roles") or {}).get("dyn12"), 12)
    tick = record.get("tick")
    tick_text = f"Onyxx tick {tick}" if isinstance(tick, int) else "Onyxx latest cycle"
    blocks = []
    labels = []
    if measured:
        labels.append("MEASURED")
        picks = []
        if "brightness" in measured.get("sight", {}):
            picks.append(f"light {measured['sight']['brightness']:.3f}")
        if "loudness" in measured.get("sound", {}):
            picks.append(f"sound {measured['sound']['loudness']:.3f}")
        if not picks:
            picks = [f"{channel} {key} {value:.3f}"
                     for channel in sorted(measured)
                     for key, value in sorted(measured[channel].items())][:3]
        blocks.append(f"Senses MEASURED ({tick_text} device): "
                      + ", ".join(picks) + ".")
    if derived:
        labels.append("DERIVED")
        picks = [f"{key} {derived[key]:.3f}" for key in
                 ("brightness", "sun_elev", "day_weight") if key in derived]
        blocks.append(f"World DERIVED ({tick_text}): "
                      + ", ".join(picks) + ".")
    sim_label = "MEASURED" if sim.get("device_measurements") is True else "SIMULATED"
    if values:
        if sim_label not in labels:
            labels.append(sim_label)
        source = (f"{tick_text} {sim.get('mode') or 'sensorium'}"
                  if isinstance(tick, int) else "Onyxx latest cycle")
        # Compact labelled senses: verbose dyn12 text diluted the small
        # mouth and condition54 already carries dyn12 as a tensor when
        # declared.
        picks = []
        for key, name in (("light_flux", "light"), ("acoustic_energy", "sound"),
                          ("thermal_gradient", "temperature")):
            if key in values:
                picks.append(f"{name} {values[key]:.3f}")
        if not picks:
            picks = [f"{k} {v:.3f}" for k, v in sorted(values.items())[:3]]
        blocks.append(f"Senses {sim_label} ({source}): "
                      + ", ".join(picks) + ".")
    else:
        source = tick_text
    label = labels[0]
    return {"label": label, "labels": labels, "source": source,
            "tick": tick if isinstance(tick, int) else None,
            "values": values, "measured_values": measured,
            "derived_values": derived, "dyn12": dyn12,
            "block": " ".join(blocks)}


def condition54_from_dyn12(dyn12) -> list[float] | None:
    """Trained owner shape: clip(dyn12) in slots 0-11 plus 42 zeros."""
    state = _finite_numbers(dyn12, 12)
    if state is None:
        return None
    return [max(-1.0, min(1.0, x)) for x in state] + [0.0] * 42


SPARK_STALE_AFTER_S = 180.0  # beastbox.spark_signal.STALE_AFTER_S


def _spark_block_age(block, record, now):
    """Exact age of a published spark block at use time, or None.

    Preferred: now minus tick_at_epoch. Legacy blocks without the
    epoch fall back to tick_age_seconds advanced by the record age
    when the record carries generated_at_utc. An applied block that
    cannot be aged is not fresh and must fail closed.
    """
    epoch = block.get("tick_at_epoch")
    if isinstance(epoch, (int, float)) and not isinstance(epoch, bool) \
            and math.isfinite(float(epoch)):
        return max(0.0, float(now) - float(epoch))
    age = block.get("tick_age_seconds")
    generated = (record or {}).get("generated_at_utc") or block.get(
        "generated_at_utc")
    if isinstance(age, (int, float)) and isinstance(generated, str):
        try:
            import datetime as _dt
            born = _dt.datetime.fromisoformat(
                generated.replace("Z", "+00:00"))
            return float(age) + max(
                0.0, (float(now) - born.timestamp()))
        except ValueError:
            return None
    return None


def condition62_from_dyn12(dyn12, record=None, pin=None, spark_block=None,
                           now=None, runner_receipt=None):
    """Owner condition62 through the one shared builder.

    Slots 0-11 clip(dyn12), 12-17 the HER54 body from the record
    her54.output_condition54, 18-53 spark (state and derivative
    SIMULATED, respark RECORDED-derived), 54-61 step. Dyn12 and body
    age from the record timestamp; absent or stale blocks are exact
    zeros with present mask False, never held last. A fresh spark
    block from the producer tail wins over the record copy; both are
    aged at use time by the builder. Returns (vector62 or None,
    receipt) with legacy her54_dyn12, spark_signal, and step_signal
    sidecars plus the full cond62 receipt.
    """
    state = _finite_numbers(dyn12, 12)
    if state is None:
        return None, {"present": False, "reason": "no usable dyn12"}
    record = record if isinstance(record, dict) else {}
    at = time.time() if now is None else float(now)
    sys.path.insert(0, str(REPO))
    from beastbox.cond62 import build_cond62, record_age_seconds, \
        step_block_from_counters, her54_body_summary
    record_age = record_age_seconds(record, at)
    if record_age is not None:
        dyn12_block = {"values": state, "age_s": record_age,
                       "source": "owner:onyxx_cns_dyn12",
                       "label": "DERIVED (Onyxx CNS dyn12, SIMULATED sensorium)"}
    else:
        # No record timestamp: carried state12, labelled CARRIED by
        # the senses block. Age 0 here means at use, not fresh senses.
        dyn12_block = {"values": state, "age_s": 0.0,
                       "source": "owner:carried_state12",
                       "label": "CARRIED (talk Hebbian state12)"}
    her54 = record.get("her54") if isinstance(record.get("her54"), dict) else {}
    condition = her54.get("output_condition54")
    body_block = her54_body_summary(
        condition, age_s=record_age,
        source="owner:onyxx_her54_output_condition54_12_17")
    if isinstance(spark_block, dict):
        spark, spark_source = spark_block, "fresh_spark_block"
    elif isinstance(record.get("spark_signal"), dict):
        spark, spark_source = record["spark_signal"], "onyxx_record"
    else:
        spark, spark_source = None, None
    if isinstance(spark, dict):
        spark = {**spark, "source": spark_source}
    step_block = record.get("step_signal") if isinstance(
        record.get("step_signal"), dict) else None
    if step_block is not None:
        step = {**step_block, "source": "onyxx_meta_step_signal",
                "generated_age_seconds": record_age if record_age is not None
                else step_block.get("generated_age_seconds")}
    else:
        step = step_block_from_counters(record, pin, record_age)
    built = build_cond62(scope="owner", now=at, dyn12=dyn12_block,
                         her54_body=body_block, spark=spark, step=step,
                         runner_receipt=runner_receipt)
    vector = built["vector62"]
    blocks = built["receipt"]["blocks"]
    her54_block = vector[:18]
    body_receipt = blocks["her54_body"]
    her54_receipt = {
        "slots": "0-17",
        "applied": any(built["present_mask"][:18]),
        "presence": "PRESENT" if any(built["present_mask"][:18]) else "ABSENT",
        "present_mask": built["present_mask"][:18],
        "dyn12": blocks["dyn12"],
        "her54_body": body_receipt,
        "age_seconds": record_age,
        "label": ("HER54/dyn12 DERIVED: clip(dyn12) in slots 0-11, "
                  "HER54 body state in slots 12-17 when present and "
                  "fresh; absent or stale body exact zeros with mask "
                  "False, same geometry as browser Talk"),
        "norm": round(sum(v * v for v in her54_block) ** 0.5, 6),
        "nonzero": sum(1 for v in her54_block if v != 0.0),
        "max_abs": round(max((abs(v) for v in her54_block), default=0.0), 6),
        "slots_12_17": ("present HER54 body" if body_receipt["applied"]
                        else "exact zeros labelled " + body_receipt["presence"]),
        "slots_12_17_semantics": built["receipt"].get(
            "slots_12_17_semantics"),
        "slots_12_17_semantics_contract": built["receipt"].get(
            "slots_12_17_semantics_contract"),
    }
    spark_blocks = {name: blocks[name] for name in
                    ("spark_state", "spark_derivative", "respark")}
    spark_receipt = {
        "slots": "18-53",
        "applied": any(built["present_mask"][18:54]),
        "presence": ("PRESENT" if any(built["present_mask"][18:54])
                     else blocks["spark_state"]["presence"]),
        "present_mask": built["present_mask"][18:54],
        "blocks": spark_blocks,
        "source": spark_source,
        "tick": blocks["spark_state"].get("tick"),
        "tick_age_seconds": blocks["spark_state"]["age_seconds"],
        "stale_after_s": blocks["spark_state"]["stale_after_s"],
        "label": "spark state/derivative SIMULATED; respark RECORDED-derived",
    }
    step_receipt = dict(blocks["step"])
    step_receipt["source"] = (step or {}).get("source")
    step_receipt["generated_age_seconds"] = record_age
    return vector, {"present": True, "her54_dyn12": her54_receipt,
                    "spark_signal": spark_receipt,
                    "step_signal": step_receipt,
                    "cond62": built["receipt"]}


def load_onyxx_record(path) -> dict | None:
    """Read the fetched onyxx-latest.json; None when absent or malformed."""
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def format_prompt(messages: list[dict]) -> str:
    # Identical to models/rawrphos/inference/server.py (chat=True).
    return "\n".join(f"{m['role']}: {m['content']}" for m in messages) + "\nassistant:"


def verify_and_extract(asset: Path, pin: dict, dest: Path) -> Path:
    """Check the release tarball against the pin, then extract it. Returns the checkpoint dir."""
    got = sha256_file(asset)
    if got != pin["promotion"]["release_asset_sha256"]:
        raise RuntimeError(f"release asset sha256 {got} does not match the pin; refusing to run")
    import tarfile
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(asset, "r:gz") as tf:
        tf.extractall(dest, filter="data")
    ckpt = dest / "accepted-checkpoint"
    if not (ckpt / "model.safetensors").is_file():
        raise RuntimeError("release asset has no accepted-checkpoint/model.safetensors")
    return ckpt


def load_hebbian_carried(path) -> dict | None:
    """Carried Talk Hebbian state from the data branch, read back into
    serving. Shape {weights 12x12, state12, step, last_lesson_hash}.
    Returns step, weight norm and state12, or None when unusable. The
    weights themselves cannot enter the pinned mouth (no cond54 tensor
    declared); state12 rides the control12 tensor lane, receipted."""
    if not path:
        return None
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict):
        return None
    state12 = _finite_numbers(state.get("state12"), 12)
    weights = state.get("weights")
    norm = None
    if isinstance(weights, list) and len(weights) == 12 and all(
            isinstance(r, list) and len(r) == 12 for r in weights):
        flat = [float(x) for r in weights for x in r
                if isinstance(x, (int, float)) and not isinstance(x, bool)]
        if len(flat) == 144 and all(math.isfinite(x) for x in flat):
            norm = round(math.sqrt(sum(x * x for x in flat)), 6)
    if state12 is None and norm is None:
        return None
    return {"step": state.get("step") if isinstance(state.get("step"), int) else None,
            "weight_norm": norm, "state12": state12,
            "weights": weights if norm is not None else None,
            "last_lesson_hash": state.get("last_lesson_hash")}


def recent_clean_lesson(rows_path, text: str) -> dict | None:
    """Most relevant recent admitted lesson, re-screened clean, as labelled
    TEACHER context. Poison rows in the append-only file never reach the
    mouth: every candidate row passes lesson_quality_ok again here."""
    if not rows_path:
        return None
    try:
        lines = Path(rows_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    rows = []
    for line in lines:
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    try:
        sys.path.insert(0, str(REPO / "scripts"))
        from zeref_talk_teacher import validate_talk_lesson_row
    except Exception:
        return None
    stop = {"what", "does", "mean", "means", "the", "and", "you",
            "your", "how", "can", "tell", "ask", "question"}
    words = set(re.findall(r"[a-z]{3,}", (text or "").lower())) - stop
    best = None
    for row in rows[-40:]:
        if not validate_talk_lesson_row(row):
            continue
        lesson_text = " ".join(str(row.get(k) or "") for k in
                               ("topic", "user", "assistant"))
        overlap = len(words & set(re.findall(r"[a-z]{3,}", lesson_text.lower())))
        if best is None or overlap > best[0]:
            best = (overlap, row)
    # Zero overlap is no lesson, not the last row. Door proof
    # 2026-12-20: "What is 2 + 2?" carried the alone definition as
    # lesson context because every row scored 0 and ties kept last.
    # Relevance floor: one shared word misfired bed/advertising/
    # airplane lessons into open turns (verdict 2026-12-21). Two
    # content words, or one when query itself is tiny.
    if best is None or best[0] == 0 or (
            best[0] < 2 and len(words) > 2):
        return None
    row = best[1]
    return {"topic": row.get("topic"),
            "lesson": str(row.get("assistant") or "")[:LESSON_CONTEXT_CHARS],
            "provenance": "TEACHER_NOT_BEAST_VOICE"}

def candidate_plan(door_kinds: list, novelty: float,
                   base_temperature: float | None = None) -> list[dict]:
    """Decoding plan connected to difficulty, door and owner chat alike.

    Base 5 of her own verbatim candidates. Combined door questions earn
    2 more per extra kind, high novelty earns 2 more (very high novelty
    chat earns 2 again), hard cap MAX_CANDIDATES (11). Door candidates
    climb the calm ladder from DOOR_TEMPERATURE; chat candidates start
    at the chat base temperature (0.8) and step calmer for diversity.
    Selection stays grounded scoring, ties earliest. Control12
    candidates come first so a tie keeps the 12D-connected reply. The
    guest path never calls this: guests stay single-sample.
    """
    kinds = list(door_kinds or [])
    base = DOOR_CANDIDATES if kinds else CHAT_CANDIDATES
    attempts = base + 2 * max(0, len(kinds) - 1)
    if novelty >= 0.65:
        attempts += 2
    if not kinds and novelty >= 0.85:
        attempts += 2
    attempts = min(MAX_CANDIDATES, attempts)
    if kinds:
        # Ladder from pool receipts (night+morning 2026-12-21/22,
        # door candidates with any grounded check): 0.6 hit 6/24,
        # 0.35 hit 6/32, 0.1 hit 5/32 (mostly the Cory template),
        # 0.8 hit 4/30, 1.0 hit 1/19 and garbled. Drop 1.0, lead
        # with the productive middle, keep one calm draw.
        temps = [0.6, 0.35, 0.8, DOOR_TEMPERATURE, 0.6]
    else:
        chat_base = 0.8 if base_temperature is None else float(base_temperature)
        temps = [round(chat_base, 3),
                 round(max(0.05, chat_base - 0.2), 3),
                 round(max(0.05, chat_base - 0.35), 3)]
    return [{"temperature": temps[i % len(temps)], "control12": i % 2 == 0}
            for i in range(attempts)]


def select_candidate(candidates: list[dict]) -> int:
    """Index of the highest grounded score; ties keep the earliest, so a
    control12 candidate wins an exact tie. Pure selection, no editing."""
    if not candidates:
        raise ValueError("no candidates to select from")
    return max(range(len(candidates)), key=lambda i: candidates[i]["score"])


_DOOR_CHECK_KEYS = ("names_herself", "knows_cory", "answers_senses",
                    "recalls_secret_word", "arithmetic",
                    "asks_question_back", "helps_kindly")


def door_pool_grounded(candidates: list[dict]) -> bool:
    """True when one verbatim candidate passes every door check present.

    Lesson relevance is not a door check and rude/unsafe must stay
    clean. This only decides whether to draw more of her own words;
    it never edits a reply or loosens a screen."""
    for cand in candidates or []:
        checks = cand.get("checks") or {}
        door_checks = [checks[k] for k in _DOOR_CHECK_KEYS if k in checks]
        if checks.get("identity_clear") is False:
            door_checks.append(False)
        if door_checks and all(door_checks) and checks.get(
                "rude_unsafe_free", True):
            return True
    return False


def door_extension_step(attempt: int) -> dict:
    """Next diversity draw when a door pool has no grounded candidate."""
    # Same receipts as candidate_plan: extension draws stay in the
    # productive 0.35 to 0.8 band instead of wasting a draw at 1.0.
    temps = [0.8, 0.6, 0.35, 0.8, 0.6, DOOR_TEMPERATURE]
    return {"temperature": temps[attempt % len(temps)],
            "control12": attempt % 2 == 0}


def cond54_declaration(engine) -> tuple[bool, str | None, int | None]:
    """Whether the loaded checkpoint declares cond54, and its width.

    The declaration lives in the model config the checkpoint was built
    from (config.cond54, config.cond_extra_dim, model.cond_width),
    and Engine.info() reports the same fields. Checkpoint metadata
    carries no top-level cond54 key from the trainer, so reading
    metadata here silently sent nothing at Talk while training used
    cond62 (receipts at pins 55,024 / 55,344 / 55,664: present false,
    checkpoint_declares_cond54 false, cond_width_declared 62).
    Metadata is deliberately not consulted: Engine.complete raises
    when config.cond54 is false, so config is the only safe source.
    Returns (declares, source, cond_width).
    """
    model = getattr(engine, "model", None)
    config = getattr(model, "config", None)
    width = getattr(model, "cond_width", None)
    if config is not None and hasattr(config, "cond54"):
        return bool(config.cond54), "model.config", width
    info = getattr(engine, "info", None)
    if callable(info):
        try:
            data = info() or {}
        except Exception:
            data = {}
        if isinstance(data, dict) and "cond54" in data:
            return (bool(data.get("cond54")), "engine.info",
                    data.get("cond_width", width))
    return False, None, width


def cond54_send_decision(engine, cond62) -> dict:
    """Decide the condition54 tensor Talk sends, receipt-shaped.

    Sends the cond62 vector sliced to the declared cond_width only
    when the loaded config declares cond54 and a vector exists.
    """
    declares, source, width = cond54_declaration(engine)
    sent = bool(cond62) and declares
    vector = list(cond62[:width]) if sent and width else (
        list(cond62) if sent else None)
    return {
        "present": sent,
        "checkpoint_declares_cond54": declares,
        "declaration_source": source,
        "width_sent": len(vector) if sent and vector else None,
        "cond_width_declared": width,
        "vector": vector,
    }


def control12_vector(dyn12, carried_state12) -> tuple[list[float] | None, dict]:
    """12D tensor lane available on the current pin: Engine control_vector
    drives state slots 0-11 even without cond54. Fresh dyn12 leads,
    carried Hebbian state12 blends at 0.25 so learned state reaches the
    mouth. Clipped to [-1, 1], labelled by source in the receipt."""
    fresh = _finite_numbers(dyn12, 12)
    carried = _finite_numbers(carried_state12, 12)
    if fresh is None and carried is None:
        return None, {"present": False, "source": None}
    if fresh is not None and carried is not None:
        vec = [max(-1.0, min(1.0, 0.75 * a + 0.25 * b))
               for a, b in zip(fresh, carried)]
        source = "fresh dyn12 0.75 + carried Hebbian state12 0.25"
    elif fresh is not None:
        vec = [max(-1.0, min(1.0, x)) for x in fresh]
        source = "fresh dyn12"
    else:
        vec = [max(-1.0, min(1.0, x)) for x in carried]
        source = "carried Hebbian state12 only, no fresh senses"
    return vec, {"present": True, "source": source}



def talk(checkpoint: str, pin: dict, history: list[dict], text: str, identity: str,
         seed: int | None = None, threads: int = 4, asset_verified: bool = False,
         onyxx_record: dict | None = None, senses_enabled: bool = True,
         hebbian_state_path=None, talk_rows_path=None,
         spark_ticks_path=None,
         decoding_profile: str = "chat",
         temperature_override: float | None = None,
         teacher_block: str | None = None, runner_receipt_path=None) -> dict:
    sys.path.insert(0, str(REPO))
    from beastbox import guest_local as gl
    from rawrphos.inference.engine import Engine
    from scripts.zeref_talk_repair import assess as assess_turn, bounded_adjustment

    text = (text or "").strip()
    if not text:
        raise ValueError("empty message")
    # Feed off sends nothing: no senses block, no condition54 tensor.
    senses = senses_for_turn(onyxx_record, now=time.time()) if senses_enabled else None
    carried = load_hebbian_carried(hebbian_state_path)
    lesson = recent_clean_lesson(talk_rows_path, text)
    lesson_block = (
        "Teacher lesson she learned earlier (TEACHER, not her words): "
        + lesson["lesson"]) if lesson else None
    # Teacher connecting rule (Cory 2026-12-21): teachers help with the
    # answer. Bounded pain, novelty, and confusion trigger labelled
    # retrieval from the memory shelves into the scaffold lane before
    # she replies. The study lane supplies its own teacher_block and is
    # never overridden. Her reply stays verbatim hers either way.
    sys.path.insert(0, str(REPO / "scripts"))
    from zeref_teacher_connecting import connecting_receipt, teacher_block as _connecting_block
    _novelty = novelty_receipt(text, history)
    teacher_connecting = connecting_receipt(
        text, _novelty.get("novelty") or 0.0,
        door_kinds=door_question_kinds(text),
        root=REPO, talk_rows_path=talk_rows_path)
    if teacher_block is None and teacher_connecting["retrieved"]:
        teacher_block = _connecting_block(teacher_connecting["retrieved"])
    if senses is None and senses_enabled and carried and carried["state12"]:
        # No fresh record: carried Hebbian state12 rides labelled CARRIED,
        # never dressed as fresh MEASURED or SIMULATED senses.
        senses = {"label": "CARRIED", "labels": ["CARRIED"],
                  "source": "talk Hebbian state12",
                  "tick": None, "values": {}, "measured_values": {},
                  "derived_values": {}, "dyn12": carried["state12"],
                  "block": "Senses CARRIED (talk Hebbian state12, no fresh "
                           "record): state12 mean "
                           f"{sum(carried['state12']) / 12:.3f}."}
    from scripts.zeref_local_skills import select_skill, consumed_receipt
    planetary_skill = select_skill(text, evaluation=decoding_profile != "chat")
    skill_block = planetary_skill.get("guidance")
    msgs, window = assemble_talk_messages(
        history, text, senses["block"] if senses else None,
        lesson_block=lesson_block, teacher_block=teacher_block, skill_block=skill_block)
    spark_block = None
    if senses and spark_ticks_path:
        # Fresh transport: compute the block from the producer tick
        # tail at reply time. The Onyxx copy is the fallback and is
        # re-aged inside condition62_from_dyn12 either way.
        try:
            sys.path.insert(0, str(REPO))
            from beastbox.spark_feed import fresh_spark_block, load_ticks
            spark_block = fresh_spark_block(
                ticks=load_ticks(str(spark_ticks_path), 600))
        except Exception:
            spark_block = None
    runner_receipt = None
    if senses and runner_receipt_path:
        try:
            with Path(runner_receipt_path).open("rb") as stream:
                data = stream.read(262145)
            if len(data) <= 262144:
                runner_receipt = json.loads(data)
        except (OSError, ValueError, UnicodeError):
            pass
    cond62, cond_receipt = (condition62_from_dyn12(
        senses["dyn12"], onyxx_record, pin, spark_block=spark_block,
        runner_receipt=runner_receipt)
        if senses else (None, None))
    cond54 = cond62
    control12, control12_receipt = control12_vector(
        senses["dyn12"] if senses else None,
        carried["state12"] if carried else None)
    if not senses_enabled:
        control12, control12_receipt = None, {"present": False,
                                              "source": "senses feed off"}
    prompt = format_prompt(msgs)
    if seed is None:
        seed = gl._request_seed(identity, text)
    engine = Engine(checkpoint, max_new_tokens=256, threads=threads,
                    expected_sha256=pin["checkpoint_sha256"])
    if engine.metadata["checkpoint_sha256"] != pin["checkpoint_sha256"]:
        raise RuntimeError("identity check failed: loaded checkpoint is not the pin")
    # Token guard for the widened byte ceiling: a dense prompt that
    # tokenizes past the context folds harder at smaller ceilings,
    # dropped stays 0, instead of failing the turn.
    for ceiling in (1900, 1400, 1000):
        if (len(engine.tokenizer.encode(prompt, add_bos=True))
                + CHAT_MAX_TOKENS <= engine.model.config.max_seq_len):
            break
        msgs, window = assemble_talk_messages(
            history, text, senses["block"] if senses else None,
            lesson_block=lesson_block, teacher_block=teacher_block,
            max_prompt_bytes=ceiling, skill_block=skill_block)
        prompt = format_prompt(msgs)
    if len(engine.tokenizer.encode(prompt, add_bos=True)) + CHAT_MAX_TOKENS > engine.model.config.max_seq_len:
        raise ValueError("context limit exceeded")
    # 12D into the mouth, only in the shape the checkpoint declares. A pin
    # without cond54 is never forced; the receipt names the absence.
    # Width negotiation: step slots only to a checkpoint that
    # declares them; older pins take slots 0-53, receipted. The
    # declaration comes from the loaded model config, not checkpoint
    # metadata, which the trainer never writes a cond54 key into.
    cond_decision = cond54_send_decision(engine, cond62)
    cond54_sent = cond_decision["present"]
    if cond54_sent:
        cond54 = cond_decision["vector"]
    t0 = time.perf_counter()
    door_kind = window.get("door_kind")
    if decoding_profile not in ("chat", "study"):
        raise ValueError(f"unknown decoding profile: {decoding_profile}")
    if decoding_profile == "study":
        # Bounded ladder from the study loop: near-greedy 0.1 alone
        # produced the same generic template 6/6 on 2026-12-20
        # (topic "cour", every reply "The answer is ..."). The loop
        # resamples her own verbatim words across temperatures and
        # the same screen plus exact PASS still decide admission.
        temperature = (STUDY_TEMPERATURE if temperature_override is None
                       else max(0.0, min(1.0, float(temperature_override))))
        max_tokens = STUDY_MAX_TOKENS
    else:
        temperature = DOOR_TEMPERATURE if door_kind else gl.CHAT_TEMPERATURE
        max_tokens = DOOR_MAX_TOKENS if door_kind else CHAT_MAX_TOKENS
    novelty_value = (window.get("novelty") or {}).get("novelty") or 0.0
    plan = candidate_plan(window.get("door_kinds") or [], novelty_value,
                          base_temperature=temperature)
    if decoding_profile == "study":
        # Study resamples across seeds itself; one calm candidate here.
        plan = [{"temperature": temperature, "control12": True}]
    candidates = []
    generation_started = time.perf_counter()
    plan_truncated_by_time = False
    # Adaptive door extension (lane 3, 2026-12-21): a fixed 5 to 7
    # draw pool with zero grounded candidates cannot be rescued by
    # scoring. When no candidate passes every door check, keep
    # drawing her own verbatim words, hotter for diversity, up to the
    # existing MAX_CANDIDATES cap and time budget. Chat turns and the
    # guest door are untouched; screens are never loosened.
    attempt = 0
    while attempt < len(plan) or (
            decoding_profile == "chat" and door_kind
            and len(candidates) < MAX_CANDIDATES
            and not door_pool_grounded(candidates)):
        step = (plan[attempt] if attempt < len(plan)
                else door_extension_step(attempt))
        attempt += 1
        if (candidates and time.perf_counter() - generation_started
                > CANDIDATE_TIME_BUDGET_SECONDS):
            # Soft budget: never start another candidate past it. The
            # selected reply still comes from generated verbatim
            # candidates and the receipt names the truncation.
            plan_truncated_by_time = True
            break
        candidate_seed = seed + attempt - 1
        cand_temp = step["temperature"] if step["temperature"] is not None else temperature
        kwargs = {}
        if cond54_sent:
            kwargs["condition54"] = cond54
        elif step["control12"] and control12:
            # 12D tensor lane the current pin actually has: control_vector
            # drives state slots 0-11. Half the candidates carry it, half
            # do not; grounded scoring chooses among her verbatim replies.
            kwargs["control_vector"] = control12
        cand_started = time.perf_counter()
        candidate = engine.complete(prompt, max_tokens=max_tokens,
                                    temperature=cand_temp, seed=candidate_seed,
                                    **kwargs)
        cand_seconds = round(time.perf_counter() - cand_started, 3)
        scored = door_reply_score(
            candidate, text, history,
            senses["label"] if senses else None,
            lesson_text=" ".join(
                ([lesson["lesson"]] if lesson else [])
                + [item["text"] for item in teacher_connecting["retrieved"]]) or None)
        intent_receipt = assess_turn(text, candidate, history)
        # On owner open-chat turns only, the bounded native selection
        # preference discourages recently identical replies. Door and
        # study selection are unchanged. Every candidate remains verbatim.
        # Keep the original grounded score and report the separate adjustment;
        # neither is a semantic or promotion gate.
        adjustment = (bounded_adjustment(intent_receipt)
                      if decoding_profile == "chat" and not door_kind else 0.0)
        scored["grounded_score"] = scored["score"]
        scored["turn_intent_adjustment"] = adjustment
        scored["score"] += adjustment
        scored["intent_receipt"] = intent_receipt
        candidates.append({"reply": candidate, "seed": candidate_seed,
                           "temperature": cand_temp,
                           "control12": "control_vector" in kwargs,
                           "condition54": "condition54" in kwargs,
                           "seconds": cand_seconds,
                           "generated_tokens": engine.last_metrics.get(
                               "generated_tokens"),
                           "hebbian_telemetry": hebbian_telemetry_receipt(
                               engine.last_metrics),
                           **scored})
    attempts = len(candidates)
    generation_seconds = round(time.perf_counter() - generation_started, 3)
    selected_index = select_candidate(candidates)
    selected = candidates[selected_index]
    reply = selected["reply"]
    # Carried lived tick synapse receipt: spark_factor from the spark
    # vector norm, intended delta into the carried 12x12 at eta 0.005
    # cap 0.01. Talk is read-only here, so applied stays False with
    # the reason named; pinned serving weights are never written.
    carried_tick = None
    if carried and carried.get("weights") and senses and senses.get("dyn12"):
        sys.path.insert(0, str(REPO))
        from beastbox.lived_hebb import tick_trace_spend
        from beastbox.spark_hebb import spark_rate_factor
        spark_block = (cond_receipt or {}).get("spark_signal") or {}
        spark_vec = list(cond62[18:54]) if cond62 else []
        amplitude = (math.sqrt(sum(v * v for v in spark_vec)) / 6.0
                     if spark_vec and spark_block.get("applied") else None)
        factor = spark_rate_factor(amplitude)
        pre12 = spark_vec[:12] if len(spark_vec) == 36 else [0.0] * 12
        _new_weights, carried_tick = tick_trace_spend(
            carried["weights"], pre12, senses["dyn12"], spark_factor=factor)
        carried_tick = dict(carried_tick)
        carried_tick["intended_delta_norm"] = carried_tick["delta_norm"]
        carried_tick["delta_norm"] = 0.0
        carried_tick["applied"] = False
        carried_tick["zero_reason"] = "talk_read_only_carried_state_no_write"
    fold_receipt = tokenizer_fold_receipt(
        msgs, window, engine.tokenizer, max_tokens, engine.model.config.max_seq_len)
    from zeref_recorded_talk_condition import capture_public_turn
    return {
        "label": LABEL.format(
            step=pin["training_steps"], sha=pin["checkpoint_sha256"][:12], where=where(),
            senses_label=(f"senses {'/'.join(senses.get('labels') or [senses['label']])} from {senses['source']}" if senses
                          else "no senses supplied (feed off or Onyxx record unavailable)")),
        "step": pin["training_steps"],
        "checkpoint_sha256": engine.metadata["checkpoint_sha256"],
        "release_tag": pin["promotion"]["release_tag"],
        "release_asset_sha256": pin["promotion"]["release_asset_sha256"],
        "release_asset_verified": asset_verified,
        "senses": (f"{'/'.join(senses.get('labels') or [senses['label']])} from {senses['source']}; labelled numbers in prompt; "
                   "no private owner state or data" if senses else
                   "none supplied (feed off or Onyxx record unavailable); "
                   "no private owner state or data"),
        "senses_detail": ({"label": senses["label"],
                           "labels": senses.get("labels") or [senses["label"]],
                           "source": senses["source"],
                           "tick": senses["tick"], "values": senses["values"],
                           "measured_values": senses.get("measured_values") or {},
                           "derived_values": senses.get("derived_values") or {},
                           "dyn12": senses["dyn12"]} if senses else
                          {"label": "none", "labels": [], "source": None,
                           "tick": None, "values": {}, "measured_values": {},
                           "derived_values": {}, "dyn12": None}),
        "condition54": {
            "present": cond54_sent,
            "available": bool(cond54),
            "source": ("/".join(senses.get("labels") or [senses["label"]])
                       + " dyn12 in slots 0-11, HER54 body in 12-17, spark vector36 in 18-53, step vector8 in 54-61"
                       if senses and cond54 else None),
            "checkpoint_declares_cond54": cond_decision["checkpoint_declares_cond54"],
            "declaration_source": cond_decision["declaration_source"],
            "width_sent": cond_decision["width_sent"],
            "cond_width_declared": cond_decision["cond_width_declared"],
            "spark_signal": (cond_receipt or {}).get("spark_signal"),
            "step_signal": (cond_receipt or {}).get("step_signal"),
            "her54_dyn12": (cond_receipt or {}).get("her54_dyn12"),
            "cond62": (cond_receipt or {}).get("cond62"),
            "absent_reason": (None if cond54_sent else
                              "senses feed off" if not senses_enabled else
                              "no usable Onyxx dyn12" if not cond54 else
                              "pinned checkpoint does not declare cond54; not forced"),
        },
        "recorded_condition": capture_public_turn(
            cond_decision, cond_receipt, senses, text,
            engine.metadata["checkpoint_sha256"], decoding_profile,
            source_record=onyxx_record, selected_condition_applied=selected["condition54"]),
        "control12": control12_receipt,
        "hebbian_fast_weight": selected.get("hebbian_telemetry"),
        "hebbian_carried": ({"step": carried["step"],
                             "weight_norm": carried["weight_norm"],
                             "state12_present": carried["state12"] is not None,
                             "last_lesson_hash": carried["last_lesson_hash"],
                             "tick_synapse": carried_tick}
                            if carried else None),
        "teacher_lesson_context": lesson,
        "teacher_connecting": teacher_connecting,
        "planetary_skill": consumed_receipt(planetary_skill, present=window.get("planetary_skill_present") is True),
        "window": window,
        "tokenizer_fold": fold_receipt,
        "novelty": window.get("novelty"),
        "candidates": candidates,
        "selected_candidate": selected_index,
        "candidate_count": attempts,
        "selected_score": selected["score"],
        "turn_intent": selected["intent_receipt"],
        "selected_control12": selected["control12"],
        "decoding": {"profile": decoding_profile, "temperature": temperature, "door_kind": door_kind, "door_kinds": window.get("door_kinds", []), "max_tokens": max_tokens, "attempts": attempts, "planned_candidate_count": len(plan), "candidate_count": attempts, "candidate_plan": plan, "door_pool_grounded": door_pool_grounded(candidates) if door_kind else None, "door_extension_draws": max(0, attempts - len(plan)) if door_kind else 0, "selected_candidate": selected_index, "selected_score": selected["score"], "selected_control12": selected["control12"], "selected_temperature": selected["temperature"], "generation_seconds": generation_seconds, "candidate_time_budget_seconds": CANDIDATE_TIME_BUDGET_SECONDS, "plan_truncated_by_time": plan_truncated_by_time, "candidate_selection": "highest grounded score among verbatim candidates, ties keep earliest, replies verbatim and unedited",
                     "seed": seed, "repetition_penalty": engine.REPETITION_PENALTY,
                     "no_repeat_ngram": engine.NO_REPEAT_NGRAM,
                     "kit_layers": os.environ.get("RAWRPHOS_KIT_LAYERS", "1")},
        "messages_sent": len(msgs),
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "cory": text,
        "zeref": reply,
        "empty": reply.strip() == "",
        "generated_tokens": selected.get("generated_tokens"),
        "seconds": round(time.perf_counter() - t0, 2),
        "edited": False,
    }


def render_markdown(result: dict) -> str:
    reply = result["zeref"]
    shown = EMPTY_NOTE if result["empty"] else reply
    fence = "````" if "```" in shown else "```"
    lines = [
        "**Zeref** (verbatim, unedited):",
        "",
        fence + "text",
        shown,
        fence,
        "",
        f"<sub>{result['label']}. Release `{result['release_tag']}` "
        f"(asset sha256 `{result['release_asset_sha256'][:12]}` "
        f"{'verified against the pin' if result['release_asset_verified'] else 'not re-checked in this run'}; "
        f"weights sha256 checked by the loader). "
        f"temp {result['decoding']['temperature']}, max {result['decoding']['max_tokens']} tokens, "
        f"seed `{result['decoding']['seed']}`, {result['messages_sent']} message(s) sent, "
        f"{result['generated_tokens']} token(s) in {result['seconds']}s. "
        "No other model, no fallback text.</sub>",
        "",
        "<sub>Window: {resident} resident, {folded} folded into digest, {dropped} dropped. "
        "Senses: {senses_label}. 12D condition54: {cond54}.</sub>".format(
            resident=(result.get("window") or {}).get("resident", "?"),
            folded=(result.get("window") or {}).get("folded", "?"),
            dropped=(result.get("window") or {}).get("dropped", "?"),
            senses_label=(result.get("senses_detail") or {}).get("label", "none"),
            cond54=("present" if (result.get("condition54") or {}).get("present")
                    else "absent (" + str((result.get("condition54") or {}).get("absent_reason")
                                           or "not recorded") + ")")),
        "",
        "<sub>Tokenizer fold: {prompt} prompt token(s), {folded} folded turn(s), 0 dropped. "
        "Novelty {novelty}. Candidates {attempts}, selected {selected} "
        "(score {score}, control12 {control12}).</sub>".format(
            prompt=(result.get("tokenizer_fold") or {}).get("prompt_tokens", "?"),
            folded=(result.get("window") or {}).get("folded", "?"),
            novelty=(result.get("novelty") or {}).get("novelty", "?"),
            attempts=(result.get("decoding") or {}).get("attempts", 1),
            selected=result.get("selected_candidate", 0),
            score=result.get("selected_score", "?"),
            control12=("present" if result.get("selected_control12")
                       else "absent")),
        "",
        encode_reply_marker(reply),
    ]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--asset", help="release .tar.gz; sha256-verified against the pin, then extracted")
    src.add_argument("--checkpoint", help="already-extracted accepted-checkpoint dir")
    ap.add_argument("--extract-to", default="build/zeref-talk/pin")
    ap.add_argument("--message", help="Cory's message (default: $ZEREF_TALK_MESSAGE)")
    ap.add_argument("--thread", help="pasted history text (default: $ZEREF_TALK_THREAD)")
    ap.add_argument("--issue-comments", help="JSON file of issue comments (issue trigger)")
    ap.add_argument("--current-comment-id", type=int, default=0)
    ap.add_argument("--onyxx-latest", help="fetched onyxx-latest.json (senses + dyn12 source)")
    ap.add_argument("--spark-ticks", help="producer spark ticks JSONL tail (fresh slots 18-53 source)")
    ap.add_argument("--runner-receipt", help="public HER54 runner attestation, fresh fallback for slots 56-58")
    ap.add_argument("--hebbian-state", help="carried talk Hebbian state json from the data branch")
    ap.add_argument("--talk-rows", help="admitted talk lesson rows jsonl from the data branch")
    ap.add_argument("--senses", choices=("on", "off"),
                    default=os.environ.get("ZEREF_TALK_SENSES", "on"),
                    help="senses feed; off sends no senses block and no condition54")
    ap.add_argument("--owner", default=os.environ.get("GITHUB_REPOSITORY_OWNER", "NavisWORLD"))
    ap.add_argument("--identity", default="github-talk:" + os.environ.get("GITHUB_RUN_ID", "local"))
    ap.add_argument("--seed", type=int, help="replay a recorded seed")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out-json", default="zeref-talk.json")
    ap.add_argument("--out-md", default="zeref-talk.md")
    a = ap.parse_args(argv)
    message = a.message if a.message is not None else os.environ.get("ZEREF_TALK_MESSAGE", "")
    if a.issue_comments:
        comments = json.loads(Path(a.issue_comments).read_text(encoding="utf-8"))
        history = history_from_issue(comments, a.current_comment_id, a.owner)
    else:
        thread = a.thread if a.thread is not None else os.environ.get("ZEREF_TALK_THREAD", "")
        history = parse_thread(thread)
    pin = load_pin()
    if a.asset:
        ckpt = verify_and_extract(Path(a.asset), pin, Path(a.extract_to))
    else:
        ckpt = Path(a.checkpoint)
    record = load_onyxx_record(a.onyxx_latest) if a.onyxx_latest else None
    result = talk(str(ckpt), pin, history, message, a.identity, a.seed, a.threads,
                  asset_verified=bool(a.asset), onyxx_record=record,
                  senses_enabled=a.senses == "on",
                  hebbian_state_path=a.hebbian_state,
                  talk_rows_path=a.talk_rows,
                  spark_ticks_path=a.spark_ticks,
                  runner_receipt_path=a.runner_receipt)
    Path(a.out_json).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    Path(a.out_md).write_text(render_markdown(result), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("label", "cory", "zeref", "empty")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

