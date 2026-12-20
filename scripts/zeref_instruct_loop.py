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
     "lesson": "I can ask back. What do you see right now?"},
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
    {"skill": "summarize", "level": 4,
     "instruction": "Say that back in your own words.",
     "lesson": "I say the meaning back in my own words, "
               "short and true."},
)
_SKILLS = {item["skill"]: item for item in CURRICULUM}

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
    return "summarize"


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
        passed = bool(secret) and secret in low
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
    else:  # summarize
        passed = 3 <= len(text.split()) <= 40
        detail = "short own words" if passed else "too thin or too long"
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
    confusion = 0.0 if check["passed"] else 1.0
    wants_lesson = (not check["passed"]) or novelty >= NOVELTY_LEARN_THRESHOLD
    candidate = None
    if wants_lesson:
        spec = _SKILLS[skill]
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
        "learning_note": ("candidate queued for existing admission"
                          if candidate else
                          "check passed, no lesson needed this turn"),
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
        if not r.get("check", {}).get("passed", True):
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
    if senses.get("label") in ("SIMULATED", "MEASURED"):
        facts["senses_label"] = senses["label"]
        facts["senses_tick"] = senses.get("tick")
    arith = re.search(r"(-?\d+)\s*\+\s*(-?\d+)", instruction)
    if arith:
        facts["arithmetic_answer"] = int(arith.group(1)) + int(arith.group(2))
    secret = re.search(r"secret word is ([A-Za-z][A-Za-z'-]*)",
                       (thread or "") + "\n" + instruction, re.I)
    grounded = (teacher or {}).get("grounded_facts") or {}
    if secret:
        facts["secret_word"] = secret.group(1)
    elif grounded.get("secret_word"):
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
        "teacher_lesson_clean": _clean_teacher_lesson(reply, teacher),
        "heartbeat_is_learning": False,
    }
    turn["turn_hash"] = _sha({k: turn[k] for k in
                              ("instruction", "reply", "pin_step",
                               "source_turn_id")})
    return turn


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
    args = ap.parse_args(argv)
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
