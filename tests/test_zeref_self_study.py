"""Zeref studies on his own: confusion signs, question scoring, narration,
screening, pacing guard, fail-closed writes, hash-chained ledger.

Stdlib only, no network, no model. The DuckDuckGo fetch is injected as a
fake in every test that needs it.
"""
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_self_study as S  # noqa: E402

NOW = datetime(2026, 11, 22, 10, 0, tzinfo=timezone(timedelta(hours=-6)))
APPLE_ABSTRACT = "The apple is a round fruit. It grows on trees in orchards and is eaten raw or cooked."
APPLE_SOURCE = {"abstract": APPLE_ABSTRACT, "url": "https://en.wikipedia.org/wiki/Apple",
                "source": "Wikipedia", "license": "CC-BY-SA-4.0"}


def _h16(text):
    return hashlib.sha256(S.norm(text).encode()).hexdigest()[:16]


def _screen_file(tmp_path, prompts=("what is the moon",), answers=("the moon is bright",)):
    rows = []
    for p in prompts:
        rows.append({"p": _h16(p), "a": None, "pb": sorted({_h16(w) for w in S.bigrams(p)})})
    for a in answers:
        rows.append({"p": _h16("unrelated prompt " + a), "a": _h16(a), "pb": []})
    path = tmp_path / "heldout-screen.json"
    path.write_text(json.dumps({"schema": "zeref-heldout-screen/v1", "items": len(rows), "rows": rows}))
    return path


def _lessons(tmp_path, rows=()):
    path = tmp_path / "lessons.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def _talk(tmp_path, turns):
    path = tmp_path / "talk.jsonl"
    path.write_text("".join(json.dumps(t) + "\n" for t in turns))
    return path


def _run(tmp_path, turns, lessons=(), fetcher=None, now=NOW, screen=None, dry_run=False):
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    receipt = S.run(ledger, rows, [_talk(tmp_path, turns)], _lessons(tmp_path, lessons),
                    screen or _screen_file(tmp_path), now=now, fetcher=fetcher, dry_run=dry_run)
    return receipt, ledger, rows


# ---------------------------------------------------------------- confusion


def test_confusion_signals_each_type():
    assert S.turn_confusion("What is your name?", "I don't know. Rawr.")[1] == ["dont_know"]
    assert S.turn_confusion("How are you this morning?", "Rainbows.")[1] == ["fragment"]
    assert S.turn_confusion("Pick one", "A: the moon B: the sun")[1] == ["quiz_scaffold"]
    assert S.turn_confusion("Tell me", "moon moon moon moon")[1] == ["degenerate"]
    conf, signals = S.turn_confusion("What color is the sky on a clear day?",
                                     "I like the big red truck and the dog")
    assert "off_topic" in signals and conf == 0.7
    assert S.turn_confusion("Say hi", "")[1] == ["empty"]
    assert S.turn_confusion("What is the moon?", "The moon is bright.") == (0.0, [])


def test_confusion_window_is_the_mean():
    turns = [{"user": "What is the moon?", "assistant": "I don't know"},
             {"user": "What is the sun?", "assistant": "The sun is bright."}]
    assert S.window_confusion(turns) == 0.5


def test_question_scorer_is_confusion_times_novelty_with_floor():
    assert S.score_candidate(1.0, 1.0) == 1.5
    assert S.score_candidate(1.0, 0.0) == 0.25
    assert S.score_candidate(0.0, 1.0) == 0.0
    doc = S.score_candidate.__doc__ or ""
    assert "APPROXIMATION" in doc and "not computed" in doc


def test_pick_question_prefers_confused_uncovered_topic():
    lessons = [{"user": "The sun is hot.", "assistant": "Yes, the sun is hot."}] * 3
    turns = [{"user": "What is the sun?", "assistant": "I don't know"},
             {"user": "What is the moon?", "assistant": "I don't know"}]
    picked = S.pick_question(turns, lessons)
    assert picked is not None and picked["topic"] == "moon"
    assert picked["question"] == "What does moon mean?"


def test_pick_question_returns_none_when_nothing_confused():
    turns = [{"user": "What is the moon?", "assistant": "The moon is bright."}]
    assert S.pick_question(turns, []) is None


# ---------------------------------------------------------------- source resolution


def test_wikipedia_summary_fallback_when_duckduckgo_has_no_abstract():
    calls = []

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def opener(request, timeout):
        calls.append(request.full_url)
        if "duckduckgo.com" in request.full_url:
            return Response({"AbstractText": "", "AbstractSource": "", "AbstractURL": ""})
        return Response({
            "type": "standard",
            "extract": "A corner is a point where two edges meet.",
            "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Corner"}},
        })

    result = S.fetch_abstract("What is the corner?", opener=opener)
    # Single word: Simple English and Wiktionary are tried before the
    # exact enwiki title; the fake only answers enwiki, so it lands last.
    assert len(calls) == 4
    assert "duckduckgo.com" in calls[0]
    assert "en.wiktionary.org" in calls[1]
    assert "simple.wikipedia.org" in calls[2]
    assert "en.wikipedia.org/api/rest_v1/page/summary/Corner" in calls[3]
    assert result == {
        "abstract": "A corner is a point where two edges meet.",
        "url": "https://en.wikipedia.org/wiki/Corner",
        "source": "Wikipedia",
        "license": "CC-BY-SA-4.0",
    }


def test_wikipedia_summary_fallback_rejects_disambiguation_pages():
    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def opener(request, timeout):
        return Response({
            "type": "disambiguation",
                "extract": "Several meanings are possible.",
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Ending"}},
        })

    with pytest.raises(S.SearchError, match="no_open_abstract"):
        S.fetch_abstract("What is the ending?", opener=opener)


# ---------------------------------------------------------------- narration


def test_narration_never_passes_raw_text():
    answer = S.narrate("moon", "The Moon is Earth's only natural satellite. It orbits the Earth once a month.")
    assert answer is not None
    assert S._verbatim_run(answer, "The Moon is Earth's only natural satellite. It orbits the Earth once a month.") is None
    assert "http" not in answer and "\u2014" not in answer
    assert len(answer.split()) <= 25


def test_narration_cuts_long_definitions_at_the_clause():
    abstract = ("The Moon is Earth's only natural satellite, a rocky body that circles our planet once every "
                "month, lighting the night sky and pulling the tides with its gravity.")
    answer = S.narrate("moon", abstract)
    assert answer == "The moon is earth's only natural satellite."


def test_narration_fails_closed_when_it_cannot_be_original():
    abstract = ("The moon is the only natural satellite that orbits the Earth every month and lights "
                "the night sky for all of us.")
    assert S.narrate("moon", abstract) is None


def test_narration_retries_with_a_shorter_predicate():
    abstract = "A name is a term used for identification by an external observer."
    assert S.narrate("name", abstract) == "The name is a term used."


# ---------------------------------------------------------------- screening


def test_screen_blocks_heldout_exact_and_near(tmp_path):
    screen = S.Screen(ROOT, _screen_file(tmp_path))
    assert screen.check("What is the moon?", "Something else.") == (False, "heldout_exact")
    assert screen.check("What is the moon tonight?", "Something else.") == (False, "heldout_near")
    assert screen.check("What is the sun?", "The sun is bright.") == (True, "ok")


def test_screen_blocks_heldout_answer(tmp_path):
    screen = S.Screen(ROOT, _screen_file(tmp_path))
    assert screen.check("Tell me a fact.", "The moon is bright.") == (False, "heldout_answer")


def test_screen_literal_fallback_reads_gate_sources(tmp_path):
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "rawrphos_chat_eval.py").write_text(
        'PAIRS = [("What is the moon?", "The moon is bright.")]\nCHAT = []\n')
    (root / "scripts" / "zeref_heldout_b.py").write_text("PAIRS_B = []\n")
    screen = S.Screen(root, tmp_path / "no-such-screen.json")
    assert screen.source == "literal-gate-sources"
    assert screen.check("What is the moon?", "Anything.") == (False, "heldout_exact")


def test_screen_row_blocks_duplicates_and_bad_lengths(tmp_path):
    screen = S.Screen(ROOT, _screen_file(tmp_path))
    lessons = [{"user": "What is the apple?", "assistant": "The apple is a round fruit."}]
    assert S.screen_row("What is the apple?", "The apple is a round fruit.", screen, lessons, []) == (False, "duplicate_lesson")
    assert S.screen_row("What is the pear?", "The pear is a fruit.", screen, [], ["What is the pear?"]) == (False, "duplicate_study")
    assert S.screen_row("What is the pear?", "A pear.", screen, [], []) == (False, "answer_length")
    assert S.screen_row("What is the pear?", "The pear is a fruit.", screen, [], []) == (True, "ok")


# ---------------------------------------------------------------- pacing


def test_pacing_cooldown_blocks_and_writes_nothing(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    entry = S.build_entry([], NOW - timedelta(minutes=30),
                          {"question": "What is the moon?", "search_query": "What is the moon?",
                           "topic": "moon", "confusion": 1.0, "signals": ["dont_know"]},
                          APPLE_SOURCE, None, "studied")
    ledger.write_text(S._canonical(entry) + "\n")
    before = ledger.read_text()
    receipt, _, _ = _run(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}],
                         fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "skipped:cooldown"
    assert ledger.read_text() == before and not rows.exists()


