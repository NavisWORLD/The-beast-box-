#!/usr/bin/env python3
"""The dictionary shelf: whole English dictionary as a reference, bounded
lessons as learning (Cory, 2026-12-20: "give zeref the whole English
dictionary ... we gotta give information").

Separation, same as every layer: the shelf is a licensed reference she
can retrieve from and measure novelty coverage against. It is not
training data poured in raw. Definition lessons leave the shelf at a
bounded rate (a small cap per cycle) and flow through the same rails as
every other lesson: deterministic quality screen, exactly-once ledger,
teacher review with exact first-line PASS, one Hebbian fast-weight step,
reviewed landing bridge, and the capped corpus EXTRA slice, so dictionary
volume cannot drown chat register or retention.

Knowledge-bank law: source and license ride every entry. Wiktionary
entries are CC-BY-SA-4.0 with the entry URL. Public-domain wordlists
(for example Webster 1913 via Project Gutenberg) are PUBLIC-DOMAIN.
Teacher words are labeled TEACHER_NOT_BEAST_VOICE, never Beast voice.
Heartbeat is never learning and never a dictionary lesson.

Whole-dictionary path: ingest_wordlist() takes any wordlist file (the
full English wordlist when Cory drops one in, or a Wiktionary title
dump), fetches definitions at a bounded rate per run, appends exactly
once by word and part of speech, and receipts counts. The shelf grows
tranche by tranche with no lifetime ceiling. Counts in the manifest
say exactly how much is on the shelf; nothing claims the whole
dictionary is ingested until the counts say so.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "zeref-dictionary-shelf/v1"
TEACHER_MODEL = "smollm2:360m"
TEACHER_LICENSE = "Apache-2.0"
ENTRY_LICENSES = {"CC-BY-SA-4.0", "CC-BY-SA-3.0", "PUBLIC-DOMAIN"}
# Rate limits, not lifetime ceilings (Cory, 2026-12-21: train on the
# whole dictionary, meanings embedded bounded for recollection).
# Ingest cap raised 100 to 500 per run and lesson cap raised 2 to 6
# per instruct cycle inside the standing teach-everything delegation;
# screens, exact PASS, exactly-once ledger, and gate bars unchanged.
# The corpus EXTRA slice still bounds training share, so admission
# rate cannot drown chat register or retention.
DEFAULT_LESSON_CAP = 6
DEFAULT_INGEST_CAP = 500
# Whole set: SCOWL 2020.12.07 en_US size 60, as shipped in the
# LibreOffice hunspell en_US.dic (49,568 dictionary entries). Whole
# means every shelf-eligible headword of that named list: lowercase
# alphabetic shape, 38,757 words, counted in
# evidence/zeref-dictionary-shelf/whole-set-wordlist.txt. Proper
# nouns, numbers, and case forms are excluded by shelf shape and
# counted separately in the manifest. This is not all English ever;
# beyond the whole set the shelf keeps growing with no ceiling.
WHOLE_SET_NAME = "SCOWL 2020.12.07 en_US size 60 (LibreOffice hunspell en_US.dic)"
WHOLE_SET_TOTAL = 38757
WHOLE_SET_SOURCE_ENTRIES = 49568
_SECRET_RE = re.compile(
    r"(api[_-]?key|secret|token|password|bearer)\s*[:=]\s*\S+",
    re.IGNORECASE)


def validate_entry(entry: dict) -> bool:
    """One shelf entry: word, definition, source, license per entry."""
    if not isinstance(entry, dict):
        return False
    word = str(entry.get("word") or "")
    definition = str(entry.get("definition") or "")
    source_url = str(entry.get("source_url") or "")
    if not re.fullmatch(r"[a-z][a-z'-]{1,30}", word):
        return False
    if not 3 <= len(definition.split()) <= 30 or len(definition) > 220:
        return False
    if "\u2014" in definition or _SECRET_RE.search(definition):
        return False
    example = entry.get("example")
    if example is not None:
        if not isinstance(example, str) or len(example) > 220:
            return False
        if "\u2014" in example or _SECRET_RE.search(example):
            return False
    related = entry.get("related_words")
    if related is not None:
        if not isinstance(related, list) or len(related) > 12:
            return False
        if any(not isinstance(w, str)
               or not re.fullmatch(r"[a-z][a-z'-]{1,30}", w)
               for w in related):
            return False
    sense_index = entry.get("sense_index")
    if sense_index is not None and (
            not isinstance(sense_index, int) or isinstance(sense_index, bool)
            or sense_index < 0):
        return False
    fetched_utc = entry.get("fetched_utc")
    if fetched_utc is not None and not isinstance(fetched_utc, str):
        return False
    definition_sha = entry.get("definition_sha256")
    if definition_sha is not None and definition_sha != hashlib.sha256(
            definition.encode("utf-8")).hexdigest():
        return False
    if entry.get("license") not in ENTRY_LICENSES:
        return False
    if entry.get("source") == "wiktionary":
        return source_url == ("https://en.wiktionary.org/wiki/"
                              + urllib.request.quote(word))
    if entry.get("source") == "public-domain-wordlist":
        return source_url.startswith("https://")
    return False


def shelf_counts(entries: list) -> dict:
    """Honest counts: what is on the shelf, by source and license."""
    valid = [e for e in entries if validate_entry(e)]
    by_license, by_source = {}, {}
    for entry in valid:
        by_license[entry["license"]] = by_license.get(entry["license"], 0) + 1
        by_source[entry["source"]] = by_source.get(entry["source"], 0) + 1
    return {"schema": SCHEMA, "entries": len(valid),
            "invalid": len(entries) - len(valid),
            "by_license": by_license, "by_source": by_source,
            "whole_dictionary_ingested": False,
            "lifetime_ceiling": None}


def whole_set_coverage(entries: list, whole_words: list,
                       skipped_no_fit: list | None = None,
                       heldout_hashes=None) -> dict:
    """Coverage counter against the named whole set, receipt shaped.

    Landed means a valid shelf entry whose word is in the whole set.
    Skipped no-fit words are accounted, never silently dropped, and
    whole_dictionary_ingested is true only for complete landed coverage.
    whole_set_accounted separately receipts reviewed skips and exclusions. Shelf words outside the set are extra
    growth beyond whole, counted, not hidden.
    """
    whole = set(whole_words)
    landed = {e["word"] for e in entries
              if validate_entry(e) and e["word"] in whole}
    outside = {e["word"] for e in entries
               if validate_entry(e) and e["word"] not in whole}
    skipped = {str(w) for w in (skipped_no_fit or [])} & whole
    skipped -= landed
    # Candidate generation permanently excludes three classes. Count
    # them disjointly; an accounted exclusion is not a landed entry.
    unaccounted = whole - landed - skipped
    heldout_words = set()
    if heldout_hashes:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from zeref_talk_teacher import prompt_is_heldout
        heldout_words = {w for w in unaccounted
                         if prompt_is_heldout(f"What does {w} mean?",
                                              heldout_hashes)}
    shape_words = {w for w in unaccounted - heldout_words
                   if not 3 <= len(w) <= 12 or "'" in w or "-" in w
                   or not re.search(r"[aeiouy]", w)}
    inflection_words = {w for w in unaccounted - heldout_words - shape_words
                        if _is_inflection(w, whole)}
    exclusions = {
        "heldout_prompt": len(heldout_words),
        "shape_excluded": len(shape_words),
        "inflection_of_headword": len(inflection_words),
    }
    excluded_total = sum(exclusions.values())
    total = len(whole)
    return {
        "whole_set": WHOLE_SET_NAME,
        "whole_set_total": total,
        "landed_in_whole_set": len(landed),
        "coverage_percent": round(100.0 * len(landed) / total, 4)
        if total else 0.0,
        "skipped_no_fit_accounted": len(skipped),
        "accounted_exclusions": exclusions,
        "accounted_exclusions_total": excluded_total,
        "remaining_unaccounted": total - len(landed) - len(skipped)
        - excluded_total,
        "shelf_words_outside_whole_set": len(outside),
        "whole_set_accounted": bool(
            total and len(landed) + len(skipped) + excluded_total == total),
        "whole_dictionary_ingested": bool(total and len(landed) == total),
        "lifetime_ceiling": None,
    }


def dictionary_denylist() -> set:
    """Validated oracle; corpus also applies its fixed gate prompt set."""
    from zeref_educational_screen import load_oracle
    return set(load_oracle()["hashes"])


def coverage_gap(word: str, seen_counts: dict) -> float:
    """Novelty coverage for one word: unseen is 1, saturated tends to 0."""
    seen = float(seen_counts.get(word) or 0)
    return 1.0 / (1.0 + seen)


def novelty(word: str, seen_counts: dict) -> float:
    """Same novelty law as study and Talk: gap / (1 + familiarity)."""
    seen = float(seen_counts.get(word) or 0)
    return coverage_gap(word, seen_counts) / (1.0 + seen)


def _lesson_definition(definition: str) -> str:
    """Short lesson form of a shelf definition, meaning preserved.

    Long definitions (warm 21 words, friend 24, question 24) made the
    teacher review echo instead of judging, and parentheticals and
    second sentences added claims to check. The lesson keeps the first
    sentence, strips parentheticals, and when still long keeps the
    first clause if that clause alone carries at least six words. The
    full definition stays on the shelf and in the review prompt, so
    the exact first-line PASS still judges against the source.
    """
    text = " ".join(str(definition or "").split())
    text = re.sub(r"\([^)]*\)", "", text)
    text = " ".join(text.split()).strip().rstrip(".")
    text = re.sub(r"\s+([,;:])", r"\1", text)
    first_sentence = re.split(r"(?<=[.!?])\s+", text)[0].strip().rstrip(".")
    if len(first_sentence.split()) >= 4:
        text = first_sentence
    if len(text.split()) > 16:
        # Cumulative clause cut: keep whole clauses until the lesson
        # carries a complete short meaning, never a dangling fragment.
        parts = re.split(r"([;:,])", text)
        clauses = []
        for i in range(0, len(parts) - 1, 2):
            clauses.append(parts[i].strip())
        clauses.append(parts[-1].strip())
        kept = ""
        for clause in clauses:
            if not clause:
                continue
            candidate = (kept + ", " + clause) if kept else clause
            if kept and len(candidate.split()) > 16:
                break
            kept = candidate
            if len(kept.split()) >= 8:
                break
        if 5 <= len(kept.split()) < len(text.split()):
            text = kept
    if len(text.split()) > 16:
        # A long definition with no clause punctuation can still carry a
        # complete first meaning before a trailing relative clause, for
        # example foot: the locomotion structure, then a second clause
        # about where it sits. Keep the first meaning only; the full
        # definition stays on the shelf for the teacher PASS review.
        head = re.split(r"\s+and\s+(?:that|which)\s+", text)[0].strip()
        if 6 <= len(head.split()) <= 16:
            text = head
    text = re.sub(r"\s+([.!?])$", r"\1", text)
    text = re.sub(r"\s+(?:and|or|with|of|to|the|a|an)$", "", text)
    return text


_RELATED_STOP = {
    "the", "a", "an", "of", "to", "or", "and", "in", "on", "for",
    "with", "by", "that", "is", "are", "as", "at", "from", "it",
    "its", "be", "being", "used", "use", "one", "any", "other",
    "than", "into", "such", "which", "who", "when", "where",
}


def related_words(entry: dict, limit: int = 6) -> list:
    """Related words: entry list if present, else definition content.

    Deterministic derivation from the licensed definition text, so
    the bounded lesson row carries word, meaning, example sentence
    when the source gives a clean one, and related words, without a
    raw dictionary dump into training.
    """
    listed = entry.get("related_words")
    if listed:
        return list(listed)[:limit]
    out = []
    for token in re.findall(r"[a-z]+", entry["definition"].lower()):
        if (len(token) > 2 and token not in _RELATED_STOP
                and token != entry["word"] and token not in out):
            out.append(token)
        if len(out) >= limit:
            break
    return out


def lesson_candidate(entry: dict) -> dict:
    """One bounded definition lesson in Talk teacher lesson shape."""
    word = entry["word"]
    definition = _lesson_definition(entry["definition"])
    first = definition[0].lower() + definition[1:] if definition else ""
    lesson = f"{word.capitalize()} means {first}."
    return {"topic": f"meaning of {word}",
            "question": f"What does {word} mean?",
            "lesson": lesson,
            "word": word,
            "meaning": entry["definition"],
            "example": entry.get("example"),
            "related_words": related_words(entry),
            "fingerprint": hashlib.sha256(
                f"dictionary:{word}:{entry.get('part_of_speech') or ''}"
                .encode("utf-8")).hexdigest()[:16]}


def select_candidates(entries: list, seen_counts: dict,
                      cap: int = DEFAULT_LESSON_CAP) -> list:
    """Highest-novelty definition lessons, bounded rate per cycle."""
    ranked = sorted(
        (e for e in entries if validate_entry(e)),
        key=lambda e: (-novelty(e["word"], seen_counts), e["word"]))
    return [lesson_candidate(e) | {"entry": e} for e in ranked[:cap]]


def admit_dictionary_candidates(entries, teacher=None, ledger_entries=None,
                                existing_rows=None, hebbian_state=None,
                                hebbian_fn=None, seen_counts=None,
                                cap: int = DEFAULT_LESSON_CAP,
                                heldout_hashes=None) -> dict:
    """Admit bounded definition lessons through the Talk teacher gate.

    Same rails as Talk and instruct lessons: quality screen, exactly-once
    by fingerprint, lesson hash, and lesson text hash, exact first-line
    PASS, Hebbian step with nonzero delta, TEACHER_NOT_BEAST_VOICE row
    carrying the dictionary source and license per entry.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from zeref_talk_teacher import (
        canonical, hebbian_fast_step, heldout_prompt_hashes,
        lesson_quality_ok, lesson_text_hash, ollama_teacher,
        prompt_is_heldout, review_with_format_retry,
        teacher_review_passed, teacher_review_verdict,
        validate_talk_lesson_row)
    if heldout_hashes is None:
        heldout_hashes = dictionary_denylist()

    call = teacher or (lambda prompt: ollama_teacher(prompt, TEACHER_MODEL))
    ledger = list(ledger_entries or [])
    rows = list(existing_rows or [])
    if seen_counts is None:
        # Novelty must see admitted lessons. The admit path used to pass
        # no seen counts, so every word measured novelty 1 forever and
        # ranking was alphabetical accident, not gap/(1+familiarity).
        seen_counts = {}
        for row in rows:
            word = str((row.get("provenance") or {}).get("word") or "")
            if not word and str(row.get("topic") or "").startswith(
                    "meaning of "):
                word = str(row["topic"])[len("meaning of "):].strip()
            if word:
                seen_counts[word] = seen_counts.get(word, 0) + 1
    clean_texts = [str(r.get("assistant") or "") for r in rows
                   if validate_talk_lesson_row(r)]
    state = dict(hebbian_state or {})
    admitted, rejected, duplicates = [], [], []
    # Rank the whole shelf, skip already-admitted words, and stop after
    # cap admissions. A quality or review rejection does not block the
    # shelf forever; the next novel word gets its bounded chance.
    attempts = 0
    for candidate in select_candidates(entries, seen_counts or {},
                                       cap=len(entries) or 1):
        if len(admitted) >= cap or attempts >= cap * 4:
            break
        entry = candidate["entry"]
        lesson = {k: candidate[k] for k in ("topic", "question", "lesson")}
        fingerprint = candidate["fingerprint"]
        lesson_hash = hashlib.sha256(
            canonical(lesson).encode("utf-8")).hexdigest()
        text_hash = lesson_text_hash(lesson["lesson"])
        base = {"skill": "dictionary", "word": entry["word"],
                "fingerprint": fingerprint, "lesson_hash": lesson_hash,
                "reply_edited": False, "heartbeat_is_learning": False}
        # A format failure (echo, no verdict) is not a FAIL. It gets
        # bounded retries across cycles before it tombstones, so one
        # echo cannot burn a word, and a word the teacher can never
        # judge still unblocks the shelf after two format cycles.
        format_failures = sum(
            1 for e in ledger
            if e.get("turn_id") == "dictionary-review-format:" + fingerprint)
        # A quality rejection is a lesson-shape fact, not a teacher FAIL
        # verdict. It retries after shape fixes, bounded at two cycles
        # so a word the screen can never admit still unblocks the shelf.
        quality_failures = sum(
            1 for e in ledger
            if e.get("turn_id") == "dictionary-quality:" + fingerprint)
        # Exactly-once admission rests on admitted entries (missing
        # status is legacy admitted shape). Pre-format-retry
        # "dictionary-rejected:" tombstones are ignored: live tranche
        # 1 ended 4 admitted, 20 rejected, and every rejection on
        # record was a teacher echo with no verdict, not a FAIL.
        # Those words get one honest retry under the format-retry
        # gate. New real FAIL tombstones use the v2 prefix and block.
        admitted_block = any(
            e.get("status") in (None, "admitted") and (
                e.get("turn_id") == "dictionary:" + fingerprint
                or e.get("lesson_hash") == lesson_hash
                or e.get("lesson_text_hash") == text_hash)
            for e in ledger)
        tombstone_block = any(
            e.get("turn_id") == "dictionary-rejected-v2:" + fingerprint
            for e in ledger)
        if (admitted_block or tombstone_block or format_failures >= 2
                or quality_failures >= 2):
            duplicates.append({**base, "status": "skipped:duplicate",
                               "gate_verdict": "already admitted exactly once"})
            continue
        if prompt_is_heldout(lesson["question"], heldout_hashes):
            # Heldout probe word: the landing bridge would hold this
            # row forever. Skip before teacher review and Hebbian so
            # the cap slot goes to a word that can actually land.
            duplicates.append({**base, "status": "skipped:heldout",
                               "gate_verdict": "heldout prompt hash"})
            continue
        attempts += 1
        ok, reason = lesson_quality_ok(
            lesson, lesson["question"], facts={},
            existing_lesson_texts=clean_texts)
        if not ok:
            rejected.append({**base, "status": "rejected:quality",
                             "gate_verdict": reason, "lesson": lesson})
            continue
        review_prompt = (
            "Review this dictionary lesson for Zeref. Source definition "
            "from " + entry["source"] + " (" + entry["license"] + "): " +
            entry["definition"] + " Reject if the lesson changes the "
            "meaning, invents claims, or is rude. Your entire first line "
            "must be a single token, either PASS or FAIL. Then one short "
            "reason.\nTopic: " + lesson["topic"] +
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
            "license": entry["license"],
            "origin": "dictionary-turn:" + fingerprint,
            "provenance": {
                "label": "TEACHER_NOT_BEAST_VOICE",
                "teacher_model": TEACHER_MODEL,
                "teacher_license": TEACHER_LICENSE,
                "teacher_review_passed": True,
                "source_lane": "zeref-dictionary-shelf",
                "skill": "dictionary", "word": entry["word"],
                "fingerprint": fingerprint,
                "lesson_hash": lesson_hash,
                "lesson_text_hash": text_hash,
                "dictionary_source": entry["source"],
                "dictionary_source_url": entry["source_url"],
                "dictionary_license": entry["license"],
                "dictionary_example": entry.get("example"),
                "dictionary_related_words": related_words(entry),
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
                         "lesson": lesson, "row": row, "hebbian": hebbian,
                         "turn_id": "dictionary:" + fingerprint,
                         "teacher_model": TEACHER_MODEL,
                         "door_failures": ["dictionary"],
                         "pin_step": None})
        ledger.append({"turn_id": "dictionary:" + fingerprint,
                       "lesson_hash": lesson_hash,
                       "lesson_text_hash": text_hash})
        clean_texts.append(lesson["lesson"])
    return {"schema": "zeref-dictionary-admission/v1",
            "admitted": admitted, "rejected": rejected,
            "duplicates": duplicates,
            "hebbian_state": state if admitted else None,
            "cap": cap,
            "rails": {"teacher_label": "TEACHER_NOT_BEAST_VOICE",
                      "exact_first_line_pass": True,
                      "exactly_once": True,
                      "heartbeat_is_learning": False,
                      "corpus_cap": "talk-lessons EXTRA 0.04 repeat 1"}}


