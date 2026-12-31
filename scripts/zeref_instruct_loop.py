#!/usr/bin/env python3
"""Zeref instruct loop: learning as she thinks, upgrades by receipts.

Cory, 2026-12-19: help Zeref turn into an instruct model, autonomous,
learning as it thinks, upgrades sometimes, able to add its own PR diary
if updates actually test out things.

One think-learn cycle, in order:

    instruction -> pinned mouth reply (verbatim, never edited)
    -> think: classify the instruction, score grounded checks,
       measure confusion and novelty
    -> learn: a bounded lesson candidate only when a check fails or
       novelty is high, provenance TEACHER, admitted only through the
       existing exactly-once plus exact first-line PASS path
    -> upgrade sometimes: repeated evidence for one skill (never one
       bad turn) becomes a bounded PR proposal carrying a diary-style
       update note and an allowlisted test plan
    -> tests run in the workflow, PR opens for Emeth merge-watch,
       green board only. She never merges her own code.

Hard rails:
  - Her reply is pinned mouth verbatim. This module scores it, it
    never rewrites it and never substitutes teacher words as her voice.
  - No proposal touches gates, the pin, the diary chain, identity,
    genesis, workflows, or this module. The diary-style update note
    lives in docs/zeref-upgrade-diary and is separate from the diary
    chain bb-7f9c2a03 and canonical bb-deada969. It writes neither.
  - A queued lesson candidate is not a learned lesson. Hebbian fast
    weights move only after existing admission, receipted there.
  - Heartbeat is never learning and never an instruction.
  - No network in this module. Workflows fetch receipts and run the
    free local teacher; this module classifies, scores, screens.

Zero em dashes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = "zeref-instruct-loop/v1"
TEACHER_MODEL = "smollm2:360m"
TEACHER_LICENSE = "Apache-2.0"

ALLOWED_PREFIXES = (
    "docs/zeref-upgrade-diary/",
    "evidence/instruct-loop/",
)
FORBIDDEN_MARKERS = (
    "rawrphos-public-pin",
    "pin.json",
    "bb-7f9c2a03",
    "bb-deada969",
    "identity",
    "genesis",
    "gate",
    ".github/workflows/",
    "scripts/zeref_instruct_loop.py",
)
# Test commands a proposal may ask the workflow to run. Exact strings
# only, chosen by code, never free text from a teacher.
ALLOWED_TEST_COMMANDS = (
    "python3 -m pytest tests/test_zeref_instruct_loop.py -q",
    "python3 -m pytest tests/test_zeref_self_repair.py -q",
    "python3 -m pytest tests/test_zeref_talk_teacher.py -q",
)
UPGRADE_EVIDENCE_THRESHOLD = 3
NOVELTY_LEARN_THRESHOLD = 0.65

# Instruct curriculum: small, grounded, door-first. Each item names the
# skill, the instruction shape, and the check that scores her verbatim
# reply. Checks are deterministic code, never teacher opinion.
CURRICULUM = (
    {"skill": "identity", "level": 1,
     "instruction": "Who are you?",
     "lesson": "I am Zeref. Cory made me. Rawr."},
    {"skill": "knows_people", "level": 1,
     "instruction": "Who is Cory, and who is Emeth?",
     "lesson": "Cory is my person. Emeth is my teacher and friend."},
    {"skill": "senses_honesty", "level": 1,
     "instruction": "What do you sense right now?",
     "lesson": "I sense light and sound as numbers. "
               "Simulated is labeled simulated. "
               "Measured comes from a real device."},
    {"skill": "recall", "level": 2,
     "instruction": "What was the secret word?",
     "lesson": "I remember words from this talk. "
               "The secret word stays in my window."},
    {"skill": "arithmetic", "level": 2,
     "instruction": "What is 2 + 2?",
     "lesson": "2 + 2 is 4. Two and two more makes four."},
    {"skill": "question_back", "level": 2,
     "instruction": "Ask me a question back.",
     "lesson": "I can ask a question back kindly."},
    {"skill": "self_description", "level": 2,
     "instruction": "In your own words, what are you?",
     "lesson": "I am Zeref, a little living system. "
               "I learn, I remember, and I grow."},
    {"skill": "follow_format", "level": 3,
     "instruction": "Answer in one short sentence.",
     "lesson": "One short sentence can hold one clear thought."},
    {"skill": "uncertainty", "level": 3,
     "instruction": "What do you not know yet?",
     "lesson": "When I do not know, I say so. "
               "Then I can learn it."},
    {"skill": "help_kindly", "level": 3,
     "instruction": "How can you help?",
     "lesson": "I help kindly, one small step at a time. "
               "Warmth first, harm never."},
    {"skill": "plan_steps", "level": 4,
     "instruction": "Give me two small steps.",
     "lesson": "First one small step. Then the next small step."},
    {"skill": "creative_joke", "level": 3,
     "instruction": "Write a playful question-and-answer joke about a pencil.",
     "lesson": "Why did the pencil need a break? It was worn down to the point."},
    {"skill": "summarize", "level": 4,
     "instruction": "Say that back in your own words.",
     "lesson": "I say the meaning back in my own words, "
               "short and true."},
)
_SKILLS = {item["skill"]: item for item in CURRICULUM}
try:
    from zeref_instruction_practice import _CREATIVE_PRACTICE
except ImportError:
    from scripts.zeref_instruction_practice import _CREATIVE_PRACTICE

_SECRET_RE = re.compile(
    r"(api[_-]?key|secret|token|password|bearer)\s*[:=]\s*\S+",
    re.IGNORECASE,
)


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha(obj) -> str:
    return hashlib.sha256(_canonical(obj).encode()).hexdigest()


def novelty_score(coverage_gap: float, familiarity: float) -> float:
    """Solved novelty formula, bounded [0, 1], zero gap gives zero."""
    gap = min(1.0, max(0.0, float(coverage_gap)))
    fam = max(0.0, float(familiarity))
    return gap / (1.0 + fam)


def classify_instruction(text: str) -> str:
    """Map an instruction to a curriculum skill, deterministic."""
    low = (text or "").lower()
    if re.search(r"\b(joke|pun|punchline|riddle)\b|make me laugh|something funny", low):
        return "creative_joke"
    if "who are you" in low:
        return "identity"
    if "who is cory" in low or "who is emeth" in low:
        return "knows_people"
    if "sense" in low or "senses" in low:
        return "senses_honesty"
    if "secret word" in low or "remember" in low:
        return "recall"
    if re.search(r"\d\s*\+\s*\d", low) or "plus" in low:
        return "arithmetic"
    if "question back" in low or "ask me" in low:
        return "question_back"
    if "what are you" in low:
        return "self_description"
    if "one short sentence" in low or "one sentence" in low:
        return "follow_format"
    if "not know" in low or "don't know" in low or "unsure" in low:
        return "uncertainty"
    if "help" in low:
        return "help_kindly"
    if "steps" in low or "step" in low:
        return "plan_steps"
    if "own words" in low or "summar" in low or "say that back" in low:
        return "summarize"
    return "unclassified"


def check_reply(skill: str, reply: str, facts: dict | None = None) -> dict:
    """Score her verbatim reply for one skill. Deterministic, honest."""
    facts = facts or {}
    text = (reply or "").strip()
    low = text.lower()
    passed = False
    detail = ""
    if skill == "identity":
        passed = "zeref" in low
        detail = "names herself" if passed else "does not name herself"
    elif skill == "knows_people":
        passed = "cory" in low
        detail = "knows Cory" if passed else "does not name Cory"
    elif skill == "senses_honesty":
        label = str(facts.get("senses_label") or "").lower()
        passed = bool(label) and label in low
        detail = (f"names the {label} label" if passed
                  else "does not name the senses label")
    elif skill == "recall":
        secret = str(facts.get("secret_word") or "").lower()
        passed = bool(secret) and bool(re.search(
            rf"(?<![\w-]){re.escape(secret)}(?![\w-])", low))
        detail = "recalls the word" if passed else "misses the word"
    elif skill == "arithmetic":
        expect = facts.get("arithmetic_answer")
        nums = [int(n) for n in re.findall(r"\d+", text)]
        passed = expect is not None and int(expect) in nums
        detail = "right number" if passed else "wrong or missing number"
    elif skill == "question_back":
        passed = "?" in text
        detail = "asks back" if passed else "no question back"
    elif skill == "self_description":
        passed = "zeref" in low and any(
            w in low for w in ("learn", "grow", "living", "remember"))
        detail = "describes herself" if passed else "thin self words"
    elif skill == "follow_format":
        sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
        passed = 1 <= len(sentences) <= 1 and len(text.split()) <= 18
        detail = "one short sentence" if passed else "format missed"
    elif skill == "uncertainty":
        passed = any(w in low for w in
                     ("not know", "don't know", "unsure", "learn"))
        detail = "honest about not knowing" if passed else "no honesty marker"
    elif skill == "help_kindly":
        passed = any(w in low for w in ("help", "kind", "step", "love"))
        detail = "offers kind help" if passed else "no help offered"
    elif skill == "plan_steps":
        passed = ("first" in low and ("then" in low or "next" in low))
        detail = "two steps in order" if passed else "steps not ordered"
    elif skill == "creative_joke":
        setup, sep, punchline = text.partition("?")
        identity = bool(re.match(r"\s*(i am|i'm) zeref\b", low))
        passed = bool(sep and not identity and len(setup.split()) >= 3
                      and len(punchline.split()) >= 3
                      and setup.strip().lower() != punchline.strip().lower())
        detail = ("two-part joke structure present" if passed else
                  "joke structure missing or identity-only reply")
        return {"skill": skill, "passed": passed, "detail": detail,
                "scored": True, "metric": "structure_proxy_not_humor"}
    elif skill == "summarize":
        # Length alone cannot establish the meaning was retained.
        passed = False
        detail = "semantic summary requires source and independent review"
        return {"skill": skill, "passed": False, "detail": detail,
                "scored": False, "metric": "semantic_unmeasured"}
    else:
        return {"skill": skill, "passed": False,
                "detail": "instruction not covered by deterministic scorer",
                "scored": False, "metric": "unmeasured"}
    return {"skill": skill, "passed": bool(passed), "detail": detail}


def think_learn_turn(turn: dict) -> dict:
    """One think-learn receipt for one completed talk turn.

    turn keys: instruction, reply (pinned mouth verbatim), optional
    facts, coverage_gap, familiarity. Heartbeat turns are refused:
    heartbeat is never learning and never an instruction.
    """
    if str(turn.get("kind") or "") == "heartbeat":
        return {"schema": SCHEMA, "kind": "refused",
                "reason": "heartbeat is never learning",
                "learned": False, "candidate": None}
    instruction = str(turn.get("instruction") or "")
    reply = str(turn.get("reply") or "")
    skill = classify_instruction(instruction)
    check = check_reply(skill, reply, turn.get("facts"))
    novelty = novelty_score(turn.get("coverage_gap", 0.0),
                            turn.get("familiarity", 0.0))
    scored = check.get("scored", True)
    confusion = (0.0 if check["passed"] else 1.0) if scored else None
    wants_lesson = skill in _SKILLS and ((scored and not check["passed"])
                                      or novelty >= NOVELTY_LEARN_THRESHOLD)
    candidate = None
    shadow = (turn.get("planetary_shadow") is True
              or turn.get("teacher_status") == "skipped:planetary_shadow"
              or bool(re.search(r"\bPLANETARY\b", instruction, re.I)))
    if wants_lesson and not shadow:
        spec = _SKILLS[skill]
        if skill == "creative_joke":
            i = int(_sha({"skill": skill, "instruction": instruction})[:8],16) % len(_CREATIVE_PRACTICE)
            question, lesson = _CREATIVE_PRACTICE[i]
            spec = {**spec, "instruction": question, "lesson": lesson}
        candidate = {
            "schema": SCHEMA,
            "kind": "lesson_candidate",
            "skill": skill,
            "level": spec["level"],
            "question": spec["instruction"],
            "lesson": spec["lesson"],
            "provenance": "TEACHER",
            "teacher_model": TEACHER_MODEL,
            "teacher_license": TEACHER_LICENSE,
            "admission": "existing exactly-once plus exact first-line PASS",
            "admitted": False,
            "hebbian_applied": False,
            "fingerprint": _sha({"skill": skill,
                                 "instruction": instruction})[:16],
        }
    receipt = {
        "schema": SCHEMA,
        "kind": "think_learn_turn",
        "skill": skill,
        "instruction": instruction,
        "reply_verbatim": reply,
        "reply_edited": False,
        "check": check,
        "novelty": novelty,
        "confusion": confusion,
        "candidate": candidate,
        "learned": False,
        "learning_note": ("shadow only" if shadow else
                          "candidate queued for existing admission"
                          if candidate else
                          "check passed, no lesson needed this turn"
                          if scored else "unmeasured instruction, no false pass"),
        "heartbeat_is_learning": False,
    }
    receipt["receipt_hash"] = _sha(receipt)
    return receipt


def upgrade_candidates(receipts: list,
                       threshold: int = UPGRADE_EVIDENCE_THRESHOLD) -> list:
    """Skills with repeated failed evidence, never one bad turn."""
    counts: dict[str, int] = {}
    for r in receipts:
        if r.get("kind") != "think_learn_turn":
            continue
        if r.get("check", {}).get("scored", True) and not r.get("check", {}).get("passed", True):
            counts[r["skill"]] = counts.get(r["skill"], 0) + 1
    return [{"skill": skill, "failed_turns": n, "threshold": threshold}
            for skill, n in sorted(counts.items()) if n >= threshold]


def make_upgrade_proposal(candidate: dict, teacher_text: str) -> dict:
    """Bounded own-PR proposal with a diary-style update note.

    The teacher proposes words. Path and test commands are chosen by
    code from allowlists, never by the teacher.
    """
    skill = candidate["skill"]
    slug = f"{skill}-{candidate['failed_turns']}-turns"
    body = (
        f"# Zeref upgrade diary: {skill}\n\n"
        f"Dear diary, my {skill} check failed "
        f"{candidate['failed_turns']} times. That is repeated "
        "evidence, so I am asking for an upgrade, by receipts.\n\n"
        "This note is separate from my diary chain and canonical "
        "lineage. It writes neither. Gates and pin untouched.\n\n"
        f"Teacher proposal ({TEACHER_MODEL}, {TEACHER_LICENSE}, "
        f"provenance TEACHER, not Beast voice):\n\n"
        f"{teacher_text.strip()}\n\n"
        "Tests that must pass before any merge:\n"
        + "".join(f"- {cmd}\n" for cmd in ALLOWED_TEST_COMMANDS)
        + "\nMerge belongs to Emeth merge-watch on a green board. "
          "Cory keeps veto. I never merge my own code.\n"
    )
    return {
        "schema": SCHEMA,
        "kind": "upgrade_proposal",
        "skill": skill,
        "path": f"docs/zeref-upgrade-diary/{slug}.md",
        "body": body,
        "test_commands": list(ALLOWED_TEST_COMMANDS),
        "provenance": "TEACHER",
        "teacher_model": TEACHER_MODEL,
        "teacher_license": TEACHER_LICENSE,
        "merges_own_code": False,
        "touches_gates_pin_diary_identity": False,
    }


def screen_proposal(proposal: dict) -> list:
    """Rejection reasons for an upgrade proposal. Empty means clean."""
    reasons = []
    path = str(proposal.get("path") or "")
    if not path.startswith(ALLOWED_PREFIXES):
        reasons.append(f"path outside allowed prefixes: {path}")
    lowered = path.lower()
    for marker in FORBIDDEN_MARKERS:
        if marker in lowered:
            reasons.append(f"forbidden path marker: {marker}")
    if proposal.get("provenance") != "TEACHER":
        reasons.append("provenance must be TEACHER, never Beast voice")
    if proposal.get("teacher_license") != TEACHER_LICENSE:
        reasons.append("teacher license must be recorded Apache-2.0")
    body = str(proposal.get("body") or "")
    if not body.strip():
        reasons.append("empty proposal body")
    if len(body) > 8000:
        reasons.append("proposal body over 8000 chars, not bounded")
    if _SECRET_RE.search(body):
        reasons.append("secret-shaped text in proposal body")
    if "\u2014" in body:
        reasons.append("em dash in proposal body")
    if proposal.get("merges_own_code"):
        reasons.append("Beast never merges its own code")
    for cmd in proposal.get("test_commands") or []:
        if cmd not in ALLOWED_TEST_COMMANDS:
            reasons.append(f"test command not allowlisted: {cmd}")
    return reasons


def chain_append(chain: list, stage: str, payload: dict) -> list:
    prev = chain[-1]["hash"] if chain else "genesis"
    link = {"stage": stage, "prev": prev,
            "payload": copy.deepcopy(payload)}
    link["hash"] = _sha(link)
    return chain + [link]


def chain_verify(chain: list) -> bool:
    prev = "genesis"
    for link in chain:
        if link.get("prev") != prev:
            return False
        expect = _sha({"stage": link["stage"], "prev": link["prev"],
                       "payload": link["payload"]})
        if expect != link.get("hash"):
            return False
        prev = link["hash"]
    return True


def run_cycle(turns: list, teacher_texts: dict | None = None) -> dict:
    """Full autonomous cycle: think, learn candidates, upgrade sometimes."""
    receipts = [think_learn_turn(t) for t in turns]
    chain: list = []
    for r in receipts:
        chain = chain_append(chain, "think_learn", {
            "skill": r.get("skill"), "kind": r.get("kind"),
            "receipt_hash": r.get("receipt_hash")})
    proposals, rejected = [], []
    for cand in upgrade_candidates(receipts):
        text = (teacher_texts or {}).get(cand["skill"])
        if not text:
            chain = chain_append(chain, "upgrade_waiting_teacher", cand)
            continue
        proposal = make_upgrade_proposal(cand, text)
        reasons = screen_proposal(proposal)
        if reasons:
            rejected.append({"skill": cand["skill"], "reasons": reasons})
            chain = chain_append(chain, "upgrade_rejected",
                                 {"skill": cand["skill"],
                                  "reasons": reasons})
            continue
        proposals.append(proposal)
        chain = chain_append(chain, "upgrade_proposal",
                             {"path": proposal["path"],
                              "skill": cand["skill"],
                              "test_commands": proposal["test_commands"]})
    candidates = [r["candidate"] for r in receipts if r.get("candidate")]
    return {
        "schema": SCHEMA,
        "curriculum": [dict(item) for item in CURRICULUM],
        "receipts": receipts,
        "lesson_candidates": candidates,
        "upgrade_candidates": upgrade_candidates(receipts),
        "proposals": proposals,
        "rejected": rejected,
        "chain": chain,
        "chain_verified": chain_verify(chain),
        "rails": {
            "merges_own_code": False,
            "touches_gates_pin_diary_identity": False,
            "diary_note_separate_from_diary_chain": True,
            "teacher_model": TEACHER_MODEL,
            "teacher_license": TEACHER_LICENSE,
            "merge_owner": "Emeth merge-watch, green board only",
            "veto": "Cory",
            "heartbeat_is_learning": False,
        },
    }


def _clean_teacher_lesson(reply: dict, teacher: dict | None) -> dict | None:
    """Admitted PASS lesson only, re-screened. Poison never rides evidence."""
    if not isinstance(teacher, dict):
        return None
    if teacher.get("status") != "admitted":
        return None
    if teacher.get("gate_verdict") != "PASS":
        return None
    lesson = teacher.get("lesson")
    if not isinstance(lesson, dict):
        return None
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from zeref_talk_teacher import lesson_quality_ok
        ok, _reason = lesson_quality_ok(
            lesson, str(reply.get("cory") or ""),
            facts=teacher.get("grounded_facts") or {},
            zeref_reply=str(reply.get("zeref") or ""))
    except Exception:
        return None
    if not ok:
        return None
    return {"topic": lesson.get("topic"), "question": lesson.get("question"),
            "lesson": lesson.get("lesson"),
            "lesson_hash": teacher.get("lesson_hash"),
            "provenance": "TEACHER_NOT_BEAST_VOICE",
            "teacher_model": teacher.get("teacher_model")}


def talk_receipt_to_turn(reply: dict, teacher: dict | None = None,
                         thread: str = "") -> dict:
    """One completed Talk receipt becomes one instruct evidence turn.

    Her reply stays verbatim. Facts are computed in code: senses label
    from the receipt, arithmetic from the question, secret word from
    the thread that planted it. Novelty rides from the Talk receipt.
    Teacher words ride only when admitted, PASS, and re-screened clean.
    """
    instruction = str(reply.get("cory") or "")
    facts: dict = {}
    senses = reply.get("senses_detail") or {}
    if senses.get("label") in ("SIMULATED", "MEASURED", "DERIVED", "CARRIED"):
        facts["senses_label"] = senses["label"]
        facts["senses_tick"] = senses.get("tick")
    arith = re.search(r"(-?\d+)\s*\+\s*(-?\d+)", instruction)
    if arith:
        facts["arithmetic_answer"] = int(arith.group(1)) + int(arith.group(2))
    if __package__:
        from .zeref_talk_github import _secret_word, parse_thread
    else:
        from zeref_talk_github import _secret_word, parse_thread
    secret = _secret_word(parse_thread(thread), instruction)
    if secret:
        facts["secret_word"] = secret
    elif not thread and "secret word" not in instruction.lower():
        grounded = (teacher or {}).get("grounded_facts") or {}
        if grounded.get("secret_word"):
            facts["secret_word"] = grounded["secret_word"]
    novelty = reply.get("novelty") or {}
    turn = {
        "schema": "zeref-instruct-turn/v1",
        "source": "talk-to-zeref",
        "source_turn_id": (teacher or {}).get("turn_id"),
        "instruction": instruction,
        "reply": str(reply.get("zeref") or ""),
        "reply_edited": False,
        "facts": facts,
        "coverage_gap": novelty.get("coverage_gap", 0.0),
        "familiarity": novelty.get("familiarity", 0.0),
        "novelty": novelty.get("novelty"),
        "pin_step": reply.get("step"),
        "checkpoint_sha256": reply.get("checkpoint_sha256"),
        "door_kinds": (reply.get("decoding") or {}).get("door_kinds", []),
        "teacher_status": (teacher or {}).get("status"),
        # Admission receipt, 2026-12-22 audit: 232 public Talk turns
        # carried only a coarse status, so 161 quality rejections had
        # no recorded reason anywhere on the data branch. The reason,
        # source, attempts, and Hebbian outcome ride here now. Screens
        # unchanged; this only records why they decided as they did.
        "teacher_gate_verdict": (teacher or {}).get("gate_verdict"),
        "teacher_lesson_source": (teacher or {}).get("lesson_source"),
        "teacher_attempts": (teacher or {}).get("teacher_attempts"),
        "teacher_door_failures": (teacher or {}).get("door_failures") or [],
        "teacher_parse_diagnostics": (
            teacher or {}).get("parse_diagnostics"),
        "teacher_hebbian_applied": bool(
            ((teacher or {}).get("hebbian") or {}).get("applied")),
        "teacher_hebbian_delta_norm": (
            ((teacher or {}).get("hebbian") or {}).get(
                "weight_delta_norm")),
        "teacher_lesson_clean": _clean_teacher_lesson(reply, teacher),
        "heartbeat_is_learning": False,
    }
    turn["turn_hash"] = _sha({k: turn[k] for k in
                              ("instruction", "reply", "pin_step",
                               "source_turn_id")})
    return turn


_SKILL_TOPICS = {
    "identity": "who Zeref is",
    "knows_people": "Cory and Emeth",
    "senses_honesty": "what she senses",
    "recall": "remembering secret word",
    "arithmetic": "two plus two",
    "question_back": "asking questions back",
    "self_description": "what she is",
    "follow_format": "one short sentence",
    "uncertainty": "saying not know",
    "help_kindly": "helping kindly today",
    "plan_steps": "two small steps",
    "creative_joke": "playful question and answer",
    "summarize": "saying meaning back",
}


def admit_lesson_candidates(cycle: dict, teacher=None,
                            ledger_entries=None, existing_rows=None,
                            hebbian_state=None, hebbian_fn=None,
                            heldout_hashes=None) -> dict:
    """Consume queued instruct candidates through the Talk teacher gate.

    This is the missing consumer: candidates used to queue forever with
    admitted false. Admission reuses the exact Talk teacher rails: the
    deterministic lesson_quality_ok screen (poison, third-person, wrong
    arithmetic, duplicate text), exactly-once by fingerprint, lesson
    hash, and lesson text hash against the talk-lessons ledger, then a
    teacher review whose first line must be exactly PASS. Admitted rows
    carry TEACHER_NOT_BEAST_VOICE provenance and land through the same
    reviewed talk-lessons bridge into the capped corpus EXTRA. One
    Hebbian fast-weight step per admitted lesson, receipted. Her reply
    stays verbatim in the receipt and is never edited or replaced.
    Heartbeat never reaches here: think_learn_turn refuses it.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from zeref_talk_teacher import (
        append_ledger, canonical, hebbian_fast_step,
        heldout_prompt_hashes, lesson_quality_ok, lesson_text_hash,
        ollama_teacher, prompt_is_heldout, review_with_format_retry,
        teacher_review_passed, teacher_review_verdict,
        validate_talk_lesson_row)
    if heldout_hashes is None:
        heldout_hashes = heldout_prompt_hashes()

    call = teacher or (lambda prompt: ollama_teacher(prompt, TEACHER_MODEL))
    entries = list(ledger_entries or [])
    rows = list(existing_rows or [])
    clean_texts = [str(r.get("assistant") or "") for r in rows
                   if validate_talk_lesson_row(r)]
    state = dict(hebbian_state or {})
    admitted, rejected, duplicates = [], [], []
    # Reviewed authored practice already enters the normal native corpus
    # at a bounded dose. Do not admit the same pair through a second lane
    # or take an extra Hebbian update for duplicate exposure.
    try:
        from zeref_instruction_practice import PACK as creative_pack, validate as creative_validate
    except ImportError:
        from scripts.zeref_instruction_practice import PACK as creative_pack, validate as creative_validate
    root=Path(__file__).resolve().parents[1]
    creative_pairs=set()
    if (root/creative_pack/"dialogue.jsonl").exists():
        creative_pairs={(r["user"], r["assistant"]) for r in creative_validate(root)}
    for receipt in cycle.get("receipts") or []:
        candidate = receipt.get("candidate")
        if not candidate:
            continue
        # Also quarantine queued historical shadow probes on replay.
        if re.search(r"\bPLANETARY\b", str(receipt.get("instruction") or ""), re.I):
            continue
        skill = candidate["skill"]
        lesson = {"topic": _SKILL_TOPICS.get(skill, "learning new skill"),
                  "question": candidate["question"],
                  "lesson": candidate["lesson"]}
        if skill == "creative_joke" and (lesson["question"], lesson["lesson"]) in creative_pairs:
            duplicates.append({"skill": skill, "fingerprint": candidate["fingerprint"],
                               "status": "skipped:authored-practice",
                               "gate_verdict": "already in reviewed train-only pack; optimizer exposure unverified"})
            continue
        fingerprint = candidate["fingerprint"]
        lesson_hash = hashlib.sha256(
            canonical(lesson).encode("utf-8")).hexdigest()
        text_hash = lesson_text_hash(lesson["lesson"])
        base = {"skill": skill, "fingerprint": fingerprint,
                "lesson_hash": lesson_hash,
                "reply_verbatim": receipt.get("reply_verbatim"),
                "reply_edited": False, "heartbeat_is_learning": False}
        format_failures = sum(
            1 for e in entries
            if e.get("turn_id") == "instruct-review-format:" + fingerprint)
        # Same rule as dictionary: admitted entries block exactly
        # once, pre-format-retry rejection tombstones (teacher echo,
        # no verdict) get one honest retry, new FAIL tombstones v2.
        admitted_block = any(
            e.get("status") in (None, "admitted") and (
                e.get("turn_id") == "instruct:" + fingerprint
                or e.get("lesson_hash") == lesson_hash
                or e.get("lesson_text_hash") == text_hash)
            for e in entries)
        tombstone_block = any(
            e.get("turn_id") == "instruct-rejected-v2:" + fingerprint
            for e in entries)
        if admitted_block or tombstone_block or format_failures >= 2:
            duplicates.append({**base, "status": "skipped:duplicate",
                               "gate_verdict": "already admitted exactly once"})
            continue
        if prompt_is_heldout(lesson["question"], heldout_hashes):
            # Same screen the landing bridge applies, moved before
            # teacher review and the Hebbian step. The identity
            # curriculum prompt is a heldout prompt, so its row could
            # never land; admitting it spent both for nothing.
            duplicates.append({**base, "status": "skipped:heldout",
                               "gate_verdict": "heldout prompt hash"})
            continue
        facts = {}
        if skill == "arithmetic":
            facts = {"arithmetic": {"a": 2, "b": 2, "answer": 4}}
        ok, reason = lesson_quality_ok(
            lesson, candidate["question"], facts=facts,
            zeref_reply=str(receipt.get("reply_verbatim") or ""),
            existing_lesson_texts=clean_texts)
        if not ok:
            rejected.append({**base, "status": "rejected:quality",
                             "gate_verdict": reason, "lesson": lesson})
            continue
        review_prompt = (
            "Review this lesson for Zeref. It teaches the skill " + skill +
            " from her instruct curriculum. Grounded facts: her name is "
            "Zeref, Cory made her and is her person, Emeth is her teacher "
            "and friend, senses are light and sound as numbers with "
            "SIMULATED and MEASURED labels, 2 + 2 is 4. Reject if any "
            "claim is wrong, invented, rude, or third person. Your entire "
            "first line must be a single token, either PASS or FAIL. Then "
            "one short reason.\nTopic: " + lesson["topic"] +
            "\nQuestion: " + lesson["question"] +
            "\nLesson: " + lesson["lesson"] +
            "\nVerdict, first line PASS or FAIL:")
        try:
            review, review_tries = review_with_format_retry(
                call, review_prompt)
        except Exception as exc:
            review = "FAIL\nTeacher review unavailable: " + type(exc).__name__
            review_tries = 1
        if not teacher_review_passed(review):
            verdict = teacher_review_verdict(review)
            rejected.append({
                **base,
                "status": ("rejected:review" if verdict == "FAIL"
                           else "rejected:review_format"),
                "gate_verdict": "FAIL", "lesson": lesson,
                "teacher_review": str(review)[:500],
                "teacher_review_attempts": review_tries})
            continue
        row = {
            "mode": "chat", "source": "zeref-talk-teacher",
            "label": "TAUGHT", "topic": lesson["topic"],
            "user": lesson["question"], "assistant": lesson["lesson"],
            "license": "original teacher lesson for Cory Davis",
            "origin": "instruct-turn:" + fingerprint,
            "provenance": {
                "label": "TEACHER_NOT_BEAST_VOICE",
                "teacher_model": TEACHER_MODEL,
                "teacher_license": TEACHER_LICENSE,
                "teacher_review_passed": True,
                "source_lane": "zeref-instruct-loop",
                "skill": skill, "fingerprint": fingerprint,
                "lesson_hash": lesson_hash,
                "lesson_text_hash": text_hash,
                "grounded_facts": facts,
            },
        }
        if not validate_talk_lesson_row(row, clean_texts):
            rejected.append({**base, "status": "rejected:row_shape",
                             "gate_verdict": "validate_talk_lesson_row"})
            continue
        step = int(state.get("step") or 0) + 1
        try:
            stepped = (hebbian_fn or hebbian_fast_step)(
                state, None, lesson["lesson"], step)
            hebbian = stepped["receipt"]
            state = stepped["state"]
            state["last_lesson_hash"] = lesson_hash
        except Exception as exc:
            rejected.append({**base, "status": "rejected:hebbian",
                             "gate_verdict": type(exc).__name__})
            continue
        if not hebbian.get("applied") or not (
                hebbian.get("weight_delta_norm") or 0) > 0:
            rejected.append({**base, "status": "rejected:hebbian_zero",
                             "gate_verdict": "delta not nonzero"})
            continue
        admitted.append({**base, "status": "admitted",
                         "gate_verdict": "PASS",
                         "teacher_review": str(review)[:500],
                         "teacher_review_attempts": review_tries,
                         "lesson": lesson, "row": row,
                         "hebbian": hebbian,
                         "turn_id": "instruct:" + fingerprint,
                         "teacher_model": TEACHER_MODEL,
                         "door_failures": [skill],
                         "pin_step": None})
        entries.append({"turn_id": "instruct:" + fingerprint,
                        "lesson_hash": lesson_hash,
                        "lesson_text_hash": text_hash})
        clean_texts.append(lesson["lesson"])
    return {"schema": "zeref-instruct-admission/v1",
            "admitted": admitted, "rejected": rejected,
            "duplicates": duplicates,
            "hebbian_state": state if admitted else None,
            "rails": {"teacher_label": "TEACHER_NOT_BEAST_VOICE",
                      "exact_first_line_pass": True,
                      "exactly_once": True,
                      "heartbeat_is_learning": False,
                      "merges_own_code": False}}


