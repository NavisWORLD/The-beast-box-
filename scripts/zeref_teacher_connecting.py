#!/usr/bin/env python3
"""Teacher connecting rule: teachers help with the answer, answers and
memories help the system grow.

Cory reminder 2026-12-21: "Remember that the teachers should be
helping with the answer and those answer and memories help the system
grow."

One named rule, two halves, never her voice:

  HELP WITH THE ANSWER (before and during the reply)
    Bounded pain, novelty, and confusion trigger retrieval from the
    memory shelves (dictionary shelf, clean TAUGHT talk rows re-screened
    at read time, authored lessons, licensed world and subject lookup). Retrieved memory rides the Talk prompt
    in the system scaffold lane labelled TEACHER_NOT_BEAST_VOICE. It is
    scaffolding for her pinned mouth, never substituted text: her reply
    stays verbatim hers, identity weirdness kept.

  ANSWERS AND MEMORIES GROW THE SYSTEM (after the reply)
    The post-turn teacher lesson still needs the deterministic quality
    screen plus exact first-line PASS, lands exactly once by turn id
    and lesson hash, steps Hebbian fast weights with a receipted
    delta, joins the dictionary and training pool through the existing
    landing bridge (006 EXTRA capped, validated rows only), and moves
    the pinned mind only through the gate and Cory veto. Onyxx and the
    page show counters read from source files, never hardcoded green.

Pain here is the DERIVED control signal from zeref_pain_memory
(P in [0,1], threshold 0.35), never a claim of felt pain. Confusion
proxies are observable only: a meaning question, a door question kind,
a recall kind, or high novelty. Heldout, private, and guest material
are never loaded: the shelf allowlist below is the whole surface.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULE = "teachers-help-with-the-answer"
LABEL = "TEACHER_NOT_BEAST_VOICE"
SCHEMA = "zeref-teacher-connecting/v1"
MAX_RETRIEVED = 3
MAX_ITEM_CHARS = 240
MAX_SHELF_ROW_BYTES = 65536

# Allowlisted public shelves only. Heldout never loads by construction.
SHELVES = [
    ("dictionary-shelf", "evidence/zeref-dictionary-shelf/entries.jsonl"),
    ("clean-talk-rows", "evidence/zeref-talk-lessons/dialogue.jsonl"),
    ("lessons-006", "evidence/zeref-lessons-006/dialogue.jsonl"),
    ("world-001", "evidence/zeref-world-001/qa.jsonl"),
    ("knowledge-003", "evidence/zeref-knowledge-003/dialogue.jsonl"),
]

_STOP = {"what", "does", "mean", "means", "the", "and", "you", "your",
         "how", "can", "tell", "ask", "question", "please", "right",
         "this", "that", "with", "from", "about", "have", "when",
         "who", "was", "were", "are", "should", "know", "where",
         "why", "not", "for", "his", "her", "they", "them", "their",
         "had", "has", "did"}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def meaning_word(text: str) -> str | None:
    """The word in a meaning question, or None. Observable confusion."""
    m = re.search(r"what does ([a-z][a-z'-]*) mean", text or "", re.I)
    if m:
        return m.group(1).lower()
    m = re.search(r"(?:define|meaning of) ([a-z][a-z'-]*)", text or "", re.I)
    return m.group(1).lower() if m else None


def _content_words(text: str) -> set:
    return {w for w in re.findall(r"[a-z][a-z0-9']+", (text or "").lower())
            if len(w) >= 3 and w not in _STOP}


def pain_trigger(text: str, novelty: float, door_kinds=None) -> dict:
    """Bounded DERIVED pain plus the retrieval decision, receipted.

    miss is an observable known gap, never a guess about her insides:
    a meaning question or a door kind is a gap the shelves can fill.
    recollection_miss only on a recall kind. gate_gap stays 0 in Talk;
    the pain A/B constant belongs to that experiment, not every turn.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    from zeref_pain_memory import pain_signal

    kinds = list(door_kinds or [])
    word = meaning_word(text)
    miss = 1.0 if (word or kinds) else 0.0
    pain = pain_signal(float(novelty or 0.0), miss,
                       recollection_miss=1.0 if "recall" in kinds else 0.0,
                       gate_gap=0.0)
    reasons = []
    if pain["above_threshold"]:
        reasons.append("pain_at_or_above_threshold")
    if word:
        reasons.append("meaning_question:" + word)
    if kinds:
        reasons.append("door_kinds:" + ",".join(kinds))
    return {"pain": pain, "meaning_word": word, "door_kinds": kinds,
            "triggered": bool(reasons), "reasons": reasons}


