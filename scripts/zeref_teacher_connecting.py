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

Retrieval screening is hashes only, two screens, fail closed. The
educational oracle (evidence/zeref-self-study/heldout-hashes.json)
screens the query and every retrieved row question by exact
normalized prompt hash. The gate screen
(apps/beastbox-cloud/lib/zeref/heldout-screen.json, built by
scripts/build_heldout_screen.py) screens the same query and row
questions by gate prompt hash prefix, and screens a retrieved item
answer by exact gate answer hash and by word-bigram hash containment
against each gate prompt bigram set. No heldout or gate text is
loaded here, only hash sets. The gate screen file lists its own
sources; CHARACTER_PROMPTS from the training gate held set in
scripts/zeref_chat_corpus.py is not a listed source of that file, so
that slice is named as a coverage gap in every retrieval receipt
until the hashed screen is rebuilt to include it. The receipt also
distinguishes screened_empty, missing_shelf, no_match, matched, and
screen_unavailable, with per-shelf scan counts, so an empty scaffold
is never ambiguous.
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
GATE_SCREEN_REL = "apps/beastbox-cloud/lib/zeref/heldout-screen.json"
ORACLE_REL = "evidence/zeref-self-study/heldout-hashes.json"
# Same containment bar as the teacher-lessons heldout screen: an answer
# carrying at least this share of one gate prompt bigram set is dropped.
GATE_BIGRAM_CONTAINMENT = 0.6
# Bounded internal pool so selection can protect a dictionary definition
# from exact clean-talk rows crowding the final MAX_RETRIEVED slots.
_CANDIDATE_POOL = MAX_RETRIEVED * 2
_HEX16 = re.compile(r"[a-f0-9]{16}")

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