# Semantic-fit deferral. Wiktionary sense order is etymology and
# editorial history, not everyday commonness: train opens with the
# trailing dress portion, shampoo with the traditional massage, and
# scissors with a cutting tool whose definition is too long for the
# shelf shape, so first-valid-sense used to fall through to the
# dogfighting maneuver. A wrong first sense teaches a wrong meaning
# with a PASS on top, so senses are scored, wrong senses are deferred
# with a reason, and a word whose everyday sense cannot be found is
# skipped instead of taught wrong.
#
# Curated everyday-sense markers for known wrong-first polysemes:
# the chosen sense must contain every marker group (any word in a
# group counts). If no sense matches, the word is skipped.
PREFERRED_SENSE_MARKERS = {
    "scissors": (("tool",), ("cutting", "cut")),
    "train": (("vehicle",), ("passenger", "passengers")),
    "shampoo": (("washing", "wash"), ("hair",)),
    "bank": (("money",),),
    "bat": (("mammal", "flying"),),
    "spring": (("season",),),
    "letter": (("alphabet",),),
    "watch": (("timepiece",),),
    "ring": (("circle", "circular"),),
    "park": (("land",), ("recreation", "preservation", "public")),
    "kind": (("benevolent", "friendly", "warm-hearted"),),
    "right": (("correct", "just", "true"),),
    "alarm": (("warning", "warn"),),
    "boots": (("footwear", "heavy shoe"),),
    "coach": (("trainer", "instructor"),),
    "cracker": (("baked",),),
    "creek": (("stream",),),
    "dawn": (("twilight", "sunrise"),),
    "doctor": (("physician",),),
    "dusk": (("twilight", "sunset", "sun has set"),),
    "elevator": (("platform", "cab"), ("floor", "floors")),
    "emerald": (("gemstone", "gemstones"),),
    "ferry": (("boat", "ship"), ("people",)),
    "boot": (("shoe", "footwear"),),
    # Lane 6 tranche 9 hand audit, 2026-12-21: first sense was not
    # the everyday sense for each of these (telescope as a light
    # support, truck as a wheel, turkey as a guinea fowl, mail as a
    # bag, hotel as a town house, office as a ceremony, team as
    # draught animals, club as a weapon, film as a thin layer, cell
    # as a hermit dwelling). Marker or skip, never teach wrong.
    "telescope": (("instrument",), ("distant", "stars", "magnif")),
    "truck": (("vehicle",), ("goods", "cargo", "carrying")),
    "turkey": (("bird",), ("north america", "large")),
    "uniform": (("clothing", "clothes", "garment", "outfit"),),
    "mail": (("letters", "letter", "post"),),
    "hotel": (("lodging", "accommodation", "travelers", "travellers"),),
    "office": (("building", "room", "place"), ("work", "business")),
    "list": (("series", "items", "names"), ("written", "record")),
    "team": (("group",), ("together", "sport", "game", "work")),
    "party": (("celebration", "gathering", "social"),),
    "club": (("group", "organization", "association"),),
    "film": (("movie", "motion picture", "cinema"),),
    "cell": (("smallest", "unit"), ("living", "organism", "life")),
    "date": (("day",), ("month", "year", "calendar")),
    "current": (("present", "now", "happening"),),
    "media": (("communication", "news", "broadcast"),),
    "art": (("creative", "expression", "painting", "beauty"),),
    "address": (("place", "location"), ("building", "home", "mail")),
    "area": (("region", "place", "part"),),
    "section": (("part", "division"),),
    "photo": (("photograph", "picture"),),
    "company": (("business", "commercial"),),
    "account": (("bank", "money", "record"),),
    "room": (("part of a building", "space in a building",
              "chamber"),),
    "model": (("representation", "example", "copy"),),
    "industry": (("business", "manufacturing", "production"),),
    "plan": (("intention", "proposal", "method", "scheme"),),
    "staff": (("employees", "workers", "people who work"),),
    "equipment": (("tools", "items", "supplies", "devices"),),
    "issue": (("problem", "topic", "subject"),),
    "building": (("structure", "house", "edifice"),),
    "court": (("law", "legal", "judge"),),
    "interest": (("curiosity", "attention", "wanting to know"),),
    "term": (("word", "phrase", "expression"),),
    "track": (("path", "course", "railway", "rails"),),
    "style": (("way", "manner", "fashion"),),
    "bill": (("money", "payment", "charge", "invoice"),),
    "adult": (("person", "human"), ("grown", "mature", "full-grown")),
    "mark": (("sign", "symbol", "spot"),),
    "cover": (("put over", "place over", "protect"),),
    "whole": (("entire", "complete", "all of"),),
    "brand": (("name", "product", "company"),),
    "entry": (("act of entering", "way in", "entrance", "item"),),
    "album": (("collection",), ("music", "songs", "photographs")),
    "bar": (("place",), ("drinks", "alcohol", "serving")),
    "screen": (("display", "surface"), ("images", "television",
                                        "computer")),
    "printer": (("machine", "device"), ("print",)),
    "menu": (("list",), ("food", "dishes", "restaurant")),
    "jewelry": (("ornaments", "decorative", "worn"),),
    "clothing": (("garments", "clothes", "worn"),),
    "fine": (("good", "satisfactory", "acceptable"),),
    "leave": (("go away", "depart", "go out"),),
    "huge": (("very large", "enormous", "immense"),),
    "zip": (("fastener", "zipper", "close"),),
    "world": (("earth", "planet"),),
    "walnut": (("nut", "seed"),),
    "tractor": (("vehicle",), ("farm", "pulling", "agricultural")),
    # Tranche 17 audit: prefer everyday behavior, broad struggle,
    # and the adjective rather than labeling a person as a noun.
    "aggression": (("hostile",), ("behavior", "behaviour", "actions")),
    "agonize": (("struggle", "strive"), ("mentally",)),
    "agoraphobic": (("pertaining",), ("agoraphobia",)),
    # Tranche 18: require the defining feature. A clipped fragment,
    # an unrelated airbag sense, or a lost exponent must not pass.
    "airbag": (("automobiles", "automobile", "car", "cars", "vehicle"),
               ("bag",), ("inflates", "inflate", "inflated", "inflatable")),
    "angstrom": (("ten-billionth", "10^-10", "10⁻¹⁰"), ("meter", "metre", "meters", "metres")),
    "amoxicillin": (("antibiotic",),),
}
# Niche, technical, or secondary senses that are never the everyday
# meaning she needs first. Deferred with this reason, never chosen
# while any other sense survives, and a word left with only these
# is skipped.
NICHE_SENSE_MARKERS = (
    "dogfighting", "maneuver in", "manoeuvre in", "body massage",
    "trailing portion", "back portion of a dress",
    "elongated or trailing", "method of skating",
    "exercise in which the legs", "iso 639", "language code",
    "champagne", "slang", "vulgar", "obsolete", "archaic",
    "figuratively", "in chess", "in poker", "in cricket",
    "in baseball", "in golf", "in tennis", "in computing",
    "in mathematics", "in physics", "in chemistry", "in law",
    "in medicine", "in astronomy", "in geology",
)
_FORM_OF_MARKERS = (
    "alternative letter-case", "alternative form of", "iso 639",
    "mw-parser", "simple past", "past participle",
    "present participle", "plural of", "third-person singular",
    "obsolete form of", "archaic form of",
    "alternative spelling of", "misspelling of", "rare form of",
    "inflection of",
    # Tranche 15 audit, 2026-12-27: abbreviation, clipping, letter-name
    # and code-name senses were the largest auto-detectable skip class
    # in 900 frequency-ordered candidates. Defer them in code so an
    # autonomous run skips them instead of teaching them.
    "abbreviation of", "initialism of", "acronym of",
    "contraction of", "clipping of", "roman numeral",
    "name of the latin script letter", "radiotelephony",
    "letter of the greek alphabet", "uncommon spelling of",
    "standard spelling of", "gerund of", "action of the verb",
)


