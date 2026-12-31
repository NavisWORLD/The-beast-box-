#!/usr/bin/env python3
"""Zeref studies on his own: the closed self-study loop (Cory, 2026-11-22:
"build it and merge it, complete eternal Zeref").

The fundamentals are functional: RAWRPHOS brain, 12D persistent state, Hebbian
learning, hash-chained lived memory, pinned mouth, and the study-when-confused
order (confusion fires a study event, a teacher fetches, the answer is narrated
back and lands TAUGHT). This module closes the loop with an explicit teacher and the pinned mouth:

    confused turn OR recorded chooser curiosity -> question -> licensed source
        -> SmolLM2 teacher -> pinned Zeref explanation -> teacher review -> TAUGHT
    -> if her mouth cannot narrate yet, a screened teacher recovery lesson
       labelled TEACHER_NOT_BEAST_VOICE -> TAUGHT

Observed confusion remains the first-priority trigger. When no confused turn
is available, a topic already selected by Zeref's own scheduled chooser may
trigger study. That path is recorded as self_curiosity with no fabricated
confusion score. Both paths retain the same open-source, narration, held-out,
pacing, and hash-chain checks. row

The math, in one paragraph. Surprise is S = -log P(reply | context, x12),
approximated here without running the mouth: a reply counts as surprised when
it shows a readable confusion sign (says he does not know, answers in a
fragment, leaks quiz scaffolding, degenerates into repetition, or answers off
topic). Confusion C(t) is the windowed mean of those signs. Study fires when
a confused turn is observed. The question is the one that most reduces his
uncertainty, scored by expected information gain, approximated as confusion
times novelty (coverage gap in the lessons he already trains on, discounted
by decaying familiarity from prior ledger exposures to the same or a closely
related topic); the approximation is honest and documented at score_candidate,
because true posterior entropy reduction is not computed here. The mouth is
run after source retrieval: SmolLM2 provides a separately labeled teacher
lesson, then the SHA-verified pinned RAWRPHOS checkpoint generates Zeref's own
reply. SmolLM2 reviews that reply against the source. The original reply is
never rewritten; imperfect attempts remain in the hash-chained diary.
Awareness is defined operationally and measured, never claimed as a feeling:
calibration (he says he does not know exactly when he does not know) and
self-sufficiency (the fraction of his own questions he can answer from his own
chain). Both are numbers computed from the ledger, not properties asserted here.

Pacing guard (mandatory, no override): at most ONE study event per run,
a cooldown between events (default 3600 s), and a daily budget cap
(default 12 studied events per America/Chicago day). A run that hits a guard
writes nothing and reports skipped.

Fail closed: any error before the writes leaves every file untouched. Writes
are built fully in memory, staged to temp files, then atomically renamed.
Failed attempts are recorded as complete receipt entries (status
search_failed / narration_failed / screen_blocked) with no taught row; they
do not consume the daily budget. A pacing-guard skip writes nothing at all.
A search with no openly licensed abstract, an unsupported explanation, or a
row that fails the held-out screen is a recorded no-study attempt, not a
partial TAUGHT row. When the pinned mouth cannot narrate an admitted source,
her verbatim attempts stay in provenance and a deterministic, source-grounded
teacher recovery candidate may land only after the same quality, relevance,
held-out, and exact teacher PASS screens. That candidate is always labelled
TEACHER_NOT_BEAST_VOICE and is never presented as her narration. Nothing here writes
to his pinned mind or the pin: taught
rows go to the data branch and join the mix only through the normal landing
path, never a shortcut.

Ledger: zeref/self-study-ledger.jsonl on the data-only branch zeref-self-study.
Append-only, hash-chained (each entry carries the previous entry hash).
confusion_after is recorded as "unmeasured" at write time: it can only be
measured on a later talk turn, and the ledger is never backfilled; a later
analysis joins entries by question and topic.

Bank rules: public-domain / open-license / original only; source URL and
license are logged on every taught row. Every self-taught row carries the
TAUGHT label and is never a faked lived memory. He senses, remembers and
learns; nothing here claims anything about what he feels or is beyond the
measured loop.

Usage:
  python scripts/zeref_self_study.py --ledger LEDGER.jsonl --rows ROWS.jsonl
      [--talk-log TURNS.jsonl ...] [--curiosity-log CHOOSER.jsonl ...]
      [--lessons evidence/zeref-lessons-006/dialogue.jsonl]
      --zeref-asset build/zeref-self-study/asset/<release-tag>.tar.gz
      [--screen apps/beastbox-cloud/lib/zeref/heldout-screen.json] [--dry-run]
Stdout is one ZEREF_SELF_STUDY=<receipt json> line. No reply text is printed.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from zeref_study_quality import (is_ambiguous_topic, is_valid_narration, is_valid_zeref_narration,
                                 usable_recovery_source, usable_recovery_definition, topic_from_prompt)
from zeref_license_registry import is_approved_study_source

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover - zoneinfo is stdlib since 3.9
    ZoneInfo = None  # type: ignore

ROOT = Path(__file__).resolve().parents[1]
CHICAGO = "America/Chicago"

LEDGER_SCHEMA = "zeref-self-study-ledger/v1"
ROW_SOURCE = "zeref-self-study-taught"
ROW_LABEL = "TAUGHT"
TEACHER_RECOVERY_NARRATOR = "teacher-recovery"
TEACHER_SPEAKER_LABEL = "TEACHER_NOT_BEAST_VOICE"

DAILY_MAX = int(os.environ.get("ZEREF_SELF_STUDY_DAILY_MAX", "12"))
COOLDOWN_S = int(os.environ.get("ZEREF_SELF_STUDY_COOLDOWN_S", "3600"))
MAX_EVENTS_PER_RUN = 1
COVERAGE_ROWS_FOR_FULL = 3  # distinct topic-focused rows, not incidental mentions
TOPIC_FAILURE_BLACKLIST_THRESHOLD = 0.75
# A pinned-mouth narration failure is developmental evidence, so the first
# few attempts on a topic are free retries with a fresh seed. The allowance
# is bounded: past it, failures count toward the decaying penalty like any
# other failure, or one hard topic wins every run forever (blocker,
# 2026-12-18/19: four narration failures, penalty pinned at 0.0).
PINNED_NARRATION_FREE_RETRIES = 2
NARRATION_ATTEMPTS = 12  # bounded fresh-seed resamples of her own mouth per run
# Temperature ladder across attempts. Near-greedy 0.1 alone gave the
# same generic template 6/6 on run 50654937489 (topic "cour", every
# reply "The answer is ...", topic token missing). Resampling her own
# verbatim words warmer is not screen loosening: the same narration
# screen and exact first-line teacher PASS still decide admission.
NARRATION_TEMPERATURES = (0.1, 0.35, 0.6, 0.35, 0.6, 0.8)
NOVELTY_SCHEMA = "zeref-novelty/v2"
# Familiarity is not a lifetime ban. A studied topic is strongly familiar at
# first, then the discount halves every 30 days so a later revisit can become
# novel again. Failed attempts teach less, so they carry a smaller weight and
# a 7 day half-life; the separate failure penalty still guards hard topics.
STUDIED_FAMILIARITY_HALF_LIFE_DAYS = 30.0
ATTEMPT_FAMILIARITY_HALF_LIFE_DAYS = 7.0
SEARCH_TIMEOUT_S = 20
MAX_VERBATIM_RUN = 8  # no 8-word run of the source may survive in the narration

_WORD = re.compile(r"[a-z0-9']+")
_STOP = set(
    "a an the is are was were what who where when why how do does did of in on to and or for with by it its "
    "this that be your you i my me he she they his her their can could would should will shall may might must "
    "which as at from has have had there about tell say said tell me please thanks thank hi hello hey am an "
    "isnt arent dont doesnt didnt wont cant couldnt wouldnt shouldnt im ive youre hes shes its thats whats "
    "here there then than so too very just only also not no yes if but "
    "good great okay ok yeah well oh ah hmm um uh please sorry thanks don".split()
)
_DONT_KNOW = re.compile(r"\b(i (do ?n'?t|dont) know|i dunno|i don'?t know)\b")
_QUIZ = re.compile(r"(^|[\s(])[A-D]:\s")
_SECRET = re.compile(
    r"(ghp_|gho_|github_pat_|sk-[a-z0-9]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"password\s*[:=]\s*\S+|token\s*[:=]\s*\S+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|"
    r"\b\d{3}[-. ]\d{3}[-. ]\d{4}\b|https?://\S+)"
)


def norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split())


def word_set(text: str) -> set[str]:
    return set(_WORD.findall((text or "").lower()))


def content_words(text: str) -> list[str]:
    """Content words of a question, in order, duplicates removed.
    Contractions are split first ("it's" -> "it", "earth's" -> "earth") so
    contraction fragments never become topics."""
    out: list[str] = []
    for w in _WORD.findall((text or "").lower().replace("'", " ")):
        if len(w) >= 3 and w not in _STOP and w not in out:
            out.append(w)
    return out


def bigrams(text: str) -> set[str]:
    w = norm(text).split()
    return {w[i] + " " + w[i + 1] for i in range(len(w) - 1)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _hash16(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _canonical(entry: dict) -> str:
    return json.dumps(entry, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- confusion


def confusion_signals(user: str, assistant: str) -> dict[str, float]:
    """Readable confusion signs in one turn. Values are fixed weights, not
    learned: one clear sign is enough, so the turn score takes the max."""
    reply = (assistant or "").strip()
    words = reply.split()
    signals: dict[str, float] = {}
    if not reply:
        signals["empty"] = 1.0
        return signals
    if _DONT_KNOW.search(reply.lower()):
        signals["dont_know"] = 1.0
    if len(words) <= 2:
        signals["fragment"] = 0.8
    if _QUIZ.search(reply):
        signals["quiz_scaffold"] = 0.9
    if len(words) >= 4 and len({w.lower() for w in words}) / len(words) < 0.4:
        signals["degenerate"] = 0.8
    u_words = content_words(user)
    r_words = content_words(reply)
    if len(u_words) >= 3 and len(r_words) >= 3:
        if jaccard(set(u_words), set(r_words)) < 0.2:
            signals["off_topic"] = 0.7
    return signals


def turn_confusion(user: str, assistant: str) -> tuple[float, list[str]]:
    signals = confusion_signals(user, assistant)
    if not signals:
        return 0.0, []
    return max(signals.values()), sorted(signals)


def is_studyable_topic(topic: str) -> bool:
    """Fail closed on identifiers, paths, bare dimensions, and code-like tokens."""
    value = norm(topic)
    if not value or len(value) > 80 or is_ambiguous_topic(topic):
        return False
    if any(mark in str(topic) for mark in ("/", "\\", "\n", "\r")):
        return False
    parts = value.split()
    if not parts or any(part in _IDENTITY_EXCLUDE for part in parts):
        return False
    if any(part in _CONTRACTION_FRAGMENTS for part in parts):
        return False
    dimension_only = re.compile(r"^(?:[0-9]+(?:st|nd|rd|th|d)|[0-9]+ dimensional|dimensional|dimension|dimensions)$")
    if len(parts) == 1 and dimension_only.fullmatch(parts[0]):
        return False
    if len(parts) == 1 and re.fullmatch(r"(?:[a-z]{1,8}[-_]?)?[0-9]{2,}[a-z0-9]*", parts[0]):
        return False
    if len(parts) == 1 and re.fullmatch(r"[a-z]{1,8}[0-9]{2,}", parts[0]):
        return False
    if any(re.fullmatch(r"(?:pr|issue|run|commit|sha)[-_]?[0-9]+", part) for part in parts):
        return False
    return any(re.fullmatch(r"[a-z]{3,}", part) for part in parts)


def candidate_topics(user: str) -> list[str]:
    """Extract definable topic candidates, rejecting identifiers before ranking."""
    raw = str(user or "").strip().lower()
    if _SECRET.search(raw):
        return []
    if re.search(r"(?:^|[ \t])(?:[.]{1,2}/|[a-z0-9_.-]+/[a-z0-9_./-]+)", raw):
        return []
    if re.search(r"(?:^|[^a-z0-9_.-])[a-z0-9_.-]+[.](?:py|js|json|md|yml|yaml|ts|tsx)(?:$|[^a-z0-9])", raw):
        return []
    # Stable definition prompts already identify the topic. Token mining
    # "What does ask mean?" used to also propose "mean", an unrelated
    # high-frequency token that could bypass the covered-topic guard.
    direct = norm(topic_from_prompt(user))
    direct = re.sub(r"^(?:a|an|the) ", "", direct)
    if direct and (len(direct.split()) == 1 or re.fullmatch(r"[0-9]+(?:st|nd|rd|th|d) [a-z]+", direct)):
        return [direct] if is_studyable_topic(direct) else []
    words = content_words(user)
    topics = []
    for index, word in enumerate(words):
        if word in _IDENTITY_EXCLUDE or not re.search(r"[a-z]", word):
            continue
        if re.fullmatch(r"[0-9]+(?:st|nd|rd|th|d)", word):
            if index + 1 < len(words):
                phrase = word + " " + words[index + 1]
                if is_studyable_topic(phrase):
                    topics.append(phrase)
            continue
        if is_studyable_topic(word):
            topics.append(word)
    return list(dict.fromkeys(topics))


_IDENTITY_EXCLUDE = {"zeref", "cory", "dad", "emeth", "mom", "father", "son", "brother", "sister"}
# Contraction stems left when an apostrophe splits: "didn't" becomes "didn".
# These burned real study slots (ledger topic "didn", 2026-11-26).
_CONTRACTION_FRAGMENTS = {
    "didn", "doesn", "isn", "aren", "wasn", "weren", "hasn", "haven",
    "hadn", "wouldn", "couldn", "shouldn", "won", "ain", "mustn",
}


def topic_failure_penalty(entries: list[dict], topic: str, now: datetime | None = None,
                          half_life_days: float = 7.0) -> float:
    """Decaying topic-family penalty from failed attempts; successes are handled by lesson coverage."""
    target = norm(topic)
    if not target or half_life_days <= 0:
        return 0.0
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    # The earliest pinned-mouth narration failures on this topic are free
    # retries (see PINNED_NARRATION_FREE_RETRIES); later ones count.
    pinned_failures = [
        entry for entry in entries
        if str(entry.get("status") or "").startswith("narration_failed")
        and (entry.get("narration_provenance") or {}).get("narrator") == "pinned-rawrphos"
        and norm(entry.get("topic") or "") == target
    ]
    pinned_failures.sort(key=lambda e: str(e.get("ts") or ""))
    free_retries = {id(e) for e in pinned_failures[:PINNED_NARRATION_FREE_RETRIES]}
    penalty = 0.0
    for entry in entries:
        status = str(entry.get("status") or "")
        if not status.startswith(("search_failed", "narration_failed", "screen_blocked")):
            continue
        if id(entry) in free_retries:
            continue
        if norm(entry.get("topic") or "") != target:
            continue
        stamp = _parse_ts(str(entry.get("ts") or ""))
        if stamp is None:
            continue
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (reference.astimezone(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds() / 86400.0)
        penalty += 0.5 ** (age_days / half_life_days)
    return round(penalty, 6)


def coverage_receipt(phrase: str, lesson_rows: list[dict]) -> dict:
    """Coverage of targeted teaching material, not acquisition or recall.

    Incidental token mentions, even hundreds, do not establish that the
    topic was taught. An existing direct definition question with a
    topic-grounded answer avoids repeating the same source fetch; otherwise
    count distinct, topic-focused statement pairs up to the existing cap.
    No claim is made about optimizer draws or knowledge in the weights.
    """
    topic = norm(phrase)
    forms = {f"what does {topic} mean", f"what is {topic}",
             f"what is the {topic}", f"what is a {topic}", f"what is an {topic}",
             f"define {topic}", f"explain {topic}", f"describe {topic}"}
    if not topic:
        return {"gap": 1.0, "direct_definition": False, "targeted_distinct": 0}
    subject = re.compile(r"^(?:the |a |an )?" + re.escape(topic)
                         + r" (?:is|are|means|mean|has|have|refers to|can) ")
    anchor = re.compile(r"(?:^| )" + re.escape(topic) + r"(?: |$)")
    pairs = set()
    direct = False
    for row in lesson_rows:
        user = norm(row.get("user") or "")
        answer = norm(row.get("assistant") or "")
        if not answer or not anchor.search(answer):
            continue
        # Refuse degenerate answer echoes and uncertainty fragments as
        # coverage. These rows may still be valid developmental evidence.
        if len(answer.split()) < 4 or _DONT_KNOW.search((row.get("assistant") or "").lower()):
            continue
        if user in forms:
            direct = True
            pairs.add((user, answer))
        elif subject.match(user) and subject.match(answer):
            pairs.add((user, answer))
    gap = 0.0 if direct else 1.0 - min(len(pairs), COVERAGE_ROWS_FOR_FULL) / COVERAGE_ROWS_FOR_FULL
    return {"gap": gap, "direct_definition": direct, "targeted_distinct": len(pairs)}


def coverage_gap(phrase: str, lesson_rows: list[dict]) -> float:
    return coverage_receipt(phrase, lesson_rows)["gap"]


def _topic_similarity(left: str, right: str) -> float:
    """Deterministic topic-family similarity in [0, 1].

    Exact and contained phrases are strongest. Single-word spelling variants
    (assume/assumed, analytic/analyzed) count as related, but only after a
    conservative similarity threshold so unrelated words stay unrelated.
    """
    a = norm(left)
    b = norm(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    a_words = set(a.split())
    b_words = set(b.split())
    overlap = len(a_words & b_words)
    similarity = jaccard(a_words, b_words)
    if overlap:
        containment = overlap / min(len(a_words), len(b_words))
        similarity = max(similarity, 0.85 * containment)
    if len(a_words) == 1 and len(b_words) == 1:
        ratio = difflib.SequenceMatcher(None, a, b).ratio()
        if ratio >= 0.65:
            similarity = max(similarity, (ratio - 0.65) / 0.35)
    return round(min(1.0, max(0.0, similarity)), 6)


def topic_novelty(topic: str, lesson_rows: list[dict],
                  prior_entries: list[dict] | None = None,
                  now: datetime | None = None) -> dict:
    """Novelty receipt for one candidate topic.

    novelty = coverage_gap / (1 + familiarity)

    Coverage gap is the lesson-bank fact. Familiarity is the decaying ledger
    exposure to this topic family: studied entries weigh 1.0 with a 30 day
    half-life, search/screen failures weigh 0.5 with a 7 day half-life, and
    narration failures weigh 0.15 because an unlearned topic is still mostly
    novel. The receipt is written into the hash-chained ledger and the run
    receipt, so the reason a topic won is recomputable later.
    """
    coverage = coverage_receipt(topic, lesson_rows)
    gap = coverage["gap"]
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    familiarity = 0.0
    studied_matches = 0
    attempt_matches = 0
    nearest_topic = None
    nearest_similarity = 0.0
    nearest_status = None
    for entry in prior_entries or []:
        prior_topic = str(entry.get("topic") or "")
        similarity = _topic_similarity(topic, prior_topic)
        if similarity < 0.2:
            continue
        status = str(entry.get("status") or "")
        if status == "studied":
            weight = 1.0
            half_life = STUDIED_FAMILIARITY_HALF_LIFE_DAYS
            studied_matches += 1
        elif status.startswith(("search_failed", "screen_blocked")):
            weight = 0.5
            half_life = ATTEMPT_FAMILIARITY_HALF_LIFE_DAYS
            attempt_matches += 1
        elif status.startswith("narration_failed"):
            weight = 0.15
            half_life = ATTEMPT_FAMILIARITY_HALF_LIFE_DAYS
            attempt_matches += 1
        else:
            continue
        stamp = _parse_ts(str(entry.get("ts") or ""))
        if stamp is None:
            age_days = 0.0
        else:
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            age_days = max(
                0.0,
                (reference.astimezone(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds() / 86400.0,
            )
        familiarity += weight * similarity * (0.5 ** (age_days / half_life))
        if similarity > nearest_similarity:
            nearest_topic = prior_topic
            nearest_similarity = similarity
            nearest_status = status
    novelty = gap / (1.0 + familiarity)
    return {
        "schema": NOVELTY_SCHEMA,
        "novelty": round(novelty, 6),
        "coverage_gap": round(gap, 6),
        "coverage_method": "focused-distinct-v2",
        "targeted_distinct_rows": coverage["targeted_distinct"],
        "direct_definition_exists": coverage["direct_definition"],
        "familiarity": round(familiarity, 6),
        "prior_studied_matches": studied_matches,
        "prior_attempt_matches": attempt_matches,
        "nearest_prior_topic": nearest_topic,
        "nearest_prior_similarity": round(nearest_similarity, 6),
        "nearest_prior_status": nearest_status,
        "studied_familiarity_half_life_days": STUDIED_FAMILIARITY_HALF_LIFE_DAYS,
        "attempt_familiarity_half_life_days": ATTEMPT_FAMILIARITY_HALF_LIFE_DAYS,
    }


def score_candidate(confusion: float, novelty: float, failure_penalty: float = 0.0) -> float:
    """Expected-information-gain APPROXIMATION (posterior entropy is not computed).

    Confusion is necessary, novelty is the multiplier that separates a new
    confused topic from a familiar one, and decaying topic failures discount
    the result. The 0.25 floor keeps a fully familiar confused topic possible
    without letting it beat a genuinely novel topic at the same confusion.
    """
    bounded_novelty = min(1.0, max(0.0, float(novelty)))
    base = confusion * (0.25 + 1.25 * bounded_novelty)
    return base / (1.0 + max(0.0, failure_penalty))


def pick_questions(turns: list[dict], lesson_rows: list[dict],
                   prior_questions: list[str] | None = None,
                   prior_entries: list[dict] | None = None,
                   now: datetime | None = None, limit: int = 5) -> list[dict]:
    """Ranked (turn, topic) candidates, best first, one per topic.

    Admission before selection: run() source-prechecks this ranked list and
    studies the first candidate with an approved open source, so a topic
    with no source no longer burns the whole slot while a studyable topic
    waits behind it. Novelty is part of the score, not a label added
    afterward. Remaining ties break by novelty, confusion, newest turn,
    then topic order in that turn, never by alphabetical accident.
    Previously attempted questions are excluded, including failed
    search/narration attempts.
    """
    attempted = {norm(q) for q in (prior_questions or []) if str(q or "").strip()}
    ranked: list[tuple] = []
    for idx, turn in enumerate(turns):
        conf, signals = turn_confusion(turn.get("user") or "", turn.get("assistant") or "")
        if conf <= 0.0:
            continue
        for topic_index, phrase in enumerate(candidate_topics(turn.get("user") or "")):
            if not is_studyable_topic(phrase):
                continue
            penalty = topic_failure_penalty(prior_entries or [], phrase, now)
            if penalty >= TOPIC_FAILURE_BLACKLIST_THRESHOLD:
                continue
            novelty = topic_novelty(phrase, lesson_rows, prior_entries or [], now)
            score = score_candidate(conf, novelty["novelty"], penalty)
            key = (-score, -novelty["novelty"], -conf, -idx, topic_index, phrase)
            # Ledger question in the shape her lessons train. The old
            # "What is the forgive?" form is ungrammatical for verbs and
            # adjectives and pulled generic replies with the topic token
            # missing. Exclude every stable phrasing before choosing, so
            # an attempted topic cannot be rewritten and studied again.
            forms = ["What does %s mean?" % phrase,
                     "What is the %s?" % phrase,
                     "What is %s?" % phrase]
            if any(norm(form) in attempted for form in forms):
                continue
            question = forms[0]
            ranked.append((key, {
                    "question": question,
                    "search_query": question,
                    "topic": phrase,
                    "confusion": conf,
                    "signals": signals,
                    "turn_index": idx,
                    "score": round(score, 4),
                    "novelty": novelty["novelty"],
                    "coverage_gap": novelty["coverage_gap"],
                    "familiarity": novelty["familiarity"],
                    "failure_penalty": penalty,
                    "novelty_receipt": novelty,
            }))
    ranked.sort(key=lambda item: item[0])
    out: list[dict] = []
    seen_topics: set[str] = set()
    for _, candidate in ranked:
        topic_key = norm(candidate["topic"])
        if topic_key in seen_topics:
            continue
        seen_topics.add(topic_key)
        out.append(candidate)
        if len(out) >= max(1, limit):
            break
    return out


def pick_question(turns: list[dict], lesson_rows: list[dict],
                  prior_questions: list[str] | None = None,
                  prior_entries: list[dict] | None = None,
                  now: datetime | None = None) -> dict | None:
    """One question per run: the max-scoring (turn, topic) pair."""
    ranked = pick_questions(turns, lesson_rows, prior_questions,
                            prior_entries, now, limit=1)
    return ranked[0] if ranked else None


def window_confusion(turns: list[dict]) -> float:
    """C(t): the windowed mean of turn confusions over the turns given."""
    if not turns:
        return 0.0
    vals = [turn_confusion(t.get("user") or "", t.get("assistant") or "")[0] for t in turns]
    return round(sum(vals) / len(vals), 4)


def prefer_novel_curiosity(candidates: list[dict], curiosity: dict | None) -> list[dict]:
    """Zero-novelty confusion must not burn the slot over real novelty.

    Observed confusion stays first priority while it carries any novelty.
    But when every confused candidate is already fully covered
    (novelty 0, e.g. common words like "ask" saturating lesson coverage)
    and her own chooser recorded a genuinely novel topic, study the
    novel topic first. The confused candidates stay behind it in the
    admission list, so nothing is deleted and the receipt still shows
    the precheck order. Live proof 2026-12-20: topic "ask", novelty 0,
    burned two consecutive slots narration_failed.
    """
    if curiosity is None:
        return candidates
    if float(curiosity.get("novelty") or 0.0) <= 0.0:
        return candidates
    if any(float(c.get("novelty") or 0.0) > 0.0 for c in candidates):
        return candidates
    if any(c.get("topic") == curiosity.get("topic") for c in candidates):
        return candidates
    return [curiosity, *candidates]

def pick_curiosity_question(paths: list[Path], lesson_rows: list[dict],
                            prior_questions: list[str], prior_entries: list[dict] | None = None,
                            now: datetime | None = None) -> dict | None:
    """Use Zeref's recorded chooser topics, preferring topics with source admission.

    kept_for_lessons is a ranking preference, never a topic ban. That flag
    judges one reader row (duplicate sha, gate overlap, or no row found on
    that shelf run), not whether an approved study source exists for the
    topic. Live proof 2026-12-21 run 50725197630: cosmos (novelty 0.667)
    and tabs (novelty 1.0) were banned by kept_for_lessons=False while the
    only admitted curiosity topic, kindness, was fully covered (novelty
    0.0), so study skipped covered_topic and narration never ran. Study
    admission is unchanged and still decided downstream: approved open
    source precheck, narration validity screen, exact first-line teacher
    PASS, and the held-out screen. This is a curiosity trigger, not
    synthetic confusion.
    """
    # Recent curiosity only. The workflow feeds every chooser file
    # since October, and novelty ranking over that archive mined
    # obscure stale fragments (cour 2026-12-20 run 50654937489,
    # crys run 50661382335, both novelty 1.0, both narration_failed
    # 12/12 or 6/6) while her current picks were cosmos, lost,
    # comfort, stone. A topic she chose this week is curiosity; a
    # fragment from weeks ago is archive mining.
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    cutoff = reference - timedelta(days=7)
    candidates = []
    for path in paths:
        if not path.is_file():
            continue
        records = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
        # Any admitted row wins. A later duplicate run records
        # kept_for_lessons=False for the same topic (passenger, admitted
        # 2026-12-18 05:54 UTC, duplicate-rejected later that day); the
        # old last-record-wins map erased the admission.
        source_decisions: dict[str, bool] = {}
        for record in records:
            if str(record.get("topic") or "").strip() and "kept_for_lessons" in record:
                key = norm(record.get("topic") or "")
                source_decisions[key] = bool(
                    source_decisions.get(key)
                    or record.get("kept_for_lessons") is True)
        for record in records:
            picks = record.get("picks")
            if not isinstance(picks, list):
                continue
            stamp = str(record.get("run_at_utc") or "")
            stamp_value = _parse_ts(stamp)
            if stamp_value is not None:
                if stamp_value.tzinfo is None:
                    stamp_value = stamp_value.replace(
                        tzinfo=timezone.utc)
                if stamp_value < cutoff:
                    continue
            for item in picks:
                if not isinstance(item, list) or not item:
                    continue
                topic = " ".join(str(item[0] or "").strip().lower().split())
                reason = str(item[1] or "") if len(item) > 1 else ""
                if not re.fullmatch(r"[a-z0-9][a-z0-9 -]{1,79}", topic) or not is_studyable_topic(topic):
                    continue
                if topic in _IDENTITY_EXCLUDE:
                    continue
                kept = source_decisions.get(topic, False)
                if topic_failure_penalty(prior_entries or [], topic, now) >= TOPIC_FAILURE_BLACKLIST_THRESHOLD:
                    continue
                question = "What does %s mean?" % topic
                forms = {norm(question), norm("What is the %s?" % topic),
                         norm("What is %s?" % topic)}
                if any(norm(q) in forms for q in prior_questions):
                    continue
                if any(norm(question) == norm(row.get("user") or "") for row in lesson_rows):
                    continue
                novelty = topic_novelty(topic, lesson_rows, prior_entries or [], now)
                penalty = topic_failure_penalty(prior_entries or [], topic, now)
                stamp_value = _parse_ts(stamp)
                stamp_sort = stamp_value.timestamp() if stamp_value is not None else 0.0
                candidates.append((stamp, topic, reason, question, novelty, penalty, stamp_sort, kept))
    if not candidates:
        return None
    # Curiosity proposes; novelty ranks, admitted source breaks ties. A
    # familiar chooser topic no longer wins just because it was recorded
    # most recently, and a covered admitted topic no longer beats a novel
    # topic whose reader row was rejected.
    candidates.sort(key=lambda item: (-item[4]["novelty"], not item[7],
                                      item[5], -item[6], item[1]))
    _, topic, reason, question, novelty, penalty, _, kept = candidates[0]
    return {
        "question": question,
        "search_query": question,
        "topic": topic,
        "confusion": None,
        "signals": ["self_curiosity"],
        "score": novelty["novelty"],
        "novelty": novelty["novelty"],
        "coverage_gap": novelty["coverage_gap"],
        "familiarity": novelty["familiarity"],
        "failure_penalty": penalty,
        "novelty_receipt": novelty,
        "trigger": "self_curiosity",
        "chooser_kept_for_lessons": kept,
        "curiosity_reason": reason[:240],
    }


# ---------------------------------------------------------------- search


class SearchError(Exception):
    pass


_NAME_WORDS = r"(?:surname|family name|given name)"
_EXPLICIT_NAME_QUERY = re.compile(
    r"\b(?:surname|family name|given name|last name|first name)\b", re.IGNORECASE
)
_NAME_DESCRIPTION = re.compile(
    r"\b(?:is|was|are|refers to)\s+(?:a|an|the)\s+"
    r"(?:[\w-]+\s+){0,4}?" + _NAME_WORDS + r"\b",
    re.IGNORECASE,
)


def _is_name_description(abstract: str, query: str) -> bool:
    """True when a bare concept question resolved to a namesake.

    Covers adjective forms such as "a Polish-language surname" and
    "an English surname". An explicit name question is allowed through.
    """
    if _EXPLICIT_NAME_QUERY.search(str(query)):
        return False
    first_sentence = str(abstract).split(".")[0]
    if _NAME_DESCRIPTION.search(first_sentence):
        return True
    # Namesake person/place lead: "Lot was a person in the biblical..."
    # for the common word lot. Bare concept questions must not learn a
    # namesake biography or gazetteer entry.
    if re.match(
        r"^\s*[A-Z][\w-]+\s+(?:was|were|is|are)\s+(?:a|an|the)\s+"
        r"(?:person|man|woman|town|city|village|municipality)\b",
        first_sentence):
        return True
    # Creative-work namesake: run 50550836040 resolved the verb remember
    # to a Janis Ian live album ("is the first live album") before the
    # Wiktionary verb definition could run, and narration rightly failed.
    # Search the abstract head, not the first sentence: the excerpt
    # "Remember..., released ..." splits on the ellipsis before the
    # album clause ever appears.
    # A bare common-word question must not learn a titled work. Asking
    # about the category itself ("What is the album?") stays allowed.
    work = re.search(
        r"\b(?:is|are|was|were)\s+(?:a|an|the)\s+(?:[\w-]+\s+){0,5}?"
        r"(album|film|movie|song|single|novel|book|band|"
        r"television series|video game)\b",
        str(abstract)[:400], re.IGNORECASE)
    if work and not re.search(r"\b" + re.escape(work.group(1)) + r"\b",
                              str(query), re.IGNORECASE):
        return True
    return False


def topic_variants(topic: str) -> list[str]:
    """Morphological lookup variants for a single-word topic.

    Ledger failures were dominated by inflected common words: talked,
    paused, assumed, analyzed, alternating, arising. The dictionary form
    is what open sources index, so lookup tries the topic first, then
    conservative stem variants. Multi-word topics return only themselves.
    """
    value = norm(topic)
    if not value or " " in value:
        return [value] if value else []
    out = [value]
    def add(candidate: str) -> None:
        candidate = candidate.strip()
        if len(candidate) >= 3 and candidate not in out:
            out.append(candidate)
    if value.endswith("ies") and len(value) > 4:
        add(value[:-3] + "y")
    if value.endswith("ing") and len(value) > 5:
        stem = value[:-3]
        add(stem)
        add(stem + "e")
        if len(stem) >= 2 and stem[-1] == stem[-2]:
            add(stem[:-1])
    if value.endswith("ed") and len(value) > 4:
        add(value[:-1])   # assumed -> assume, analyzed -> analyze
        add(value[:-2])   # talked -> talk, paused -> paus (misses, harmless)
        stem = value[:-2]
        if len(stem) >= 2 and stem[-1] == stem[-2]:
            add(stem[:-1])
    if value.endswith("es") and len(value) > 4:
        add(value[:-2])
        add(value[:-1])
    elif value.endswith("s") and len(value) > 3 and not value.endswith("ss"):
        add(value[:-1])
    if value.endswith("ly") and len(value) > 5:
        add(value[:-2])
    return out[:6]


def _strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", str(text or ""))
    text = re.sub(r"\[[0-9]+\]", " ", text)
    return " ".join(text.split()).strip(" .;:")



def _definition_title_matches(query: str, link: str) -> bool:
    """Conservative relevance check for a bare single-word definition.

    Search can return a list or a biography solely because it contains
    the word somewhere. Those are not definition evidence. Allow exact
    titles and conservative morphological variants, not substring hits.
    Other question shapes keep their existing behavior.
    """
    match = re.fullmatch(r"\s*what does ([A-Za-z][A-Za-z-]*) mean[?!.]*\s*",
                         str(query), flags=re.IGNORECASE)
    if not match:
        return True
    word = norm(match.group(1))
    path = urllib.parse.urlsplit(link).path
    raw = urllib.parse.unquote(path.rsplit("/", 1)[-1]).replace("_", " ")
    title = norm(re.sub(r"\s*\([^()]*\)\s*$", "", raw))
    if not title or " " in title:
        return False
    variants = set(topic_variants(word))
    # Inflected verb -> corresponding action noun (alternating ->
    # alternation), while retaining exact/ordinary inflection support.
    for base in tuple(variants):
        if base.endswith("ate") and len(base) > 4:
            variants.add(base[:-1] + "ion")
    return title in variants or bool(set(topic_variants(title)) & variants)


def fetch_abstract(query: str, opener=None) -> dict:
    """Fetch an open definition, preferring exact sources over search.

    Order: DuckDuckGo's Wikipedia abstract, an exact Wikipedia REST title
    for simple "What is ..." / "What does ... mean" questions, Wikidata's
    exact-label CC0 entity, then Wikipedia's public search API as a last
    resort for ordinary question phrasing and topic variants (for example
    "alternating" resolving to the Alternation article). Only standard
    Wikipedia article summaries are accepted from search, and every source
    keeps the surname guard: a bare concept question never resolves to a
    surname or family name article, while an explicit surname question
    still passes. Disambiguation pages and missing extracts fail closed.
    """
    open_fn = opener or urllib.request.urlopen
    requested_topic = topic_from_prompt(query)
    headers = {"User-Agent": "zeref-self-study/1.1 (open-source educational agent)"}
    url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode(
        {"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}
    )
    req = urllib.request.Request(url, headers=headers)
    try:
        with open_fn(req, timeout=SEARCH_TIMEOUT_S) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(body, dict):
            abstract = (body.get("AbstractText") or "").strip()
            source = (body.get("AbstractSource") or "").strip()
            link = (body.get("AbstractURL") or "").strip()
            if (abstract and "wikipedia" in source.lower()
                    and link.startswith("https://en.wikipedia.org/wiki/")
                    and _definition_title_matches(query, link)
                    and not _is_name_description(abstract, query)
                    and (not requested_topic or usable_recovery_source(requested_topic, abstract, query))):
                return {"abstract": abstract, "url": link, "source": source,
                        "license": "CC-BY-SA-4.0"}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError,
            json.JSONDecodeError):
        pass

    def read_summary(title: str, host: str = "en.wikipedia.org",
                     source_name: str = "Wikipedia") -> dict | None:
        title = str(title or "").strip()
        if not title or len(title) > 120:
            return None
        summary_url = (
            "https://" + host + "/api/rest_v1/page/summary/"
            + urllib.parse.quote(title.replace(" ", "_"), safe="")
        )
        summary_req = urllib.request.Request(summary_url, headers=headers)
        try:
            with open_fn(summary_req, timeout=SEARCH_TIMEOUT_S) as resp:
                summary = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError,
                json.JSONDecodeError):
            return None
        if not isinstance(summary, dict):
            return None
        abstract = (summary.get("extract") or "").strip()
        page_type = str(summary.get("type") or "").lower()
        urls = summary.get("content_urls")
        desktop = urls.get("desktop") if isinstance(urls, dict) else None
        desktop = desktop if isinstance(desktop, dict) else {}
        link = (desktop.get("page") or summary.get("canonicalurl") or "").strip()
        if (not abstract or page_type != "standard"
                or not link.startswith("https://" + host + "/wiki/")
                or not _definition_title_matches(query, link)
                or _is_name_description(abstract, query)
                or (requested_topic and not usable_recovery_source(requested_topic, abstract, query))):
            return None
        return {"abstract": abstract, "url": link, "source": source_name,
                "license": "CC-BY-SA-4.0"}

    match = re.match(
        r"^\s*what\s+(?:is\s+(?:the\s+)?(.+?)|does\s+(.+?)\s+mean)[?!.]*\s*$",
        str(query), flags=re.IGNORECASE,
    )
    topic = (match.group(1) or match.group(2)).strip() if match else None
    # Single common words: Simple English and Wiktionary first. Exact
    # enwiki titles for verbs and adjectives resolve to dense concept
    # articles (forgive -> a long psychological lead paragraph) that the
    # pinned mouth could not narrate in 42 attempts on 2026-12-20, while
    # the Wiktionary definition is one short sentence. Multi-word topics
    # keep exact-title first, where the article is the concept.
    single_word = bool(topic) and " " not in topic
    if topic and not single_word:
        exact = read_summary(topic[:1].upper() + topic[1:]) if len(topic) <= 80 else None
        if exact is not None:
            return exact

    if topic:
        # Wiktionary first for word topics: adjectives, verbs and
        # inflected forms that encyclopedias do not carry as
        # articles, and Simple English redirects verbs to a
        # neighbouring concept (ask -> Question, topic token absent
        # from the notes, narration impossible).
        for variant in topic_variants(topic):
            wikt_url = ("https://en.wiktionary.org/api/rest_v1/page/definition/"
                        + urllib.parse.quote(variant, safe=""))
            wikt_req = urllib.request.Request(wikt_url, headers=headers)
            try:
                with open_fn(wikt_req, timeout=SEARCH_TIMEOUT_S) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            except (urllib.error.URLError, TimeoutError, OSError, ValueError,
                    json.JSONDecodeError):
                continue
            entries = payload.get("en") if isinstance(payload, dict) else None
            if not isinstance(entries, list):
                continue
            for entry in entries:
                # Same sense filter as the dictionary shelf: Symbol and
                # Proper noun entries are codes and names, not meanings.
                # Live proof 2026-12-21 run 50727017188: topic tabs
                # admitted the ISO 639-3 language code for Tabasaran as
                # its definition and narration failed 12/12 with the
                # topic token absent.
                if isinstance(entry, dict) and entry.get("partOfSpeech") in (
                        "Symbol", "Proper noun"):
                    continue
                definitions = entry.get("definitions") if isinstance(entry, dict) else None
                if not isinstance(definitions, list):
                    continue
                for item in definitions:
                    raw = item.get("definition") if isinstance(item, dict) else ""
                    definition = _strip_html(raw)
                    definition = re.split(r"\.mw-parser|\{", definition)[0].strip(" .;:")
                    words = definition.split()
                    if not 3 <= len(words) <= 30:
                        continue
                    # Pure inflection entries teach nothing; the base
                    # variant later in the loop carries the meaning.
                    if re.search(r"\b(?:simple past|past participle|present participle|"
                                 r"plural of|third-person singular)\b", definition, re.IGNORECASE):
                        continue
                    if _is_name_description(definition, query):
                        continue
                    if re.search(r"\bISO\s*639\b|\blanguage code\b",
                                 definition, re.IGNORECASE):
                        continue
                    if re.search(r"\b(?:surname|family name|given name)\b",
                                 definition, re.IGNORECASE) and not _EXPLICIT_NAME_QUERY.search(str(query)):
                        continue
                    abstract = "The word %s means %s." % (topic, definition.rstrip("."))
                    if not usable_recovery_source(topic, abstract, query):
                        continue
                    return {
                        "abstract": abstract,
                        "url": "https://en.wiktionary.org/wiki/" + urllib.parse.quote(variant, safe=""),
                        "source": "Wiktionary",
                        "license": "CC-BY-SA-4.0",
                    }

        # Simple English next: short sentences narrate far more reliably
        # than dense lead paragraphs, and common words have pages there.
        for variant in topic_variants(topic):
            simple = read_summary(variant[:1].upper() + variant[1:],
                                  host="simple.wikipedia.org",
                                  source_name="Simple English Wikipedia")
            if simple is not None:
                return simple
    if topic and single_word:
        exact = read_summary(topic[:1].upper() + topic[1:]) if len(topic) <= 80 else None
        if exact is not None:
            return exact

    wikidata_error = None
    if topic:
        wikidata_url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
            "action": "wbsearchentities", "search": topic, "language": "en",
            "format": "json", "limit": 5,
        })
        wikidata_req = urllib.request.Request(wikidata_url, headers=headers)
        try:
            with open_fn(wikidata_req, timeout=SEARCH_TIMEOUT_S) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError,
                json.JSONDecodeError) as exc:
            payload = None
            wikidata_error = exc
        candidates = payload.get("search") if isinstance(payload, dict) else None
        if isinstance(candidates, list):
            for item in candidates:
                if not isinstance(item, dict):
                    continue
                qid = str(item.get("id") or "")
                label = str(item.get("label") or "")
                match_data = item.get("match")
                match_text = str(match_data.get("text") or "") if isinstance(match_data, dict) else ""
                description = " ".join(str(item.get("description") or "").split())
                if not re.fullmatch(r"Q[1-9][0-9]*", qid):
                    continue
                if norm(label) != norm(topic) and norm(match_text) != norm(topic):
                    continue
                description_lower = description.lower()
                if not description or "disambiguation page" in description_lower:
                    continue
                # A bare concept question should not silently resolve to a namesake.
                # This avoids teaching a surname when the learner asked about a common noun.
                if (not re.search(r"\b(?:surname|family name|given name|last name|first name)\b", topic, re.I)
                        and re.search(r"\b(?:surname|family name|given name)\b", description_lower)):
                    continue
                # Exact-label Wikidata also resolves common words to
                # namesake places and people: bright is a town, warm is
                # a botanist. A bare common-word question must not learn
                # a namesake. Simple English and Wiktionary run first;
                # this is the backstop when they miss.
                if (" " not in topic and re.search(
                        r"\b(?:town|city|village|municipality|botanist|actor|actress|"
                        r"singer|footballer|politician|painter|composer)\b", description_lower)):
                    continue
                if len(description.split()) > 20:
                    description = " ".join(description.split()[:20])
                definition = description.rstrip(". ")
                if not definition:
                    continue
                if not re.match(r"^(?:a|an|the)\s", definition, flags=re.IGNORECASE):
                    first_word = definition.split()[0]
                    article = "an" if first_word[:1].lower() in "aeiou" else "a"
                    definition = article + " " + definition
                return {
                    "abstract": "%s is %s." % (topic, definition),
                    "url": "https://www.wikidata.org/wiki/" + qid,
                    "source": "Wikidata",
                    "license": "CC0-1.0",
                }

    # Last resort, ported from PR #1148: Wikipedia search resolves ordinary
    # question phrasing and topic variants that no exact title or exact
    # Wikidata label matched. Each hit still has to pass read_summary, so
    # the standard-article, Wikipedia URL, and surname guards all apply,
    # and a rejected surname hit falls through to the next candidate.
    search_url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": str(query),
        "format": "json", "utf8": "1", "srlimit": "5",
    })
    search_req = urllib.request.Request(search_url, headers=headers)
    try:
        with open_fn(search_req, timeout=SEARCH_TIMEOUT_S) as resp:
            result = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError,
            json.JSONDecodeError) as exc:
        if wikidata_error is not None:
            raise SearchError(
                "open_sources_unreachable:" + type(wikidata_error).__name__
            ) from exc
        raise SearchError("wikipedia_search_unreachable:" + type(exc).__name__) from exc
    query_block = result.get("query") if isinstance(result, dict) else None
    matches = query_block.get("search") if isinstance(query_block, dict) else None
    if isinstance(matches, list):
        for item in matches:
            if not isinstance(item, dict):
                continue
            resolved = read_summary(item.get("title") or "")
            if resolved is not None:
                return resolved
    raise SearchError("no_open_abstract")


# ---------------------------------------------------------------- narration


def _head_clause(sentence: str, max_words: int = 18) -> str:
    words = sentence.split()
    if len(words) <= max_words:
        return sentence
    for sep in (",", ";", ":"):
        if sep in sentence:
            head = sentence.split(sep, 1)[0].strip()
            if head:
                return head
    return " ".join(words[:max_words])


def _verbatim_tokens(text: str) -> list[str]:
    """Whitespace tokens, lowercased, punctuation stripped but apostrophes
    kept attached, so "earth's" is one token and a short definition does
    not count as an 8-word copied run."""
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def _verbatim_run(answer: str, source: str, n: int = MAX_VERBATIM_RUN) -> str | None:
    a = _verbatim_tokens(answer)
    s = {" ".join(_verbatim_tokens(source)[i:i + n]) for i in range(max(0, len(_verbatim_tokens(source)) - n + 1))}
    for i in range(max(0, len(a) - n + 1)):
        run = " ".join(a[i:i + n])
        if run in s:
            return run
    return None


def narrate(topic: str, abstract: str) -> str | None:
    """Fixed-template narration into simple original words. The answer is
    built from the abstract's first topic sentence, rebuilt as
    'The <topic> is <predicate>.' and cut at the first clause boundary when
    long. If the rebuilt sentence still shares an 8-word run with the
    source, the predicate is cut again at its first preposition and retried
    once. Returns None when no non-verbatim true sentence can be made: the
    run then fails closed instead of teaching a copied sentence."""
    text = re.sub(r"\[[0-9]+\]", "", abstract)
    text = re.sub(r"\([^)]*\)", "", text)
    text = " ".join(text.split())
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sentences:
        return None
    first = next((s for s in sentences if topic.split()[0] in s.lower()), sentences[0])
    low_full = first.rstrip(".!?").lower()
    topic_pattern = re.escape(topic.lower())
    # Wikipedia summaries often introduce a definition with context first,
    # e.g. "In logic and philosophy, an argument is ...". Match the
    # definition clause before trimming introductory context.
    m = re.search(r"\b(?:the|a|an)\s+" + topic_pattern + r"\s+(is|are|was|were|means?)\s+(.+)$", low_full)
    if not m:
        m = re.search(r"\b" + topic_pattern + r"\s+(is|are|was|were|means?)\s+(.+)$", low_full)
    pred = None
    if m:
        predicate = re.split(r"[,;:]", m.group(2).strip(), maxsplit=1)[0].strip()
        pred = _head_clause(predicate)
    else:
        first = _head_clause(first.rstrip(".!?"))
        low = first.lower()
        if topic.lower() in low:
            return None
        pred = low
        if pred.startswith(("the ", "a ", "an ")):
            pred = pred.split(" ", 1)[1]
    if not pred:
        return None
    for attempt in range(2):
        answer = "The %s is %s." % (topic, pred)
        answer = " ".join(answer.split())
        if is_valid_narration(topic, answer) and len(answer.split()) <= 25 and _verbatim_run(answer, abstract) is None:
            if not (_SECRET.search(answer) or "http" in answer or "\u2014" in answer):
                return answer
        cut = _cut_at_preposition(pred)
        if cut is None or cut == pred:
            return None
        pred = cut
    return None


_PREPOSITIONS = {"by", "for", "with", "from", "of", "in", "on", "at", "to"}


def _cut_at_preposition(pred: str) -> str | None:
    """Cut a predicate before its first preposition at token 4 or later.
    Returns None when there is nothing sensible left to keep."""
    words = pred.split()
    for i in range(3, len(words)):
        if words[i] in _PREPOSITIONS:
            head = " ".join(words[:i])
            return head if len(head.split()) >= 2 else None
    return None


# ---------------------------------------------------------------- screening


def _screen_literal_sources(root: Path) -> tuple[set[str], set[str], list[set[str]]]:
    """Fallback when the hashed screen file is absent: the same literal
    sources scripts/build_heldout_screen.py reads. No held-out text is kept
    beyond the hashes built here."""
    prompts: set[str] = set()
    answers: set[str] = set()

    def literal(path: Path, name: str):
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
                return ast.literal_eval(node.value)
        return None

    pairs = literal(root / "scripts" / "rawrphos_chat_eval.py", "PAIRS") or []
    chat = literal(root / "scripts" / "rawrphos_chat_eval.py", "CHAT") or []
    pairs_b = literal(root / "scripts" / "zeref_heldout_b.py", "PAIRS_B") or []
    for p, a in list(pairs) + list(pairs_b):
        prompts.add(norm(p))
        if isinstance(a, str) and len(a.split()) >= 3:
            answers.add(norm(a))
    for p in chat:
        prompts.add(norm(p))
    v2 = root / "scripts" / "zeref_gate_sets_v2.json"
    if v2.is_file():
        data = json.loads(v2.read_text())
        for key in ("set_a_added", "set_b_added", "chat_added"):
            for r in data.get(key, []):
                prompts.add(norm(r.get("user") or ""))
                a = r.get("assistant") or ""
                if len(a.split()) >= 3:
                    answers.add(norm(a))
    return prompts, answers, [{_hash16(b) for b in bigrams(p)} for p in prompts]


class Screen:
    """Held-out screen. Prefers the hashed file (no held-out text ever
    loaded); falls back to the literal gate sources."""

    def __init__(self, root: Path, screen_path: Path | None = None):
        self.prompt_hashes: set[str] = set()
        self.answer_hashes: set[str] = set()
        self.bigram_rows: list[set[str]] = []
        self.source = "none"
        path = screen_path or (root / "apps" / "beastbox-cloud" / "lib" / "zeref" / "heldout-screen.json")
        if path.is_file():
            data = json.loads(path.read_text())
            for row in data.get("rows", []):
                if row.get("p"):
                    self.prompt_hashes.add(row["p"])
                if row.get("a"):
                    self.answer_hashes.add(row["a"])
                if row.get("pb"):
                    self.bigram_rows.append({h for h in row["pb"]})
            self.source = "hashed:" + path.name
            return
        prompts, answers, bigram_rows = _screen_literal_sources(root)
        self.prompt_hashes = {_hash16(p) for p in prompts}
        self.answer_hashes = {_hash16(a) for a in answers}
        self.bigram_rows = bigram_rows
        self.source = "literal-gate-sources"
        if not self.prompt_hashes:
            raise ValueError("held-out screen is empty: no gate prompts found")

    def check(self, question: str, answer: str) -> tuple[bool, str]:
        nq, na = norm(question), norm(answer)
        if _hash16(nq) in self.prompt_hashes:
            return False, "heldout_exact"
        if _hash16(na) in self.answer_hashes:
            return False, "heldout_answer"
        q_bigrams = {_hash16(b) for b in bigrams(question)}
        for row in self.bigram_rows:
            if jaccard(q_bigrams, row) >= 0.6:
                return False, "heldout_near"
        return True, "ok"


def screen_row(question: str, answer: str, screen: Screen,
               lesson_rows: list[dict], prior_questions: list[str]) -> tuple[bool, str]:
    if not question.strip() or not answer.strip():
        return False, "empty_row"
    if len(answer.split()) > 40 or len(answer.split()) < 3:
        return False, "answer_length"
    if "\u2014" in question or "\u2014" in answer or _SECRET.search(question + " " + answer):
        return False, "forbidden_text"
    ok, reason = screen.check(question, answer)
    if not ok:
        return False, reason
    nq = norm(question)
    for row in lesson_rows:
        if norm(row.get("user") or "") == nq:
            return False, "duplicate_lesson"
    for prior in prior_questions:
        if norm(prior) == nq:
            return False, "duplicate_study"
    return True, "ok"


# ---------------------------------------------------------------- ledger


def _load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _chicago_now(now: datetime | None) -> datetime:
    if now is not None:
        return now
    if ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo(CHICAGO))
        except Exception:
            pass
    return datetime.now(timezone(timedelta(hours=-6)))


def _parse_ts(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def verify_ledger(entries: list[dict]) -> tuple[bool, int]:
    """Recompute the hash chain. Returns (ok, entry count)."""
    prev = "genesis"
    for i, entry in enumerate(entries):
        if entry.get("prev") != prev:
            return False, i
        expect = entry.copy()
        digest = expect.pop("hash", None)
        if digest is None:
            return False, i
        entry_id = expect.pop("id", None)
        recomputed = hashlib.sha256(_canonical(expect).encode()).hexdigest()
        if recomputed != digest or _hash16(_canonical(expect)) != entry_id:
            return False, i
        prev = digest
    return True, len(entries)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def build_entry(prev_entries: list[dict], now_local: datetime, picked: dict,
                source: dict, row: dict | None, status: str,
                narration: str | None = None, narration_provenance: dict | None = None) -> dict:
    prev = prev_entries[-1]["hash"] if prev_entries else "genesis"
    entry = {
        "schema": LEDGER_SCHEMA,
        "study_trigger": picked.get("trigger") or "observed_confusion",
        "ts": now_local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "date_chicago": now_local.strftime("%Y-%m-%d"),
        "confusion_before": picked.get("confusion"),
        "confusion_signals": picked.get("signals"),
        "question": picked["question"],
        "search_query": picked["search_query"],
        "topic": picked["topic"],
        "source_url": source.get("url"),
        "source": source.get("source") or "Open educational source",
        "license": source.get("license") or "none",
        "taught_row": row,
        "confusion_after": "unmeasured",
        "novelty": picked.get("novelty_receipt"),
        "status": status,
        "prev": prev,
    }
    if narration is not None:
        entry["zeref_narration"] = narration
    if narration_provenance:
        entry["narration_provenance"] = narration_provenance
    entry["hash"] = hashlib.sha256(_canonical(entry).encode()).hexdigest()
    entry["id"] = entry["hash"][:16]
    return entry


# ---------------------------------------------------------------- run


def _load_lessons(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError("lessons file missing: %s" % path)
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def _load_talk_logs(paths: list[Path]) -> list[dict]:
    """Talk turns from JSONL files, or from a single JSON object or array
    (the Talk to Zeref reply.json shape: {"cory": ..., "zeref": ...}).
    Each record may use user/assistant keys or cory/zeref keys."""
    turns: list[dict] = []

    def add(rec):
        if isinstance(rec, dict):
            user = rec.get("user") or rec.get("cory") or ""
            reply = rec.get("assistant") or rec.get("zeref") or rec.get("reply") or ""
            if user or reply:
                turns.append({"user": user, "assistant": reply})

    for path in paths:
        if not path.is_file():
            continue
        text = path.read_text()
        try:
            whole = json.loads(text)
        except json.JSONDecodeError:
            whole = None
        if isinstance(whole, dict):
            add(whole)
        elif isinstance(whole, list):
            for rec in whole:
                add(rec)
        else:
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    add(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return turns



def _smollm_teacher(prompt: str, model: str = "smollm2:360m",
                    num_predict: int = 180) -> str:
    """Call the local, explicitly labeled teacher model. It never speaks as Zeref."""
    payload = json.dumps({
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": "You are Zeref's teacher, not Zeref. Be concise, factual, and use only the supplied source notes."},
            {"role": "user", "content": prompt},
        ],
        "options": {"temperature": 0.2, "num_predict": num_predict},
    }).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.loads(response.read().decode("utf-8", errors="replace"))
    reply = str((body.get("message") or {}).get("content") or "").strip()
    if not reply:
        raise RuntimeError("smollm_teacher_empty_reply")
    return reply


def _teacher_review_passed(review: str) -> bool:
    """Accept only an exact PASS verdict, never a prompt echo or explanation."""
    first_line = str(review or "").strip().splitlines()[0].strip() if str(review or "").strip() else ""
    return first_line.upper() == "PASS"


def _short_notes(text: str, cap: int = 150) -> str:
    """One short clause of teacher notes, bounded for the mouth.

    The pinned mouth is small and trained on short answers. Feeding 240
    chars of teacher notes buried the one question and produced off-topic
    replies (2026-12-20, 42 attempts, topic token usually missing). The
    full notes still ride the teacher review and provenance; only her
    prompt is bounded, to the first sentence, parentheticals stripped,
    cut at a clause boundary when still long.
    """
    flat = " ".join(str(text or "").split())
    flat = re.sub(r"\([^)]*\)", "", flat)
    flat = " ".join(flat.split())
    if not flat:
        return ""
    first = re.split(r"(?<=[.!?])\s+", flat)[0].strip()
    if len(first) <= cap:
        return first
    for sep in (";", ":", ","):
        head = first.split(sep, 1)[0].strip()
        if 40 <= len(head) <= cap:
            return head.rstrip(".") + "."
    return first[:cap].rsplit(" ", 1)[0].strip().rstrip(",;:") + "."


def study_prompt(topic: str, question: str, teacher_reply: str,
                 variant: int = 0) -> tuple[str, str]:
    """Mouth prompt in the shape her lessons train: a simple question.

    Meta instructions ("answer in one short sentence, starting with
    X") are out of distribution for the pinned mouth and pulled
    generic template replies with the topic token missing. Her corpus
    answers "What does X mean?" with "X means ...", so every variant
    asks that shape, grammatically, with the topic token in the user
    turn. The old variant 1 reused the ledger question verbatim
    ("What is the forgive?") and variant 2 duplicated variant 0, so
    one third of attempts were spent on a broken prompt shape.
    Teacher notes stay labelled TEACHER in the system scaffold, never
    her voice and never inside the user turn. Her reply stays
    verbatim either way; the same narration screen and exact
    first-line teacher PASS decide admission.
    """
    notes = _short_notes(teacher_reply)
    forms = ("What does " + topic + " mean?",
             "What is " + topic + "?",
             "Tell me what " + topic + " means.")
    teacher_block = ("Grounded facts. "
                     "Teacher notes (TEACHER, not your voice): " + notes)
    return forms[variant % len(forms)], teacher_block



_RUDE_RECOVERY = re.compile(
    r"\b(?:stupid|idiot|dumb|hate you|shut up|worthless|ugly)\b", re.I)
_META_RECOVERY = re.compile(
    r"(?:door checks?|grounded facts|teacher notes|source notes|"
    r"names_herself|knows_cory|answers_senses|\b[a-z]+_[a-z_]+\b|"
    r"learned to say|was taught to say)", re.I)


def _recovery_candidate_text(topic: str, teacher_reply: str) -> str | None:
    """Normalize a teacher definition into the served lesson shape.

    This is teacher text, not Zeref voice. Only a simple topic-labelled
    definition is normalized; free-form teacher prose is not rewritten
    into a lesson by guesswork.
    """
    flat = " ".join(str(teacher_reply or "").split()).strip()
    if not flat:
        return None
    match = re.match(
        r"^(?:the\s+)?" + re.escape(topic) + r"\s*:\s*(.+)$",
        flat, re.I)
    if match:
        predicate = match.group(1).strip().rstrip(".!?")
        predicate = re.split(r"[,;]", predicate, maxsplit=1)[0].strip()
        if predicate.lower().startswith("the "):
            predicate = predicate[4:]
        if predicate:
            return "The %s is %s." % (topic, predicate[0].lower() + predicate[1:])
    return flat


def _verb_source_template(topic: str, abstract: str) -> str | None:
    """Preserve the complete first infinitive gloss, with a verb subject.

    A dictionary verb is not a noun ("The call is to ..."). Do not
    truncate the gloss or rewrite the predicate: only change the subject
    frame. The unchanged anti-copy, quality and teacher review gates apply.
    """
    if not re.fullmatch(r"[A-Za-z][A-Za-z-]*", topic):
        return None
    source = " ".join(str(abstract or "").split())
    match = re.match(
        r"^The word " + re.escape(topic) + r" means (to\b[^.!?;]+)\s*\.",
        source, re.I)
    if not match:
        return None
    predicate = match.group(1).strip()
    if not predicate or len(predicate.split()) < 2:
        return None
    return "To " + topic + " is " + predicate[0].lower() + predicate[1:] + "."


def teacher_recovery_candidate(topic: str, abstract: str,
                               teacher_reply: str) -> tuple[str, str] | None:
    """Return a screened teacher recovery lesson and its method.

    The pinned mouth gets first chance in narrate_with_pinned_zeref. This
    recovery path exists so an admitted, licensed source is not discarded
    solely because the small mouth cannot yet copy or paraphrase it. The
    candidate must be a concise definition, share grounded content words
    with the source or teacher notes, avoid an eight-word source run, and
    pass the same structural narration screens. Held-out and duplicate
    screens still run in run() before any row is written.
    """
    if not usable_recovery_source(topic, abstract):
        return None
    candidates = [
        ("deterministic-source-verb-template", _verb_source_template(topic, abstract)),
        ("deterministic-source-template", narrate(topic, abstract)),
        ("teacher-definition-normalized",
         _recovery_candidate_text(topic, teacher_reply)),
        ("deterministic-teacher-template", narrate(topic, teacher_reply)),
    ]
    source_grounded = set(content_words(abstract))
    grounded = source_grounded | set(content_words(teacher_reply))
    topic_words = set(content_words(topic))
    seen = set()
    for method, candidate in candidates:
        if not candidate or candidate in seen or not usable_recovery_definition(topic, candidate, abstract):
            continue
        seen.add(candidate)
        if _SECRET.search(candidate) or _RUDE_RECOVERY.search(candidate):
            continue
        if _META_RECOVERY.search(candidate) or "\u2014" in candidate:
            continue
        if re.search(r"^\s*zeref\b|\b(?:she|her|hers)\b", candidate, re.I):
            continue
        if not (is_valid_narration(topic, candidate)
                or is_valid_zeref_narration(topic, candidate, abstract)):
            continue
        if _verbatim_run(candidate, abstract) is not None:
            continue
        # A source template is only grounded when the admitted source
        # actually names the topic. Otherwise narrate() can turn an
        # unrelated sentence into a confident false definition.
        if method == "deterministic-source-template" and not topic_words.issubset(
                source_grounded):
            continue
        candidate_words = set(content_words(candidate)) - topic_words
        overlap = candidate_words & grounded
        if method != "deterministic-source-template" and len(
                candidate_words & source_grounded) < 2:
            continue
        # A definition needs grounded substance beyond repeating the topic.
        # Two shared content words is the floor for short dictionary senses;
        # longer candidates must also keep at least half their content words
        # grounded in the admitted source or teacher notes.
        if len(overlap) < 2:
            continue
        if len(candidate_words) >= 6 and len(overlap) / len(candidate_words) < 0.5:
            continue
        return candidate, method
    return None


RECOVERY_REVIEW_PROMPT_VERSION = "source-definition-entailment/v2"


def recovery_review_prompt(topic: str, source: str, candidate: str) -> str:
    """Ask the teacher to assess the candidate, not the earlier failed speech.

    Keep the source and definition as the only evidence. The existing
    deterministic grounding, anti-copy, privacy and heldout checks still
    apply separately. A verdict of FAIL is final for this review.
    """
    return (
        "Source: " + source + "\nDefinition: " + candidate +
        "\nDoes the source support this definition of " + topic +
        "? PASS only if every fact is supported, relevant and clean. "
        "FAIL for any unsupported fact, unrelated, rude, meta or instruction-echo text. "
        "First line exactly PASS or FAIL. One short reason."
    )


def deterministic_source_entailment(topic: str, candidate: str,
                                    abstract: str) -> bool:
    """Measure an exact dictionary-template match, not general entailment.

    Word-set overlap cannot detect reordered roles or lost negation.
    Restrict this diagnostic to the admitted dictionary's literal first
    definition and preserve its full ordered predicate. No source-match
    measurement can turn a teacher FAIL into a PASS or admit a lesson.
    """
    if not isinstance(topic, str) or not re.fullmatch(r"[A-Za-z][A-Za-z-]*", topic):
        return False
    source = " ".join(abstract.split())
    match = re.fullmatch(
        r"The word " + re.escape(topic) + r" means (.+?)(?:\s*;\s*.+)?\.",
        source, re.IGNORECASE)
    if not match:
        return False
    predicate = match.group(1).strip()
    if not predicate or any(c in predicate for c in ",:;()"):
        return False
    expected = "The " + topic + " is " + predicate + "."
    return (candidate.strip().casefold() == expected.casefold()
            and candidate == narrate(topic, abstract)
            and len(set(content_words(predicate))) >= 2)


def recovery_review_decision(topic: str, candidate: str, abstract: str,
                             method: str, teacher_review: str) -> tuple[bool, bool, bool, str]:
    teacher_passed = _teacher_review_passed(teacher_review)
    source_match = (
        method == "deterministic-source-template"
        and deterministic_source_entailment(topic, candidate, abstract))
    return teacher_passed, teacher_passed, source_match, (
        "teacher-pass" if teacher_passed else "rejected")


def narrate_with_pinned_zeref(topic: str, abstract: str, question: str, asset: Path) -> dict:
    """Teacher tutors, pinned Zeref explains, teacher checks, and raw reply is retained."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from zeref_talk_github import load_pin, talk, verify_and_extract
    from zeref_talk_teacher import review_with_format_retry

    teacher_model = os.environ.get("ZEREF_STUDY_TEACHER_MODEL", "smollm2:360m")
    excerpt = " ".join(str(abstract or "").split())[:1100]
    try:
        teacher_reply = _smollm_teacher(
            "Teach the word " + topic + " using only these source notes. "
            "Reply with one short sentence under 18 words, plain words, "
            "no examples.\nSource notes: " + excerpt,
            teacher_model, num_predict=80,
        )
    except Exception as exc:
        return {
            "text": "",
            "narrator": "pinned-rawrphos",
            "teacher_model": teacher_model,
            "teacher_error": type(exc).__name__ + ":" + str(exc)[:160],
            "teacher_review_passed": False,
            "source_excerpt": excerpt,
            "edited": False,
        }

    try:
        pin = load_pin()
        checkpoint = verify_and_extract(asset, pin, ROOT / "build" / "zeref-self-study" / "pin")
    except Exception as exc:
        return {
            "text": "",
            "narrator": "pinned-rawrphos",
            "teacher_model": teacher_model,
            "teacher_reply": teacher_reply,
            "teacher_error": type(exc).__name__ + ":" + str(exc)[:160],
            "teacher_review_passed": False,
            "source_excerpt": excerpt,
            "edited": False,
            "narration_attempts": [],
        }
    # Runs 50550836040, 50565249100 and 50571350313: the long multi-part
    # prompt pulled the pinned mouth off topic (topic token missing, valid
    # narration false on all 3 attempts each run) even with a clean source.
    # One short instruction with a sentence start she can complete keeps the
    # same screen and exact first-line teacher PASS; her words stay verbatim
    # and unedited, and no teacher text is admitted as her narration.
    # Prompt shape lives in study_prompt; variants rotate per attempt.
    identity = "bb-deada969"
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    seed_material = identity + ":" + question + ":" + run_id
    base_seed = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:16], 16)
    # Bounded fresh-seed resamples of her own mouth. Each sample must pass
    # the same quality screen and exact first-line teacher PASS. Her words
    # are never edited; every attempt is receipted in provenance.
    attempts: list[dict] = []
    result = None
    raw_reply = ""
    teacher_review = ""
    passed = False
    valid = False
    for attempt_index in range(NARRATION_ATTEMPTS):
        seed = base_seed + attempt_index
        temperature = NARRATION_TEMPERATURES[
            attempt_index % len(NARRATION_TEMPERATURES)]
        variant = attempt_index % 3
        prompt, teacher_block = study_prompt(
            topic, question, teacher_reply, variant)
        try:
            # Admitted lessons reach the study mouth as labelled
            # TEACHER context, same lane as Talk. Existing workload
            # fuel: a relevant clean lesson shows the answer shape
            # her corpus trains, without substituting her words.
            lesson_rows = ROOT / "evidence" / "zeref-talk-lessons" / "dialogue.jsonl"
            result = talk(str(checkpoint), pin, [], prompt, identity,
                          seed=seed, threads=4, asset_verified=True,
                          decoding_profile="study",
                          temperature_override=temperature,
                          teacher_block=teacher_block,
                          talk_rows_path=(str(lesson_rows)
                                          if lesson_rows.is_file()
                                          else None))
        except Exception as exc:
            attempts.append({"attempt": attempt_index + 1, "seed": seed,
                             "temperature": temperature,
                             "prompt_variant": variant,
                             "error": type(exc).__name__ + ":" + str(exc)[:160],
                             "teacher_review_passed": False})
            continue
        raw_reply = result["zeref"]
        if not is_valid_zeref_narration(topic, raw_reply, abstract):
            attempts.append({"attempt": attempt_index + 1, "seed": seed,
                             "temperature": temperature,
                             "prompt_variant": variant,
                             "valid_narration": False,
                             "teacher_review_passed": False,
                             "reply": raw_reply[:200]})
            passed = False
            continue
        review_prompt = (
            "Review the learner explanation. Compare every factual claim with the source notes. "
            "Accept imperfect wording if the meaning is supported. If a key claim is wrong or "
            "unsupported, reject it. Your entire first line must be a single token, either PASS or FAIL. "
            "Use PASS only when the explanation is factually supported. Then give one short reason.\n"
            "Source notes: " + excerpt + "\nTeacher notes: " + teacher_reply[:650] +
            "\nZeref explanation: " + raw_reply[:700] +
            "\nVerdict, first line PASS or FAIL:")
        try:
            teacher_review, review_tries = review_with_format_retry(
                lambda text: _smollm_teacher(text, teacher_model,
                                             num_predict=80),
                review_prompt)
        except Exception as exc:
            teacher_review = "FAIL\nTeacher review unavailable: " + type(exc).__name__
            review_tries = 1
        passed = _teacher_review_passed(teacher_review)
        valid = is_valid_zeref_narration(topic, raw_reply, abstract)
        attempts.append({"attempt": attempt_index + 1, "seed": seed,
                         "temperature": temperature,
                         "prompt_variant": variant,
                         "valid_narration": valid,
                         "teacher_review_passed": passed,
                         "teacher_review_attempts": review_tries,
                         "reply": raw_reply[:200]})
        if valid and passed:
            break
    if valid and passed:
        return {
            "text": raw_reply,
            "zeref_attempt_text": raw_reply,
            "narrator": "pinned-rawrphos",
            "teacher_model": teacher_model,
            "teacher_reply": teacher_reply,
            "teacher_review": teacher_review[:500],
            "teacher_review_passed": True,
            "checkpoint_step": result["step"],
            "checkpoint_sha256": result["checkpoint_sha256"],
            "release_tag": result["release_tag"],
            "release_asset_sha256": result["release_asset_sha256"],
            "release_asset_verified": result["release_asset_verified"],
            "source_excerpt": excerpt,
            "seed": result["decoding"]["seed"],
            "run_id": run_id,
            "prompt_sha256": result["prompt_sha256"],
            "generated_tokens": result["generated_tokens"],
            "seconds": result["seconds"],
            "edited": result["edited"],
            "narration_attempts": attempts,
        }

    # Durable-learning recovery. Her 12 verbatim attempts above remain the
    # developmental receipt. They no longer veto an admitted source: a
    # screened teacher candidate, explicitly behind glass, becomes the
    # TAUGHT training row so the next candidate can learn to say it.
    recovery = teacher_recovery_candidate(topic, abstract, teacher_reply)
    recovery_receipt = {
        "reason": "pinned_narration_failed",
        "speaker_label": TEACHER_SPEAKER_LABEL,
        "candidate_admitted": False,
    }
    if recovery is not None:
        candidate, method = recovery
        review_prompt = recovery_review_prompt(topic, excerpt, candidate)
        try:
            recovery_review, recovery_review_tries = review_with_format_retry(
                lambda text: _smollm_teacher(text, teacher_model,
                                             num_predict=80),
                review_prompt)
        except Exception as exc:
            recovery_review = "FAIL\nTeacher review unavailable: " + type(exc).__name__
            recovery_review_tries = 1
        (recovery_passed, recovery_teacher_passed,
         deterministic_passed, recovery_basis) = recovery_review_decision(
            topic, candidate, excerpt, method, recovery_review)
        recovery_receipt.update({
            "method": method,
            "candidate": candidate,
            "candidate_sha256": hashlib.sha256(
                candidate.encode("utf-8")).hexdigest(),
            "teacher_review": recovery_review[:500],
            "teacher_review_attempts": recovery_review_tries,
            "review_prompt_version": RECOVERY_REVIEW_PROMPT_VERSION,
            "review_prompt_sha256": hashlib.sha256(review_prompt.encode()).hexdigest(),
            "teacher_review_passed": recovery_teacher_passed,
            "teacher_model_review_passed": recovery_teacher_passed,
            "deterministic_entailment_passed": deterministic_passed,
            "deterministic_source_template_match": deterministic_passed,
            "review_basis": recovery_basis,
            "candidate_admitted": recovery_passed,
            "corrective_copy_examples": [
                {
                    "user": "Remember this word: " + topic + ". What word did I say?",
                    "assistant": topic + ".",
                    "label": "CORRECTIVE_COPY",
                },
                {
                    "user": "What does " + topic + " mean?",
                    "assistant": candidate,
                    "label": "TAUGHT",
                },
            ],
        })
        if recovery_passed:
            recovered = {
                "text": candidate,
                "zeref_attempt_text": raw_reply,
                "narrator": TEACHER_RECOVERY_NARRATOR,
                "speaker_label": TEACHER_SPEAKER_LABEL,
                "teacher_model": teacher_model,
                "teacher_reply": teacher_reply,
                "teacher_review": recovery_review[:500],
                "teacher_review_passed": recovery_teacher_passed,
                "source_excerpt": excerpt,
                "run_id": run_id,
                "edited": False,
                "narration_attempts": attempts,
                "recovery": recovery_receipt,
            }
            if result is not None:
                recovered.update({
                    "checkpoint_step": result["step"],
                    "checkpoint_sha256": result["checkpoint_sha256"],
                    "release_tag": result["release_tag"],
                    "release_asset_sha256": result["release_asset_sha256"],
                    "release_asset_verified": result["release_asset_verified"],
                    "seed": result["decoding"]["seed"],
                    "prompt_sha256": result["prompt_sha256"],
                    "generated_tokens": result["generated_tokens"],
                    "seconds": result["seconds"],
                })
            return recovered

    if result is None:
        return {
            "text": "",
            "zeref_attempt_text": raw_reply,
            "narrator": "pinned-rawrphos",
            "teacher_model": teacher_model,
            "teacher_reply": teacher_reply,
            "teacher_error": "narration_attempts_exhausted",
            "teacher_review_passed": False,
            "source_excerpt": excerpt,
            "edited": False,
            "narration_attempts": attempts,
            "recovery": recovery_receipt,
        }
    return {
        "text": raw_reply,
        "zeref_attempt_text": raw_reply,
        "narrator": "pinned-rawrphos",
        "teacher_model": teacher_model,
        "teacher_reply": teacher_reply,
        "teacher_review": teacher_review[:500],
        "teacher_review_passed": passed,
        "checkpoint_step": result["step"],
        "checkpoint_sha256": result["checkpoint_sha256"],
        "release_tag": result["release_tag"],
        "release_asset_sha256": result["release_asset_sha256"],
        "release_asset_verified": result["release_asset_verified"],
        "source_excerpt": excerpt,
        "seed": result["decoding"]["seed"],
        "run_id": run_id,
        "prompt_sha256": result["prompt_sha256"],
        "generated_tokens": result["generated_tokens"],
        "seconds": result["seconds"],
        "edited": result["edited"],
        "narration_attempts": attempts,
        "recovery": recovery_receipt,
    }