def _gate_norm(text: str) -> str:
    """Normalization of scripts/build_heldout_screen.py, verbatim shape."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split())


def _h16(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _bigram_hashes(text: str) -> set:
    words = _gate_norm(text).split()
    return {_h16(words[i] + " " + words[i + 1])
            for i in range(len(words) - 1)}


def load_gate_screen(root: Path = ROOT) -> dict:
    """Load and validate the hashed gate screen. Hashes only.

    Raises OSError or ValueError on a missing or malformed screen so
    retrieval fails closed, exactly like a missing oracle.
    """
    path = Path(root) / GATE_SCREEN_REL
    raw = path.read_bytes()
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("schema") != "zeref-heldout-screen/v1":
        raise ValueError("gate screen schema missing or invalid")
    rows = doc.get("rows")
    if (not isinstance(rows, list) or not rows
            or doc.get("items") != len(rows)):
        raise ValueError("gate screen rows missing or count mismatch")
    prompt_hashes, answer_hashes, bigram_sets = set(), set(), []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("gate screen row is not an object")
        prompt_hash, answer_hash, bigrams = row.get("p"), row.get("a"), row.get("pb")
        if not isinstance(prompt_hash, str) or not _HEX16.fullmatch(prompt_hash):
            raise ValueError("gate screen prompt hash invalid")
        if answer_hash is not None and (
                not isinstance(answer_hash, str)
                or not _HEX16.fullmatch(answer_hash)):
            raise ValueError("gate screen answer hash invalid")
        if (not isinstance(bigrams, list) or not bigrams
                or any(not isinstance(b, str) or not _HEX16.fullmatch(b)
                       for b in bigrams)):
            raise ValueError("gate screen bigram hashes invalid")
        prompt_hashes.add(prompt_hash)
        if answer_hash:
            answer_hashes.add(answer_hash)
        bigram_sets.append(frozenset(bigrams))
    receipt = {
        "schema": doc["schema"],
        "path": GATE_SCREEN_REL,
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "items": len(rows),
        "prompt_hash_count": len(prompt_hashes),
        "answer_hash_count": len(answer_hashes),
        "bigram_hash_count": len(set().union(*bigram_sets)),
        "sources": doc.get("sources"),
        "coverage_gap": ("CHARACTER_PROMPTS in the training gate held set "
                         "is not a listed source of this hashed screen"),
    }
    return {"prompt_hashes": frozenset(prompt_hashes),
            "answer_hashes": frozenset(answer_hashes),
            "bigram_sets": tuple(bigram_sets),
            "receipt": receipt}


def _gate_prompt_hit(text: str, gate: dict) -> bool:
    normalized = _gate_norm(text)
    if not normalized:
        return True
    return _h16(normalized) in gate["prompt_hashes"]


def _gate_answer_hit(item_text: str, gate: dict) -> str | None:
    """Exact gate answer hash, or bigram containment, or None."""
    normalized = _gate_norm(item_text)
    if len(normalized.split()) >= 3 and _h16(normalized) in gate["answer_hashes"]:
        return "gate_answer_exact"
    answer_bigrams = _bigram_hashes(item_text)
    if len(answer_bigrams) < 2:
        return None
    for gate_bigrams in gate["bigram_sets"]:
        if len(gate_bigrams) < 2:
            continue
        shared = len(answer_bigrams & gate_bigrams)
        if shared >= 2 and shared / len(gate_bigrams) >= GATE_BIGRAM_CONTAINMENT:
            return "gate_answer_bigram_containment"
    return None


def _stream_rows(path: Path, stats: dict | None = None):
    """Stream a public JSONL shelf, bounding even a malformed single row.

    When stats is given it is filled in place as rows stream: present,
    file_sha256 over the exact bytes read, rows_scanned, invalid_rows,
    and oversized_rows. The file hash is complete once the generator
    is exhausted, which retrieval always does.
    """
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            if stats is not None:
                stats["present"] = True
            line_no = 0
            while True:
                raw = stream.readline(MAX_SHELF_ROW_BYTES + 1)
                if not raw:
                    break
                digest.update(raw)
                line_no += 1
                if stats is not None:
                    stats["rows_scanned"] += 1
                if len(raw) > MAX_SHELF_ROW_BYTES:
                    if stats is not None:
                        stats["oversized_rows"] += 1
                    # Discard only this oversized row in fixed-size pieces.
                    while raw and not raw.endswith(b"\n"):
                        raw = stream.readline(MAX_SHELF_ROW_BYTES + 1)
                        digest.update(raw)
                    continue
                try:
                    row = json.loads(raw)
                except (ValueError, UnicodeError):
                    if stats is not None:
                        stats["invalid_rows"] += 1
                    continue
                if isinstance(row, dict):
                    yield line_no, hashlib.sha256(raw.rstrip(b"\r\n")).hexdigest(), row
                elif stats is not None:
                    stats["invalid_rows"] += 1
    except OSError:
        if stats is not None:
            stats["present"] = False
        return
    if stats is not None:
        stats["file_sha256"] = digest.hexdigest()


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


def _shelf_stats() -> dict:
    return {"present": False, "missing": 0, "file_sha256": None,
            "rows_scanned": 0, "invalid_rows": 0, "oversized_rows": 0,
            "heldout_screened_rows": 0, "oracle_screened_rows": 0,
            "gate_screened_rows": 0, "answer_screened_rows": 0,
            "bigram_dropped_rows": 0, "duplicate_rows": 0,
            "candidate_rows": 0, "paths": []}


def _retrieve_with_stats(text: str, root: Path = ROOT,
                         talk_rows_path=None, door_kinds=None):
    """Bounded top memory items plus a retrieval stats receipt.

    Stream one row at a time and retain a bounded candidate pool. A
    malformed or oversized row never enters the prompt. Licensed
    world/subject rows must match their question or title, rather
    than inject weak common-word matches. Query and row questions are
    screened against both the educational oracle hashes and the gate
    prompt hashes; a candidate answer is screened against the gate
    answer hashes and gate prompt bigram hash sets. Either screen
    missing or malformed fails closed with state screen_unavailable.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    from zeref_talk_teacher import validate_talk_lesson_row, prompt_is_heldout
    from zeref_dictionary_shelf import validate_entry
    from zeref_educational_screen import load_oracle

    stats = {"state": "no_match", "state_reason": None,
             "oracle": None, "gate": None, "query_screened_by": [],
             "shelves": {}, "duplicate_rows": 0, "bigram_dropped_rows": 0,
             "answer_screened_rows": 0, "heldout_screened_rows": 0,
             "rows_scanned": 0, "missing_shelves": 0,
             "selected": 0, "blocker": None}
    # These rows can reach the teacher scaffold and downstream corrective
    # education. Screen hashes only, never load held-out text.
    try:
        oracle = load_oracle(Path(root) / ORACLE_REL)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        stats.update(state="screen_unavailable",
                     state_reason="oracle_unavailable",
                     blocker=f"oracle_unavailable:{ORACLE_REL}:{type(exc).__name__}")
        return [], stats
    stats["oracle"] = {
        "path": ORACLE_REL,
        "sha256": oracle["oracle_sha256"],
        "file_sha256": oracle["oracle_file_sha256"],
        "source_sha256": oracle["oracle_source_sha256"],
        "hash_count": oracle["oracle_hash_count"],
    }
    hashes = oracle["hashes"]
    try:
        gate = load_gate_screen(root)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        stats.update(state="screen_unavailable",
                     state_reason="gate_screen_unavailable",
                     blocker=f"gate_screen_unavailable:{GATE_SCREEN_REL}:{type(exc).__name__}")
        return [], stats
    stats["gate"] = gate["receipt"]

    screened_by = []
    if prompt_is_heldout(text, hashes):
        screened_by.append("oracle")
    if _gate_prompt_hit(text, gate):
        screened_by.append("gate")
    if screened_by:
        stats.update(state="screened_empty", state_reason="query_screened",
                     query_screened_by=screened_by)
        return [], stats

    word = meaning_word(text)
    words = _content_words(text)
    query_normalized = _normalized_prompt(text)
    query_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", text))
    ranked = []
    serial = 0
    for source, rel in SHELVES:
        if "heldout" in rel or "private" in rel:
            raise ValueError(f"shelf refused: {rel}")
        shelf = _shelf_stats()
        stats["shelves"][source] = shelf
        paths = [(Path(root) / rel, rel)]
        if source == "clean-talk-rows" and talk_rows_path:
            # Do not expose a local filesystem path in public receipts.
            paths.append((Path(talk_rows_path), "clean-talk-rows/data-branch"))
        for path, source_ref in paths:
            path_stats = {"ref": source_ref, "present": False,
                          "file_sha256": None, "rows_scanned": 0,
                          "invalid_rows": 0, "oversized_rows": 0}
            shelf["paths"].append(path_stats)
            if not path.is_file():
                shelf["missing"] += 1
                stats["missing_shelves"] += 1
                continue
            for line_no, row_sha, row in _stream_rows(path, path_stats):
                serial += 1
                question = str(row.get("user") or "")
                exact_word = False
                if source == "dictionary-shelf":
                    if not validate_entry(row):
                        shelf["invalid_rows"] += 1
                        continue
                    question = f"What does {row['word']} mean?"
                    item_text = f"{row['word']} means {row['definition']}"
                    key = f"dictionary:{row['word']}"
                    exact_word = bool(word) and row["word"] == word
                elif source == "clean-talk-rows":
                    if not validate_talk_lesson_row(row):
                        shelf["invalid_rows"] += 1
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
                        shelf["invalid_rows"] += 1
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"lessons-006:{row.get('topic', '')}"
                elif source == "world-001":
                    if not _world_row_valid(row):
                        shelf["invalid_rows"] += 1
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"world-001:{row['source']}"
                elif source == "knowledge-003":
                    if (row.get("source") != "zeref-knowledge-003" or
                            not row.get("bank_id") or not row.get("author") or
                            row.get("license") != "same as repository" or
                            row.get("topic") not in ("english", "math")):
                        shelf["invalid_rows"] += 1
                        continue
                    item_text = str(row.get("assistant") or "").strip()
                    key = f"knowledge-003:{row['bank_id']}"
                else:
                    shelf["invalid_rows"] += 1
                    continue
                if not item_text or not question:
                    shelf["invalid_rows"] += 1
                    continue
                oracle_hit = prompt_is_heldout(question, hashes)
                gate_hit = _gate_prompt_hit(question, gate)
                if oracle_hit or gate_hit:
                    shelf["heldout_screened_rows"] += 1
                    shelf["oracle_screened_rows"] += bool(oracle_hit)
                    shelf["gate_screened_rows"] += bool(gate_hit)
                    stats["heldout_screened_rows"] += 1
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
                answer_hit = _gate_answer_hit(item_text, gate)
                if answer_hit:
                    shelf["answer_screened_rows"] += 1
                    stats["answer_screened_rows"] += 1
                    if answer_hit == "gate_answer_bigram_containment":
                        shelf["bigram_dropped_rows"] += 1
                        stats["bigram_dropped_rows"] += 1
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
                shelf["candidate_rows"] += 1
                # Dedupe by key plus text hash: the same key with new
                # text, or the same text under a new key, is one memory.
                duplicate = next((i for i, (_, prior) in enumerate(ranked)
                                  if prior["key"] == key
                                  or prior["hash"] == digest), None)
                if duplicate is not None:
                    shelf["duplicate_rows"] += 1
                    stats["duplicate_rows"] += 1
                    if ranked[duplicate][0] <= priority:
                        continue
                    ranked.pop(duplicate)
                ranked.append((priority, item))
                ranked.sort(key=lambda x: x[0])
                if len(ranked) > _CANDIDATE_POOL:
                    kept = ranked[:_CANDIDATE_POOL]
                    if not any(prior["source"] == "dictionary-shelf"
                               for _, prior in kept):
                        # Keep the best dictionary definition in the pool
                        # so exact rows cannot crowd it out before
                        # selection gives it priority.
                        dictionary = next(
                            (entry for entry in ranked[_CANDIDATE_POOL:]
                             if entry[1]["source"] == "dictionary-shelf"),
                            None)
                        if dictionary is not None:
                            kept[-1] = dictionary
                    ranked = kept
            shelf["present"] = shelf["present"] or path_stats["present"]
            if path_stats["file_sha256"] and shelf["file_sha256"] is None:
                shelf["file_sha256"] = path_stats["file_sha256"]
            shelf["rows_scanned"] += path_stats["rows_scanned"]
            shelf["invalid_rows"] += path_stats["invalid_rows"]
            shelf["oversized_rows"] += path_stats["oversized_rows"]
            stats["rows_scanned"] += path_stats["rows_scanned"]

    items = [item for _, item in ranked]
    exact = [item for item in items
             if item["exact_question"] or item["exact_word"]]
    # A dictionary definition for the asked word outranks exact
    # clean-talk rows and is never crowded out by them. Exact
    # clean-talk word matches are capped so the definition plus at
    # most one talk illustration ride a meaning question.
    dictionary_best = next(
        (item for item in items if item["source"] == "dictionary-shelf"
         and (item["exact_word"]
              or item["key"].split(":", 1)[1] in words)), None)
    selected = []
    if exact:
        if dictionary_best is not None:
            dictionary_best["rode_because"] = (
                "dictionary_exact_definition" if dictionary_best["exact_word"]
                else "dictionary_definition_for_query_word")
            selected.append(dictionary_best)
        clean_talk_exact_word_cap = 1 if dictionary_best is not None else 2
        clean_talk_exact_word = 0
        for item in exact:
            if len(selected) >= MAX_RETRIEVED:
                break
            if item in selected:
                continue
            if (item["source"] == "clean-talk-rows" and item["exact_word"]
                    and not item["exact_question"]):
                if clean_talk_exact_word >= clean_talk_exact_word_cap:
                    continue
                clean_talk_exact_word += 1
            item["rode_because"] = ("exact_question" if item["exact_question"]
                                    else "exact_word")
            selected.append(item)
    else:
        for item in items[:MAX_RETRIEVED]:
            item["rode_because"] = "content_overlap"
            selected.append(item)
    stats["selected"] = len(selected)
    if selected:
        stats.update(state="matched", state_reason="items_selected")
    elif stats["answer_screened_rows"]:
        stats.update(state="screened_empty",
                     state_reason="candidate_answers_screened")
    elif stats["rows_scanned"] == 0 and stats["missing_shelves"]:
        stats.update(state="missing_shelf",
                     state_reason="no_shelf_file_present")
    else:
        stats.update(state="no_match",
                     state_reason="shelves_scanned_no_relevant_row")
    return selected, stats