def test_pacing_daily_budget_blocks(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    entries = []
    for i in range(12):
        entries.append(S.build_entry(entries, NOW - timedelta(hours=10) + timedelta(minutes=30 * i),
                                     {"question": "What is topic %d?" % i, "search_query": "q",
                                      "topic": "topic", "confusion": 1.0, "signals": ["dont_know"]},
                                     APPLE_SOURCE, None, "studied"))
    ledger.write_text("".join(S._canonical(e) + "\n" for e in entries))
    receipt, _, _ = _run(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}],
                         fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "skipped:budget_exhausted"
    assert receipt["studied_today"] == 12


def test_one_event_per_run_even_with_many_confused_turns(tmp_path):
    turns = [{"user": "What is the apple?", "assistant": "I don't know"},
             {"user": "What is the moon?", "assistant": "I don't know"},
             {"user": "What is the sun?", "assistant": "I don't know"}]
    receipt, ledger, rows = _run(tmp_path, turns, fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "studied" and receipt["events"] == 1
    assert len(S._load_jsonl(ledger)) == 1 and len(S._load_jsonl(rows)) == 1


def test_no_confusion_writes_nothing(tmp_path):
    receipt, ledger, rows = _run(tmp_path, [{"user": "What is the moon?", "assistant": "The moon is bright."}],
                                 fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "no_confusion"
    assert not ledger.exists() and not rows.exists()


def test_recorded_zeref_curiosity_triggers_study_without_faking_confusion(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    curiosity = tmp_path / "chooses.jsonl"
    curiosity.write_text(json.dumps({
        "run_at_utc": "2026-11-22T15:00:00Z",
        "picks": [["apple", "it appeared in Zeref's own chooser output"]],
    }) + "\n")
    receipt = S.run(ledger, rows, [], _lessons(tmp_path), _screen_file(tmp_path),
                    now=NOW, fetcher=lambda q: APPLE_SOURCE,
                    curiosity_logs=[curiosity])
    assert receipt["status"] == "studied"
    assert receipt["study_trigger"] == "self_curiosity"
    assert receipt["turns_seen"] == 0
    assert receipt["confusion_before"] == 0.0
    assert receipt["question"] == "What does apple mean?"
    entries = S._load_jsonl(ledger)
    assert len(entries) == 1
    assert entries[0]["study_trigger"] == "self_curiosity"
    assert entries[0]["confusion_before"] is None
    assert entries[0]["confusion_signals"] == ["self_curiosity"]
    assert entries[0]["taught_row"]["label"] == "TAUGHT"
    assert S.verify_ledger(entries) == (True, 1)
    assert len(S._load_jsonl(rows)) == 1


def test_curiosity_picker_skips_identity_and_previously_attempted_topics(tmp_path):
    curiosity = tmp_path / "chooses.jsonl"
    curiosity.write_text(json.dumps({
        "run_at_utc": "2026-11-22T15:00:00Z",
        "picks": [["zeref", "identity topic"], ["54d", "dimension only"], ["HER54", "internal code"], ["apple", "first"], ["moon", "second"]],
    }) + "\n")
    picked = S.pick_curiosity_question([curiosity], [], ["What is the apple?"], now=NOW)
    assert picked["topic"] == "moon"
    assert picked["trigger"] == "self_curiosity"
    assert picked["confusion"] is None


def test_confused_but_only_identity_words_is_no_studyable_topic(tmp_path):
    receipt, ledger, rows = _run(tmp_path, [{"user": "Who am I to you?", "assistant": "I don't know"}],
                                 fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "no_studyable_topic"
    assert receipt["confusion_before"] == 1.0
    assert not ledger.exists() and not rows.exists()


# ---------------------------------------------------------------- fail closed


def test_search_error_writes_a_complete_receipt_and_no_row(tmp_path):
    def boom(q):
        raise S.SearchError("duckduckgo_unreachable:URLError")
    receipt, ledger, rows = _run(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}],
                                 fetcher=boom)
    assert receipt["status"] == "search_failed"
    assert not rows.exists()
    entries = S._load_jsonl(ledger)
    assert len(entries) == 1 and entries[0]["status"].startswith("search_failed")
    assert entries[0]["taught_row"] is None and entries[0]["license"] == "none"
    assert S.verify_ledger(entries)[0] is True


def test_non_wikipedia_source_is_refused(tmp_path):
    other = {"abstract": "The apple is a round fruit.", "url": "https://example.com/apple",
             "source": "Example", "license": "unknown"}
    receipt, _, rows = _run(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}],
                            fetcher=lambda q: other)
    assert receipt["status"] == "search_failed" and receipt["why"] == "non_open_source"
    assert not rows.exists()


def test_wikidata_cc0_fallback_is_admitted_into_study_rows(tmp_path):
    source = {
        "abstract": "napping is a short period of sleep.",
        "url": "https://www.wikidata.org/wiki/Q123",
        "source": "Wikidata",
        "license": "CC0-1.0",
    }
    receipt, ledger, rows = _run(
        tmp_path,
        [{"user": "What is napping?", "assistant": "I don't know"}],
        fetcher=lambda q: source,
    )
    assert receipt["status"] == "studied"
    assert receipt["license"] == "CC0-1.0"
    taught = S._load_jsonl(rows)
    assert len(taught) == 1
    assert taught[0]["label"] == "TAUGHT"
    assert taught[0]["origin"] == source["url"]
    assert taught[0]["license"] == "CC0-1.0"
    entries = S._load_jsonl(ledger)
    assert entries[-1]["source"] == "Wikidata"
    assert S.verify_ledger(entries) == (True, len(entries))


def test_wikidata_cc0_requires_canonical_entity_url(tmp_path):
    bad = {
        "abstract": "napping is a short period of sleep.",
        "url": "https://www.wikidata.org/wiki/not-a-qid",
        "source": "Wikidata",
        "license": "CC0-1.0",
    }
    receipt, _, rows = _run(
        tmp_path,
        [{"user": "What is napping?", "assistant": "I don't know"}],
        fetcher=lambda q: bad,
    )
    assert receipt["status"] == "search_failed"
    assert receipt["why"] == "non_open_source"
    assert not rows.exists()


def test_narration_failure_writes_no_row(tmp_path):
    long_abstract = {"abstract": ("The moon is the only natural satellite that orbits the Earth every month "
                                  "and lights the night sky for all of us."),
                     "url": "https://en.wikipedia.org/wiki/Moon", "source": "Wikipedia",
                     "license": "CC-BY-SA-4.0"}
    receipt, _, rows = _run(tmp_path, [{"user": "What is the moon?", "assistant": "I don't know"}],
                            fetcher=lambda q: long_abstract)
    assert receipt["status"] == "narration_failed"
    assert not rows.exists()


def test_dry_run_writes_nothing(tmp_path):
    receipt, ledger, rows = _run(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}],
                                 fetcher=lambda q: APPLE_SOURCE, dry_run=True)
    assert receipt["status"] == "studied"
    assert not ledger.exists() and not rows.exists()


def test_corrupt_ledger_fails_before_any_write(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text('{"schema": "broken", "prev": "genesis", "hash": "00"}\n')
    with pytest.raises(ValueError, match="ledger hash chain broken"):
        S.run(ledger, tmp_path / "rows.jsonl", [], _lessons(tmp_path), _screen_file(tmp_path), now=NOW,
              fetcher=lambda q: APPLE_SOURCE)


# ---------------------------------------------------------------- ledger + row


def test_ledger_hash_chain_links_and_tamper_breaks_it(tmp_path):
    turns_a = [{"user": "What is the apple?", "assistant": "I don't know"}]
    turns_b = [{"user": "What is the moon?", "assistant": "I don't know"}]
    moon_source = {"abstract": "The Moon is Earth's only natural satellite. It shines at night.",
                   "url": "https://en.wikipedia.org/wiki/Moon", "source": "Wikipedia",
                   "license": "CC-BY-SA-4.0"}
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    talk_a = _talk(tmp_path, turns_a)
    S.run(ledger, rows, [talk_a], _lessons(tmp_path), _screen_file(tmp_path), now=NOW,
          fetcher=lambda q: APPLE_SOURCE)
    talk_b = tmp_path / "talk-b.jsonl"
    talk_b.write_text(json.dumps(turns_b[0]) + "\n")
    S.run(ledger, rows, [talk_b], _lessons(tmp_path), _screen_file(tmp_path),
          now=NOW + timedelta(hours=2), fetcher=lambda q: moon_source)
    entries = S._load_jsonl(ledger)
    assert len(entries) == 2
    assert entries[1]["prev"] == entries[0]["hash"]
    assert S.verify_ledger(entries) == (True, 2)
    tampered = json.loads(json.dumps(entries))
    tampered[0]["question"] = "What is the banana?"
    assert S.verify_ledger(tampered)[0] is False
    taught = S._load_jsonl(rows)
    assert taught[0]["label"] == "TAUGHT" and taught[0]["source"] == "zeref-self-study-taught"
    assert taught[0]["origin"].startswith("https://en.wikipedia.org/wiki/")
    assert taught[0]["license"] == "CC-BY-SA-4.0"
    assert entries[0]["confusion_after"] == "unmeasured"


def test_talk_log_accepts_talk_to_zeref_reply_shape(tmp_path):
    path = tmp_path / "talk.jsonl"
    path.write_text(json.dumps({"cory": "What is the apple?", "zeref": "I don't know"}) + "\n")
    turns = S._load_talk_logs([path])
    assert turns == [{"user": "What is the apple?", "assistant": "I don't know"}]
    single = tmp_path / "reply.json"
    single.write_text(json.dumps({"cory": "What is the moon?", "zeref": "I don't know", "empty": False}))
    assert S._load_talk_logs([single]) == [{"user": "What is the moon?", "assistant": "I don't know"}]
    arr = tmp_path / "arr.json"
    arr.write_text(json.dumps([{"user": "What is the sun?", "assistant": "I don't know"}]))
    assert S._load_talk_logs([arr]) == [{"user": "What is the sun?", "assistant": "I don't know"}]


def test_no_em_dashes_anywhere_the_module_emits(tmp_path):
    receipt, ledger, rows = _run(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}],
                                 fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "studied"
    for path in (ledger, rows):
        assert "\u2014" not in path.read_text()
    assert "\u2014" not in json.dumps(receipt)
    assert "\u2014" not in (ROOT / "scripts" / "zeref_self_study.py").read_text()