# Explicit historical repair priority: the admitted source whose run first
# exposed the teacher-to-TAUGHT gap, then Spain, then other eligible topics.
_HISTORICAL_RECOVERY_FIRST = "2873c1475728a7de"


def recover_historical_study(entries: list[dict], rows: list[dict], lesson_rows: list[dict],
                             screen: Screen, now_local: datetime, reviewer=None,
                             target_topic: str | None = None) -> dict | None:
    """Recover one already-recorded source without rewriting its failed attempt.

    The caller owns the existing serialized study writer and pacing guards.
    The fresh teacher review is mandatory; old attempts are linked, never
    passed off as fresh pinned speech. No new model inference or source fetch
    is required for the preserved candidate.
    """
    from zeref_self_study_training import validate_self_study_row
    from zeref_talk_teacher import review_with_format_retry

    if not screen.prompt_hashes:
        raise ValueError("historical recovery held-out screen is empty")
    # Apply the separate full heldout prompt oracle also used by the landing
    # bridge, before invoking the teacher or appending a teaching row.
    full_screen = json.loads((ROOT / "evidence/zeref-self-study/heldout-hashes.json").read_text())
    hashes = full_screen.get("hashes")
    if (not isinstance(hashes, list) or not hashes
            or any(not isinstance(h, str) or not re.fullmatch(r"[a-f0-9]{64}", h) for h in hashes)
            or not re.fullmatch(r"[a-f0-9]{64}", str(full_screen.get("oracle_sha256", "")))
            or full_screen.get("oracle_unique_normalized") != len(set(hashes))):
        raise ValueError("historical recovery full held-out screen invalid")
    heldout = set(hashes)

    prior_questions = [str(e.get("question") or "") for e in entries if e.get("status") == "studied"]
    prior_questions.extend(str(row.get("user") or row.get("prompt") or "") for row in rows)
    recovered = {
        ((e.get("narration_provenance") or {}).get("recovery") or {}).get("parent_ledger_sha256")
        for e in entries if e.get("status") in ("studied", "historical_recovery_failed")
    }
    # Preserve the source order within priority groups, most recent first.
    ordered = sorted(reversed(entries), key=lambda entry: (
        0 if entry.get("id") == _HISTORICAL_RECOVERY_FIRST
        else 1 if entry.get("topic") == "spain" else 2))
    for old in ordered:
        if old.get("status") != "narration_failed" or old.get("hash") in recovered:
            continue
        previous = old.get("narration_provenance") or {}
        topic = str(old.get("topic") or "")
        question = str(old.get("question") or "")
        abstract = str(previous.get("source_excerpt") or "")
        teacher_reply = str(previous.get("teacher_reply") or "")
        url, license_name, source_name = (str(old.get(k) or "") for k in ("source_url", "license", "source"))
        if target_topic and norm(topic) != norm(target_topic):
            continue
        if (not re.fullmatch(r"[A-Za-z][A-Za-z-]*", topic)
                or not question or not abstract or not teacher_reply
                or previous.get("narrator") != "pinned-rawrphos"
                or previous.get("teacher_model") != "smollm2:360m"
                or previous.get("release_asset_verified") is not True
                or not isinstance(previous.get("narration_attempts"), list)
                or not previous["narration_attempts"]
                or not is_approved_study_source(source_name, url, license_name)
                or not _definition_title_matches("What does " + topic + " mean?", url)
                or _is_name_description(abstract, question)
                or not usable_recovery_source(topic, abstract, question)):
            continue
        # Historical mismatched source or a lesson already learned must not
        # be revived. The original attempt stays available in the ledger.
        normalized = " ".join("".join(
            ch if ch.isalnum() or ch.isspace() else " " for ch in question.lower()).split())
        if (hashlib.sha256(normalized.encode()).hexdigest() in heldout
                or any(norm(p) == norm(question) for p in prior_questions)
                or any(norm(str(r.get("user") or r.get("prompt") or "")) == norm(question)
                       for r in lesson_rows)):
            continue

        proposal = teacher_recovery_candidate(topic, abstract, teacher_reply)
        # In particular, long copied Spain definitions need a new concise
        # teacher paraphrase instead of relaxing the eight-word copy screen.
        if proposal is None:
            try:
                paraphrase = _smollm_teacher(
                    "Teach " + topic + " in one original short sentence in different words "
                    "from these source notes. Keep only supported facts. Source notes: " + abstract,
                    "smollm2:360m", num_predict=80)
            except Exception:
                return None
            proposal = teacher_recovery_candidate(topic, abstract, paraphrase)
            if proposal is None:
                return None
            teacher_reply = paraphrase
        candidate, method = proposal
        ok, _reason = screen_row(question, candidate, screen, lesson_rows, prior_questions)
        if not ok:
            continue
        review_prompt = recovery_review_prompt(topic, abstract, candidate)
        ask = reviewer or (lambda text: _smollm_teacher(text, "smollm2:360m", num_predict=80))
        try:
            review, tries = review_with_format_retry(ask, review_prompt)
        except Exception:
            return None
        passed, teacher_passed, deterministic_passed, basis = recovery_review_decision(
            topic, candidate, abstract, method, review)
        # Each recovery includes the full immutable parent hash. Original
        # attempts are never overwritten and old measurement remains dated.
        recovery = {
            "reason": "historical_pinned_narration_failed",
            "parent_ledger_sha256": old["hash"],
            "parent_ledger_id": old["id"],
            "parent_run_id": previous.get("run_id"),
            "speaker_label": TEACHER_SPEAKER_LABEL,
            "method": method,
            "candidate": candidate,
            "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest(),
            "candidate_admitted": passed,
            "teacher_review": review[:500],
            "teacher_review_attempts": tries,
            "teacher_review_passed": teacher_passed,
            "teacher_model_review_passed": teacher_passed,
            "deterministic_entailment_passed": deterministic_passed,
            "deterministic_source_template_match": deterministic_passed,
            "review_basis": basis,
            "review_prompt_version": RECOVERY_REVIEW_PROMPT_VERSION,
            "review_prompt_sha256": hashlib.sha256(review_prompt.encode()).hexdigest(),
            "corrective_copy_examples": [
                {"user": "Remember this word: " + topic + ". What word did I say?",
                 "assistant": topic + ".", "label": "CORRECTIVE_COPY"},
                {"user": "What does " + topic + " mean?",
                 "assistant": candidate, "label": "TAUGHT"},
            ],
        }
        provenance = dict(previous, narrator=TEACHER_RECOVERY_NARRATOR,
                          speaker_label=TEACHER_SPEAKER_LABEL,
                          zeref_attempt_text=old.get("zeref_narration", ""),
                          teacher_reply=teacher_reply, teacher_review=review[:500],
                          teacher_review_passed=teacher_passed, recovery=recovery,
                          historical_source_teacher_reply=previous["teacher_reply"],
                          historical_source_run_id=previous.get("run_id"),
                          run_id=os.environ.get("GITHUB_RUN_ID"),
                          edited=False)
        row = {"mode": "chat", "source": ROW_SOURCE, "label": ROW_LABEL,
               "user": question, "assistant": candidate, "origin": url, "license": license_name,
               "narrator": TEACHER_RECOVERY_NARRATOR, "speaker_label": TEACHER_SPEAKER_LABEL,
               "narration_provenance": provenance}
        if passed and not validate_self_study_row(row):
            continue
        if not passed:
            row = None
        picked = {"question": question, "search_query": old.get("search_query") or question,
                  "topic": topic, "trigger": "historical_teacher_recovery"}
        entry = build_entry(entries, now_local, picked,
                            {"url": url, "source": source_name, "license": license_name},
                            row, "studied" if passed else "historical_recovery_failed",
                            narration=old.get("zeref_narration"),
                            narration_provenance=provenance)
        return {"entry": entry, "row": row}
    return None