def _clip_definition(text: str) -> str:
    """Shelf-shape form of a sense definition, meaning preserved.

    A long first sense (scissors: the cutting tool, 33 words) used
    to fail validate_entry and fall through to a later wrong sense.
    Keep the first sentence, then the first clause that still
    carries a complete meaning, so the everyday sense survives in
    shelf shape instead of being discarded for length.
    """
    text = html.unescape(str(text or ""))
    text = " ".join(text.split()).strip()
    text = text.split(".mw-parser-output")[0].strip()
    text = re.sub(r"\([^)]*\)", "", text)
    text = " ".join(text.split()).strip()
    text = re.sub(r"\s+([,;:])", r"\1", text)
    # Subdefinition lists concatenated after the head definition are
    # examples of the sense, not the sense itself.
    first = re.split(r"(?<=[.!?])\s+", text)[0].strip()
    if len(first.split()) >= 3:
        text = first
    head = text.split(";")[0].strip()
    if len(head.split()) >= 4:
        text = head
    # Trailing participial detail is not the sense itself; cutting
    # there keeps a complete meaning instead of a clause fragment
    # (beetle: "...characterized by a pair of hard" taught nothing).
    for marker in (", characterized by", ", consisting of",
                   " characterized by"):
        if marker in text:
            head = text.split(marker)[0].strip()
            if len(head.split()) >= 5:
                text = head
            break
    if len(text.split()) > 30 or len(text) > 220:
        kept = ""
        for clause in re.split(r"[,;:]", text):
            clause = clause.strip()
            if not clause:
                continue
            candidate = (kept + ", " + clause) if kept else clause
            if kept and (len(candidate.split()) > 30
                         or len(candidate) > 220):
                break
            kept = candidate
            if len(kept.split()) >= 6:
                break
        if 3 <= len(kept.split()) <= 30 and len(kept) <= 220:
            text = kept
    text = re.sub(r"\s+([.!?])$", r"\1", text)
    text = re.sub(r"\s+(?:and|or|with|of|to|the|a|an)$", "", text)
    if text and not text.endswith("."):
        text += "."
    return text