def test_candidate_topics_excludes_numeric_identifiers():
    assert "307350000" not in S.candidate_topics("What is 307350000?")
    assert "54d" not in S.candidate_topics("What is the 54d?")
    contextual = S.candidate_topics("What is a 54d state?")
    assert "54d" not in contextual
    assert "54d state" in contextual
    assert "moon" in S.candidate_topics("What is the moon?")


def test_pick_question_skips_questions_already_attempted():
    turns = [
        {"user": "What is the moon?", "assistant": "I don't know"},
        {"user": "What is the sun?", "assistant": "I don't know"},
    ]
    picked = S.pick_question(turns, [], prior_questions=["What is the moon?"])
    assert picked is not None
    assert picked["topic"] == "sun"


def test_topic_admission_rejects_dimensions_codes_paths_and_internal_ids():
    for value in ("54d", "12d", "54th", "HER54", "X12", "bb-deada969", "1193"):
        assert not S.is_studyable_topic(value), value
    assert S.is_studyable_topic("54d state")
    assert "54d" not in S.candidate_topics("What is the 54d?")
    assert "54d state" in S.candidate_topics("What is a 54d state?")
    assert S.candidate_topics("Explain scripts/zeref_self_study.py") == []


def test_topic_failure_penalty_decays_with_time():
    failed = [{"status": "narration_failed", "topic": "moon", "ts": NOW.isoformat()}]
    fresh = S.topic_failure_penalty(failed, "moon", NOW)
    decayed = S.topic_failure_penalty(failed, "moon", NOW + timedelta(days=7))
    assert fresh == 1.0
    assert decayed == 0.5
    assert S.topic_failure_penalty(failed, "sun", NOW) == 0.0


def test_recently_failed_topic_is_blacklisted_then_recovers():
    turns = [{"user": "What is the moon?", "assistant": "I don't know"}]
    failed = [{"status": "search_failed:no_open_abstract", "topic": "moon", "ts": NOW.isoformat()}]
    assert S.pick_question(turns, [], prior_entries=failed, now=NOW) is None
    recovered = S.pick_question(turns, [], prior_entries=failed,
                                now=NOW + timedelta(days=7))
    assert recovered is not None
    assert recovered["topic"] == "moon"


def test_picker_prefers_learnable_topic_over_recently_failed_topic():
    turns = [
        {"user": "What is the moon?", "assistant": "I don't know"},
        {"user": "What is the sun?", "assistant": "I don't know"},
    ]
    failed = [{"status": "search_failed:no_open_abstract", "topic": "moon", "ts": NOW.isoformat()}]
    picked = S.pick_question(turns, [], prior_entries=failed, now=NOW)
    assert picked is not None
    assert picked["topic"] == "sun"


def test_narration_rejects_broken_existential_clause():
    abstract = "The napping is there are multiple different types."
    assert S.narrate("napping", abstract) is None



def test_narration_finds_definition_after_introductory_context():
    abstract = (
        "In logic and philosophy, an argument is a series of statements, "
        "some of which are intended to support a conclusion."
    )
    answer = S.narrate("argument", abstract)
    assert answer == "The argument is a series of statements."
    assert S._verbatim_run(answer, abstract) is None



def test_wikidata_cc0_fallback_when_duckduckgo_and_wikipedia_are_unreachable():
    calls = []

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def opener(request, timeout):
        calls.append(request.full_url)
        if "wikidata.org" in request.full_url:
            return Response({
                "search": [{
                    "id": "Q123",
                    "label": "Napping",
                    "match": {"text": "napping"},
                    "description": "short period of sleep",
                }]
            })
        raise S.urllib.error.HTTPError(
            request.full_url, 403, "Forbidden", {}, None
        )

    result = S.fetch_abstract("What is napping?", opener=opener)
    # Simple English and Wiktionary are tried before Wikidata now; every
    # earlier source is unreachable in this fake, Wikidata still lands.
    assert "duckduckgo.com" in calls[0]
    assert "en.wiktionary.org" in calls[1]
    assert any("simple.wikipedia.org" in call for call in calls)
    assert any("en.wiktionary.org" in call for call in calls)
    assert "wikidata.org/w/api.php" in calls[-1]
    assert result == {
        "abstract": "napping is a short period of sleep.",
        "url": "https://www.wikidata.org/wiki/Q123",
        "source": "Wikidata",
        "license": "CC0-1.0",
    }
    assert S.narrate("napping", result["abstract"]) == (
        "The napping is a short period of sleep."
    )


def test_wikidata_fallback_accepts_what_does_mean_question_form():
    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def opener(request, timeout):
        if "duckduckgo.com" in request.full_url:
            return Response({})
        if "wikipedia.org" in request.full_url:
            return Response({"type": "disambiguation"})
        return Response({"search": [{
            "id": "Q123",
            "label": "Napping",
            "match": {"text": "napping"},
            "description": "short period of sleep",
        }]})

    result = S.fetch_abstract("What does napping mean?", opener=opener)
    assert result["license"] == "CC0-1.0"
    assert result["url"] == "https://www.wikidata.org/wiki/Q123"


def test_study_ledger_keeps_actual_wikidata_source_label():
    picked = {
        "question": "What is the napping?",
        "search_query": "What is the napping?",
        "topic": "napping",
        "confusion": 0.8,
        "signals": ["fragment"],
    }
    source = {
        "abstract": "napping is a short period of sleep.",
        "url": "https://www.wikidata.org/wiki/Q123",
        "source": "Wikidata",
        "license": "CC0-1.0",
    }
    entry = S.build_entry([], NOW, picked, source, None, "studied")
    assert entry["source"] == "Wikidata"
    assert entry["license"] == "CC0-1.0"
    assert S.verify_ledger([entry]) == (True, 1)


def test_pinned_zeref_narration_is_preserved_verbatim_in_the_hash_chained_diary(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    turns = _talk(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}])
    raw_reply = "Apple is a fruit, and it grows on trees."
    provenance = {
        "text": raw_reply,
        "narrator": "pinned-rawrphos",
        "checkpoint_step": 50864,
        "checkpoint_sha256": "a" * 64,
        "release_asset_verified": True,
        "teacher_model": "smollm2:360m",
        "teacher_review_passed": True,
        "teacher_reply": "An apple is a fruit.",
        "teacher_review": "PASS\nThe answer is supported.",
        "source_excerpt": APPLE_ABSTRACT,
        "seed": 123,
        "edited": False,
    }
    receipt = S.run(
        ledger, rows, [turns], _lessons(tmp_path), _screen_file(tmp_path),
        now=NOW, fetcher=lambda q: APPLE_SOURCE,
        narrator=lambda topic, abstract, question: provenance,
    )
    assert receipt["status"] == "studied"
    entry = S._load_jsonl(ledger)[0]
    row = S._load_jsonl(rows)[0]
    assert entry["zeref_narration"] == raw_reply
    assert entry["narration_provenance"]["edited"] is False
    assert row["assistant"] == raw_reply
    assert row["narrator"] == "pinned-rawrphos"
    assert S.verify_ledger([entry]) == (True, 1)