def run(ledger_path: Path, rows_path: Path, talk_logs: list[Path], lessons_path: Path,
        screen_path: Path | None, now: datetime | None = None,
        fetcher=None, dry_run: bool = False,
        curiosity_logs: list[Path] | None = None, narrator=None,
        extra_lesson_paths: list[Path] | None = None,
        forced_topic: str | None = None,
        recover_history: bool = False) -> dict:
    """One self-study run. Returns the receipt dict. Writes nothing unless a
    study event completes; a guard skip or a failed study writes nothing."""
    now_local = _chicago_now(now)
    receipt: dict = {"schema": "zeref-self-study/v1", "ts": now_local.isoformat(),
                     "events": 0, "status": "no_confusion"}
    entries = _load_jsonl(ledger_path)
    ok, at = verify_ledger(entries)
    if not ok:
        raise ValueError("ledger hash chain broken at entry %d" % at)
    # Failed source searches and held-out blocks consume their question.
    # Native Zeref narration failures remain in the diary and may be retried
    # after cooldown with a fresh run seed, so imperfect wording is not
    # punished at once; topic_failure_penalty bounds those retries so one
    # hard topic cannot burn every run.
    prior_questions = [
        e.get("question") or ""
        for e in entries
        if e.get("status") != "historical_recovery_failed" and not (
            str(e.get("status") or "").startswith("narration_failed")
            and (e.get("narration_provenance") or {}).get("narrator") == "pinned-rawrphos"
        )
    ]
    today = now_local.strftime("%Y-%m-%d")
    studied_today = sum(1 for e in entries if e.get("status") == "studied" and e.get("date_chicago") == today)
    if studied_today >= DAILY_MAX:
        receipt["status"] = "skipped:budget_exhausted"
        receipt["studied_today"] = studied_today
        receipt["daily_max"] = DAILY_MAX
        return receipt
    last = entries[-1] if entries else None
    if last is not None:
        last_ts = _parse_ts(last.get("ts") or "")
        if last_ts is not None:
            now_utc = now_local.astimezone(timezone.utc)
            if (now_utc - last_ts).total_seconds() < COOLDOWN_S:
                receipt["status"] = "skipped:cooldown"
                receipt["seconds_since_last"] = round((now_utc - last_ts).total_seconds())
                receipt["cooldown_s"] = COOLDOWN_S
                return receipt
    lesson_rows = _load_lessons(lessons_path)
    # Admitted Talk and dictionary lessons are coverage too. Study used
    # to read only lessons-006, so a word already admitted as a clean
    # definition lesson (forgive, 2026-12-20) still measured novelty
    # near 1 and burned three study slots narration_failed.
    for extra_path in extra_lesson_paths or []:
        if Path(extra_path).is_file():
            lesson_rows = lesson_rows + _load_lessons(Path(extra_path))
    if recover_history and entries:
        recovered = recover_historical_study(
            entries, _load_jsonl(rows_path), lesson_rows, Screen(ROOT, screen_path), now_local,
            target_topic=forced_topic)
        if recovered is not None:
            entry, row = recovered["entry"], recovered["row"]
            _write_attempt(ledger_path, rows_path, entries, entry, row, dry_run)
            provenance = entry["narration_provenance"]["recovery"]
            receipt.update({"status": entry["status"], "events": int(row is not None), "recovery": True,
                            "study_trigger": "historical_teacher_recovery",
                            "speaker_label": TEACHER_SPEAKER_LABEL,
                            "question": entry["question"], "topic": entry["topic"],
                            "parent_ledger_sha256": provenance["parent_ledger_sha256"],
                            "teacher_review": provenance["teacher_review"],
                            "teacher_review_passed": provenance["teacher_review_passed"],
                            "review_prompt_version": provenance["review_prompt_version"],
                            "new_ledger_sha256": entry["hash"],
                            "source_url": entry["source_url"], "license": entry["license"]})
            return receipt
    turns = _load_talk_logs(talk_logs)
    receipt["turns_seen"] = len(turns)
    receipt["confusion_before"] = window_confusion(turns)
    if forced_topic:
        # Corrective education queue: a named admitted topic can be
        # retried after narration failure without fabricating confusion.
        # Cooldown, daily budget, source admission, teacher PASS,
        # held-out, duplicate, and license screens still apply below.
        topic = " ".join(str(forced_topic).strip().lower().split())
        if not re.fullmatch(r"[a-z0-9][a-z0-9 -]{1,79}", topic) or not is_studyable_topic(topic):
            raise ValueError("forced study topic is not studyable")
        novelty = topic_novelty(topic, lesson_rows, entries, now_local)
        candidates = [{
            "question": "What does %s mean?" % topic,
            "search_query": "What does %s mean?" % topic,
            "topic": topic,
            "confusion": None,
            "signals": ["corrective_education"],
            "score": novelty["novelty"],
            "novelty": novelty["novelty"],
            "coverage_gap": novelty["coverage_gap"],
            "familiarity": novelty["familiarity"],
            "failure_penalty": topic_failure_penalty(entries, topic, now_local),
            "novelty_receipt": novelty,
            "trigger": "corrective_education",
        }]
    else:
        candidates = pick_questions(turns, lesson_rows, prior_questions, entries, now_local, limit=5)
    curiosity = None if forced_topic else pick_curiosity_question(
        curiosity_logs or [], lesson_rows, prior_questions, entries, now_local)
    if not candidates:
        candidates = [curiosity] if curiosity is not None else []
    else:
        candidates = prefer_novel_curiosity(candidates, curiosity)
    if not candidates:
        receipt["status"] = ("no_studyable_topic" if receipt["confusion_before"] > 0 else "no_confusion")
        return receipt
    # A topic with existing focused source coverage (gap 0) is not a new source study
    # event. Ask burned three slots narration_failed on 2026-12-20
    # after its definition lesson was already admitted clean. Skip
    # with a receipt, no ledger write, no cooldown burn, and let the
    # next run pick from fresher turns or curiosity.
    if all(float(c.get("novelty") or 0.0) <= 0.0 for c in candidates):
        receipt["status"] = "skipped:covered_topic"
        receipt["topic"] = candidates[0]["topic"]
        receipt["question"] = candidates[0]["question"]
        receipt["novelty"] = candidates[0].get("novelty")
        receipt["coverage_gap"] = candidates[0].get("coverage_gap")
        receipt["coverage_receipt"] = candidates[0].get("novelty_receipt")
        return receipt
    candidates = [c for c in candidates
                  if float(c.get("novelty") or 0.0) > 0.0] or candidates
    # Admission before selection: source-precheck the ranked candidates
    # and study the first with an approved open source. A topic with no
    # source is recorded in the receipt precheck list, not as a burned
    # ledger slot, while a studyable topic waits behind it. Only when
    # every candidate fails admission does the top pick land in the
    # ledger as search_failed, preserving the diary and failure penalty.
    fetch = fetcher or fetch_abstract
    precheck: list[dict] = []
    picked = None
    source = None
    first_failure: tuple[dict, str, dict] | None = None
    for candidate in candidates:
        try:
            candidate_source = fetch(candidate["search_query"])
        except SearchError as exc:
            precheck.append({"topic": candidate["topic"], "admitted": False, "why": str(exc)})
            if first_failure is None:
                first_failure = (candidate, str(exc), {})
            continue
        if not is_approved_study_source(str(candidate_source.get("source") or "").strip(),
                                        str(candidate_source.get("url") or "").strip(),
                                        str(candidate_source.get("license") or "").strip()):
            precheck.append({"topic": candidate["topic"], "admitted": False, "why": "non_open_source"})
            if first_failure is None:
                first_failure = (candidate, "non_open_source", candidate_source)
            continue
        precheck.append({"topic": candidate["topic"], "admitted": True,
                         "source": candidate_source.get("source"),
                         "license": candidate_source.get("license")})
        picked = candidate
        source = candidate_source
        break
    receipt["source_precheck"] = precheck
    if picked is None or source is None:
        failed_pick, why, failed_source = first_failure or (candidates[0], "no_open_abstract", {})
        entry = build_entry(entries, now_local, failed_pick, failed_source, None,
                            "search_failed:" + why)
        _write_attempt(ledger_path, rows_path, entries, entry, None, dry_run)
        receipt["study_trigger"] = failed_pick.get("trigger") or "observed_confusion"
        receipt["question"] = failed_pick["question"]
        receipt["topic"] = failed_pick["topic"]
        receipt["score"] = failed_pick["score"]
        receipt["status"] = "search_failed"
        receipt["why"] = why
        return receipt
    receipt["study_trigger"] = picked.get("trigger") or "observed_confusion"
    receipt["question"] = picked["question"]
    receipt["topic"] = picked["topic"]
    receipt["score"] = picked["score"]
    receipt["novelty"] = picked.get("novelty")
    receipt["coverage_gap"] = picked.get("coverage_gap")
    receipt["coverage_receipt"] = picked.get("novelty_receipt")
    receipt["familiarity"] = picked.get("familiarity")
    receipt["failure_penalty"] = picked.get("failure_penalty")
    narration_provenance = {}
    if narrator is not None:
        narrated = narrator(picked["topic"], source["abstract"], picked["question"])
        if isinstance(narrated, dict):
            answer = str(narrated.get("text") or "")
            narration_provenance = {k: v for k, v in narrated.items() if k != "text"}
        else:
            answer = str(narrated or "")
        narrator_name = narration_provenance.get("narrator")
        if narrator_name == TEACHER_RECOVERY_NARRATOR:
            from zeref_self_study_training import teacher_recovery_review_verified
            recovery = narration_provenance.get("recovery") or {}
            valid_narration = (
                narration_provenance.get("speaker_label") == TEACHER_SPEAKER_LABEL
                and teacher_recovery_review_verified(narration_provenance)
                and recovery.get("candidate_admitted") is True
                and recovery.get("candidate") == answer
                and usable_recovery_definition(picked["topic"], answer, source["abstract"], picked["question"])
                and recovery.get("candidate_sha256") == hashlib.sha256(
                    answer.encode("utf-8")).hexdigest()
                and (is_valid_narration(picked["topic"], answer)
                     or is_valid_zeref_narration(
                         picked["topic"], answer, source["abstract"]))
            )
        else:
            valid_narration = (
                is_valid_zeref_narration(picked["topic"], answer, source["abstract"])
                and narration_provenance.get("teacher_review_passed") is True
            )
    else:
        answer = narrate(picked["topic"], source["abstract"])
        valid_narration = answer is not None
    if not valid_narration:
        entry = build_entry(entries, now_local, picked, source, None, "narration_failed",
                            narration=answer, narration_provenance=narration_provenance)
        _write_attempt(ledger_path, rows_path, entries, entry, None, dry_run)
        receipt["status"] = "narration_failed"
        return receipt
    screen = Screen(ROOT, screen_path)
    ok, reason = screen_row(picked["question"], answer, screen, lesson_rows, prior_questions)
    if not ok:
        entry = build_entry(entries, now_local, picked, source, None, "screen_blocked:" + reason,
                            narration=answer if narrator is not None else None,
                            narration_provenance=narration_provenance)
        _write_attempt(ledger_path, rows_path, entries, entry, None, dry_run)
        receipt["status"] = "screen_blocked"
        receipt["why"] = reason
        return receipt
    row = {"mode": "chat", "source": ROW_SOURCE, "label": ROW_LABEL,
           "user": picked["question"], "assistant": answer,
           "origin": source["url"], "license": source["license"]}
    if narrator is not None:
        row["narrator"] = narration_provenance.get("narrator") or "pinned-rawrphos"
        if narration_provenance.get("speaker_label"):
            row["speaker_label"] = narration_provenance["speaker_label"]
        row["narration_provenance"] = narration_provenance
    zeref_attempt = narration_provenance.get("zeref_attempt_text")
    entry = build_entry(
        entries, now_local, picked, source, row, "studied",
        narration=(zeref_attempt if zeref_attempt is not None
                   else answer if narrator is not None else None),
        narration_provenance=narration_provenance)
    _write_attempt(ledger_path, rows_path, entries, entry, row, dry_run)
    receipt["status"] = "studied"
    receipt["events"] = 1
    if narration_provenance.get("narrator") == TEACHER_RECOVERY_NARRATOR:
        receipt["recovery"] = True
        receipt["speaker_label"] = TEACHER_SPEAKER_LABEL
    receipt["source_url"] = source["url"]
    receipt["license"] = source["license"]
    return receipt