def _stream_rows(path: Path):
    """Stream a public JSONL shelf, bounding even a malformed single row."""
    try:
        with path.open("rb") as stream:
            line_no = 0
            while True:
                raw = stream.readline(MAX_SHELF_ROW_BYTES + 1)
                if not raw:
                    break
                line_no += 1
                if len(raw) > MAX_SHELF_ROW_BYTES:
                    # Discard only this oversized row in fixed-size pieces.
                    while raw and not raw.endswith(b"\n"):
                        raw = stream.readline(MAX_SHELF_ROW_BYTES + 1)
                    continue
                try:
                    row = json.loads(raw)
                except (ValueError, UnicodeError):
                    continue
                if isinstance(row, dict):
                    yield line_no, hashlib.sha256(raw.rstrip(b"\r\n")).hexdigest(), row
    except OSError:
        return


def _normalized_prompt(text: str) -> str:
    return re.sub(r"[^\w+*/=−-]+", " ", text.lower()).strip()


def _world_row_valid(row: dict) -> bool:
    """Only the two licensed, revision-bound world-001 bank sources."""
    source = str(row.get("source") or "")
    if row.get("split") != "bank" or not row.get("author"):
        return False
    if row.get("license") == "CC BY-SA 4.0" and row.get("subject") == "world_knowledge":
        revision = row.get("revision_id")
        return (isinstance(revision, int) and not isinstance(revision, bool)
                and revision > 0
                and source.startswith("https://simple.wikipedia.org/w/index.php?title=")
                and source.endswith("&oldid=" + str(revision))
                and row.get("license_url") == "https://creativecommons.org/licenses/by-sa/4.0/")
    if row.get("license") == "MIT" and row.get("subject") == "math":
        match = re.fullmatch(
            r"https://github\.com/openai/grade-school-math/blob/([a-f0-9]{40})/"
            r"grade_school_math/data/train\.jsonl#L[1-9][0-9]*", source)
        return bool(match and row.get("license_url") ==
                    "https://github.com/openai/grade-school-math/blob/"
                    + match.group(1) + "/LICENSE")
    return False