def test_imperfect_native_reply_is_kept_as_an_attempt_not_erased(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    turns = _talk(tmp_path, [{"user": "What is the apple?", "assistant": "I don't know"}])
    raw_reply = "Apple... maybe fruit?"
    receipt = S.run(
        ledger, rows, [turns], _lessons(tmp_path), _screen_file(tmp_path),
        now=NOW, fetcher=lambda q: APPLE_SOURCE,
        narrator=lambda topic, abstract, question: {
            "text": raw_reply, "narrator": "pinned-rawrphos",
            "checkpoint_step": 50864, "edited": False,
            "release_asset_verified": True,
            "teacher_model": "smollm2:360m",
            "teacher_review_passed": False,
            "checkpoint_sha256": "a" * 64,
            "source_excerpt": APPLE_ABSTRACT,
        },
    )
    assert receipt["status"] == "narration_failed"
    entry = S._load_jsonl(ledger)[0]
    assert entry["zeref_narration"] == raw_reply
    assert entry["taught_row"] is None
    assert not rows.exists()
    assert S.verify_ledger([entry]) == (True, 1)


def test_native_narration_failure_does_not_blacklist_its_topic():
    failed = [{
        "status": "narration_failed",
        "topic": "moon",
        "ts": NOW.isoformat(),
        "narration_provenance": {"narrator": "pinned-rawrphos"},
    }]
    assert S.topic_failure_penalty(failed, "moon", NOW) == 0.0


def _pinned_failure(topic, when):
    return {
        "status": "narration_failed",
        "topic": topic,
        "ts": when.isoformat(),
        "narration_provenance": {"narrator": "pinned-rawrphos"},
    }


def test_pinned_narration_retries_are_bounded_then_count_toward_penalty():
    # Regression guard for the stuck blocker topic (2026-12-18/19): every
    # pinned narration failure was exempt, so penalty stayed 0.0 and the
    # same topic won every run. Free retries stay, but they are bounded.
    free = [_pinned_failure("blocker", NOW) for _ in range(S.PINNED_NARRATION_FREE_RETRIES)]
    assert S.topic_failure_penalty(free, "blocker", NOW) == 0.0
    exhausted = free + [_pinned_failure("blocker", NOW)]
    assert S.topic_failure_penalty(exhausted, "blocker", NOW) == 1.0
    assert S.topic_failure_penalty(exhausted, "blocker", NOW) >= S.TOPIC_FAILURE_BLACKLIST_THRESHOLD


def test_picker_moves_to_next_topic_after_pinned_retries_exhausted():
    turns = [
        {"user": "What is the blocker?", "assistant": "I don't know"},
        {"user": "What is the moon?", "assistant": "I don't know"},
    ]
    failed = [_pinned_failure("blocker", NOW) for _ in range(4)]
    picked = S.pick_question(turns, [], prior_entries=failed, now=NOW)
    assert picked is not None
    assert picked["topic"] == "moon"
    # The block decays: a week later the counted failures halve below the
    # threshold and the topic is studyable again.
    later = S.pick_question(turns[:1], [], prior_entries=failed,
                            now=NOW + timedelta(days=14))
    assert later is not None
    assert later["topic"] == "blocker"


def test_curiosity_picker_prefers_chooser_admission_at_equal_novelty(tmp_path):
    curiosity = tmp_path / "chooses.jsonl"
    records = [
        {
            "run_at_utc": "2026-12-18T05:54:12Z",
            "picks": [["lost", "frequent word"], ["cosmos", "frequent word"], ["passenger", "frequent word"]],
        },
        {"topic": "lost", "kept_for_lessons": False, "url": None},
        {"topic": "cosmos", "kept_for_lessons": False, "url": "https://simple.wikipedia.org/wiki/Universe"},
        {"topic": "passenger", "kept_for_lessons": True, "url": "https://en.wikipedia.org/wiki/Passenger"},
    ]
    curiosity.write_text("".join(json.dumps(row) + "\n" for row in records))
    picked = S.pick_curiosity_question(
        [curiosity], [], [],
        now=datetime(2026, 12, 19, tzinfo=timezone.utc))
    assert picked is not None
    assert picked["topic"] == "passenger"
    assert picked["trigger"] == "self_curiosity"


def test_curiosity_novel_topic_not_banned_by_reader_row_rejection(tmp_path):
    # Live proof 2026-12-21 run 50725197630: cosmos novelty 0.667 and
    # tabs novelty 1.0 were banned by kept_for_lessons=False (that flag
    # judges one reader row, not study source admission), the only
    # admitted curiosity topic was fully covered, and study skipped
    # covered_topic without narration ever running. Admission screens
    # downstream are unchanged.
    curiosity = tmp_path / "chooses.jsonl"
    records = [
        {
            "run_at_utc": "2026-12-20T21:55:55Z",
            "picks": [["cosmos", "frequent word"], ["kindness", "frequent word"]],
        },
        {"topic": "cosmos", "kept_for_lessons": False,
         "url": "https://simple.wikipedia.org/wiki/Universe"},
        {"topic": "kindness", "kept_for_lessons": True,
         "url": "https://en.wikipedia.org/wiki/Kindness"},
        # Duplicate later run must not erase an earlier admission.
        {"topic": "kindness", "kept_for_lessons": False, "url": None},
    ]
    curiosity.write_text("".join(json.dumps(row) + "\n" for row in records))
    lessons = [{"user": "What does kindness mean?",
                "assistant": "Kindness means being gentle and helpful."}] * 3
    picked = S.pick_curiosity_question(
        [curiosity], lessons, [],
        now=datetime(2026, 12, 21, tzinfo=timezone.utc))
    assert picked is not None
    assert picked["topic"] == "cosmos"
    assert picked["novelty"] == 1.0
    assert picked["chooser_kept_for_lessons"] is False


def test_study_picker_rejects_ambiguous_bare_topics_but_keeps_contextual_topics():
    assert not S.is_studyable_topic("bound")
    assert not S.is_studyable_topic("Banach")
    assert S.is_studyable_topic("Banach space")


def test_teacher_review_requires_an_exact_first_line_verdict():
    assert S._teacher_review_passed("PASS\nThe explanation is supported.") is True
    assert S._teacher_review_passed("pass\nSupported.") is True
    assert S._teacher_review_passed("Pass on the first line only when supported.") is False
    assert S._teacher_review_passed("PASS: supported") is False
    assert S._teacher_review_passed("FAIL\nUnsupported.") is False
    assert S._teacher_review_passed("") is False


def test_wikidata_fallback_rejects_a_surname_for_a_bare_concept_question():
    calls = []

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def opener(request, timeout):
        calls.append(request.full_url)
        if "duckduckgo.com" in request.full_url:
            return Response({"AbstractText": "", "AbstractSource": "", "AbstractURL": ""})
        if "en.wikipedia.org/w/api.php" in request.full_url:
            return Response({"query": {"search": [{"title": "Blocker"}]}})
        if "wikipedia.org/api/rest_v1" in request.full_url:
            return Response({"type": "standard", "extract": "Blocker is a family name.",
                             "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Blocker"}}})
        return Response({"search": [{"id": "Q16803045", "label": "Blocker",
                                      "description": "family name",
                                      "match": {"text": "Blocker"}}]})

    with pytest.raises(S.SearchError, match="no_open_abstract"):
        S.fetch_abstract("What is the blocker?", opener=opener)
    # Every lane rejects the surname: exact, Simple English, Wiktionary,
    # Wikidata, and search. Order changed, rejection did not.
    assert any("simple.wikipedia.org" in call for call in calls)
    assert any("wikidata.org/w/api.php" in call for call in calls)
    assert "en.wikipedia.org/w/api.php" in calls[-2]
    assert "page/summary/Blocker" in calls[-1]


def test_duckduckgo_surname_abstract_does_not_bypass_rejection():
    calls = []

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def opener(request, timeout):
        calls.append(request.full_url)
        if "duckduckgo.com" in request.full_url:
            return Response({
                "AbstractText": "Banach is a Polish-language surname.",
                "AbstractSource": "Wikipedia",
                "AbstractURL": "https://en.wikipedia.org/wiki/Banach",
            })
        if "en.wikipedia.org/w/api.php" in request.full_url:
            return Response({"query": {"search": [{"title": "Banach"}]}})
        if "wikipedia.org/api/rest_v1" in request.full_url:
            return Response({"type": "standard",
                             "extract": "Banach is an English surname.",
                             "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Banach"}}})
        return Response({"search": [{"id": "Q1", "label": "Banach",
                                      "description": "surname",
                                      "match": {"text": "Banach"}}]})

    with pytest.raises(S.SearchError, match="no_open_abstract"):
        S.fetch_abstract("What is banach?", opener=opener)
    assert "en.wikipedia.org/w/api.php" in calls[-2]
    assert "page/summary/Banach" in calls[-1]


def test_explicit_surname_question_is_allowed():
    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def opener(request, timeout):
        return Response({
            "AbstractText": "Banach is a Polish-language surname.",
            "AbstractSource": "Wikipedia",
            "AbstractURL": "https://en.wikipedia.org/wiki/Banach",
        })

    result = S.fetch_abstract("What surname is Banach?", opener=opener)
    assert result["url"] == "https://en.wikipedia.org/wiki/Banach"


