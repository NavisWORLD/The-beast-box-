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
    at read time, lessons-006). Retrieved memory rides the Talk prompt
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

# Allowlisted public shelves only. Heldout never loads by construction.
SHELVES = [
    ("dictionary-shelf", "evidence/zeref-dictionary-shelf/entries.jsonl"),
    ("clean-talk-rows", "evidence/zeref-talk-lessons/dialogue.jsonl"),
    ("lessons-006", "evidence/zeref-lessons-006/dialogue.jsonl"),
]

_STOP = {"what", "does", "mean", "means", "the", "and", "you", "your",
         "how", "can", "tell", "ask", "question", "please", "right",
         "this", "that", "with", "from", "about", "have", "when"}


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


def _load_rows(path: Path) -> list:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def retrieve_shelves(text: str, root: Path = ROOT,
                     talk_rows_path=None, door_kinds=None) -> list:
    """Top bounded memory items for this turn, labelled, allowlist only.

    Dictionary exact word wins first (the lantern case: the definition
    sat on the shelf while Talk retrieved nothing). Clean talk rows
    are re-screened with validate_talk_lesson_row at read time, so a
    poison row in an append-only file never reaches the mouth.
    Lessons-006 rows ride as authored teacher memory, labelled.
    Zero overlap is no retrieval, never the last row.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    from zeref_talk_teacher import validate_talk_lesson_row

    word = meaning_word(text)
    words = _content_words(text)
    scored = []
    for source, rel in SHELVES:
        if "heldout" in rel or "private" in rel:
            raise ValueError(f"shelf refused: {rel}")
        paths = [Path(root) / rel]
        if source == "clean-talk-rows" and talk_rows_path:
            paths.append(Path(talk_rows_path))
        seen_hashes = set()
        for path in paths:
            for row in _load_rows(path):
                if source == "dictionary-shelf":
                    item_text = (f"{row.get('word', '')} means "
                                 f"{row.get('definition', '')}").strip()
                    key = f"dictionary:{row.get('word', '')}"
                    exact = bool(word) and row.get("word") == word
                elif source == "clean-talk-rows":
                    if not validate_talk_lesson_row(row):
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"clean-talk:{row.get('origin', '')}"
                    exact = bool(word) and word in _content_words(
                        str(row.get("topic") or "") + " "
                        + str(row.get("user") or ""))
                else:
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"lessons-006:{row.get('topic', '')}"
                    exact = False
                if not item_text:
                    continue
                digest = _sha(item_text)
                if digest in seen_hashes:
                    continue
                seen_hashes.add(digest)
                hay = _content_words(
                    item_text + " " + str(row.get("topic") or "") + " "
                    + str(row.get("user") or "") + " "
                    + str(row.get("word") or ""))
                overlap = len(words & hay)
                # Relevance floor, verdict 2026-12-21 misfires: one
                # common word injected bed/advertising/airplane into
                # open turns. Exact meaning word always wins. Else
                # need two content words, or one when the whole query
                # is at most two content words.
                if not exact and overlap < 2 and not (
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
                # Exact dictionary word first, then clean talk, then
                # lessons; overlap breaks ties inside a shelf.
                rank = (0 if exact and source == "dictionary-shelf"
                        else 1 if source == "clean-talk-rows"
                        else 2 if source == "dictionary-shelf" else 3)
                scored.append((rank, -(overlap + door_boost), {
                    "source": source, "key": key, "hash": digest,
                    "text": item_text[:MAX_ITEM_CHARS], "label": LABEL,
                    "overlap": overlap, "door_boost": door_boost, "exact_word": exact}))
    scored.sort(key=lambda item: (item[1] - (100 if item[0] == 0 else 0), item[0]))
    out, used = [], set()
    for _, _, item in scored:
        if item["hash"] in used:
            continue
        used.add(item["hash"])
        out.append(item)
        if len(out) >= MAX_RETRIEVED:
            break
    return out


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
