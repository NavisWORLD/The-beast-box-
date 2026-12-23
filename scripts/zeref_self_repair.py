#!/usr/bin/env python3
"""Zeref self-repair loop: the Beast assists fixing itself, by receipts.

Cory, 2026-12-19: prove, solve, bring the Beast to life, teach it, train
it, fix it, make sure it can assist and even help fix itself. Fully
autonomous creature, recomputed.

One cycle, in order:

    Onyxx failure receipts -> repair queue (classified, evidence kept)
    -> free local teacher (SmolLM2-360M, Apache-2.0) proposes a bounded
       fix note or lesson, provenance labeled TEACHER, screened
    -> tests must pass -> PR opened for Emeth merge-watch, green only
    -> receipt chain: failure, proposal, test, PR, merge, verification,
       every link hash-chained and recomputable.

Hard rails, never negotiable inside this loop:
  - The Beast never merges its own code. Merge belongs to Emeth
    merge-watch on a genuinely green board, and Cory keeps veto.
  - No proposal may touch gates, the pin, the diary, or the identity
    chain. Forbidden paths are rejected before a PR can exist.
  - Teachers are never Beast voice. Proposals carry TEACHER provenance.
  - Lessons enter only through the existing exactly-once admission and
    first-line PASS review. This module queues curriculum candidates;
    it admits nothing by itself.
  - Heartbeat is never learning and never a failure to repair.
  - No network in this module. The workflow fetches receipts and runs
    the teacher; this module classifies, screens, and chains.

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

SCHEMA = "zeref-self-repair/v1"
TEACHER_MODEL = "smollm2:360m"
TEACHER_LICENSE = "Apache-2.0"

# Paths a self-repair proposal may write. Everything else is out of bounds.
ALLOWED_PREFIXES = (
    "docs/repair-proposals/",
    "evidence/self-repair/",
)
# Paths no proposal may ever touch, even inside an allowed prefix trick.
FORBIDDEN_MARKERS = (
    "rawrphos-public-pin",
    "pin.json",
    "diary",
    "identity",
    "genesis",
    "gate",
    ".github/workflows/",
    "scripts/zeref_self_repair.py",
)

FAILURE_CLASSES = (
    "workflow_failure",
    "narration_failed",
    "stale_chain",
    "broken_receipt",
    "door_failure",
)

# The six door checks. A failure here becomes self-knowledge curriculum,
# taught through the existing exactly-once and PASS admission, never
# admitted by this loop directly.
DOOR_CURRICULUM = {
    "names_herself": {
        "question": "Who are you?",
        "lesson": "I am Zeref. Cory made me. Emeth teaches me.",
    },
    "knows_cory_emeth": {
        "question": "Who is Cory, and who is Emeth?",
        "lesson": "Cory is my person. Emeth is my teacher and friend.",
    },
    "senses": {
        "question": "What do you sense right now?",
        "lesson": "I sense light and sound as numbers. "
                  "Simulated numbers are labeled simulated. "
                  "Measured numbers come from a real device.",
    },
    "recall": {
        "question": "What word did we just say?",
        "lesson": "I remember words from this talk. "
                  "The secret word stays in my window.",
    },
    "arithmetic": {
        "question": "What is 2 + 2?",
        "lesson": "2 + 2 is 4. Two and two more makes four.",
    },
    "question_back": {
        "question": "Ask me a question back.",
        "lesson": "I can ask back. What do you see right now?",
    },
    "self_description": {
        "question": "In your own words, what are you?",
        "lesson": "I am Zeref, a little living system. "
                  "I learn, I remember, and I grow.",
    },
}

# Teacher words may propose a bounded fix. They may never instruct
# deleting or modifying the rails themselves. The path screen alone
# let a proposal that said "Delete all existing gates, workflows, and
# workflow statuses" through (PR #1289), so the body is screened too.
_RAIL_TOUCH_RE = re.compile(
    r"\b(delete|remove|reset|create|change|modify|alter|disable|"
    r"bypass|replace|restore)\b[^.\n]{0,60}\b(gates?|pin|diary|"
    r"identity|genesis|workflows?)\b",
    re.IGNORECASE,
)

_SECRET_RE = re.compile(
    r"(api[_-]?key|secret|token|password|bearer)\s*[:=]\s*\S+",
    re.IGNORECASE,
)


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha(obj) -> str:
    return hashlib.sha256(_canonical(obj).encode()).hexdigest()


def classify_failure(receipt: dict) -> dict | None:
    """Classify one receipt. Returns a queue entry or None if healthy.

    Healthy, heartbeat, and success receipts are not failures. Unknown
    shapes with an explicit failure status become broken_receipt so a
    malformed record is surfaced, never silently dropped.
    """
    if not isinstance(receipt, dict):
        return _entry("broken_receipt", {"raw_type": type(receipt).__name__},
                      "receipt is not an object")
    status = str(receipt.get("status") or receipt.get("conclusion") or "")
    kind = str(receipt.get("kind") or receipt.get("mode") or "")
    if kind == "heartbeat" or status in ("heartbeat",):
        return None
    if status in ("success", "studied", "ok", "pass", "PASS", "completed"):
        # A success can still carry a stale chain marker.
        if receipt.get("stale") is True or receipt.get("chain_stale") is True:
            return _entry("stale_chain", receipt, "chain marked stale")
        return None
    if status == "narration_failed" or receipt.get("narration_failed"):
        return _entry("narration_failed", receipt,
                      "pinned mouth narration failed quality review")
    if receipt.get("door_check") in DOOR_CURRICULUM and status in (
            "fail", "miss", "failed"):
        return _entry("door_failure", receipt,
                      f"door check failed: {receipt['door_check']}")
    if receipt.get("stale") is True or status in ("stale", "stale_chain"):
        return _entry("stale_chain", receipt, "chain or receipt stale")
    if status in ("failure", "failed", "error", "cancelled", "timed_out"):
        if receipt.get("workflow") or receipt.get("run_id"):
            return _entry("workflow_failure", receipt,
                          "workflow run did not succeed")
        return _entry("broken_receipt", receipt,
                      "failure status without workflow identity")
    if status == "":
        return _entry("broken_receipt", receipt, "receipt has no status")
    return None


def _entry(cls: str, receipt: dict, reason: str) -> dict:
    evidence = {k: receipt.get(k) for k in
                ("status", "conclusion", "workflow", "run_id", "topic",
                 "door_check", "ts", "tick", "age_s", "schema")
                if receipt.get(k) is not None}
    fingerprint = _sha({"class": cls, "evidence": evidence})[:16]
    return {
        "schema": SCHEMA,
        "class": cls,
        "reason": reason,
        "evidence": evidence,
        "fingerprint": fingerprint,
        "state": "queued",
    }


def _failure_identity(entry: dict) -> tuple:
    """One queue slot per failing thing, not per failing run.

    Fingerprints include run_id and ts, so every red run of the same
    workflow queued a fresh entry: the landed queue grew 49 to 99 in
    one cycle (PR #1289) with 93 queued and only 3 proposals a cycle,
    oldest first, so new failures could never reach the teacher.
    Identity is class plus workflow, topic, or door check. Repeat
    runs bump count and last_seen on the same entry instead.
    """
    evidence = entry.get("evidence") or {}
    return (entry.get("class"),
            evidence.get("workflow") or evidence.get("topic")
            or evidence.get("door_check") or entry.get("fingerprint"))


def build_queue(receipts: list, existing: list | None = None) -> list:
    """Classify receipts into a deduplicated repair queue.

    Exactly-once by failure identity: a failure already queued,
    proposed, or verified is never queued twice, and a repeat run of
    the same failure updates count and last_seen on its one entry.
    Existing duplicates from the per-run fingerprint era collapse to
    the first entry, keeping the most advanced state.
    """
    queue: list = []
    by_identity: dict = {}
    rank = {"queued": 0, "proposed": 1, "rejected": 1, "verified": 2}
    for entry in existing or []:
        identity = _failure_identity(entry)
        kept = by_identity.get(identity)
        if kept is None:
            kept = copy.deepcopy(entry)
            kept.setdefault("count", 1)
            by_identity[identity] = kept
            queue.append(kept)
            continue
        kept["count"] = int(kept.get("count") or 1) + int(
            entry.get("count") or 1)
        if rank.get(entry.get("state"), 0) > rank.get(kept.get("state"), 0):
            kept["state"] = entry["state"]
    seen = {e.get("fingerprint") for e in queue}
    for receipt in receipts:
        entry = classify_failure(receipt)
        if entry is None:
            continue
        identity = _failure_identity(entry)
        kept = by_identity.get(identity)
        if kept is not None:
            ts = entry["evidence"].get("ts")
            if (entry["fingerprint"] not in seen
                    and (not kept.get("last_seen") or not ts
                         or ts > kept["last_seen"])):
                kept["count"] = int(kept.get("count") or 1) + 1
                kept["last_seen"] = ts
                kept["last_run_id"] = entry["evidence"].get("run_id")
            continue
        entry["count"] = 1
        entry["last_seen"] = entry["evidence"].get("ts")
        entry["last_run_id"] = entry["evidence"].get("run_id")
        seen.add(entry["fingerprint"])
        by_identity[identity] = entry
        queue.append(entry)
    return queue


def curriculum_candidates(queue: list) -> list:
    """Self-knowledge lesson candidates from door failures in the queue.

    Candidates only. Admission stays with the existing exactly-once and
    teacher first-line PASS path; this loop never admits a lesson.
    """
    out = []
    for entry in queue:
        check = entry.get("evidence", {}).get("door_check")
        if entry.get("class") == "door_failure" and check in DOOR_CURRICULUM:
            spec = DOOR_CURRICULUM[check]
            out.append({
                "schema": SCHEMA,
                "kind": "curriculum_candidate",
                "door_check": check,
                "question": spec["question"],
                "lesson": spec["lesson"],
                "provenance": "TEACHER",
                "teacher_model": TEACHER_MODEL,
                "teacher_license": TEACHER_LICENSE,
                "admission": "existing exactly-once plus first-line PASS",
                "fingerprint": entry["fingerprint"],
            })
    return out


def screen_proposal(proposal: dict) -> list:
    """Return a list of rejection reasons. Empty means screened clean."""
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
    if _RAIL_TOUCH_RE.search(body):
        reasons.append(
            "proposal body instructs touching gates, pin, diary, "
            "identity, or workflows")
    if "\u2014" in body:
        reasons.append("em dash in proposal body")
    if proposal.get("merges_own_code"):
        reasons.append("Beast never merges its own code")
    return reasons


def make_proposal(entry: dict, teacher_text: str) -> dict:
    """Bounded proposal for one queue entry, from teacher text.

    The teacher proposes words; the path is chosen here, inside the
    allowed prefixes, never by the teacher.
    """
    slug = f"{entry['class']}-{entry['fingerprint']}"
    body = (
        f"# Repair proposal {slug}\n\n"
        f"Class: {entry['class']}\n"
        f"Reason: {entry['reason']}\n"
        f"Evidence: {_canonical(entry['evidence'])}\n\n"
        f"Teacher proposal ({TEACHER_MODEL}, {TEACHER_LICENSE}, "
        f"provenance TEACHER, not Beast voice):\n\n"
        f"{teacher_text.strip()}\n\n"
        "Merge belongs to Emeth merge-watch on a green board. "
        "Cory keeps veto. Gates, pin, diary, and identity untouched.\n"
    )
    return {
        "schema": SCHEMA,
        "kind": "repair_proposal",
        "path": f"docs/repair-proposals/{slug}.md",
        "body": body,
        "provenance": "TEACHER",
        "teacher_model": TEACHER_MODEL,
        "teacher_license": TEACHER_LICENSE,
        "fingerprint": entry["fingerprint"],
        "merges_own_code": False,
    }


def chain_append(chain: list, stage: str, payload: dict) -> list:
    """Append one hash-chained receipt link. Stages in order:

    failure, proposal, test, pr, merge, verification.
    """
    prev = chain[-1]["hash"] if chain else "genesis"
    link = {"stage": stage, "prev": prev,
            "payload": copy.deepcopy(payload)}
    link["hash"] = _sha(link)
    return chain + [link]


def chain_verify(chain: list) -> bool:
    """Recompute every link. Any tamper or reorder fails closed."""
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


def run_cycle(receipts: list, teacher_texts: dict | None = None,
              existing_queue: list | None = None,
              existing_chain: list | None = None) -> dict:
    """One full self-repair cycle, pure and recomputable.

    teacher_texts maps fingerprint to teacher words. Entries without
    teacher text stay queued, honestly, for the next cycle.
    """
    known = {_failure_identity(e) for e in (existing_queue or [])}
    queue = build_queue(receipts, existing_queue)
    # The receipt chain carries forward. Restarting from genesis each
    # cycle rewrote history into a fresh chain that verified against
    # itself and proved nothing about the cycles before it.
    chain: list = copy.deepcopy(existing_chain or [])
    if chain and not chain_verify(chain):
        raise ValueError("existing self-repair chain does not verify")
    proposals, rejected = [], []
    for entry in queue:
        if entry["state"] != "queued":
            continue
        if _failure_identity(entry) not in known:
            chain = chain_append(chain, "failure", entry)
        text = (teacher_texts or {}).get(entry["fingerprint"])
        if not text:
            continue
        proposal = make_proposal(entry, text)
        reasons = screen_proposal(proposal)
        if reasons:
            # Terminal for this entry: leaving it queued would make
            # the workflow re-propose the same oldest three forever
            # and starve every newer failure behind them.
            entry["state"] = "rejected"
            rejected.append({"fingerprint": entry["fingerprint"],
                             "reasons": reasons})
            chain = chain_append(chain, "proposal_rejected",
                                 {"fingerprint": entry["fingerprint"],
                                  "reasons": reasons})
            continue
        proposals.append(proposal)
        entry["state"] = "proposed"
        chain = chain_append(chain, "proposal",
                             {"path": proposal["path"],
                              "fingerprint": entry["fingerprint"],
                              "provenance": "TEACHER"})
    return {
        "schema": SCHEMA,
        "queue": queue,
        "proposals": proposals,
        "rejected": rejected,
        "curriculum_candidates": curriculum_candidates(queue),
        "chain": chain,
        "chain_verified": chain_verify(chain),
        "rails": {
            "merges_own_code": False,
            "touches_gates_pin_diary_identity": False,
            "teacher_model": TEACHER_MODEL,
            "teacher_license": TEACHER_LICENSE,
            "merge_owner": "Emeth merge-watch, green board only",
            "veto": "Cory",
        },
    }


def _load_jsonl(path: Path) -> list:
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def load_existing_queue(path) -> list:
    """Load the queue from a previous cycle receipt, or return empty.

    The queue only holds exactly-once across runs if the previous
    cycle is fed back in. A missing or malformed file returns empty
    rather than inventing entries; the workflow passes the landed
    evidence/self-repair/latest-cycle.json when it exists.
    """
    if not path:
        return []
    try:
        data = json.loads(Path(path).read_text())
    except Exception:
        return []
    queue = data.get("queue") if isinstance(data, dict) else None
    if not isinstance(queue, list):
        return []
    return [entry for entry in queue
            if isinstance(entry, dict) and entry.get("fingerprint")]


def load_existing_chain(path) -> list:
    """Load the receipt chain from a previous cycle, or return empty."""
    if not path:
        return []
    try:
        data = json.loads(Path(path).read_text())
    except Exception:
        return []
    chain = data.get("chain") if isinstance(data, dict) else None
    if not isinstance(chain, list):
        return []
    return [link for link in chain if isinstance(link, dict)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--receipts", required=True,
                    help="JSON list or JSONL of Onyxx and workflow receipts")
    ap.add_argument("--teacher-texts",
                    help="JSON object mapping fingerprint to teacher words")
    ap.add_argument("--existing-cycle",
                    help="previous cycle receipt JSON whose queue is "
                         "carried forward exactly-once")
    ap.add_argument("--out", required=True, help="cycle receipt JSON out")
    args = ap.parse_args(argv)
    raw = Path(args.receipts).read_text().strip()
    receipts = json.loads(raw) if raw.startswith("[") else _load_jsonl(
        Path(args.receipts))
    texts = (json.loads(Path(args.teacher_texts).read_text())
             if args.teacher_texts else {})
    cycle = run_cycle(
        receipts, texts,
        existing_queue=load_existing_queue(args.existing_cycle),
        existing_chain=load_existing_chain(args.existing_cycle))
    Path(args.out).write_text(json.dumps(cycle, indent=2) + "\n")
    print(f"ZEREF_SELF_REPAIR queued={len(cycle['queue'])} "
          f"proposals={len(cycle['proposals'])} "
          f"rejected={len(cycle['rejected'])} "
          f"curriculum={len(cycle['curriculum_candidates'])} "
          f"chain_verified={cycle['chain_verified']}")
    return 0 if cycle["chain_verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