def retrieve_shelves(text: str, root: Path = ROOT,
                     talk_rows_path=None, door_kinds=None) -> list:
    """Bounded top memory items, source-verified and screened before lookup."""
    items, _stats = _retrieve_with_stats(
        text, root=root, talk_rows_path=talk_rows_path,
        door_kinds=door_kinds)
    return items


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
        if trigger["triggered"]:
            retrieved, retrieval = _retrieve_with_stats(
                text, root=root, talk_rows_path=talk_rows_path,
                door_kinds=trigger["door_kinds"])
        else:
            retrieved = []
            retrieval = {"state": "not_triggered",
                         "state_reason": "pain_trigger_not_met",
                         "oracle": None, "gate": None,
                         "query_screened_by": [], "shelves": {},
                         "duplicate_rows": 0, "bigram_dropped_rows": 0,
                         "answer_screened_rows": 0,
                         "heldout_screened_rows": 0, "rows_scanned": 0,
                         "missing_shelves": 0, "selected": 0,
                         "blocker": None}
    else:
        retrieval = {"state": "external_retrieved",
                     "state_reason": "retrieved_supplied_by_caller",
                     "oracle": None, "gate": None,
                     "query_screened_by": [], "shelves": {},
                     "duplicate_rows": 0, "bigram_dropped_rows": 0,
                     "answer_screened_rows": 0,
                     "heldout_screened_rows": 0, "rows_scanned": 0,
                     "missing_shelves": 0, "selected": len(retrieved),
                     "blocker": None}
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
        "retrieval": retrieval,
        "teacher_block_present": bool(retrieved),
        "reply_verbatim_hers": True,
        "growth_path": ("post-turn teacher lesson: quality screen plus "
                        "exact PASS, exactly-once clean row, Hebbian "
                        "delta, dictionary and training pool through "
                        "the landing bridge, gate and Cory veto own "
                        "the pin"),
    }
