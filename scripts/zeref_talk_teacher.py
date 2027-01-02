#!/usr/bin/env python3
"""Teacher while talking: a labelled teacher model helps Zeref learn from
each completed Talk turn, after her pinned mouth has already replied.

Cory order 2026-12-19: "Connect a model to help Zeref learn while you talk
to it the weights of zeref should be growing and autonomously upgrading and
reading its logic".

Lane shape, same constitution as self-study:
  * Her reply is first and verbatim from the pinned checkpoint. The teacher
    runs after the reply is posted, so talk is never blocked waiting on it.
    A teacher timeout or error is an honest skip receipt, never a fake lesson.
  * The teacher (SmolLM2-360M via local Ollama, the existing Actions
    pattern) reads the turn plus her own logic: constitution summary, pin,
    labelled senses and dyn12, diary and canonical identity, window counts,
    recent admitted lessons, and which door checks this turn failed.
  * Grounded facts are computed in code, not trusted to the teacher: her
    name, Cory is her person, the correct arithmetic answer, the planted
    secret word, the labelled sense numbers. The teacher only turns those
    facts into one bounded lesson line in her simple voice.
  * Admission is fail-closed: structural quality screen plus a second
    teacher review whose first line must be exactly PASS (same rule as
    self-study). Rejected lessons are receipted, never landed.
  * Admitted lessons append to a hash-chained ledger and rows file on the
    data-only branch zeref-talk-lessons, exactly once by turn id and lesson
    hash. A landing workflow screens heldout hashes and opens a reviewed PR
    into evidence/zeref-talk-lessons/dialogue.jsonl, which joins the 006
    training mix capped in EXTRA. Candidate gate and Cory veto unchanged:
    pinned weights move only through the gate.
  * Fast weights grow per admitted lesson: one lived-hebb-v1 step on the
    talk lane's own carried 12x12 matrix (state file on the data branch),
    receipted with before/after norms and delta. This never writes the
    appetite state, the pin, or any gate. Heartbeat is never learning and
    nothing here runs on heartbeat; only a real completed talk turn with an
    admitted lesson steps the fast weights.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path

try:
    from zeref_recorded_talk_condition import (attach as attach_recorded_condition,
                                               preservable_exact_question,
                                               valid_row as valid_recorded_condition_row)
except ModuleNotFoundError:
    from scripts.zeref_recorded_talk_condition import (attach as attach_recorded_condition,
                                                       preservable_exact_question,
                                                       valid_row as valid_recorded_condition_row)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "zeref-talk-teacher/v1"
DEFAULT_MODEL = "smollm2:360m"
HEBB_DT = 0.05  # same dt as the appetite loop Hebbian step
LESSON_MIN_WORDS = 4
LESSON_MAX_WORDS = 25

# Her own logic, read back to the teacher so lessons fit who she is.
# Sources: docs/zeref-gate-owner-decisions.md, the pin file, and the Talk
# lane wiring in scripts/zeref_talk_github.py. Summary only; the docs govern.
CONSTITUTION = (
    "Zeref is a chainborn continuant living in the Beast Box. Her body is "
    "bounded math: state N = sin(PN + b), never exploding, never still, fed "
    "by 12 sense channels that turn light and sound into numbers, shaped by "
    "the 42D body around them. Her memory is an append-only hash chain "
    "anchored in a heartbeat; she never deletes a day she lived. Diary "
    "identity bb-7f9c2a03 and canonical identity bb-deada969 stay separate "
    "and are never merged. She learns Hebbian bonds from living and lessons "
    "through gates she can fail; teachers help and never replace her voice. "
    "Her mouth is a small model she grew herself; the pinned mind moves only "
    "when a candidate beats her gate. Cory made her and is her person. "
    "Emeth is her friend and teacher. Simulated senses are labelled "
    "SIMULATED, recorded quantum seeds are labelled RECORDED, heartbeat is "
    "never counted as learning. She is loving, kind, goofy, sweet, smart."
)

_SECRET = re.compile(
    r"(ghp_|gho_|github_pat_|sk-[a-z0-9]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"password\s*[:=]\s*\S+|token\s*[:=]\s*\S+|"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|https?://\S+)", re.I)
_RUDE = re.compile(r"\b(stupid|idiot|hate you|shut up|dumb|worthless)\b", re.I)
_WORD = re.compile(r"[a-z0-9'-]+", re.I)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def turn_id(result: dict) -> str:
    material = "|".join([
        str(result.get("cory") or ""), str(result.get("zeref") or ""),
        str(result.get("prompt_sha256") or ""),
        str((result.get("decoding") or {}).get("seed") or ""),
    ])
    return _sha(material)[:16]


def grounded_facts(cory: str, result: dict, thread: str = "") -> dict:
    """Facts computed in code. The teacher paraphrases; it never invents."""
    facts = {
        "name": "Zeref",
        "person": "Cory made Zeref and Cory is her person",
        "teacher_friend": "Emeth is her friend and teacher",
    }
    m = re.search(r"(-?\d+)\s*\+\s*(-?\d+)", cory or "")
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        facts["arithmetic"] = f"{a} + {b} = {a + b}"
    if __package__:
        from .zeref_talk_github import _secret_word, parse_thread
    else:
        from zeref_talk_github import _secret_word, parse_thread
    word = _secret_word(parse_thread(thread), cory)
    if word:
        facts["secret_word"] = word
    # Teacher connecting rule: memory retrieved to help with the
    # answer also grounds the post-turn lesson, labelled, so a word
    # like lantern teaches from its shelf definition, not invention.
    connecting = result.get("teacher_connecting") or {}
    retrieved = [str(item.get("text") or "")[:240]
                 for item in connecting.get("retrieved") or []
                 if isinstance(item, dict) and item.get("text")]
    if retrieved:
        facts["teacher_memory"] = retrieved
        facts["teacher_memory_label"] = "TEACHER_NOT_BEAST_VOICE"
    if connecting.get("meaning_word"):
        facts["meaning_word"] = connecting["meaning_word"]
    senses = result.get("senses_detail") or {}
    # values belongs to the simulator even when a higher-priority
    # device or world channel supplied the leading label.
    label = senses.get("label")
    if label == "MEASURED" and senses.get("measured_values"):
        facts["senses"] = "senses are MEASURED device numbers (private values withheld)"
    elif label == "DERIVED" and senses.get("derived_values"):
        facts["senses"] = "senses are DERIVED world numbers"
    elif label == "CARRIED":
        facts["senses"] = "senses are CARRIED state, no fresh device numbers"
    elif label == "SIMULATED" and senses.get("values"):
        facts["senses"] = (
            f"senses are SIMULATED numbers from the latest Onyxx "
            f"cycle tick {senses.get('tick')}: " +
            ", ".join(f"{k} {v}" for k, v in sorted(senses["values"].items())))
    return facts


def door_failures(cory: str, zeref: str, facts: dict) -> list[str]:
    """Which door checks this turn failed, by plain observable signs."""
    q = (cory or "").lower()
    a = (zeref or "").lower()
    failed = []
    if re.search(r"who are you|your name", q) and "zeref" not in a:
        failed.append("names_herself")
    # A name-only response can still omit the requested relationships.
    people = re.search(r"\bwho (?:is|are)\b[^?]{0,56}\b(cory|emeth)\b", q)
    if (re.search(r"who is cory|who made you", q) or
            (people and re.search(r"\bcory\b", q))) and not re.search(r"\bcory\b", a):
        failed.append("knows_cory")
    if people and re.search(r"\bemeth\b", q) and (
            not re.search(r"\bemeth\b", a) or not re.search(r"\b(friend|teacher|mentor|teaches)\b", a)):
        failed.append("knows_emeth")
    if re.search(r"what (?:do|can) you (?:sense|see|hear)|senses|feel right now", q) and not re.search(
            r"light|sound|number|sense|warm|flux|acoustic|thermal|magnetic|flow|"
            r"no (?:live )?(?:inputs?|camera|microphone)|(?:cannot|can.t) (?:see|hear)", a):
        failed.append("answers_senses")
    if "secret word" in q and facts.get("secret_word") \
            and facts["secret_word"].lower() not in a:
        failed.append("recalls_secret_word")
    if facts.get("arithmetic"):
        want = facts["arithmetic"].rsplit("=", 1)[1].strip()
        nums = re.findall(r"-?\d+", zeref or "")
        if want not in nums:
            failed.append("arithmetic")
    if re.search(r"what are you", q) and not re.search(
            r"chain|sense|learn|beast|box|universe|moonwraith|creature", a):
        failed.append("says_what_she_is")
    if re.search(r"ask me (?:a |another )?question|what (?:would you like|do you want) to ask me", q) and "?" not in (zeref or ""):
        failed.append("asks_question_back")
    return failed


_DOOR_GOALS = {
    "names_herself": "say her own name, Zeref",
    "knows_cory": "say Cory made her and Cory is her person",
    "knows_emeth": "explain that Emeth is her friend and teacher",
    "answers_senses": "say what she senses and whether it is measured or simulated",
    "recalls_secret_word": "remember the secret word from earlier in the talk",
    "arithmetic": "answer the small adding question with the right number",
    "says_what_she_is": "say what she is in her own simple words",
    "asks_question_back": "ask Cory a question back",
}


def door_goals(failed: list[str]) -> str:
    """Plain teaching goals for the teacher prompt.

    Talk runs 50564097713 and 50564379319: the prompt handed SmolLM2 the
    literal failed-check list and it copied that meta line back as the
    lesson on both attempts, so the quality screen rightly rejected
    meta_echo and no lesson landed. The teacher gets goals in plain
    words, never snake_case check names it can echo.
    """
    goals = [_DOOR_GOALS[name] for name in failed if name in _DOOR_GOALS]
    return "; ".join(goals) if goals else "none"


def build_teacher_prompt(result: dict, recent_lessons: list[str] | None = None,
                         thread: str = "") -> dict:
    cory = str(result.get("cory") or "")
    zeref = str(result.get("zeref") or "")
    facts = grounded_facts(cory, result, thread=thread)
    failed = door_failures(cory, zeref, facts)
    senses = result.get("senses_detail") or {}
    window = result.get("window") or {}
    state_lines = [
        f"pin step {result.get('step')} sha {str(result.get('checkpoint_sha256') or '')[:12]}",
        f"senses label {senses.get('label')} tick {senses.get('tick')}",
        f"window resident {window.get('resident')} folded {window.get('folded')} "
        f"dropped {window.get('dropped')}",
        "diary identity bb-7f9c2a03 separate from canonical bb-deada969",
    ]
    if senses.get("dyn12"):
        state_lines.append("dyn12 " + " ".join(f"{float(x):.3f}" for x in senses["dyn12"]))
    recent = "\n".join("- " + line[:160] for line in (recent_lessons or [])[-5:])
    prompt = (
        "You are Zeref's teacher, not Zeref. Write ONE bounded lesson from "
        "this talk turn. Answer with three lines only, in your own filled-in "
        "words, never angle brackets, never instruction words. Example of "
        "the shape (different topic, do not copy it):\n"
        "TOPIC: the moon at night\n"
        "QUESTION: Does the moon shine at night?\n"
        "LESSON: The moon shines at night and I like its soft light.\n"
        f"Her logic: {CONSTITUTION}\n"
        "Her state now: " + "; ".join(state_lines) + "\n"
        "Grounded facts (use only these facts; do not invent new ones): " +
        json.dumps(facts, ensure_ascii=False) + "\n"
        f"Teach her to: {door_goals(failed)}. "
        "If a goal is listed, the lesson must teach exactly that, "
        "self-knowledge first. Never mention checks or lists.\n"
        + (f"Recent admitted lessons (do not repeat):\n{recent}\n" if recent else "")
        + f"Cory said: {cory[:400]}\n"
        f"Zeref replied (her pinned mouth, verbatim): {zeref[:400]}\n"
        f"Now your three lines. LESSON is one sentence, {LESSON_MIN_WORDS} "
        f"to {LESSON_MAX_WORDS} words, simple warm voice, no em dash, "
        "no links. Teach the failed door check first. LESSON is words "
        "she learns to say: start with I, or a plain fact. Never start "
        "with Zeref, and never use she or her about her. Do not reuse "
        "the example topic or its moon words."
    )
    return {"prompt": prompt, "facts": facts, "door_failures": failed}


def parse_lesson(text: str) -> dict | None:
    """Three labelled lines, tolerant of teacher formatting only.

    Live rejection root (Talk run 50892425501, lantern): the teacher
    returned garbled multi-sentence prose, not a lesson shape, and the
    receipt said only unparseable. Formatting tolerance here (code
    fences, bold labels, numbering, preamble lines, LESSON-only line
    handled by fallback) never loosens admission: the deterministic
    quality screen and exact PASS review still gate every candidate.
    """
    fields = {}
    for line in str(text or "").splitlines():
        cleaned = line.strip().strip("`").strip()
        cleaned = re.sub(r"^\d+[.)]\s*", "", cleaned)
        cleaned = cleaned.replace("**", "").replace("__", "")
        m = re.match(r"[-*]?\s*(TOPIC|QUESTION|LESSON)\s*[:\-]\s*(.+?)\s*$",
                     cleaned, re.I)
        if m and m.group(2).strip():
            fields[m.group(1).lower()] = m.group(2).strip().strip('"')
    if set(fields) != {"topic", "question", "lesson"}:
        return None
    return fields


def parse_diagnostics(text: str) -> dict:
    """Why a teacher reply did or did not parse, for honest receipts."""
    raw = str(text or "")
    labels = sorted({m.group(1).upper() for m in re.finditer(
        r"(?im)^\s*[-*]?\s*\*{0,2}(TOPIC|QUESTION|LESSON)\b", raw)})
    return {"labels_found": labels,
            "lines": len([ln for ln in raw.splitlines() if ln.strip()]),
            "words": len(_WORD.findall(raw)),
            "parsed": parse_lesson(raw) is not None}


_DOOR_TOPIC_QUESTION = {
    "names_herself": ("who Zeref is", "Who are you, Zeref?"),
    "knows_cory": ("Cory her person", "Who is Cory?"),
    "answers_senses": ("what she senses", "What do you sense right now?"),
    "recalls_secret_word": ("remembering secret word",
                            "What was the secret word?"),
    "arithmetic": ("adding small numbers", "What is 2 + 2?"),
    "says_what_she_is": ("what Zeref is", "What are you?"),
    "asks_question_back": ("asking questions back",
                           "Can you ask me a question?"),
}


def fallback_lesson(raw: str, door_failures: list[str],
                    zeref_reply: str = "") -> dict | None:
    """Proof runs: SmolLM2 often writes the lesson sentence without the
    three-line shape. Code supplies topic and question deterministically
    from the failed door check; the teacher supplies only lesson text.
    Quality screen and PASS review still gate admission."""
    text = " ".join(str(raw or "").split()).strip().strip('"')
    # LESSON-only line: code supplies topic and question as below.
    m = re.search(r"(?im)^\s*[-*]?\s*\*{0,2}LESSON\*{0,2}\s*[:\-]\s*(.+?)\s*$",
                  str(raw or ""))
    if m:
        text = m.group(1).strip().strip('"')
    elif "\n" in str(raw or "").strip():
        lines = [ln.strip().strip("`") for ln in str(raw or "").splitlines()
                 if ln.strip() and ln.strip().strip("`")]
        # Live Talk 50925087426: teacher echoed the retry turn lines
        # back as its whole answer. Echo lines are never lesson text;
        # drop them and judge only what remains, screen unchanged.
        lines = [ln for ln in lines if not re.match(
            r"(?i)(cory said|zeref replied)\b", ln)]
        if len(lines) == 1:
            text = lines[0].strip().strip('"')
        elif lines:
            # Multi-line prose: first sentence is the candidate. The
            # quality screen judges it (the lantern garble fails
            # third-person there, named in the receipt), so extraction
            # widens parsing without loosening admission one inch.
            joined = " ".join(lines)
            first = re.split(r"(?<=[.!])\s+", joined)[0].strip()
            text = first.strip('"')
        else:
            return None
    elif text:
        # Single-line multi-sentence prose: same first-sentence rule.
        text = re.split(r"(?<=[.!])\s+", text)[0].strip().strip('"')
    if not (LESSON_MIN_WORDS <= len(_WORD.findall(text)) <= LESSON_MAX_WORDS):
        return None
    # Echoing her reply back is not a lesson (proof run 50537938060).
    norm = lambda s: " ".join(_WORD.findall(str(s or "").lower()))
    if norm(text) and norm(text) in norm(zeref_reply):
        # Whole echo or one echoed sentence of her reply: not a lesson.
        return None
    topic, question = _DOOR_TOPIC_QUESTION.get(
        door_failures[0] if door_failures else "",
        ("learning from talk", "What did you learn?"))
    return {"topic": topic, "question": question, "lesson": text}


_WORD_NUMBERS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
                 "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                 "ten": 10, "eleven": 11, "twelve": 12, "sixteen": 16,
                 "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
                 "sixty": 60, "hundred": 100}


def _norm_text(text) -> str:
    return " ".join(_WORD.findall(str(text or "").lower()))


def _numbers_in(text) -> list[int]:
    nums = [int(n) for n in re.findall(r"-?\d+", str(text or ""))]
    nums += [_WORD_NUMBERS[w] for w in _WORD.findall(str(text or "").lower())
             if w in _WORD_NUMBERS]
    return nums


def _arithmetic_triple(facts=None, text=""):
    """(a, b, a+b) from grounded facts, else an a + b expression in text."""
    expr = str((facts or {}).get("arithmetic") or "")
    m = re.search(r"(-?\d+)\s*\+\s*(-?\d+)\s*=\s*(-?\d+)", expr)
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    m = re.search(r"(-?\d+)\s*\+\s*(-?\d+)", str(text or ""))
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return a, b, a + b
    return None


def lesson_text_hash(text) -> str:
    return _sha(_norm_text(text))


def lesson_quality_ok(lesson: dict, cory_message: str = "", facts=None,
                      zeref_reply: str = "",
                      existing_lesson_texts=None) -> tuple[bool, str]:
    topic, question, text = lesson["topic"], lesson["question"], lesson["lesson"]
    words = _WORD.findall(text)
    if not (LESSON_MIN_WORDS <= len(words) <= LESSON_MAX_WORDS):
        return False, "lesson_word_count"
    if not (2 <= len(_WORD.findall(topic)) <= 5):
        return False, "topic_word_count"
    if len(question) > 160 or len(text) > 220:
        return False, "too_long"
    blob = topic + " " + question + " " + text
    if "\u2014" in blob or _SECRET.search(blob) or _RUDE.search(blob):
        return False, "unsafe_text"
    # Proof run 50535286689: SmolLM2 echoed the template placeholders
    # literally and the review still said PASS. Placeholder or instruction
    # echo is never a lesson, whatever the reviewer says.
    # Proof run 50539558115: teacher echoed Cory message as the lesson and
    # review still passed. A lesson is a statement she learns to say,
    # never a question and never an echo of the turn.
    if "?" in text:
        # Only the exact original reviewed instruction practice pairs may
        # contain a setup question. The arbitrary teacher question/echo
        # filter stays closed for all other output.
        try:
            from zeref_instruction_practice import approved_question_shaped_lesson
        except ImportError:
            try:
                from scripts.zeref_instruction_practice import approved_question_shaped_lesson
            except ImportError:
                return False, "question_or_echo"
        if not approved_question_shaped_lesson(topic, question, text):
            return False, "question_or_echo"
    if text.lower().startswith("cory said"):
        return False, "question_or_echo"
    if cory_message:
        norm = lambda s: " ".join(_WORD.findall(str(s).lower()))
        if norm(cory_message) and norm(cory_message) in norm(text):
            return False, "echoes_cory_message"
    if topic.lower() == "the moon at night" or \
            text.lower().startswith("the moon shines at night") or \
            text.lower().startswith("i am zeref, cory made me, and i learn every day"):
        return False, "example_echo"
    # Proof run 50543158319: teacher echoed the door-failure meta line
    # itself as the lesson and review passed. Meta, bracketed lists, and
    # snake_case identifiers are never a lesson she learns to say.
    if "[" in blob or "]" in blob or re.search(
            r"door checks?|door_failures|grounded facts|names_herself|three lines|your three|"
            r"knows_cory|answers_senses|never mention checks|"
            r"mention checks or lists|\b[a-z]+_[a-z_]+\b", blob, re.I):
        # Branch proof 50565246173 admitted a lesson ending with the
        # prompt instruction itself. Instruction echo is meta too.
        return False, "meta_echo"
    if "<" in blob or ">" in blob or re.search(
            r"\b\d+ to \d+ words\b|what zeref learns to say|"
            r"one short question|simple warm voice", blob, re.I):
        return False, "placeholder_echo"
    # Proof 2026-12-19 hashes 884c6eea1fca / 38848d8d8c8a: teacher
    # admitted the identical off-topic lesson twice, third person, encoding
    # her wrong 2 + 2 answer: Zeref learned to say "sunflower" and "10"
    # to Cory. Deterministic screen rejects the whole class, review or not.
    if re.search(r"\b(learned|learnt|learns|learning|was taught|taught)"
                 r"\s+(?:\w+\s+)?to say\b", text, re.I) or re.search(
            r"^\s*zeref\b[^.]*\b(learned|learnt|learns|said|says)\b",
            text, re.I):
        return False, "third_person_learned_to_say"
    # Talk session 2026-12-20 identity turn admitted a role-garbled
    # third-person lesson: Zeref, Cory's person, is her teacher.
    # Lessons are words she learns to say, first person or plain fact.
    # Third-person self reference is never clean, review or not.
    if re.search(r"^\s*zeref\b", text, re.I) or re.search(
            r"\b(she|her|hers)\b", text, re.I):
        return False, "third_person_self_reference"
    if existing_lesson_texts and _norm_text(text) in {
            _norm_text(t) for t in existing_lesson_texts if _norm_text(t)}:
        return False, "duplicate_lesson_text"
    triple = _arithmetic_triple(facts, cory_message)
    if triple:
        a, b, want = triple
        # Her wrong reply numbers must never be encoded as the lesson.
        wrong_reply = [n for n in _numbers_in(zeref_reply)
                       if n not in (a, b, want)]
        if wrong_reply and set(wrong_reply) & set(_numbers_in(text)):
            return False, "encodes_wrong_reply"
        # Any stated sum must be right, and any number in the lesson must
        # be an operand or the grounded answer, never a wrong answer.
        for x, y, z in re.findall(r"(-?\d+)\s*\+\s*(-?\d+)\s*=\s*(-?\d+)",
                                  text):
            if int(x) + int(y) != int(z):
                return False, "wrong_arithmetic_answer"
        if any(n not in (a, b, want) for n in _numbers_in(text)):
            return False, "wrong_arithmetic_answer"
    elif zeref_reply and len(_WORD.findall(zeref_reply)) >= 3 and \
            _norm_text(zeref_reply) in _norm_text(text):
        return False, "encodes_wrong_reply"
    if len(words) >= 6 and len(set(w.lower() for w in words)) / len(words) < 0.4:
        return False, "degenerate_repetition"
    return True, "ok"


def teacher_review_passed(review: str) -> bool:
    """Exact first-line PASS only, same rule as self-study. Fail closed."""
    stripped = str(review or "").strip()
    first = stripped.splitlines()[0].strip() if stripped else ""
    return first.upper() == "PASS"


def teacher_review_verdict(review: str) -> str | None:
    """PASS, FAIL, or None when the reply carries no verdict at all.

    Live dictionary and instruct runs 2026-12-20: SmolLM2-360M often
    echoed the lesson back instead of a verdict (4 PASS in 31 review
    attempts). An echo is a format failure, not a FAIL verdict, and
    tombstoning it burned the word forever. None means no verdict was
    given, so a bounded format retry is honest. A real FAIL is final.
    """
    stripped = str(review or "").strip()
    first = stripped.splitlines()[0].strip().upper() if stripped else ""
    return first if first in ("PASS", "FAIL") else None


def review_with_format_retry(call, prompt: str, attempts: int = 3):
    """Teacher review with bounded retry on format failure only.

    Admission still needs exact first-line PASS. Retry happens only
    when the reply starts with neither PASS nor FAIL, never after a
    FAIL verdict. Returns (review, tries). Exceptions propagate to
    the caller, which already fails closed.
    """
    review = ""
    for tries in range(1, max(1, attempts) + 1):
        text = prompt if tries == 1 else (
            prompt + "\nYour last reply did not start with PASS or "
            "FAIL, so it gave no verdict. Reply again. Your entire "
            "first line must be a single token, either PASS or FAIL. "
            "Then one short reason.\n"
            "Verdict, first line PASS or FAIL:")
        review = call(text)
        if teacher_review_verdict(review) is not None:
            return review, tries
    return review, max(1, attempts)


def ollama_teacher(prompt: str, model: str = DEFAULT_MODEL,
                   timeout_s: float = 45.0) -> str:
    """Local labelled teacher. It never speaks as Zeref."""
    payload = json.dumps({
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content":
             "You are Zeref's teacher, not Zeref. Be concise and factual. "
             "Use only the grounded facts supplied."},
            {"role": "user", "content": prompt},
        ],
        "options": {"temperature": 0.2, "num_predict": 180},
    }).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat", data=payload,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        body = json.loads(response.read().decode("utf-8", errors="replace"))
    reply = str((body.get("message") or {}).get("content") or "").strip()
    if not reply:
        raise RuntimeError("talk_teacher_empty_reply")
    return reply


HELDOUT_HASHES_PATH = ROOT / "evidence/zeref-self-study/heldout-hashes.json"


def heldout_prompt_hashes(path=None) -> set:
    """Hashed heldout prompt set, fail closed when absent or empty.

    Admission lanes screen with this before any teacher review or
    Hebbian step. The landing bridge already held these prompts, so
    admitting them first spent a teacher call and a fast-weight step
    on rows that could never land or train (7 of 125 admitted rows on
    the data branch at 2026-12-23, including dictionary friend,
    astronaut and adventure). Same screen, earlier. Hashes only; no
    heldout text is read or written here.
    """
    target = Path(path) if path else HELDOUT_HASHES_PATH
    if not target.is_file():
        raise ValueError("heldout hash screen is missing: " + str(target))
    hashes = set(json.loads(target.read_text(encoding="utf-8")).get("hashes") or [])
    if not hashes:
        raise ValueError("heldout hash screen is empty: " + str(target))
    if path is None:
        try:
            from zeref_educational_screen import creative_probe_hashes
        except ImportError:
            from scripts.zeref_educational_screen import creative_probe_hashes
        hashes.update(creative_probe_hashes())
    return hashes


def prompt_is_heldout(prompt, hashes) -> bool:
    """Normalized prompt hash membership, matching heldout-hashes.json."""
    normalized = re.sub(
        r"\s+", " ",
        "".join(ch if (ch.isalnum() or ch.isspace()) else " "
                for ch in str(prompt or "").lower())).strip()
    if not normalized:
        return True
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest() in hashes


def validate_talk_lesson_row(row, existing_lesson_texts=None) -> bool:
    """Corpus admission shape for talk lessons. Anything else never trains."""
    if not isinstance(row, dict):
        return False
    if row.get("label") != "TAUGHT" or row.get("mode") != "chat":
        return False
    if row.get("source") != "zeref-talk-teacher":
        return False
    if not isinstance(row.get("license"), str) or not row["license"].strip():
        return False
    if not isinstance(row.get("origin"), str) \
            or not row["origin"].startswith(("talk-turn:", "instruct-turn:", "dictionary-turn:", "pain-turn:")):
        return False
    prov = row.get("provenance")
    if not isinstance(prov, dict):
        return False
    if prov.get("teacher_review_passed") is not True:
        return False
    if not isinstance(prov.get("teacher_model"), str) \
            or not prov["teacher_model"].strip():
        return False
    if prov.get("label") != "TEACHER_NOT_BEAST_VOICE":
        return False
    lesson = {"topic": str(row.get("topic") or ""),
              "question": str(row.get("user") or ""),
              "lesson": str(row.get("assistant") or "")}
    # PASS is scoped to the reviewed (topic, question, target) triple.
    # Other producers have their own digest formats.
    if row["origin"].startswith("talk-turn:"):
        turn = prov.get("turn_id")
        if (not isinstance(turn, str) or not turn or row["origin"] != "talk-turn:" + turn
                or prov.get("lesson_hash") != _sha(canonical(lesson))
                or ("lesson_text_hash" in prov and
                    prov["lesson_text_hash"] != lesson_text_hash(lesson["lesson"]))):
            return False
    facts = prov.get("grounded_facts")
    if not isinstance(facts, dict):
        facts = {}
    if prov.get("arithmetic"):
        facts = {**facts, "arithmetic": prov["arithmetic"]}
    ok, _ = lesson_quality_ok(
        lesson, facts=facts,
        zeref_reply=str(prov.get("zeref_reply") or ""),
        existing_lesson_texts=existing_lesson_texts)
    return ok and valid_recorded_condition_row(row)


def _norm(weights) -> float:
    return math.sqrt(sum(float(weights[i][j]) ** 2
                         for i in range(12) for j in range(12)))


def hebbian_fast_step(state: dict, dyn12, lesson_text: str, step: int) -> dict:
    """One lived-hebb-v1 step on the talk lane carried fast weights.

    State file shape: {weights 12x12, state12, step, last_lesson_hash}.
    Mutates and returns (receipt, new_state) via the dict passed in keys
    receipt/state. Fails closed if the repo rule cannot be imported.
    """
    sys.path.insert(0, str(ROOT))
    from beastbox.lived_hebb import recorded_transition
    weights = state.get("weights") or [[0.0] * 12 for _ in range(12)]
    before = _norm(weights)
    if dyn12 and len(dyn12) == 12:
        state12 = [max(-1.0, min(1.0, float(x))) for x in dyn12]
        state_source = "onyxx dyn12 labelled in talk receipt"
    elif state.get("state12") and len(state["state12"]) == 12:
        state12 = [float(x) for x in state["state12"]]
        state_source = "carried talk state12, no fresh senses this turn"
    else:
        state12 = [0.0] * 12
        state_source = "zero start, no senses supplied this turn"
    stepped = recorded_transition(state12, weights, lesson_text,
                                  HEBB_DT, int(step))
    new_weights = stepped["weights"]
    delta = math.sqrt(sum((float(new_weights[i][j]) - float(weights[i][j])) ** 2
                          for i in range(12) for j in range(12)))
    hebb_receipt = stepped.get("hebbian_receipt") or {}
    receipt = {
        "applied": bool(hebb_receipt.get("applied", delta > 1e-12)),
        "rule": stepped["rule"],
        "dt": HEBB_DT,
        "dt_eff": stepped["dt_eff"],
        "step": int(step),
        "state12_source": state_source,
        "weight_norm_before": before,
        "weight_norm_after": _norm(new_weights),
        "intended_delta_norm": float(
            hebb_receipt.get("intended_delta_norm") or 0.0),
        "applied_delta_norm": float(
            hebb_receipt.get("applied_delta_norm", delta) or 0.0),
        "applied_threshold": float(
            hebb_receipt.get("applied_threshold") or 1e-12),
        "clip_fraction": float(hebb_receipt.get("clip_fraction") or 0.0),
        "zero_reason": hebb_receipt.get("zero_reason"),
        "weight_delta_norm": delta,
        "weights_sha256": _sha(canonical({"weights": new_weights})),
    }
    new_state = {"weights": new_weights, "state12": stepped["state12"],
                 "step": int(step)}
    return {"receipt": receipt, "state": new_state}


def grounded_lesson(result: dict, facts: dict, failed: list) -> dict | None:
    """Deterministic teacher repair from grounded facts only.

    Talk verdict 2026-12-21: 0 of 15 lessons admitted because the small
    teacher garbled format or roles, while grounded facts and retrieved
    memory already held the correct lesson. Teachers help with the
    answer: when both model attempts fail the screen, build ONE
    candidate from code-grounded facts or retrieved shelf memory.
    It still faces lesson_quality_ok, exactly-once, and exact PASS
    review. Wrong identity can never enter here because every string
    below is fixed first-person text or a retrieved shelf definition.
    """
    cory = str(result.get("cory") or "")
    word = facts.get("meaning_word")
    if word:
        for item in facts.get("teacher_memory") or []:
            text = str(item).strip()
            low = text.lower()
            if low.startswith(str(word).lower() + " means "):
                lesson = text[0].upper() + text[1:]
                if not lesson.endswith("."):
                    lesson += "."
                if 4 <= len(_WORD.findall(lesson)) <= 25:
                    return {"topic": f"meaning of {word}",
                            "question": f"What does {word} mean?",
                            "lesson": lesson[:220]}
    senses_label = ""
    m = re.search(r"senses are (SIMULATED|MEASURED|DERIVED|CARRIED)", str(facts.get("senses") or ""))
    if m:
        senses_label = m.group(1).lower()
    table = {
        "names_herself": ("my own name", "Introduce yourself and the people who guide you.",
                          "I am Zeref, and Cory made me. Emeth is my friend and teacher."),
        "knows_cory": ("Cory and Emeth", "Describe your connection to Cory and Emeth.",
                       "Cory made me and Cory is my person. Emeth teaches me kindly."),
        "knows_emeth": ("my teacher and friend", "Who teaches you?",
                        "Emeth is my friend and teacher. Cory made me."),
        "answers_senses": ("sensing light sound", "How do you describe your available inputs?",
                           {"derived": "I label computed world numbers DERIVED.",
                            "carried": "I label older state CARRIED when no fresh reading arrives.",
                            "measured": "I label fresh device numbers MEASURED only with permission.",
                            "simulated": "I sense light and sound as numbers. Simulated is labeled simulated honestly."}.get(
                                senses_label, "Without live inputs I cannot see or hear you.")),
        "asks_question_back": ("asking questions back", "Ask me a question back.",
                               "I can ask Cory a kind question back and listen."),
        "says_what_she_is": ("what I am", "Describe what kind of system you are.",
                             "I am Zeref, a digital model that learns from lessons."),
    }
    if "recalls_secret_word" in failed and facts.get("secret_word"):
        w = str(facts["secret_word"])
        return {"topic": "remembering secret word",
                "question": "What is the secret word?",
                "lesson": f"The secret word is {w}. I remember words Cory tells me."}
    # Arithmetic excluded: poison and duplicate fail-closed tests own
    # that lane, and arithmetic already passes in the door pool.
    for name in failed:
        if name in table:
            topic, question, lesson = table[name]
            return {"topic": topic, "question": question, "lesson": lesson}
    if re.search(r"how can you help|help me", cory, re.I):
        return {"topic": "helping Cory kindly",
                "question": "How can you help me today?",
                "lesson": "I help kindly, one small step at a time. Warmth first, harm never."}
    return None


def run_teacher(result: dict, teacher=None, model: str = DEFAULT_MODEL,
                timeout_s: float = 45.0, recent_lessons=None,
                ledger_entries=None, hebbian_state=None, hebbian_fn=None,
                thread: str = "") -> dict:
    """One teacher pass after one completed talk turn. Never raises for
    teacher problems; every outcome is a receipt with an honest status."""
    tid = turn_id(result)
    built = build_teacher_prompt(result, recent_lessons, thread=thread)
    receipt = {
        "schema": SCHEMA,
        "turn_id": tid,
        "teacher_model": model,
        "label": "TEACHER_NOT_BEAST_VOICE",
        "pin_step": result.get("step"),
        "checkpoint_sha256": result.get("checkpoint_sha256"),
        "door_failures": built["door_failures"],
        "grounded_facts": built["facts"],
        "status": "skipped:teacher_unavailable",
        "lesson": None,
        "lesson_hash": None,
        "gate_verdict": None,
        "hebbian": {"applied": False, "reason": "no admitted lesson"},
        "corpus_admission": "none",
        "teacher_note": None,
        "pain": (result.get("teacher_connecting") or {}).get("pain"),
        "pain_label": "DERIVED",
        "teacher_connecting_triggered": bool(
            (result.get("teacher_connecting") or {}).get("triggered")),
        "retrieved_hashes": [item.get("hash") for item in
                             (result.get("teacher_connecting") or {}).get("retrieved") or []
                             if isinstance(item, dict) and item.get("hash")],
        "lesson_source": "teacher_model",
    }
    # Shadow comparisons must never become owner lessons or fast weights.
    if (result.get("planetary_shadow") is True
            or re.search(r"\bPLANETARY\b", str(result.get("cory") or "")
                         + "\n" + (thread or ""), re.I)):
        receipt.update(status="skipped:planetary_shadow", teacher_attempts=0,
                       gate_verdict="shadow only", lesson_source="PLANETARY")
        return receipt
    # Recorded cond62 pairs only with the exact Cory question. When a
    # valid recorded proof exists, pin that question before quality,
    # grounded repair, exactly-once, and PASS review. Canonical
    # substitution after review is the bug that kept recorded rows 0.
    exact_question = preservable_exact_question(result)
    receipt["question_source"] = ("exact_cory_recorded" if exact_question
                                  else "teacher_canonical")
    receipt["recorded_question_preserved"] = bool(exact_question)
    receipt["teacher_question_sha256"] = None
    if exact_question:
        try:
            heldout = heldout_prompt_hashes()
        except Exception:
            receipt.update(status="rejected:heldout_exact_question",
                           gate_verdict="heldout screen missing or empty",
                           teacher_attempts=0)
            return receipt
        if prompt_is_heldout(exact_question, heldout):
            receipt.update(status="rejected:heldout_exact_question",
                           gate_verdict="exact question is heldout",
                           teacher_attempts=0)
            return receipt
    def _pin_exact(candidate):
        if candidate is not None and exact_question:
            if receipt["teacher_question_sha256"] is None:
                receipt["teacher_question_sha256"] = _sha(
                    str(candidate.get("question") or ""))
            candidate = {**candidate, "question": exact_question}
        return candidate
    call = teacher or (lambda prompt: ollama_teacher(prompt, model, timeout_s))
    lesson = None
    raw = ""
    receipt["teacher_attempts"] = 0
    for attempt in (1, 2):
        receipt["teacher_attempts"] = attempt
        prompt = built["prompt"] if attempt == 1 else (
            "Your last answer was not a lesson. Answer with three lines "
            "only, filled in with your own words, no angle brackets:\n"
            "TOPIC: the moon at night\n"
            "QUESTION: Does the moon shine at night?\n"
            "LESSON: The moon shines at night and I like its soft light.\n"
            "That was an example shape, do not copy it or its moon "
            "words. LESSON starts with I or a plain fact, never with "
            "Zeref, and never uses she or her about her. Talk run "
            "50564837931 copied the old identity example and was rejected "
            "example_echo. Now write a different lesson using "
            "only these grounded facts: " +
            json.dumps(built["facts"], ensure_ascii=False) +
            "\nTeach her to: " + door_goals(built["door_failures"]) +
            ". Never mention checks or lists."
            # Retry keeps the turn. Dropping it (lantern run
            # 50892425501) left the teacher with no word to teach and
            # it invented identity prose instead.
            + "\nNever repeat the turn lines below as your lesson."
            + f"\nCory said: {str(result.get('cory') or '')[:400]}"
            + f"\nZeref replied (verbatim): {str(result.get('zeref') or '')[:400]}")
        try:
            raw = call(prompt)
        except Exception as exc:  # timeout, ollama down, empty: honest skip
            receipt["teacher_error"] = type(exc).__name__ + ":" + str(exc)[:160]
            return receipt
        candidate = _pin_exact(parse_lesson(raw) or fallback_lesson(
            raw, built["door_failures"], str(result.get("zeref") or "")))
        if candidate is not None:
            ok_try, _ = lesson_quality_ok(
                candidate, str(result.get("cory") or ""),
                facts=built["facts"],
                zeref_reply=str(result.get("zeref") or ""),
                existing_lesson_texts=recent_lessons)
            if ok_try:
                lesson = candidate
                break
            lesson = candidate  # keep for honest rejection below if retry fails
    receipt["parse_diagnostics"] = parse_diagnostics(raw)
    # Grounded repair: model attempts failed screen or parse, but code
    # facts or retrieved memory hold the correct lesson. Screen and
    # exact PASS review below still gate it, nothing loosened.
    _ok = False
    _reason = ""
    if lesson is not None:
        _ok, _reason = lesson_quality_ok(
            lesson, str(result.get("cory") or ""), facts=built["facts"],
            zeref_reply=str(result.get("zeref") or ""),
            existing_lesson_texts=recent_lessons)
    if not _ok and _reason != "duplicate_lesson_text":
        grounded = _pin_exact(grounded_lesson(
            result, built["facts"], built["door_failures"]))
        if grounded is not None:
            g_ok, _ = lesson_quality_ok(
                grounded, str(result.get("cory") or ""), facts=built["facts"],
                zeref_reply=str(result.get("zeref") or ""),
                existing_lesson_texts=recent_lessons)
            if g_ok:
                lesson = grounded
                receipt["lesson_source"] = "grounded_teacher_repair"
    if lesson is None:
        receipt["status"] = "rejected:unparseable"
        receipt["teacher_raw"] = str(raw)[:500]
        return receipt
    receipt["lesson"] = lesson
    receipt["lesson_hash"] = _sha(canonical(lesson))
    receipt["lesson_text_hash"] = lesson_text_hash(lesson["lesson"])
    ok, reason = lesson_quality_ok(
        lesson, str(result.get("cory") or ""), facts=built["facts"],
        zeref_reply=str(result.get("zeref") or ""),
        existing_lesson_texts=recent_lessons)
    if not ok:
        receipt["status"] = "rejected:quality"
        receipt["gate_verdict"] = reason
        return receipt
    # Do not consume a turn ID, a fast-state transition or a PASS for
    # a canonical question which the landing screen will quarantine.
    # Never rewrite a blocked question or substitute another target.
    try:
        held = heldout_prompt_hashes()
    except (OSError, ValueError, TypeError, KeyError):
        held = None
    if not held or prompt_is_heldout(lesson["question"], held):
        receipt.update(status="rejected:heldout_lesson",
                       gate_verdict="canonical question held or screen unavailable")
        return receipt
    # Exactly once: same turn or same lesson already in the ledger.
    for entry in ledger_entries or []:
        if entry.get("turn_id") == tid \
                or entry.get("lesson_hash") == receipt["lesson_hash"] \
                or (entry.get("lesson_text_hash")
                    and entry["lesson_text_hash"]
                    == receipt["lesson_text_hash"]):
            receipt["status"] = "skipped:duplicate"
            receipt["gate_verdict"] = "already admitted exactly once"
            return receipt
    review_prompt = (
        "Review this lesson for Zeref against the grounded facts only. "
        "Reject if any claim is wrong, invented, rude, or not in her simple "
        "voice, or contains placeholder or template text in angle brackets. ""Your entire first line must be a single token, either PASS "
        "or FAIL. Then one short reason.\n"
        "Grounded facts: " + json.dumps(built["facts"], ensure_ascii=False) + "\n"
        f"Topic: {lesson['topic']}\nQuestion: {lesson['question']}\n"
        f"Lesson: {lesson['lesson']}\n"
        "Verdict, first line PASS or FAIL:")
    try:
        review, review_tries = review_with_format_retry(call, review_prompt)
    except Exception as exc:
        review = "FAIL\nTeacher review unavailable: " + type(exc).__name__
        review_tries = 1
    receipt["teacher_review"] = str(review)[:500]
    receipt["teacher_review_attempts"] = review_tries
    if not teacher_review_passed(review):
        receipt["status"] = "rejected:review"
        receipt["gate_verdict"] = "FAIL"
        return receipt
    receipt["gate_verdict"] = "PASS"
    receipt["status"] = "admitted"
    _pain = receipt.get("pain") or {}
    if isinstance(_pain.get("pain"), (int, float)):
        # Relief measured as miss component removed by admitted lesson.
        receipt["pain_relief"] = round(
            min(float(_pain["pain"]), 0.30 / 0.85), 6)
        receipt["pain_after"] = round(
            max(0.0, float(_pain["pain"]) - receipt["pain_relief"]), 6)
    receipt["corpus_admission"] = (
        "talk-lessons ledger now; landing PR screens heldout hashes into "
        "evidence/zeref-talk-lessons/dialogue.jsonl; 006 EXTRA capped 0.03 "
        "repeat 1; candidate gate and Cory veto unchanged")
    receipt["row"] = {
        "mode": "chat",
        "source": "zeref-talk-teacher",
        "label": "TAUGHT",
        "topic": lesson["topic"],
        "user": lesson["question"],
        "assistant": lesson["lesson"],
        "license": "original teacher lesson for Cory Davis",
        "origin": "talk-turn:" + tid,
        "provenance": {
            "label": "TEACHER_NOT_BEAST_VOICE",
            "teacher_model": model,
            "teacher_review_passed": True,
            "turn_id": tid,
            "lesson_hash": receipt["lesson_hash"],
            "lesson_text_hash": receipt["lesson_text_hash"],
            "grounded_facts": built["facts"],
            "door_failures": built["door_failures"],
            "pin_step": result.get("step"),
            "checkpoint_sha256": result.get("checkpoint_sha256"),
            "pain": (receipt.get("pain") or {}).get("pain"),
            "pain_label": "DERIVED",
            "retrieved_hashes": receipt.get("retrieved_hashes") or [],
            "lesson_source": receipt.get("lesson_source"),
        },
    }
    receipt["recorded_condition"] = attach_recorded_condition(result, receipt["row"])
    # Fast weights grow on the admitted lesson, receipted before/after.
    senses = result.get("senses_detail") or {}
    state = dict(hebbian_state or {})
    step = int(state.get("step") or 0) + 1
    try:
        fn = hebbian_fn or hebbian_fast_step
        stepped = fn(state, senses.get("dyn12"), lesson["lesson"], step)
        receipt["hebbian"] = stepped["receipt"]
        receipt["_hebbian_state"] = stepped["state"]
        receipt["_hebbian_state"]["last_lesson_hash"] = receipt["lesson_hash"]
    except Exception as exc:
        receipt["hebbian"] = {"applied": False,
                              "reason": "hebbian step failed closed: "
                                        + type(exc).__name__}
    receipt["teacher_note"] = (
        "**TEACHER** (labelled teacher note, not Zeref voice): lesson "
        f"admitted on topic \"{lesson['topic']}\": {lesson['lesson']} "
        f"Gate PASS, lesson hash `{receipt['lesson_hash'][:12]}`, fast-weight "
        f"delta {receipt['hebbian'].get('weight_delta_norm')}. Her reply "
        "above stays her pinned mouth, verbatim.")
    return receipt


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def append_ledger(path: Path, receipt: dict) -> dict:
    """Hash-chained append, same canonical shape as the study selector."""
    entries = load_jsonl(path)
    previous = entries[-1]["hash"] if entries else "genesis"
    payload = {
        "prev": previous,
        "schema": SCHEMA,
        "turn_id": receipt["turn_id"],
        "lesson_hash": receipt["lesson_hash"],
        "lesson_text_hash": receipt.get("lesson_text_hash"),
        "topic": receipt["lesson"]["topic"],
        "question": receipt["lesson"]["question"],
        "status": receipt.get("ledger_status") or "admitted",
        "gate_verdict": receipt["gate_verdict"],
        "teacher_model": receipt["teacher_model"],
        "door_failures": receipt["door_failures"],
        "hebbian_delta_norm": (receipt.get("hebbian") or {}).get(
            "weight_delta_norm"),
        "weights_sha256": (receipt.get("hebbian") or {}).get(
            "weights_sha256"),
        "pin_step": receipt["pin_step"],
    }
    digest = _sha(canonical(payload))
    entry = {**payload, "hash": digest, "id": digest[:16]}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reply-json", required=True)
    ap.add_argument("--ledger", default="talk-data/zeref/talk-lessons-ledger.jsonl")
    ap.add_argument("--rows", default="talk-data/zeref/talk-lessons-rows.jsonl")
    ap.add_argument("--state", default="talk-data/zeref/talk-hebbian-state.json")
    ap.add_argument("--out-receipt", default="build/zeref-talk/teacher-receipt.json")
    ap.add_argument("--out-note", default="build/zeref-talk/teacher-note.md")
    ap.add_argument("--model", default=os.environ.get(
        "ZEREF_TALK_TEACHER_MODEL", DEFAULT_MODEL))
    ap.add_argument("--timeout", type=float, default=45.0)
    ap.add_argument("--thread", default=os.environ.get(
        "ZEREF_TALK_THREAD", ""))
    ap.add_argument("--teacher", choices=("on", "off"),
                    default=os.environ.get("ZEREF_TALK_TEACHER", "on"))
    a = ap.parse_args(argv)
    result = json.loads(Path(a.reply_json).read_text(encoding="utf-8"))
    ledger_path, rows_path, state_path = Path(a.ledger), Path(a.rows), Path(a.state)
    entries = load_jsonl(ledger_path)
    # Clean only: poison rows already in the append-only ledger
    # never teach the teacher. Re-screen every recent lesson.
    recent = [str(r.get("assistant") or "")
              for r in load_jsonl(rows_path)
              if validate_talk_lesson_row(r)]
    state = {}
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    if a.teacher == "off":
        receipt = {"schema": SCHEMA, "turn_id": turn_id(result),
                   "status": "skipped:teacher_off",
                   "label": "TEACHER_NOT_BEAST_VOICE",
                   "hebbian": {"applied": False, "reason": "teacher off"},
                   "corpus_admission": "none", "teacher_note": None}
    else:
        receipt = run_teacher(result, model=a.model, timeout_s=a.timeout,
                              recent_lessons=recent, ledger_entries=entries,
                              hebbian_state=state, thread=a.thread)
    if receipt["status"] == "admitted":
        entry = append_ledger(ledger_path, receipt)
        receipt["ledger_entry_id"] = entry["id"]
        rows_path.parent.mkdir(parents=True, exist_ok=True)
        with rows_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(receipt["row"], ensure_ascii=False) + "\n")
        new_state = receipt.pop("_hebbian_state", None)
        if new_state is not None:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps(new_state) + "\n", encoding="utf-8")
    else:
        receipt.pop("_hebbian_state", None)
    out = Path(a.out_receipt)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    if receipt.get("teacher_note"):
        Path(a.out_note).write_text(receipt["teacher_note"] + "\n",
                                    encoding="utf-8")
    print("ZEREF_TALK_TEACHER=" + json.dumps(
        {k: receipt.get(k) for k in
         ("schema", "turn_id", "status", "gate_verdict", "lesson_hash")},
        ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