def test_novelty_discounts_recent_studied_topic_and_decays_back():
    prior = [{"status": "studied", "topic": "moon", "ts": NOW.isoformat()}]
    fresh = S.topic_novelty("moon", [], prior, NOW)
    later = S.topic_novelty("moon", [], prior, NOW + timedelta(days=30))
    assert fresh["coverage_gap"] == 1.0
    assert fresh["familiarity"] == 1.0
    assert fresh["novelty"] == 0.5
    assert later["familiarity"] == 0.5
    assert later["novelty"] > fresh["novelty"]


def test_novelty_recognizes_related_topic_family():
    prior = [{"status": "search_failed:no_open_abstract", "topic": "assume",
              "ts": NOW.isoformat()}]
    receipt = S.topic_novelty("assumed", [], prior, NOW)
    assert receipt["nearest_prior_topic"] == "assume"
    assert receipt["nearest_prior_similarity"] > 0.5
    assert receipt["familiarity"] > 0.0
    assert receipt["novelty"] < 1.0


def test_picker_uses_novelty_not_alphabetical_order():
    turns = [
        {"user": "What is the apple?", "assistant": "I don't know"},
        {"user": "What is the zebra?", "assistant": "I don't know"},
    ]
    prior = [{"status": "studied", "topic": "apple", "ts": NOW.isoformat()}]
    picked = S.pick_question(
        turns, [], prior_questions=["What is the apple?"],
        prior_entries=prior, now=NOW,
    )
    assert picked is not None
    assert picked["topic"] == "zebra"
    assert picked["novelty"] == 1.0
    assert picked["novelty_receipt"]["schema"] == "zeref-novelty/v2"


def test_curiosity_picker_ranks_by_novelty_before_recency(tmp_path):
    curiosity = tmp_path / "chooses.jsonl"
    records = [
        {"run_at_utc": "2026-11-20T00:00:00Z", "picks": [["zebra", "older"]]},
        {"run_at_utc": "2026-11-22T00:00:00Z", "picks": [["apple", "newer"]]},
    ]
    curiosity.write_text("".join(json.dumps(row) + "\n" for row in records))
    prior = [{"status": "studied", "topic": "apple", "ts": NOW.isoformat()}]
    picked = S.pick_curiosity_question(
        [curiosity], [], ["What is the apple?"], prior_entries=prior, now=NOW,
    )
    assert picked is not None
    assert picked["topic"] == "zebra"
    assert picked["score"] == picked["novelty"] == 1.0


def test_run_receipts_novelty_in_receipt_and_hash_chained_ledger(tmp_path):
    turns = [{"user": "What is the apple?", "assistant": "I don't know"}]
    receipt, ledger, _ = _run(tmp_path, turns, fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "studied"
    assert receipt["novelty"] == 1.0
    assert receipt["coverage_gap"] == 1.0
    assert receipt["familiarity"] == 0.0
    entry = S._load_jsonl(ledger)[0]
    assert entry["novelty"]["schema"] == "zeref-novelty/v2"
    assert entry["novelty"]["novelty"] == 1.0
    assert S.verify_ledger([entry]) == (True, 1)

def _search_response_class():
    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    return Response


def test_wikipedia_search_fallback_resolves_ordinary_question_phrasing():
    calls = []
    Response = _search_response_class()

    def opener(request, timeout):
        calls.append(request.full_url)
        if "duckduckgo.com" in request.full_url:
            return Response({"AbstractText": "", "AbstractSource": "", "AbstractURL": ""})
        if "en.wikipedia.org/w/api.php" in request.full_url:
            return Response({"query": {"search": [{"title": "Alternation"}]}})
        return Response({
            "type": "standard",
            "extract": "Alternation is a repeated change between different states.",
            "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Alternation"}},
        })

    result = S.fetch_abstract("How does alternating work?", opener=opener)
    assert len(calls) == 3
    assert "duckduckgo.com" in calls[0]
    assert "en.wikipedia.org/w/api.php" in calls[1]
    assert "page/summary/Alternation" in calls[2]
    assert result["source"] == "Wikipedia"
    assert result["license"] == "CC-BY-SA-4.0"
    assert result["url"] == "https://en.wikipedia.org/wiki/Alternation"


def test_wikipedia_search_fallback_resolves_topic_variant_after_exact_misses():
    calls = []
    Response = _search_response_class()

    def opener(request, timeout):
        calls.append(request.full_url)
        if "duckduckgo.com" in request.full_url:
            return Response({"AbstractText": "", "AbstractSource": "", "AbstractURL": ""})
        if "en.wikipedia.org/w/api.php" in request.full_url:
            return Response({"query": {"search": [
                {"title": "Alternating"}, {"title": "Alternation"}]}})
        if "page/summary/Alternating" in request.full_url:
            return Response({"type": "disambiguation",
                             "extract": "Alternating may refer to several things.",
                             "content_urls": {"desktop": {
                                 "page": "https://en.wikipedia.org/wiki/Alternating"}}})
        if "page/summary/Alternation" in request.full_url:
            return Response({
                "type": "standard",
                "extract": "Alternation is a repeated change between different states.",
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Alternation"}},
            })
        return Response({"search": []})

    result = S.fetch_abstract("What does alternating mean?", opener=opener)
    assert any("simple.wikipedia.org" in call for call in calls)
    assert any("wikidata.org/w/api.php" in call for call in calls)
    assert "en.wikipedia.org/w/api.php" in calls[-3]
    assert result["url"] == "https://en.wikipedia.org/wiki/Alternation"
    assert result["license"] == "CC-BY-SA-4.0"


def test_wikipedia_search_fallback_skips_surname_hit_for_bare_concept():
    Response = _search_response_class()

    def opener(request, timeout):
        if "duckduckgo.com" in request.full_url:
            return Response({"AbstractText": "", "AbstractSource": "", "AbstractURL": ""})
        if "en.wikipedia.org/w/api.php" in request.full_url:
            return Response({"query": {"search": [
                {"title": "Blocker"}, {"title": "Blocking"}]}})
        if "page/summary/Blocking" in request.full_url:
            return Response({
                "type": "standard",
                "extract": "Blocking is the act of stopping something from moving.",
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Blocking"}},
            })
        if "wikipedia.org/api/rest_v1" in request.full_url:
            return Response({"type": "standard", "extract": "Blocker is a family name.",
                             "content_urls": {"desktop": {
                                 "page": "https://en.wikipedia.org/wiki/Blocker"}}})
        return Response({"search": [{"id": "Q16803045", "label": "Blocker",
                                      "description": "family name",
                                      "match": {"text": "Blocker"}}]})

    result = S.fetch_abstract("What is the blocker?", opener=opener)
    assert result["url"] == "https://en.wikipedia.org/wiki/Blocking"
    assert "family name" not in result["abstract"]


def test_wikipedia_search_fallback_allows_explicit_surname_question():
    calls = []
    Response = _search_response_class()

    def opener(request, timeout):
        calls.append(request.full_url)
        if "duckduckgo.com" in request.full_url:
            return Response({"AbstractText": "", "AbstractSource": "", "AbstractURL": ""})
        if "en.wikipedia.org/w/api.php" in request.full_url:
            return Response({"query": {"search": [{"title": "Banach"}]}})
        return Response({
            "type": "standard",
            "extract": "Banach is a Polish-language surname.",
            "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Banach"}},
        })

    result = S.fetch_abstract("What surname is Banach?", opener=opener)
    assert len(calls) == 3
    assert "en.wikipedia.org/w/api.php" in calls[1]
    assert result["url"] == "https://en.wikipedia.org/wiki/Banach"


# ------------------------------------------------------- learning rate fix
# Ledger evidence 2026-12-19: 51 attempts, 5 studied, 25 no_open_abstract,
# 17 narration_failed. Retrieval and narration were the rate limit.

def test_topic_variants_dictionary_forms():
    assert S.topic_variants("assumed")[1] == "assume"
    assert S.topic_variants("analyzed")[1] == "analyze"
    assert "talk" in S.topic_variants("talked")
    assert "alternate" in S.topic_variants("alternating")
    assert "arise" in S.topic_variants("arising")
    assert S.topic_variants("bright") == ["bright"]
    assert S.topic_variants("12d core") == ["12d core"]


def test_contraction_fragments_are_not_topics():
    assert not S.is_studyable_topic("didn")
    assert not S.is_studyable_topic("doesn")
    assert S.is_studyable_topic("bright")


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_fetch_abstract_wiktionary_for_common_word():
    def opener(request, timeout=None):
        url = request.full_url
        if "duckduckgo" in url:
            return _FakeResponse({})
        if "en.wiktionary.org" in url:
            return _FakeResponse({"en": [{"partOfSpeech": "Adjective", "definitions": [
                {"definition": "Giving out or reflecting <b>a lot of light</b>."}]}]})
        raise OSError("no page")

    source = S.fetch_abstract("What is the bright?", opener=opener)
    assert source["source"] == "Wiktionary"
    assert source["license"] == "CC-BY-SA-4.0"
    assert "bright" in source["abstract"]
    assert "a lot of light" in source["abstract"]