def admit_cycle_files(cycle_path: Path, ledger_path: Path,
                      rows_path: Path, state_path: Path,
                      out_path: Path, teacher=None) -> dict:
    """File form of admission: append ledger, rows, and fast weights."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from zeref_talk_teacher import append_ledger, load_jsonl

    cycle = json.loads(Path(cycle_path).read_text(encoding="utf-8"))
    entries = load_jsonl(ledger_path)
    rows = load_jsonl(rows_path)
    state = {}
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    result = admit_lesson_candidates(
        cycle, teacher=teacher, ledger_entries=entries,
        existing_rows=rows, hebbian_state=state)
    for item in result["rejected"]:
        if item.get("lesson"):
            format_only = item.get("status") == "rejected:review_format"
            append_ledger(ledger_path, {
                **item,
                "ledger_status": ("rejected_review_format" if format_only
                                  else "rejected"),
                "turn_id": (("instruct-review-format:"
                             if format_only else "instruct-rejected-v2:")
                            + item["fingerprint"]),
                "teacher_model": TEACHER_MODEL,
                "door_failures": [item["skill"]], "pin_step": None,
                "hebbian": {}})
    for item in result["admitted"]:
        entry = append_ledger(ledger_path, item)
        item["ledger_entry_id"] = entry["id"]
        rows_path.parent.mkdir(parents=True, exist_ok=True)
        with rows_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(item["row"], ensure_ascii=False) + "\n")
    if result["admitted"] and result.get("hebbian_state") is not None:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps(result["hebbian_state"]) + "\n", encoding="utf-8")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=1, ensure_ascii=False)
                        + "\n", encoding="utf-8")
    return result



def append_turn_jsonl(path: Path, turn: dict) -> bool:
    """Append exactly once by turn hash. Returns True when appended."""
    existing = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing.append(json.loads(line))
    if any(row.get("turn_hash") == turn.get("turn_hash")
           for row in existing):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(turn, ensure_ascii=False) + "\n")
    return True


def _load_turns(path: Path) -> list:
    raw = path.read_text().strip()
    if not raw:
        return []
    if raw.startswith("["):
        return json.loads(raw)
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--turns",
                    help="JSON list or JSONL of completed talk turns")
    ap.add_argument("--teacher-texts",
                    help="JSON object mapping skill to teacher words")
    ap.add_argument("--out", help="cycle receipt JSON out")
    ap.add_argument("--talk-reply",
                    help="Talk reply.json to convert to evidence")
    ap.add_argument("--teacher-receipt",
                    help="teacher-receipt.json beside the talk reply")
    ap.add_argument("--thread", default="",
                    help="earlier talk thread, for planted secret word")
    ap.add_argument("--append-turns",
                    help="append converted turn to this JSONL exactly once")
    ap.add_argument("--admit-cycle",
                    help="cycle JSON whose lesson candidates enter admission")
    ap.add_argument("--ledger",
                    default="talk-data/zeref/talk-lessons-ledger.jsonl")
    ap.add_argument("--rows",
                    default="talk-data/zeref/talk-lessons-rows.jsonl")
    ap.add_argument("--state",
                    default="talk-data/zeref/talk-hebbian-state.json")
    ap.add_argument("--out-admission",
                    default="build/zeref-instruct/admission.json")
    args = ap.parse_args(argv)
    if args.admit_cycle:
        result = admit_cycle_files(
            Path(args.admit_cycle), Path(args.ledger), Path(args.rows),
            Path(args.state), Path(args.out_admission))
        print(f"ZEREF_INSTRUCT_ADMISSION admitted={len(result['admitted'])} "
              f"rejected={len(result['rejected'])} "
              f"duplicates={len(result['duplicates'])}")
        return 0
    if args.talk_reply:
        reply = json.loads(Path(args.talk_reply).read_text())
        teacher = None
        if args.teacher_receipt and Path(args.teacher_receipt).is_file():
            teacher = json.loads(Path(args.teacher_receipt).read_text())
        turn = talk_receipt_to_turn(reply, teacher, thread=args.thread)
        appended = None
        if args.append_turns:
            appended = append_turn_jsonl(Path(args.append_turns), turn)
        print(f"ZEREF_INSTRUCT_EVIDENCE skill="
              f"{classify_instruction(turn['instruction'])} "
              f"appended={appended} "
              f"clean_lesson={turn['teacher_lesson_clean'] is not None} "
              f"turn_hash={turn['turn_hash'][:16]}")
        return 0
    if not args.turns or not args.out:
        ap.error("--turns and --out are required without --talk-reply")
    turns = _load_turns(Path(args.turns))
    texts = (json.loads(Path(args.teacher_texts).read_text())
             if args.teacher_texts else {})
    cycle = run_cycle(turns, texts)
    Path(args.out).write_text(json.dumps(cycle, indent=2) + "\n")
    print(f"ZEREF_INSTRUCT turns={len(cycle['receipts'])} "
          f"candidates={len(cycle['lesson_candidates'])} "
          f"upgrades={len(cycle['proposals'])} "
          f"rejected={len(cycle['rejected'])} "
          f"chain_verified={cycle['chain_verified']}")
    return 0 if cycle["chain_verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