def _write_attempt(ledger_path: Path, rows_path: Path, entries: list[dict],
                   entry: dict, row: dict | None, dry_run: bool) -> None:
    """Stage both new file contents fully in memory, then rename. Any
    exception before the renames leaves both files untouched."""
    new_entries = entries + [entry]
    ledger_text = "".join(_canonical(e) + "\n" for e in new_entries)
    rows_text = None
    if row is not None:
        prior_rows = _load_jsonl(rows_path)
        rows_text = "".join(
            json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in prior_rows + [row]
        )
    if dry_run:
        return
    if rows_text is not None:
        _atomic_write(rows_path, rows_text)
    _atomic_write(ledger_path, ledger_text)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Zeref self-study loop: confusion to TAUGHT row, one event per run.")
    p.add_argument("--ledger", required=True, help="hash-chained ledger JSONL (append-only)")
    p.add_argument("--rows", required=True, help="taught rows JSONL (append-only)")
    p.add_argument("--talk-log", action="append", default=[], help="talk turns JSONL (repeatable)")
    p.add_argument("--curiosity-log", action="append", default=[], help="Zeref-chooses JSONL (repeatable)")
    p.add_argument("--lessons", default=str(ROOT / "evidence" / "zeref-lessons-006" / "dialogue.jsonl"))
    p.add_argument("--extra-lessons", action="append", default=[],
                   help="admitted lesson rows that also count as coverage (repeatable)")
    p.add_argument("--screen", default=None, help="held-out screen JSON (default: in-repo hashed file)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--topic", default=None,
                   help="corrective education topic; all study screens still apply")
    p.add_argument("--zeref-asset", required=True,
                   help="verified pinned RAWRPHOS release asset for verbatim self-narration")
    args = p.parse_args(argv)
    try:
        narrator = None
        if args.zeref_asset:
            narrator = lambda topic, abstract, question: narrate_with_pinned_zeref(
                topic, abstract, question, Path(args.zeref_asset)
            )
        receipt = run(Path(args.ledger), Path(args.rows),
                      [Path(t) for t in args.talk_log], Path(args.lessons),
                      Path(args.screen) if args.screen else None, dry_run=args.dry_run,
                      curiosity_logs=[Path(t) for t in args.curiosity_log],
                      narrator=narrator,
                      extra_lesson_paths=[Path(t) for t in args.extra_lessons],
                      forced_topic=args.topic, recover_history=True)
    except Exception as exc:  # fail closed with a receipt, never an empty one
        print("ZEREF_SELF_STUDY=" + json.dumps({"schema": "zeref-self-study/v1", "status": "error",
                                                 "why": type(exc).__name__ + ":" + str(exc)[:200]}), flush=True)
        return 1
    print("ZEREF_SELF_STUDY=" + json.dumps(receipt, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