def _marker_in(text: str, marker: str) -> bool:
    """Word-boundary marker match. Substring hits inside longer words
    must not satisfy an everyday-sense marker or trigger niche deferral."""
    pattern = r"(?<![a-z0-9])" + re.escape(marker.lower()).replace(
        r"\ ", r"\s+") + r"(?![a-z0-9])"
    return re.search(pattern, text.lower()) is not None


def _source_plain_text(markup: str) -> str:
    """Remove non-definition markup before flattening visible text.

    A TemplateStyles stylesheet must not truncate the formula and the rest
    of its sentence. Keep simple numeric superscripts visibly distinct
    from baseline digits, so a power of ten never becomes ten meters.
    More complex scientific notation requires source audit.
    """
    text = re.sub(r"<style\b[^>]*>.*?</style\s*>", "", str(markup or ""),
                  flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<sup\b[^>]*>\s*([+−-]?\d+)\s*</sup\s*>",
                  lambda match: "^" + match.group(1).replace("−", "-"),
                  text, flags=re.IGNORECASE)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", text)).split())


def select_wiktionary_sense(word: str, payload: dict) -> dict:
    """Choose the everyday sense, deferring wrong senses with reasons.

    Returns {"entry": entry or None, "deferred": [{definition,
    reason}, ...]}. Entry is None when no sense is fit to teach:
    the word is skipped, never taught with a wrong meaning.
    """
    deferred = []
    candidates = []
    candidate_raw = {}
    sense_index = -1
    for sense in payload.get("en") or []:
        if sense.get("partOfSpeech") in ("Symbol", "Proper noun"):
            for item in sense.get("definitions") or []:
                raw = re.sub(r"<[^>]+>", "",
                             item.get("definition") or "")
                raw = " ".join(raw.split()).strip()
                if raw:
                    deferred.append({
                        "definition": raw[:220],
                        "reason": "symbol_or_proper_noun_sense"})
            continue
        for item in sense.get("definitions") or []:
            sense_index += 1
            raw = _source_plain_text(item.get("definition") or "")
            raw = raw.split(".mw-parser-output")[0].strip()
            if not raw:
                continue
            lowered = raw.lower()
            if any(marker in lowered for marker in _FORM_OF_MARKERS):
                deferred.append({"definition": raw[:220],
                                 "reason": "form_of_sense"})
                continue
            if re.search(r"\b(she|her|hers)\b", lowered):
                deferred.append({"definition": raw[:220],
                                 "reason": "fails_lesson_quality_screen"})
                continue
            if raw.count("(") != raw.count(")"):
                deferred.append({"definition": raw[:220],
                                 "reason": "unbalanced_parentheses"})
                continue
            text = _clip_definition(raw)
            if re.search(r"\bwith the formula\.$", text, re.IGNORECASE) or (
                    " in which when " in text.lower() and text != raw):
                deferred.append({"definition": raw[:220],
                                 "reason": "incomplete_clipped_definition"})
                continue
            entry = {"word": word,
                     "part_of_speech": sense.get("partOfSpeech") or "",
                     "definition": text,
                     "source": "wiktionary",
                     "source_url": "https://en.wiktionary.org/wiki/"
                     + urllib.request.quote(word),
                     "license": "CC-BY-SA-4.0",
                     "sense_index": sense_index,
                     "definition_sha256": hashlib.sha256(
                         text.encode("utf-8")).hexdigest()}
            # Example sentence from the same licensed sense, only
            # when clean enough for her voice shape: short, contains
            # the word, no third-person self reference screen trip.
            for raw_example in item.get("examples") or []:
                example = re.sub(r"<[^>]+>", "", str(raw_example))
                example = " ".join(html.unescape(example).split())
                if (_marker_in(example, word)
                        and 3 <= len(example.split()) <= 16
                        and len(example) <= 160
                        and not re.search(r"\b(she|her|hers)\b",
                                          example.lower())
                        and "\u2014" not in example):
                    entry["example"] = example
                    break
            if not validate_entry(entry):
                deferred.append({"definition": raw[:220],
                                 "reason": "no_shelf_shape_definition"})
                continue
            candidates.append(entry)
            candidate_raw[id(entry)] = raw
    if not candidates:
        return {"entry": None, "deferred": deferred}
    markers = PREFERRED_SENSE_MARKERS.get(word)
    if markers:
        for entry in candidates:
            lowered = entry["definition"].lower()
            if all(any(_marker_in(lowered, m) for m in group)
                   for group in markers):
                for other in candidates:
                    if other is not entry:
                        deferred.append({
                            "definition": other["definition"],
                            "reason": "not_the_everyday_sense"})
                return {"entry": entry, "deferred": deferred}
        for entry in candidates:
            deferred.append({"definition": entry["definition"],
                             "reason": "everyday_sense_not_found"})
        return {"entry": None, "deferred": deferred}
    everyday = []
    for entry in candidates:
        # Detect niche labels before clipping strips the parentheticals.
        lowered = candidate_raw[id(entry)].lower()
        niche = [m for m in NICHE_SENSE_MARKERS
                 if _marker_in(lowered, m)]
        if niche:
            deferred.append({
                "definition": entry["definition"],
                "reason": "niche_sense:" + niche[0]})
        else:
            everyday.append(entry)
    if not everyday:
        return {"entry": None, "deferred": deferred}
    chosen = everyday[0]
    for other in everyday[1:]:
        deferred.append({"definition": other["definition"],
                         "reason": "later_sense_not_chosen"})
    return {"entry": chosen, "deferred": deferred}