def test_fetch_abstract_simple_english_before_search():
    def opener(request, timeout=None):
        url = request.full_url
        if "duckduckgo" in url:
            return _FakeResponse({})
        if "simple.wikipedia.org" in url:
            return _FakeResponse({
                "type": "standard",
                "extract": "Warm means having a medium amount of heat.",
                "content_urls": {"desktop": {"page": "https://simple.wikipedia.org/wiki/Warm"}},
            })
        raise OSError("no page")

    source = S.fetch_abstract("What is the warm?", opener=opener)
    assert source["source"] == "Simple English Wikipedia"
    assert source["url"].startswith("https://simple.wikipedia.org/wiki/")


def test_admission_before_selection_skips_sourceless_topic(tmp_path):
    # Newest turn ranks first on ties, so sourceless farrid is prechecked
    # first and must not burn the slot.
    turns = [
        {"user": "What is the apple?", "assistant": "I don't know"},
        {"user": "What is the farrid?", "assistant": "I don't know"},
    ]

    def fetcher(query):
        if "farrid" in query:
            raise S.SearchError("no_open_abstract")
        return dict(APPLE_SOURCE)

    receipt, ledger, rows = _run(tmp_path, turns, fetcher=fetcher)
    assert receipt["status"] == "studied"
    assert receipt["topic"] == "apple"
    precheck = {item["topic"]: item["admitted"] for item in receipt["source_precheck"]}
    assert precheck.get("farrid") is False
    assert precheck.get("apple") is True
    entries = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    assert len(entries) == 1
    assert entries[0]["status"] == "studied"


def test_namesake_person_lead_is_rejected():
    assert S._is_name_description(
        "Lot was a person in the biblical Book of Genesis.", "What is the lot?")
    assert not S._is_name_description(
        "Warm is the opposite of cool.", "What is the warm?")


def test_namesake_creative_work_lead_is_rejected():
    # Run 50550836040: remember resolved to a live album namesake.
    assert S._is_name_description(
        "Remember is the first live album by an American singer.",
        "What is the remember?")
    assert S._is_name_description(
        "Bound is a 1996 film directed by someone.", "What is the bound?")
    # Asking about the category itself stays allowed.
    assert not S._is_name_description(
        "An album is a collection of songs.", "What is the album?")
    assert not S._is_name_description(
        "Warm is the opposite of cool.", "What is the warm?")


def test_pinned_narration_retry_loop_receipts_attempts(monkeypatch):
    # Regression 2026-12-19 run 50538618376: narration_attempts referenced
    # an undefined attempts name, crashing study with an empty receipt.
    import types
    replies = iter(["gibberish zzz", "Bright means emitting much light and shining."])
    fake = types.ModuleType("zeref_talk_github")
    fake.load_pin = lambda: {}
    fake.verify_and_extract = lambda asset, pin, dest: dest
    prompts = []
    profiles = []
    temps = []
    def fake_talk(checkpoint, pin, history, prompt, identity, seed=0, threads=4, asset_verified=False, decoding_profile="chat", temperature_override=None, teacher_block=None, talk_rows_path=None):
        prompts.append(prompt)
        profiles.append(decoding_profile)
        temps.append(temperature_override)
        return {"zeref": next(replies), "step": 50864, "checkpoint_sha256": "x",
                "release_tag": "t", "release_asset_sha256": "y",
                "release_asset_verified": True, "decoding": {"seed": seed},
                "prompt_sha256": "z", "generated_tokens": 8, "seconds": 0.1,
                "edited": False}
    fake.talk = fake_talk
    monkeypatch.setitem(sys.modules, "zeref_talk_github", fake)
    # Invalid first reply spends no teacher review; PASS gates the valid one.
    reviews = iter(["teach notes", "PASS\nsupported"])
    monkeypatch.setattr(S, "_smollm_teacher", lambda prompt, model="smollm2:360m", **kw: next(reviews))
    out = S.narrate_with_pinned_zeref(
        "bright", "Bright means emitting much light.", "What is the bright?",
        Path("asset.tar.gz"))
    assert out["teacher_review_passed"] is True
    assert len(out["narration_attempts"]) == 2
    assert out["narration_attempts"][0]["teacher_review_passed"] is False
    assert out["narration_attempts"][1]["valid_narration"] is True
    # Simple question shape her lessons train, no meta instruction.
    assert prompts[0] == "What does bright mean?"
    assert "one short sentence" not in prompts[0]
    assert profiles == ["study", "study"]
    assert temps == [0.1, 0.35]
    assert S.NARRATION_ATTEMPTS == 12
    assert out["narration_attempts"][1]["temperature"] == 0.35


def test_zero_novelty_confusion_yields_to_novel_curiosity():
    ask = {"topic": "ask", "novelty": 0.0}
    moon = {"topic": "moon", "novelty": 0.5}
    assert S.prefer_novel_curiosity([ask], moon) == [moon, ask]


def test_novel_confusion_keeps_priority():
    moon = {"topic": "moon", "novelty": 0.5}
    ask = {"topic": "ask", "novelty": 0.0}
    assert S.prefer_novel_curiosity([moon], ask) == [moon]
    assert S.prefer_novel_curiosity([ask], None) == [ask]
    assert S.prefer_novel_curiosity([ask], {"topic": "ask", "novelty": 0.5}) == [ask]


def test_short_notes_bounds_mouth_prompt():
    long_notes = " ".join(
        f"Sentence {i} carries some teacher detail here." for i in range(30))
    short = S._short_notes(long_notes)
    assert len(short) <= 150
    assert short.startswith("Sentence 0")


def test_appetite_accepts_valid_pinned_narration_not_legacy_template():
    # Largest downstream break: Appetite rechecked pinned narration
    # with the legacy "The <topic> is ..." template, rejecting her
    # valid own-words reply and blocking Hebbian learning forever.
    import zeref_appetite_loop as A
    event = {
        "event_id": "abc", "question": "What is the bright?",
        "narration": "Bright means emitting much light and shining warmly.",
        "source": "https://en.wiktionary.org/wiki/bright",
        "source_label": "wiktionary", "license": "CC-BY-SA-4.0",
        "topic": "bright", "confusion": 1.0, "novelty": 0.5,
        "narrator": "pinned-rawrphos", "teacher_review_passed": True,
        "source_excerpt": "Emitting much light; visually dazzling.",
    }
    normalized = A.validate_study_event(event)
    assert normalized["novelty"] == 0.5
    no_pass = dict(event, teacher_review_passed=False)
    try:
        A.validate_study_event(no_pass)
        raise AssertionError("pinned narration without PASS admitted")
    except ValueError:
        pass