def retrieve_shelves(text: str, root: Path = ROOT,
                     talk_rows_path=None, door_kinds=None) -> list:
    """Bounded top memory items, source-verified and screened before lookup.

    Stream one row at a time and retain at most MAX_RETRIEVED ranked
    candidates. A malformed or oversized row never enters the prompt.
    A repeat may replace an inferior duplicate; no all-shelf hash set
    grows with the corpus. Licensed world/subject rows must match their
    question or title, rather than inject weak common-word matches.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    from zeref_talk_teacher import (validate_talk_lesson_row,
        heldout_prompt_hashes, prompt_is_heldout)
    from zeref_dictionary_shelf import validate_entry

    # These rows can reach the teacher scaffold and downstream corrective
    # education. Screen hashes only, never load held-out text.
    try:
        hashes = heldout_prompt_hashes(
            Path(root) / "evidence/zeref-self-study/heldout-hashes.json")
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    if any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h)
           for h in hashes):
        return []
    if prompt_is_heldout(text, hashes):
        return []

    word = meaning_word(text)
    words = _content_words(text)
    query_normalized = _normalized_prompt(text)
    query_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", text))
    ranked = []
    serial = 0
    for source, rel in SHELVES:
        if "heldout" in rel or "private" in rel:
            raise ValueError(f"shelf refused: {rel}")
        paths = [(Path(root) / rel, rel)]
        if source == "clean-talk-rows" and talk_rows_path:
            # Do not expose a local filesystem path in public receipts.
            paths.append((Path(talk_rows_path), "clean-talk-rows/data-branch"))
        for path, source_ref in paths:
            for line_no, row_sha, row in _stream_rows(path):
                serial += 1
                question = str(row.get("user") or "")
                exact_word = False
                if source == "dictionary-shelf":
                    if not validate_entry(row):
                        continue
                    question = f"What does {row['word']} mean?"
                    item_text = f"{row['word']} means {row['definition']}"
                    key = f"dictionary:{row['word']}"
                    exact_word = bool(word) and row["word"] == word
                elif source == "clean-talk-rows":
                    if not validate_talk_lesson_row(row):
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"clean-talk:{row.get('origin', '')}"
                    exact_word = bool(word) and word in _content_words(
                        str(row.get("topic") or "") + " " + question)
                elif source == "lessons-006":
                    if (row.get("source") != "zeref-lessons-006" or
                            row.get("split") != "train" or
                            row.get("teacher_role") != "AUTHORED_BY_EMETH_FOR_CORY" or
                            not row.get("author")):
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"lessons-006:{row.get('topic', '')}"
                elif source == "world-001":
                    if not _world_row_valid(row):
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"world-001:{row['source']}"
                elif source == "knowledge-003":
                    if (row.get("source") != "zeref-knowledge-003" or
                            not row.get("bank_id") or not row.get("author") or
                            row.get("license") != "same as repository" or
                            row.get("topic") not in ("english", "math")):
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"knowledge-003:{row['bank_id']}"
                else:
                    continue
                if not item_text or not question or prompt_is_heldout(question, hashes):
                    continue
                exact_question = query_normalized == _normalized_prompt(question)
                if query_numbers and not exact_question:
                    # Do not transfer a neighboring numerical example into
                    # a different arithmetic problem or quantity question.
                    continue
                title_words = _content_words(str(row.get("title") or ""))
                if source in ("world-001", "knowledge-003") and not (
                        exact_question or (title_words and title_words <= words)):
                    continue
                hay = _content_words(
                    item_text + " " + str(row.get("topic") or "") + " "
                    + question + " " + str(row.get("word") or ""))
                overlap = len(words & hay)
                # A meaning lookup cannot use a word mentioned only in an
                # unrelated example prompt as if it were a definition.
                if word and not exact_question and word not in _content_words(
                        item_text + " " + str(row.get("topic") or "")):
                    continue
                if not exact_word and not exact_question and overlap < 2 and not (
                        overlap == 1 and len(words) <= 2):
                    continue
                door_boost = 0
                _door_words = {
                    "senses": {"sense", "light", "sound", "numbers", "simulated", "measured"},
                    "identity": {"zeref", "cory", "emeth", "person"},
                    "recall": {"secret", "word", "remember"},
                    "help": {"help", "kindly", "warmth"},
                    "question_back": {"question", "ask", "kindly"},
                }
                for kind in door_kinds or []:
                    door_boost += len(_door_words.get(kind, set()) & hay)
                rank = (0 if exact_word and source == "dictionary-shelf"
                        else 1 if source == "clean-talk-rows"
                        else 2 if source == "dictionary-shelf"
                        else 3 if source == "lessons-006" else 4)
                priority = (-(overlap + door_boost) - (100 if rank == 0 else 0),
                            rank, serial)
                if exact_question:
                    priority = (priority[0] - 50, rank, serial)
                digest = _sha(item_text)
                source_url = (row.get("source_url") if source == "dictionary-shelf"
                              else row.get("source") if source == "world-001"
                              else None)
                item = {
                    "source": source, "key": key, "hash": digest,
                    "text": item_text[:MAX_ITEM_CHARS], "label": LABEL,
                    "excerpt_sha256": _sha(item_text[:MAX_ITEM_CHARS]),
                    "overlap": overlap, "door_boost": door_boost,
                    "exact_word": exact_word, "exact_question": exact_question,
                    "source_row_sha256": row_sha,
                    "source_ref": f"{source_ref}#L{line_no}",
                    "source_url": source_url,
                    "license": row.get("license"),
                    "license_url": row.get("license_url"),
                    "author": row.get("author"),
                    "origin": row.get("origin"),
                    "revision_id": row.get("revision_id"),
                    "lookup_only": True,
                }
                duplicate = next((i for i, (_, prior) in enumerate(ranked)
                                  if prior["hash"] == digest), None)
                if duplicate is not None:
                    if ranked[duplicate][0] <= priority:
                        continue
                    ranked.pop(duplicate)
                ranked.append((priority, item))
                ranked.sort(key=lambda x: x[0])
                del ranked[MAX_RETRIEVED:]
    # Exact matches outrank incidental overlap, and when present are
    # sufficient. In particular, do not mix another arithmetic question
    # or an unrelated illustration into a known question's scaffold.
    items = [item for _, item in ranked]
    exact = [item for item in items if item['exact_question'] or item['exact_word']]
    return exact or items


def teacher_block(retrieved: list) -> str | None:
    """Labelled scaffold for the system lane. Never her words."""
    if not retrieved:
        return None
    lines = "; ".join(f"[{item['source']}] {item['text']}"
                      for item in retrieved)
    return ("Teacher memory helping with the answer "
            "(TEACHER_NOT_BEAST_VOICE, not her words, answer in her "
            "own voice): " + lines)


def connecting_receipt(text: str, novelty: float, door_kinds=None,
                       root: Path = ROOT, talk_rows_path=None,
                       retrieved=None) -> dict:
    """One receipt naming the rule, the trigger, and what rode along."""
    trigger = pain_trigger(text, novelty, door_kinds)
    if retrieved is None:
        retrieved = (retrieve_shelves(text, root=root,
                                      talk_rows_path=talk_rows_path,
                                      door_kinds=trigger["door_kinds"])
                     if trigger["triggered"] else [])
    return {
        "schema": SCHEMA,
        "rule": RULE,
        "label": LABEL,
        "pain": trigger["pain"],
        "meaning_word": trigger["meaning_word"],
        "door_kinds": trigger["door_kinds"],
        "triggered": trigger["triggered"],
        "trigger_reasons": trigger["reasons"],
        "retrieved": retrieved,
        "teacher_block_present": bool(retrieved),
        "reply_verbatim_hers": True,
        "growth_path": ("post-turn teacher lesson: quality screen plus "
                        "exact PASS, exactly-once clean row, Hebbian "
                        "delta, dictionary and training pool through "
                        "the landing bridge, gate and Cory veto own "
                        "the pin"),
    }