def fetch_wiktionary_result(word: str, opener=None) -> dict:
    """Full sense-selection result for one word, CC-BY-SA.

    Sense selection is semantic-fit, not first-valid: wrong first
    senses are deferred with reasons (see select_wiktionary_sense)
    and a word with no fit sense returns entry None so ingest skips
    it instead of teaching a wrong meaning. Deferred reasons ride
    the result so a run receipts why each sense was not chosen.
    """
    url = ("https://en.wiktionary.org/api/rest_v1/page/definition/"
           + urllib.request.quote(word))
    request = urllib.request.Request(
        url, headers={"User-Agent": "beast-box-dictionary-shelf/1.0 "
                      "(https://github.com/NavisWORLD/The-beast-box-)"})
    open_fn = opener or urllib.request.urlopen
    with open_fn(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    result = select_wiktionary_sense(word, payload)
    if result.get("entry") is not None:
        result["entry"]["fetched_utc"] = datetime.now(
            timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return result


def fetch_wiktionary_entry(word: str, opener=None) -> dict | None:
    """Everyday English definition entry for one word, or None."""
    return fetch_wiktionary_result(word, opener=opener)["entry"]


def ingest_wordlist(words, existing, cap: int = DEFAULT_INGEST_CAP,
                    fetcher=None, excluded=None,
                    attempt_cap: int | None = None,
                    heldout_hashes=None) -> dict:
    """Bounded-rate ingest: at most cap new entries, exactly once.

    Excluded words (skipped-no-fit, heldout prompt words) are never
    fetched. attempt_cap bounds fetches per run so a run over the
    whole remaining set cannot scan unboundedly when many words have
    no fit sense; the default is three attempts per cap slot, the
    audited tranche 15 ratio was 900 attempts for 500 kept.
    No-fit words are receipted apart from fetch errors: a no-fit word
    is accounted in skipped-no-fit, an errored word is retried next
    run and never accounted as skipped.
    """
    fetch = fetcher or fetch_wiktionary_result
    have = {e["word"] for e in existing if validate_entry(e)}
    excluded = {str(w).strip().lower() for w in (excluded or [])}
    if attempt_cap is None:
        attempt_cap = cap * 3
    added, skipped, failed, deferred, no_fit = [], 0, [], [], []
    attempts = 0
    attempted_words = set()
    from zeref_talk_teacher import prompt_is_heldout
    for word in words:
        if len(added) >= cap or attempts >= attempt_cap:
            break
        word = str(word).strip().lower()
        if (not re.fullmatch(r"[a-z][a-z'-]{1,30}", word)
                or word in have or word in excluded or word in attempted_words
                or (heldout_hashes and prompt_is_heldout(
                    f"What does {word} mean?", heldout_hashes))):
            skipped += 1
            continue
        attempts += 1
        attempted_words.add(word)
        try:
            fetched = fetch(word)
            if isinstance(fetched, dict) and "deferred" in fetched:
                deferred.extend(
                    {"word": word, **d} for d in fetched["deferred"])
                entry = fetched.get("entry")
            else:
                entry = fetched
        except Exception as exc:
            failed.append({"word": word, "error": type(exc).__name__})
            continue
        if entry is None:
            no_fit.append(word)
            continue
        if not validate_entry(entry) or entry["word"] != word:
            failed.append({"word": word, "error": "source_entry_invalid_or_mismatch"})
            continue
        added.append(entry)
        have.add(word)
    return {"added": added, "skipped": skipped, "failed": failed,
            "no_fit": no_fit, "deferred": deferred,
            "attempts": attempts, "attempt_cap": attempt_cap,
            "cap": cap, "counts": shelf_counts(list(existing) + added)}


CONTINUATION_ENTRY_FIELDS = (
    "word", "part_of_speech", "definition", "example", "related_words",
    "source", "source_url", "license", "sense_index", "fetched_utc",
    "definition_sha256")


def consume_audited_continuation(rows, existing, skipped_words,
                                 heldout_hashes=None, cap=DEFAULT_INGEST_CAP):
    """Consume audited beyond-cap rows exactly once, bounded by cap.

    Row shape is a validate_entry-clean entry plus audit_tranche,
    audit_decision, auditor_lane, and deferred reasons. Invalid, unaudited
    and heldout rows stay pending; only explicit audited no-fit rows are
    counted as skips. Consumed audit rows are returned for append-only
    evidence, and beyond-cap rows remain queued.
    Nothing audited is silently dropped, and unaudited rows never
    land through this lane.
    """
    have = {e["word"] for e in existing if validate_entry(e)}
    skipped = {str(w).strip().lower() for w in (skipped_words or [])}
    added, no_fit, remaining, deferred, pending, journal = [], [], [], [], [], []
    from zeref_talk_teacher import prompt_is_heldout
    consumed = 0
    for row in rows or []:
        if not isinstance(row, dict):
            remaining.append(row)
            pending.append({"word": "", "reason": "invalid_audit_row"})
            continue
        word = str(row.get("word") or "").strip().lower()
        decision = row.get("audit_decision")
        if consumed >= cap:
            remaining.append(row)
            continue
        entry = {key: row[key] for key in CONTINUATION_ENTRY_FIELDS if key in row}
        audited = (isinstance(row.get("audit_tranche"), int)
                   and not isinstance(row["audit_tranche"], bool)
                   and row["audit_tranche"] > 0
                   and isinstance(row.get("auditor_lane"), str)
                   and bool(row["auditor_lane"].strip())
                   and bool(re.fullmatch(r"[a-z][a-z'-]{1,30}", word)))
        heldout = bool(heldout_hashes and prompt_is_heldout(
            f"What does {word} mean?", heldout_hashes))
        reason = None
        if not audited or decision not in ("keep", "skip_no_fit"):
            reason = "audit_required"
        elif heldout:
            reason = "heldout_prompt"
        elif decision == "keep" and (not validate_entry(entry) or entry["word"] != word):
            reason = "invalid_keep_entry"
        if reason:
            remaining.append(row)
            pending.append({"word": word, "reason": reason})
            continue
        deferred.extend({"word": word, **d}
                        for d in (row.get("deferred") or [])
                        if isinstance(d, dict))
        if word in have or word in skipped:
            outcome = "already_accounted"
        elif decision == "skip_no_fit":
            no_fit.append(word)
            skipped.add(word)
            outcome = "skipped_no_fit"
        else:
            added.append(entry)
            have.add(word)
            outcome = "kept"
        journal.append({"outcome": outcome, "audit_row": row})
        consumed += 1
    return {"added": added, "no_fit": no_fit, "remaining": remaining,
            "deferred": deferred, "consumed": consumed,
            "kept": len(added), "pending": pending, "journal": journal}


def _is_inflection(word: str, whole: set) -> bool:
    """Obvious inflection of another whole-set word, not a headword."""
    stems = set()
    if word.endswith("ies") and len(word) > 4:
        stems.add(word[:-3] + "y")
    if word.endswith("es"):
        stems.update({word[:-2], word[:-1]})
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        stems.add(word[:-1])
    if word.endswith("ing") and len(word) > 5:
        stems.update({word[:-3], word[:-3] + "e"})
        if len(word) > 6 and word[-4] == word[-5]:
            stems.add(word[:-4])
    if word.endswith("ed") and len(word) > 4:
        stems.update({word[:-2], word[:-1]})
        if len(word) > 5 and word[-3] == word[-4]:
            stems.add(word[:-3])
    if word.endswith("ly") and len(word) > 4:
        stems.add(word[:-2])
    return any(stem in whole and stem != word for stem in stems)


def candidate_words(whole_words, existing, skipped_words,
                    heldout_hashes=None, frequency_words=None) -> list:
    """Next ingest candidates, deterministic, screens first.

    Whole-set words not on the shelf, not in skipped-no-fit, and not
    heldout prompt words, in frequency order when a frequency list is
    supplied locally, else whole-set order. Shape and inflection
    filters keep the attempt budget on headwords. The frequency list
    is a local ordering input only; it is never written to the shelf.
    """
    whole = list(whole_words)
    whole_set = set(whole)
    have = {e["word"] for e in existing if validate_entry(e)}
    skipped = {str(w) for w in (skipped_words or [])}
    held = set()
    if heldout_hashes:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from zeref_talk_teacher import prompt_is_heldout
        held = {w for w in whole
                if prompt_is_heldout(f"What does {w} mean?",
                                     heldout_hashes)}
    ordered = []
    seen = set()
    source = list(frequency_words or []) + whole
    for word in source:
        word = str(word).strip().lower()
        if word in seen or word not in whole_set:
            continue
        seen.add(word)
        if word in have or word in skipped or word in held:
            continue
        if not 3 <= len(word) <= 12 or "'" in word or "-" in word:
            continue
        if not re.search(r"[aeiouy]", word):
            continue
        if _is_inflection(word, whole_set):
            continue
        ordered.append(word)
    return ordered


def update_manifest_counts(manifest: dict, entries: list,
                           whole_words: list, skipped_words: list,
                           tranche: int, skipped_added: int,
                           heldout_hashes=None) -> dict:
    """Recount manifest totals from the files, preserving prose.

    Counts are derived, never hand typed: entries, license and source
    tallies from shelf_counts, coverage from whole_set_coverage.
    Vocab gap and note prose stay the landing lane's to refresh.
    """
    counts = shelf_counts(entries)
    manifest = dict(manifest)
    manifest["tranche"] = tranche
    manifest["entries"] = counts["entries"]
    manifest["invalid"] = counts["invalid"]
    manifest["by_license"] = counts["by_license"]
    manifest["by_source"] = counts["by_source"]
    manifest["coverage"] = whole_set_coverage(
        entries, whole_words, skipped_no_fit=skipped_words,
        heldout_hashes=heldout_hashes)
    manifest["whole_dictionary_ingested"] = manifest["coverage"]["whole_dictionary_ingested"]
    manifest[f"skipped_no_fit_tranche_{tranche}"] = skipped_added
    return manifest


def dictionary_vocab_gap(entries: list, tokenizer_path: Path) -> dict:
    """Recount against the exact tokenizer file, never assign token ids."""
    raw = tokenizer_path.read_bytes()
    vocab = json.loads(raw)["model"]["vocab"]
    if not isinstance(vocab, dict) or not vocab:
        raise ValueError("pinned tokenizer vocab missing")
    words = {r["word"] for r in entries if validate_entry(r)}
    single = sum("\u0120" + word in vocab for word in words)
    return {"pinned_vocab_size": len(vocab),
            "tokenizer_sha256": hashlib.sha256(raw).hexdigest(),
            "method": "word with the BPE space prefix (U+0120) is a single token in site/weights/tokenizer.json vocab",
            "shelf_words": len(words), "single_token": single,
            "not_single_token": len(words) - single,
            "fragmentation_accepted": True,
            "note": "Derived from the exact shelf and tokenizer; no token reassignment or embedding growth."}


def load_entries(path: Path) -> list:
    if not path.is_file():
        return []
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--entries",
                    default="evidence/zeref-dictionary-shelf/entries.jsonl")
    ap.add_argument("--ingest-words",
                    help="wordlist file, one word per line, bounded ingest")
    ap.add_argument("--ingest-cap", type=int, default=DEFAULT_INGEST_CAP)
    ap.add_argument("--attempt-cap", type=int, default=None,
                    help="max fetches this run, default 3x ingest cap")
    ap.add_argument("--whole-set",
                    default="evidence/zeref-dictionary-shelf/"
                            "whole-set-wordlist.txt")
    ap.add_argument("--skipped",
                    default="evidence/zeref-dictionary-shelf/"
                            "skipped-no-fit.jsonl")
    ap.add_argument("--tokenizer", default="site/weights/tokenizer.json")
    ap.add_argument("--manifest",
                    default="evidence/zeref-dictionary-shelf/manifest.json")
    ap.add_argument("--continuation",
                    default="evidence/zeref-dictionary-shelf/"
                            "audited-continuation.jsonl")
    ap.add_argument("--continuation-journal",
                    default="evidence/zeref-dictionary-shelf/"
                            "audited-continuation-journal.jsonl")
    ap.add_argument("--tranche", type=int, default=None,
                    help="tranche number for skipped rows and manifest")
    ap.add_argument("--candidates-from-whole-set", action="store_true",
                    help="generate candidates from the whole set minus "
                         "shelf, skipped-no-fit and heldout prompts")
    ap.add_argument("--frequency-file",
                    help="local frequency-ordered wordlist for candidate "
                         "ordering only, never written to the shelf")
    ap.add_argument("--admit", action="store_true",
                    help="admit bounded definition lessons to talk data")
    ap.add_argument("--cap", type=int, default=DEFAULT_LESSON_CAP)
    ap.add_argument("--ledger",
                    default="talk-data/zeref/talk-lessons-ledger.jsonl")
    ap.add_argument("--rows",
                    default="talk-data/zeref/talk-lessons-rows.jsonl")
    ap.add_argument("--state",
                    default="talk-data/zeref/talk-hebbian-state.json")
    ap.add_argument("--out", help="receipt JSON out")
    args = ap.parse_args(argv)
    entries_path = Path(args.entries)
    entries = load_entries(entries_path)
    if args.ingest_words or args.candidates_from_whole_set:
        skipped_path = Path(args.skipped)
        skipped_rows = load_entries(skipped_path)
        skipped_words = [str(r.get("word") or "") for r in skipped_rows]
        whole_words = Path(args.whole_set).read_text(
            encoding="utf-8").split() if Path(args.whole_set).is_file() else []
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        heldout_hashes = dictionary_denylist()
        continuation_path = Path(args.continuation)
        continuation_rows = load_entries(continuation_path)
        continuation = consume_audited_continuation(
            continuation_rows, entries, skipped_words,
            heldout_hashes=heldout_hashes, cap=args.ingest_cap)
        candidate_order_source = "ingest_words"
        if args.candidates_from_whole_set:
            frequency = None
            if args.frequency_file:
                frequency = Path(args.frequency_file).read_text(
                    encoding="utf-8").split()
                candidate_order_source = "frequency_file"
            else:
                candidate_order_source = "whole_set_order"
            words = candidate_words(
                whole_words, entries + continuation["added"],
                skipped_words + continuation["no_fit"],
                heldout_hashes=heldout_hashes,
                frequency_words=frequency)
        else:
            words = Path(args.ingest_words).read_text(
                encoding="utf-8").splitlines()
        remaining_cap = max(0, args.ingest_cap - continuation["consumed"])
        pending_words = [r.get("word", "") for r in continuation["remaining"]
                         if isinstance(r, dict)]
        result = ingest_wordlist(
            words, entries + continuation["added"], cap=remaining_cap,
            excluded=skipped_words + continuation["no_fit"] + pending_words,
            attempt_cap=args.attempt_cap, heldout_hashes=heldout_hashes)
        result["added"] = continuation["added"] + result["added"]
        result["no_fit"] = continuation["no_fit"] + result["no_fit"]
        result["deferred"] = continuation["deferred"] + result["deferred"]
        result["counts"] = shelf_counts(entries + result["added"])
        vocab_gap = (dictionary_vocab_gap(entries + result["added"], Path(args.tokenizer))
                     if Path(args.manifest).is_file() and whole_words else None)
        entries_path.parent.mkdir(parents=True, exist_ok=True)
        with entries_path.open("a", encoding="utf-8") as fh:
            for entry in result["added"]:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if continuation_rows:
            # Preserve the exact reviewed rows before shrinking the work queue.
            if continuation["journal"]:
                journal_path = Path(args.continuation_journal)
                journal_path.parent.mkdir(parents=True, exist_ok=True)
                with journal_path.open("a", encoding="utf-8") as fh:
                    for event in continuation["journal"]:
                        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
            continuation_path.parent.mkdir(parents=True, exist_ok=True)
            continuation_path.write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n"
                        for row in continuation["remaining"]),
                encoding="utf-8")
        tranche = args.tranche
        if tranche is None and Path(args.manifest).is_file():
            tranche = int(json.loads(Path(args.manifest).read_text(
                encoding="utf-8")).get("tranche") or 0) + 1
        skipped_added = 0
        if result["no_fit"]:
            skipped_path.parent.mkdir(parents=True, exist_ok=True)
            with skipped_path.open("a", encoding="utf-8") as fh:
                for word in result["no_fit"]:
                    fh.write(json.dumps({
                        "word": word, "reason": "no_valid_definition",
                        "tranche": tranche,
                        "note": "skipped rather than taught wrong; "
                                "remains in whole-set denominator"},
                        ensure_ascii=False) + "\n")
                    skipped_added += 1
        if whole_words and Path(args.manifest).is_file():
            manifest = json.loads(Path(args.manifest).read_text(
                encoding="utf-8"))
            manifest = update_manifest_counts(
                manifest, entries + result["added"], whole_words,
                skipped_words + result["no_fit"], tranche, skipped_added,
                heldout_hashes=heldout_hashes)
            manifest["vocab_gap"] = vocab_gap
            Path(args.manifest).write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8")
        coverage_after = whole_set_coverage(
            entries + result["added"], whole_words,
            skipped_no_fit=skipped_words + result["no_fit"],
            heldout_hashes=heldout_hashes) if whole_words else None
        receipt = {"ingested": len(result["added"]),
                   "skipped": result["skipped"],
                   "no_fit": result["no_fit"],
                   "failed": result["failed"],
                   "deferred": result["deferred"],
                   "attempts": result["attempts"],
                   "attempt_cap": result["attempt_cap"],
                   "tranche": tranche,
                   "candidate_order_source": candidate_order_source,
                   "continuation": {
                       "rows_before": len(continuation_rows),
                       "consumed": continuation["consumed"],
                       "kept": continuation["kept"],
                       "remaining": len(continuation["remaining"]),
                       "pending": continuation["pending"],
                       "journal_events": len(continuation["journal"])},
                   "coverage_after": coverage_after,
                   "counts": result["counts"]}
        print("ZEREF_DICTIONARY_INGEST " + json.dumps(receipt))
        if args.out:
            Path(args.out).write_text(json.dumps(receipt, indent=1) + "\n")
        return 0
    if args.admit:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from zeref_talk_teacher import append_ledger, load_jsonl
        ledger_path, rows_path = Path(args.ledger), Path(args.rows)
        state_path = Path(args.state)
        state = (json.loads(state_path.read_text(encoding="utf-8"))
                 if state_path.is_file() else {})
        result = admit_dictionary_candidates(
            entries, ledger_entries=load_jsonl(ledger_path),
            existing_rows=load_jsonl(rows_path), hebbian_state=state,
            cap=args.cap)
        for item in result["rejected"]:
            if item.get("lesson"):
                # Only a real teacher FAIL tombstones permanently.
                # Format echoes and quality-shape rejections get their
                # own bounded-retry prefixes; tombstoning them as FAIL
                # burned words the teacher never judged.
                status = item.get("status") or ""
                if status == "rejected:review_format":
                    prefix = "dictionary-review-format:"
                    ledger_status = "rejected_review_format"
                elif status == "rejected:review":
                    prefix = "dictionary-rejected-v2:"
                    ledger_status = "rejected"
                else:
                    prefix = "dictionary-quality:"
                    ledger_status = "rejected_quality"
                append_ledger(ledger_path, {
                    **item,
                    "ledger_status": ledger_status,
                    "turn_id": prefix + item["fingerprint"],
                    "teacher_model": TEACHER_MODEL,
                    "door_failures": ["dictionary"], "pin_step": None,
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
                json.dumps(result["hebbian_state"]) + "\n",
                encoding="utf-8")
        print(f"ZEREF_DICTIONARY_ADMISSION admitted={len(result['admitted'])} "
              f"rejected={len(result['rejected'])} "
              f"duplicates={len(result['duplicates'])} cap={args.cap}")
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(result, indent=1, ensure_ascii=False)
                           + "\n", encoding="utf-8")
        return 0
    print("ZEREF_DICTIONARY_SHELF " + json.dumps(shelf_counts(entries)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