def test_selector_consumed_fingerprint_includes_novelty():
    # Selector fingerprint omitted novelty while Appetite included it,
    # so hash-only exactly-once missed novelty-bearing events.
    import hashlib
    import json as _json
    import zeref_select_study_event as SEL
    entry = {
        "status": "studied", "hash": "event1", "topic": "academy",
        "question": "What is the academy?",
        "source": "wikipedia",
        "source_url": "https://en.wikipedia.org/wiki/Academy",
        "license": "CC-BY-SA-4.0", "confusion_before": 1.0,
        "novelty": 0.5,
        "taught_row": {
            "label": "TAUGHT", "mode": "chat",
            "source": "zeref-self-study-taught",
            "user": "What is the academy?",
            "assistant": "The academy is an institution of tertiary education.",
            "origin": "https://en.wikipedia.org/wiki/Academy",
            "license": "CC-BY-SA-4.0"},
    }
    event = SEL._event_for_entry(entry)
    shape = {"event_id": "event1", "question": entry["question"],
             "narration": entry["taught_row"]["assistant"],
             "source": entry["source_url"], "license": "CC-BY-SA-4.0",
             "topic": "academy", "confusion": 1.0, "novelty": 0.5}
    fingerprint = hashlib.sha256(_json.dumps(
        shape, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")).hexdigest()
    assert SEL.select_event([entry], consumed_hashes=[fingerprint]) is None
    assert SEL.select_event([entry])["event_id"] == "event1"
    assert "narrator" not in event


def test_selector_consumed_fingerprint_novelty_receipt_dict():
    # Real ledger novelty is a receipt dict; Appetite fingerprints the
    # extracted float. Selector must mirror that or hash-only
    # exactly-once misses every fresh study event.
    import hashlib
    import json as _json
    import zeref_select_study_event as SEL
    entry = {
        "status": "studied", "hash": "event2", "topic": "academy",
        "question": "What is the academy?",
        "source": "wikipedia",
        "source_url": "https://en.wikipedia.org/wiki/Academy",
        "license": "CC-BY-SA-4.0", "confusion_before": 1.0,
        "novelty": {"schema": "zeref-novelty/v1", "novelty": 0.5,
                    "coverage_gap": 0.5, "familiarity": 0.0},
        "taught_row": {
            "label": "TAUGHT", "mode": "chat",
            "source": "zeref-self-study-taught",
            "user": "What is the academy?",
            "assistant": "The academy is an institution of tertiary education.",
            "origin": "https://en.wikipedia.org/wiki/Academy",
            "license": "CC-BY-SA-4.0"},
    }
    shape = {"event_id": "event2", "question": entry["question"],
             "narration": entry["taught_row"]["assistant"],
             "source": entry["source_url"], "license": "CC-BY-SA-4.0",
             "topic": "academy", "confusion": 1.0, "novelty": 0.5}
    fingerprint = hashlib.sha256(_json.dumps(
        shape, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")).hexdigest()
    assert SEL.select_event([entry], consumed_hashes=[fingerprint]) is None
    assert SEL.select_event([entry])["event_id"] == "event2"


def test_curiosity_picker_ignores_stale_archive_topics(tmp_path):
    # Live 2026-12-20: archive mining picked cour then crys, novelty
    # 1.0 stale fragments, narration_failed every attempt, while her
    # current chooser picks were common words.
    curiosity = tmp_path / "chooses.jsonl"
    records = [
        {"run_at_utc": "2026-10-31T00:00:00Z",
         "picks": [["crys", "stale fragment"]]},
        {"run_at_utc": "2026-11-22T00:00:00Z",
         "picks": [["stone", "current pick"]]},
    ]
    curiosity.write_text(
        "".join(json.dumps(row) + "\n" for row in records))
    picked = S.pick_curiosity_question(
        [curiosity], [], [], prior_entries=[], now=NOW)
    assert picked is not None
    assert picked["topic"] == "stone"


def test_namesake_band_with_are_is_rejected():
    assert S._is_name_description(
        "Crys are a Welsh heavy rock band from Resolven.",
        "What is the crys?")


def test_teacher_notes_ride_system_scaffold_not_user_turn():
    import zeref_talk_github as TG
    question, block = S.study_prompt(
        "forgive", "What is the forgive?",
        "Forgiveness is letting go of hurt.", 0)
    assert question == "What does forgive mean?"
    assert "TEACHER, not your voice" in block
    msgs, _ = TG.assemble_talk_messages([], question, teacher_block=block)
    assert msgs[-1] == {"role": "user", "content": question}
    assert any(m["role"] == "system" and "Forgiveness is letting go"
               in m["content"] for m in msgs)
    assert all("Forgiveness is letting go" not in m["content"]
               for m in msgs if m["role"] == "user")


def test_study_prompt_variants_all_grammatical_topic_in_user_turn():
    # Old variant 1 reused "What is the forgive?" and variant 2
    # duplicated variant 0; one third of attempts were a broken shape.
    forms = [S.study_prompt("forgive", "What is the forgive?",
                            "Forgiveness is letting go of hurt.", v)[0]
             for v in range(3)]
    assert forms == ["What does forgive mean?",
                     "What is forgive?",
                     "Tell me what forgive means."]
    assert len(set(forms)) == 3


def test_short_notes_first_clause_only():
    notes = ("Forgiveness is the intentional and voluntary process by "
             "which one who has felt wronged changes their feelings "
             "towards the offender (a long parenthetical aside here), "
             "and overcomes the impact of the offense. More follows.")
    short = S._short_notes(notes)
    assert len(short) <= 150
    assert "parenthetical" not in short
    assert "More follows" not in short


def test_extra_lesson_rows_count_as_coverage(tmp_path):
    # A word admitted as a clean Talk/dictionary lesson is coverage.
    # Study used to read only lessons-006 and burned slots on forgive.
    extra = tmp_path / "talk-lessons.jsonl"
    extra.write_text(json.dumps({
        "user": "What does forgive mean?",
        "assistant": "Forgive means to pardon."}) + "\n")
    rows = S._load_lessons(extra)
    assert S.coverage_gap("forgive", rows) < 1.0
    assert S.topic_novelty("forgive", rows, [], NOW)["novelty"] < 1.0


def test_single_word_source_prefers_simple_and_wiktionary():
    # Exact enwiki for a verb resolves to a dense concept article the
    # pinned mouth could not narrate; Wiktionary is one short sentence.
    calls = []
    def opener(request, timeout=0):
        url = request.full_url
        calls.append(url)
        class Resp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                if "en.wiktionary.org" in url:
                    return json.dumps({"en": [{
                        "partOfSpeech": "Verb",
                        "definitions": [{"definition":
                                         "To pardon (someone)."}]}]}
                    ).encode()
                if "simple.wikipedia.org" in url:
                    return json.dumps({"type": "missing"}).encode()
                return json.dumps({"AbstractText": "",
                                   "AbstractSource": "",
                                   "AbstractURL": ""}).encode()
        return Resp()
    source = S.fetch_abstract("What does forgive mean?", opener=opener)
    assert source["source"] == "Wiktionary"
    assert not any("en.wikipedia.org/api" in call for call in calls)


def test_wiktionary_symbol_sense_is_not_a_meaning():
    # Live proof 2026-12-21 run 50727017188: topic tabs admitted
    # "ISO 639-3 language code for Tabasaran" (Symbol sense) as its
    # definition; narration failed 12/12, topic token absent. The
    # dictionary shelf already skips Symbol and Proper noun senses.
    def opener(request, timeout=0):
        url = request.full_url
        class Resp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                if "en.wiktionary.org" in url and url.endswith("/tabs"):
                    return json.dumps({"en": [
                        {"partOfSpeech": "Noun", "definitions": [
                            {"definition": "plural of tab"}]},
                        {"partOfSpeech": "Symbol", "definitions": [
                            {"definition":
                             "ISO 639-3 language code for Tabasaran."}]},
                    ]}).encode()
                if "en.wiktionary.org" in url:
                    return json.dumps({"en": [{
                        "partOfSpeech": "Noun",
                        "definitions": [{"definition":
                            "A small flat piece used to mark a place."}]}]}
                    ).encode()
                return json.dumps({"AbstractText": "",
                                   "AbstractSource": "",
                                   "AbstractURL": ""}).encode()
        return Resp()
    source = S.fetch_abstract("What does tabs mean?", opener=opener)
    assert source["source"] == "Wiktionary"
    assert "Tabasaran" not in source["abstract"]
    assert "small flat piece" in source["abstract"]


def test_covered_topic_skips_without_ledger_write(tmp_path):
    # Ask burned three slots after its definition lesson was admitted.
    lessons = [{"user": "What does ask mean?",
                "assistant": "Ask means to request or petition."}] * 3
    turns = [{"user": "What does ask mean?",
              "assistant": "I don't know"}]
    receipt, ledger, rows = _run(
        tmp_path, turns, lessons=lessons,
        fetcher=lambda q: APPLE_SOURCE)
    assert receipt["status"] == "skipped:covered_topic"
    assert receipt["topic"] == "ask"
    assert not ledger.exists() or ledger.read_text() == ""




def test_bare_definition_refuses_unrelated_search_list_or_biography():
    Response = _search_response_class()
    def opener(request, timeout):
        url = request.full_url
        if "duckduckgo.com" in url:
            return Response({"AbstractText": "An annotated list of characters.",
                "AbstractSource": "Wikipedia", "AbstractURL":
                "https://en.wikipedia.org/wiki/List_of_characters_in_animation"})
        if "en.wikipedia.org/w/api.php" in url:
            return Response({"query": {"search": [{"title": "List of characters in animation"},
                                                    {"title": "Bella Thorne"}]}})
        if "page/summary/" in url:
            return Response({"type": "standard", "extract": "An unrelated article about a public person.",
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Bella_Thorne"}}})
        return Response({"search": []})
    for topic in ("moonberry", "thorne"):
        with pytest.raises(S.SearchError, match="no_open_abstract"):
            S.fetch_abstract(f"What does {topic} mean?", opener=opener)
    assert S._definition_title_matches("What does alternating mean?", "https://en.wikipedia.org/wiki/Alternation")
    assert S._definition_title_matches("What does apple mean?", "https://en.wikipedia.org/wiki/Apple_(fruit)")


def test_teacher_recovery_candidate_caterpillar_is_source_grounded():
    candidate = S.teacher_recovery_candidate(
        "caterpillar",
        "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
        "Caterpillar: The larva of a butterfly or moth, feeding on leaves.",
    )
    assert candidate == (
        "The caterpillar is the larva of a butterfly or moth.",
        "deterministic-source-template",
    )


def test_teacher_recovery_candidate_rejects_meta_and_ungrounded_text():
    # The deterministic source template is grounded even when teacher prose
    # is bad; teacher review still decides admission in the full path.
    assert S.teacher_recovery_candidate(
        "caterpillar",
        "The word caterpillar means The larva of a butterfly or moth.",
        "Caterpillar: door checks names_herself grounded facts.",
    )[0] == "The caterpillar is the larva of a butterfly or moth."
    assert S.teacher_recovery_candidate(
        "caterpillar",
        "Insects change form during life.",
        "Caterpillar: A purple engine for crossing oceans.",
    ) is None


def test_pinned_failure_recovers_screened_teacher_lesson(monkeypatch):
    import types
    fake = types.ModuleType("zeref_talk_github")
    fake.load_pin = lambda: {}
    fake.verify_and_extract = lambda asset, pin, dest: dest
    def fake_talk(checkpoint, pin, history, prompt, identity, seed=0, threads=4,
                  asset_verified=False, decoding_profile="chat",
                  temperature_override=None, teacher_block=None,
                  talk_rows_path=None):
        return {"zeref": " It's a flower.", "step": 56624,
                "checkpoint_sha256": "a" * 64,
                "release_tag": "zeref-006-cycle-120-430222b06b82",
                "release_asset_sha256": "b" * 64,
                "release_asset_verified": True, "decoding": {"seed": seed},
                "prompt_sha256": "c" * 64, "generated_tokens": 6,
                "seconds": 0.1, "edited": False}
    fake.talk = fake_talk
    monkeypatch.setitem(sys.modules, "zeref_talk_github", fake)
    teacher_replies = iter([
        "Caterpillar: The larva of a butterfly or moth, feeding on leaves.",
        "PASS\nThe recovery lesson is supported by the source.",
    ])
    monkeypatch.setattr(
        S, "_smollm_teacher",
        lambda prompt, model="smollm2:360m", **kw: next(teacher_replies))
    out = S.narrate_with_pinned_zeref(
        "caterpillar",
        "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
        "What does caterpillar mean?",
        Path("asset.tar.gz"),
    )
    assert out["narrator"] == "teacher-recovery"
    assert out["speaker_label"] == "TEACHER_NOT_BEAST_VOICE"
    assert out["text"] == "The caterpillar is the larva of a butterfly or moth."
    assert out["zeref_attempt_text"] == " It's a flower."
    assert len(out["narration_attempts"]) == 12
    assert all(not a["valid_narration"] for a in out["narration_attempts"])
    assert out["recovery"]["candidate_admitted"] is True
    assert out["recovery"]["corrective_copy_examples"][0]["assistant"] == "caterpillar."


def test_teacher_recovery_row_lands_without_rewriting_zeref_attempt(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    turns = _talk(tmp_path, [{"user": "What does caterpillar mean?",
                              "assistant": "I don't know"}])
    source = {
        "abstract": "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
        "url": "https://en.wiktionary.org/wiki/caterpillar",
        "source": "Wiktionary",
        "license": "CC-BY-SA-4.0",
    }
    answer = "The caterpillar is the larva of a butterfly or moth."
    provenance = {
        "text": answer,
        "zeref_attempt_text": " It's a flower.",
        "narrator": "teacher-recovery",
        "speaker_label": "TEACHER_NOT_BEAST_VOICE",
        "teacher_model": "smollm2:360m",
        "teacher_reply": "Caterpillar: The larva of a butterfly or moth, feeding on leaves.",
        "teacher_review": "PASS\nSupported.",
        "teacher_review_passed": True,
        "source_excerpt": source["abstract"],
        "narration_attempts": [{"attempt": 1, "reply": " It's a flower.",
                                "valid_narration": False,
                                "teacher_review_passed": False}],
        "recovery": {
            "reason": "pinned_narration_failed",
            "speaker_label": "TEACHER_NOT_BEAST_VOICE",
            "method": "deterministic-source-template",
            "candidate": answer,
            "candidate_sha256": hashlib.sha256(answer.encode()).hexdigest(),
            "candidate_admitted": True,
        },
        "edited": False,
    }
    receipt = S.run(
        ledger, rows, [turns], _lessons(tmp_path), _screen_file(tmp_path),
        now=NOW, fetcher=lambda q: source,
        narrator=lambda topic, abstract, question: provenance,
    )
    assert receipt["status"] == "studied"
    assert receipt["recovery"] is True
    entry = S._load_jsonl(ledger)[0]
    row = S._load_jsonl(rows)[0]
    assert entry["zeref_narration"] == " It's a flower."
    assert row["assistant"] == answer
    assert row["narrator"] == "teacher-recovery"
    assert row["speaker_label"] == "TEACHER_NOT_BEAST_VOICE"
    assert S.verify_ledger([entry]) == (True, 1)


def test_forced_corrective_topic_still_uses_all_study_screens(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    source = {
        "abstract": "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
        "url": "https://en.wiktionary.org/wiki/caterpillar",
        "source": "Wiktionary",
        "license": "CC-BY-SA-4.0",
    }
    receipt = S.run(
        ledger, rows, [], _lessons(tmp_path), _screen_file(tmp_path),
        now=NOW, fetcher=lambda q: source, forced_topic="caterpillar",
        narrator=lambda topic, abstract, question: {
            "text": "The caterpillar is the larva of a butterfly or moth.",
            "narrator": "pinned-rawrphos",
            "teacher_review_passed": True,
        },
    )
    assert receipt["status"] == "studied"
    assert receipt["study_trigger"] == "corrective_education"
    assert S._load_jsonl(rows)[0]["user"] == "What does caterpillar mean?"



def test_deterministic_source_entailment_reviews_extractive_candidate():
    assert S.deterministic_source_entailment(
        "caterpillar",
        "The caterpillar is the larva of a butterfly or moth.",
        "The word caterpillar means The larva of a butterfly or moth ; leafworm.")
    assert not S.deterministic_source_entailment(
        "caterpillar",
        "The caterpillar is a purple engine for crossing oceans.",
        "The word caterpillar means The larva of a butterfly or moth ; leafworm.")
    passed, teacher, deterministic, basis = S.recovery_review_decision(
        "caterpillar",
        "The caterpillar is the larva of a butterfly or moth.",
        "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
        "deterministic-source-template", "FAIL")
    assert not passed and deterministic and not teacher
    assert basis == "rejected"
    # Bag-of-words membership cannot prove an ordered definition or negation.
    assert not S.deterministic_source_entailment(
        "caterpillar", "The caterpillar is the butterfly of a larva or moth.",
        "The word caterpillar means The larva of a butterfly or moth ; leafworm.")
    assert not S.deterministic_source_entailment(
        "caterpillar", "The caterpillar is the larva of a butterfly or moth.",
        "The word caterpillar means not the larva of a butterfly or moth ; leafworm.")


def test_definition_topic_is_not_its_instruction_word():
    assert S.candidate_topics("What does ask mean?") == ["ask"]
    assert S.candidate_topics("What is a cat?") == ["cat"]
    assert S.candidate_topics("What is a 54d state?") == ["54d state"]
    assert S.candidate_topics("What does name@example.org mean?") == []


def test_incidental_mentions_are_not_topic_education():
    rows = [{"user": f"Can you make call number {i}?", "assistant": "I can call someone later."} for i in range(126)]
    assert S.coverage_receipt("call", rows) == {"gap": 1.0, "direct_definition": False, "targeted_distinct": 0}
    picked = S.pick_question([{"user":"What does call mean?","assistant":"I don't know"}], rows)
    assert picked["topic"] == "call" and picked["novelty"] == 1.0
    assert picked["novelty_receipt"]["coverage_method"] == "focused-distinct-v2"
    assert S.coverage_gap("call", rows+[{"user":"What does call mean?","assistant":"Call means to summon or contact someone."}]) == 0.0


def test_coverage_separates_topic_subject_duplicates_and_false_reply():
    rows = [{"user":"The moon is a satellite.", "assistant":"The moon is a satellite of Earth."}]*20
    coverage = S.coverage_receipt("moon", rows)
    assert coverage["targeted_distinct"] == 1 and not coverage["direct_definition"]
    assert abs(coverage["gap"] - 2/3) < 1e-8
    assert S.coverage_gap("moon", [{"user":"What is the moon?", "assistant":"I don't know what moon is."}]) == 1.0
    assert S.coverage_gap("cat", [{"user":"What is a cat?", "assistant":"A cat is a domestic mammal."}]) == 0.0
    assert S.coverage_gap("cat", [{"user":"What is a cat?", "assistant":"A category is a class of things."}]) == 1.0


def test_actual_call_failure_recovers_verb_not_noun_candidate():
    # Recorded run 52892387923: native 0/12; source and teacher text
    # passed topic selection, but every prior candidate was rejected.
    source = "The word call means To reach out with one's voice . To request , summon , or beckon."
    teacher = "The word call means to reach out with one's voice to request, summon, or beckon."
    answer, method = S.teacher_recovery_candidate("call", source, teacher)
    assert answer == "To call is to reach out with one's voice."
    assert method == "deterministic-source-verb-template"
    assert S.is_valid_zeref_narration("call", answer, source)
    assert S._verbatim_run(answer, source) is None
    assert S.usable_recovery_definition("call", answer, source)
    assert not S.recovery_review_decision("call", answer, source, method, "FAIL")[0]
    assert not S.recovery_review_decision("call", answer, source, method, "PASS maybe")[0]
    assert S.recovery_review_decision("call", answer, source, method, "PASS")[0]


def test_verb_recovery_preserves_negation_and_never_truncates_long_gloss():
    source = "The word abstain means To not take part in a vote."
    assert S._verb_source_template("abstain", source) == "To abstain is to not take part in a vote."
    assert S._verb_source_template("call", "A cat is an animal.") is None
    assert S._verb_source_template("call", "The word call means A telephone conversation.") is None
    long_source = "The word call means To reach out with a voice to request another person to provide help."
    candidate = S._verb_source_template("call", long_source)
    assert candidate == "To call is to reach out with a voice to request another person to provide help."
    assert S._verbatim_run(candidate, long_source) is not None
    assert S.teacher_recovery_candidate("call", long_source, "") is None
