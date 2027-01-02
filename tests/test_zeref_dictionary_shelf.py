import sys
import json
import hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from zeref_dictionary_shelf import (  # noqa: E402
    admit_dictionary_candidates, consume_audited_continuation,
    coverage_gap, ingest_wordlist, lesson_candidate, load_entries,
    novelty, select_wiktionary_sense, shelf_counts, validate_entry,
    whole_set_coverage)
from zeref_talk_teacher import validate_talk_lesson_row  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = ROOT / "evidence" / "zeref-dictionary-shelf" / "entries.jsonl"


def _heb(state, dyn, text, step):
    return {"receipt": {"applied": True, "weight_delta_norm": 0.01,
                        "step": step},
            "state": {"weights": [], "state12": [0] * 12, "step": step}}


def test_tranche_counts_honest():
    # Tranche 1 was 24; tranches 2, 3, 4, and 5 each added the
    # bounded 100 on 2026-12-20, tranches 6, 7, and 8 each added
    # 100 on 2026-12-21, tranche 9 added 400 on 2026-12-21 under
    # the raised ingest cap of 500 per run, tranche 10 added 118
    # hand-audited everyday entries on 2026-12-21 night (176 audited,
    # 58 skipped no-fit rather than taught wrong), tranche 11 added
    # 133 everyday entries on 2026-12-22 (182 audited, 49 skipped),
    # tranche 12 added 137 everyday entries on 2026-12-22 (192
    # audited, 55 skipped no-fit rather than taught wrong), tranche 13
    # added 231 everyday entries on 2026-12-22 (320 audited, 89 skipped), tranche 14
    # added 129 everyday entries on 2026-12-23 (180 audited, 51 skipped),
    # tranche 15 added 500 entries on 2026-12-27 at the ingest cap
    # (900 frequency-ordered candidates audited, 251 skipped after
    # hand audit, 49 no valid definition, 100 audited good held
    # for the next tranche).
    entries = load_entries(ENTRIES)
    counts = shelf_counts(entries)
    manifest = json.loads(ENTRIES.with_name("manifest.json").read_text())
    assert counts["entries"] == manifest["entries"] >= 2788
    assert counts["invalid"] == manifest["invalid"] == 0
    assert counts["by_license"] == manifest["by_license"] == {
        "CC-BY-SA-4.0": counts["entries"]}
    words = [e["word"] for e in entries]
    assert len(words) == len(set(words))
    by_word = {e["word"]: e["definition"] for e in entries}
    assert "tool used for cutting" in by_word["scissors"]
    assert "vehicle carrying" in by_word["train"]
    assert "washing hair" in by_word["shampoo"]
    assert counts["whole_dictionary_ingested"] is False
    assert counts["lifetime_ceiling"] is None
    for entry in entries:
        assert validate_entry(entry)
        assert entry["source_url"].startswith(
            "https://en.wiktionary.org/wiki/")


def test_novelty_coverage_law():
    assert coverage_gap("bright", {}) == 1.0
    assert novelty("bright", {}) == 1.0
    assert novelty("bright", {"bright": 3}) < novelty("bright", {})


def test_bounded_admission_exactly_once_and_progression():
    entries = load_entries(ENTRIES)
    result = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        hebbian_fn=_heb, cap=2)
    assert len(result["admitted"]) == 2
    for item in result["admitted"]:
        assert validate_talk_lesson_row(item["row"])
        assert item["row"]["license"] == "CC-BY-SA-4.0"
        assert item["row"]["provenance"]["dictionary_source_url"]
        assert item["hebbian"]["weight_delta_norm"] > 0
    ledger = [{"turn_id": a["turn_id"], "lesson_hash": a["lesson_hash"]}
              for a in result["admitted"]]
    nxt = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        ledger_entries=ledger, hebbian_fn=_heb, cap=2)
    assert len(nxt["admitted"]) == 2
    assert {a["word"] for a in nxt["admitted"]}.isdisjoint(
        {a["word"] for a in result["admitted"]})


def test_ingest_bounded_and_exactly_once():
    def fetch(word):
        return {"word": word, "part_of_speech": "Noun",
                "definition": "A test definition with enough words here.",
                "source": "wiktionary",
                "source_url": "https://en.wiktionary.org/wiki/" + word,
                "license": "CC-BY-SA-4.0"}
    result = ingest_wordlist(
        ["alpha", "beta", "gamma"], [], cap=2, fetcher=fetch)
    assert len(result["added"]) == 2
    again = ingest_wordlist(
        ["alpha", "beta", "gamma"], result["added"], cap=2,
        fetcher=fetch)
    assert [e["word"] for e in again["added"]] == ["gamma"]


def test_lesson_candidate_shape():
    entry = {"word": "bright", "part_of_speech": "Adjective",
             "definition": "Emitting much light.",
             "source": "wiktionary",
             "source_url": "https://en.wiktionary.org/wiki/bright",
             "license": "CC-BY-SA-4.0"}
    candidate = lesson_candidate(entry)
    assert candidate["lesson"] == "Bright means emitting much light."
    assert candidate["topic"] == "meaning of bright"


def test_corpus_taught_rows_train_verbatim():
    # persona_style truncates to two sentences and would cut "Rawr."
    # off the identity lesson after admission screened the full text.
    corpus = (ROOT / "scripts" / "zeref_chat_corpus.py").read_text()
    assert "evidence/zeref-talk-lessons/dialogue.jsonl" in corpus
    assert "Validated TAUGHT rows train verbatim" in corpus


def test_rejected_word_tombstone_unblocks_shelf():
    entries = load_entries(ENTRIES)
    first = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "FAIL\nno",
        hebbian_fn=_heb, cap=2)
    assert first["admitted"] == []
    assert first["rejected"]
    tombstones = [{
        "turn_id": "dictionary-rejected-v2:" + r["fingerprint"],
        "lesson_hash": r["lesson_hash"], "status": "rejected"}
        for r in first["rejected"]]
    nxt = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        ledger_entries=tombstones, hebbian_fn=_heb, cap=2)
    assert len(nxt["admitted"]) == 2
    assert {a["word"] for a in nxt["admitted"]}.isdisjoint(
        {r["word"] for r in first["rejected"]})


def test_review_echo_retries_then_pass_admits():
    # Live 2026-12-20: teacher echoed the lesson instead of a verdict
    # in most attempts. Echo is format failure, not FAIL.
    entries = load_entries(ENTRIES)
    replies = iter(["Answer means a response or reply.", "PASS\nok",
                    "PASS\nok"])
    result = admit_dictionary_candidates(
        entries, teacher=lambda prompt: next(replies),
        hebbian_fn=_heb, cap=2)
    assert len(result["admitted"]) == 2
    assert result["admitted"][0]["teacher_review_attempts"] == 2


def test_review_format_failure_does_not_tombstone_at_once():
    entries = load_entries(ENTRIES)
    result = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "echo with no verdict",
        hebbian_fn=_heb, cap=2)
    assert result["admitted"] == []
    assert result["rejected"]
    assert all(r["status"] == "rejected:review_format"
               for r in result["rejected"])
    assert all(r["teacher_review_attempts"] == 3
               for r in result["rejected"])
    # One prior format cycle: still retryable. Two: shelf unblocks.
    one = [{"turn_id": "dictionary-review-format:" + r["fingerprint"]}
           for r in result["rejected"]]
    retry = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        ledger_entries=one, hebbian_fn=_heb, cap=2)
    assert len(retry["admitted"]) == 2
    two = one + one
    nxt = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        ledger_entries=two, hebbian_fn=_heb, cap=2)
    assert len(nxt["admitted"]) == 2
    assert {a["word"] for a in nxt["admitted"]}.isdisjoint(
        {r["word"] for r in result["rejected"]})


def test_legacy_echo_tombstone_gets_one_honest_retry():
    # Tranche 1 live: 4 admitted, 20 echo rejections tombstoned
    # before format retry existed. Legacy tombstones do not block;
    # admitted lesson hashes still block exactly once.
    entries = load_entries(ENTRIES)
    first = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "FAIL\nno",
        hebbian_fn=_heb, cap=2)
    legacy = [{"turn_id": "dictionary-rejected:" + r["fingerprint"],
               "lesson_hash": r["lesson_hash"], "status": "rejected"}
              for r in first["rejected"]]
    retry = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        ledger_entries=legacy, hebbian_fn=_heb, cap=2)
    assert len(retry["admitted"]) == 2
    assert {a["word"] for a in retry["admitted"]} == \
        {r["word"] for r in first["rejected"][:2]}


def test_long_definition_lesson_shape_short_clause():
    # Long definitions made the teacher echo instead of judging.
    # The lesson keeps a short complete clause; the full definition
    # stays on the shelf for the review prompt.
    entry = {"word": "warm", "part_of_speech": "Adjective",
             "definition": "Of a somewhat high temperature, often but "
                           "not always connoting that the high "
                           "temperature is pleasant rather than "
                           "uncomfortable.",
             "source": "wiktionary",
             "source_url": "https://en.wiktionary.org/wiki/warm",
             "license": "CC-BY-SA-4.0"}
    candidate = lesson_candidate(entry)
    assert candidate["lesson"] == \
        "Warm means of a somewhat high temperature."


def test_every_shelf_lesson_passes_quality_screen():
    from zeref_talk_teacher import lesson_quality_ok
    for entry in load_entries(ENTRIES):
        candidate = lesson_candidate(entry)
        ok, reason = lesson_quality_ok(
            {k: candidate[k] for k in ("topic", "question", "lesson")},
            candidate["question"])
        assert ok, (entry["word"], reason, candidate["lesson"])


def test_quality_rejection_retries_bounded_not_fail_tombstone():
    # A quality rejection is lesson shape, not a teacher FAIL verdict.
    entries = load_entries(ENTRIES)
    first = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        hebbian_fn=_heb, cap=2)
    quality = [{"turn_id": "dictionary-quality:" + a["fingerprint"]}
               for a in first["admitted"]]
    retry = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        ledger_entries=quality, hebbian_fn=_heb, cap=2)
    assert {a["word"] for a in retry["admitted"]} == \
        {a["word"] for a in first["admitted"]}
    blocked = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        ledger_entries=quality + quality, hebbian_fn=_heb, cap=2)
    assert {a["word"] for a in blocked["admitted"]}.isdisjoint(
        {a["word"] for a in first["admitted"]})


def test_seen_counts_from_admitted_rows_rank_novelty():
    entries = load_entries(ENTRIES)
    first = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        hebbian_fn=_heb, cap=2)
    rows = [a["row"] for a in first["admitted"]]
    nxt = admit_dictionary_candidates(
        entries, teacher=lambda prompt: "PASS\nok",
        existing_rows=rows, hebbian_fn=_heb, cap=2)
    assert {a["word"] for a in nxt["admitted"]}.isdisjoint(
        {a["word"] for a in first["admitted"]})


def _payload(*definitions, pos="Noun"):
    return {"en": [{"partOfSpeech": pos,
                    "definitions": [{"definition": d}
                                    for d in definitions]}]}


def test_semantic_fit_scissors_long_first_sense_not_dogfighting():
    # The cutting-tool sense is 33 words: too long for shelf shape,
    # so first-valid fell through to the dogfighting maneuver.
    result = select_wiktionary_sense("scissors", _payload(
        "A tool used for cutting thin material, consisting of two "
        "crossing blades attached at a pivot point in such a way "
        "that the blades slide across each other when the handles "
        "are closed.",
        "A type of defensive maneuver in dogfighting, involving "
        "repeatedly turning one's aircraft towards that of the "
        "attacker in order to force them to overshoot."))
    assert result["entry"]["definition"] == \
        "A tool used for cutting thin material."
    assert any("dogfighting" in d["definition"]
               for d in result["deferred"])


def test_semantic_fit_train_not_dress_portion():
    result = select_wiktionary_sense("train", _payload(
        "Elongated or trailing portion. The elongated back portion "
        "of a dress or skirt, which drags along the ground.",
        "A mechanical vehicle carrying a large number of "
        "passengers and freight along a designated track or path, "
        "typically on rails."))
    assert "vehicle carrying" in result["entry"]["definition"]
    assert any(d["reason"] == "not_the_everyday_sense"
               for d in result["deferred"])


def test_semantic_fit_shampoo_not_massage():
    result = select_wiktionary_sense("shampoo", _payload(
        "A traditional Indian and Persian body massage given after "
        "pouring warm water over the body and rubbing it with "
        "extracts from herbs.",
        "A commercial liquid soaplike product for washing hair or "
        "other fibers, such as carpets."))
    assert "washing hair" in result["entry"]["definition"]


def test_semantic_fit_skips_word_without_everyday_sense():
    # Boots has no footwear sense in the payload (plural form,
    # servant, slang): skip the word, never teach a wrong meaning.
    result = select_wiktionary_sense("boots", _payload(
        "plural of boot",
        "A servant at a hotel who cleans and blacks the boots "
        "and shoes."))
    assert result["entry"] is None
    assert result["deferred"]


def test_semantic_fit_niche_sense_deferred_with_reason():
    result = select_wiktionary_sense("gadget", _payload(
        "A type of defensive maneuver in dogfighting used by "
        "pilots in training exercises.",
        "A small mechanical device or tool."))
    assert result["entry"]["definition"] == \
        "A small mechanical device or tool."
    assert any(d["reason"].startswith("niche_sense")
               for d in result["deferred"])



def test_whole_set_coverage_counter_and_caps():
    from zeref_dictionary_shelf import (
        DEFAULT_INGEST_CAP, DEFAULT_LESSON_CAP, WHOLE_SET_TOTAL,
        whole_set_coverage)
    assert DEFAULT_INGEST_CAP == 500
    assert DEFAULT_LESSON_CAP == 6
    whole = (ROOT / "evidence" / "zeref-dictionary-shelf"
             / "whole-set-wordlist.txt").read_text().split()
    assert len(whole) == WHOLE_SET_TOTAL == 38757
    assert len(set(whole)) == len(whole)
    entries = load_entries(ENTRIES)
    skipped = [line.split('"word": "')[1].split('"')[0] for line in
               (ROOT / "evidence" / "zeref-dictionary-shelf"
                / "skipped-no-fit.jsonl").read_text().splitlines()
               if line.strip()]
    from zeref_dictionary_shelf import dictionary_denylist
    assert len(skipped) >= 781
    cov = whole_set_coverage(entries, whole, skipped_no_fit=skipped,
                             heldout_hashes=dictionary_denylist())
    manifest = json.loads(ENTRIES.with_name("manifest.json").read_text())
    assert cov == manifest["coverage"]
    assert cov["whole_set_total"] == 38757
    assert cov["landed_in_whole_set"] >= 2769
    assert cov["shelf_words_outside_whole_set"] >= 19
    assert cov["skipped_no_fit_accounted"] >= 780
    assert cov["accounted_exclusions_total"] > 0
    assert cov["remaining_unaccounted"] == (
        38757 - cov["landed_in_whole_set"] - cov["skipped_no_fit_accounted"]
        - cov["accounted_exclusions_total"])
    assert sum(cov["accounted_exclusions"].values()) == \
        cov["accounted_exclusions_total"]
    assert cov["whole_dictionary_ingested"] is False
    assert cov["lifetime_ceiling"] is None
    assert 0 < cov["coverage_percent"] < 100


def test_lesson_candidate_carries_meaning_example_related():
    entry = {"word": "television", "part_of_speech": "Noun",
             "definition": "An electronic device with a screen for "
                           "receiving broadcast programs.",
             "example": "I watch television in the evening.",
             "source": "wiktionary",
             "source_url": "https://en.wiktionary.org/wiki/television",
             "license": "CC-BY-SA-4.0"}
    assert validate_entry(entry)
    candidate = lesson_candidate(entry)
    assert candidate["meaning"] == entry["definition"]
    assert candidate["example"] == entry["example"]
    assert "electronic" in candidate["related_words"]
    assert "screen" in candidate["related_words"]


def test_recollection_probe_scores_trained_vs_control():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "probe", ROOT / "scripts"
        / "zeref_dictionary_recollection_probe.py")
    probe_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe_mod)
    entries = load_entries(ENTRIES)
    admitted = ["alphabet", "anchor"]
    probe = probe_mod.build_probe(entries, admitted, per_group=2)
    assert [r["word"] for r in probe["trained"]] == admitted
    assert all(r["word"] not in admitted for r in probe["control"])
    assert probe["trained"][0]["dispatch"]["inputs"]["teacher"] == "off"
    by_word = {e["word"]: e for e in entries}
    hit = probe_mod.score_reply(
        by_word["alphabet"],
        "Alphabet means the set of letters used when writing.")
    assert hit["hit"] is True
    miss = probe_mod.score_reply(by_word["alphabet"], "I love you too.")
    assert miss["hit"] is False


def test_heldout_words_skip_before_teacher_and_hebbian():
    # Friend, astronaut and adventure are heldout probe prompts. They
    # used to be admitted, spend a Hebbian step, then sit held at the
    # landing bridge forever. The same hash screen now runs first.
    entries = [e for e in load_entries(ENTRIES)
               if e["word"] in ("friend", "astronaut", "adventure")]
    assert len(entries) == 3
    calls = []
    def teacher(prompt):
        calls.append(prompt)
        return "PASS\nok"
    result = admit_dictionary_candidates(
        entries, teacher=teacher, hebbian_fn=_heb, cap=6)
    assert result["admitted"] == []
    assert calls == []
    assert {d["status"] for d in result["duplicates"]} == {"skipped:heldout"}
    assert result["hebbian_state"] is None


def _continuation_row(word, decision="keep", definition=None):
    return {
        "word": word, "part_of_speech": "Noun",
        "definition": definition or "A small useful thing for learning.",
        "source": "wiktionary",
        "source_url": f"https://en.wiktionary.org/wiki/{word}",
        "license": "CC-BY-SA-4.0", "sense_index": 0,
        "audit_tranche": 15, "audit_decision": decision,
        "auditor_lane": "test",
        "deferred": [{"definition": "A niche meaning.",
                      "reason": "later_sense_not_chosen"}],
    }


def test_audited_continuation_consumes_exactly_once_bounded():
    rows = [_continuation_row("lantern"),
            _continuation_row("badword", definition="Too short"),
            _continuation_row("skipword", decision="skip_no_fit"),
            _continuation_row("laterword")]
    result = consume_audited_continuation(rows, [], [], cap=3)
    assert result["no_fit"] == ["skipword"]
    assert [r["word"] for r in result["remaining"]] == ["badword"]
    assert [r["word"] for r in result["added"]] == ["lantern", "laterword"]
    assert result["pending"] == [{"word": "badword", "reason": "invalid_keep_entry"}]
    assert result["consumed"] == len(result["journal"]) == 3
    assert result["deferred"]
    assert "audit_decision" not in result["added"][0]


def test_coverage_exclusion_classes_reach_zero():
    entries = [{"word": "lantern", "part_of_speech": "Noun",
                "definition": "A lamp you can carry safely.",
                "source": "wiktionary",
                "source_url": "https://en.wiktionary.org/wiki/lantern",
                "license": "CC-BY-SA-4.0"}]
    whole = ["lantern", "skippedword", "ox", "lanterns"]
    cov = whole_set_coverage(entries, whole, skipped_no_fit=["skippedword"])
    assert cov["accounted_exclusions"]["shape_excluded"] == 1
    assert cov["accounted_exclusions"]["inflection_of_headword"] == 1
    assert cov["remaining_unaccounted"] == 0
    assert cov["whole_set_accounted"] is True
    assert cov["whole_dictionary_ingested"] is False
    assert whole_set_coverage(entries, ["lantern"])["whole_dictionary_ingested"]


def test_sense_provenance_and_marker_word_boundaries():
    result = select_wiktionary_sense("gadget", _payload(
        "A small mechanical device or tool."))
    entry = result["entry"]
    assert entry["sense_index"] == 0
    assert len(entry["definition_sha256"]) == 64
    assert validate_entry(entry)
    # A niche marker inside a longer word must not defer the sense.
    result = select_wiktionary_sense("gadget", _payload(
        "A small device used in dogfightinglike play and learning."))
    assert result["entry"] is not None



def test_explicit_ingest_refuses_heldout_invalid_mismatch_and_duplicate_fetch():
    from zeref_educational_screen import prompt_hash
    calls = []
    def fetch(word):
        calls.append(word)
        if word == "wrongword":
            return {"entry": _continuation_row("differentword"), "deferred": []}
        if word == "badword":
            return {"entry": _continuation_row(word, definition="Too short"), "deferred": []}
        return {"entry": _continuation_row(word), "deferred": []}
    result = ingest_wordlist(["heldword", "wrongword", "wrongword", "badword",
                              "goodword"], [], cap=5, fetcher=fetch,
                             heldout_hashes={prompt_hash("What does heldword mean?")})
    assert calls == ["wrongword", "badword", "goodword"]
    assert [e["word"] for e in result["added"]] == ["goodword"]
    assert len(result["failed"]) == 2 and not result["no_fit"]
    assert not validate_entry(_continuation_row("otherword") | {
        "source_url": "https://en.wiktionary.org/wiki/unrelated"})


def test_audited_queue_retains_unreviewed_heldout_and_beyond_cap():
    from zeref_educational_screen import prompt_hash
    rows = [_continuation_row("needsreview", decision="needs_review"),
            _continuation_row("heldword", decision="skip_no_fit"),
            _continuation_row("lantern"), _continuation_row("laterword")]
    result = consume_audited_continuation(rows, [], [], cap=1,
        heldout_hashes={prompt_hash("What does heldword mean?")})
    assert result["remaining"] == [rows[0], rows[1], rows[3]]
    assert result["no_fit"] == []
    assert result["journal"] == [{"outcome": "kept", "audit_row": rows[2]}]
    again = consume_audited_continuation(result["remaining"], result["added"], [], cap=2,
        heldout_hashes={prompt_hash("What does heldword mean?")})
    assert [e["word"] for e in again["added"]] == ["laterword"]
    assert again["remaining"] == rows[:2]


def test_niche_label_survives_definition_clipping_and_audited_markers():
    result = select_wiktionary_sense("exampleword", _payload(
        "(in computing) A fixed memory slot.", "A useful everyday word."))
    assert result["entry"]["definition"] == "A useful everyday word."
    assert any(d["reason"] == "niche_sense:in computing" for d in result["deferred"])
    result = select_wiktionary_sense("aggression", _payload(
        "The act of initiating hostilities or invasion.",
        "Hostile or destructive behavior or actions."))
    assert result["entry"]["sense_index"] == 1


def test_tranche17_audit_conservation_and_historical_recount():
    path = ENTRIES.parent
    audit = json.loads((path / "receipts/tranche-17-source-audit.json").read_text())
    consume = json.loads((path / "receipts/tranche-17-consume.json").read_text())
    entries = load_entries(ENTRIES)
    original_receipt = json.loads((path / "receipts/dictionary-ingest-52182598157.json").read_text())
    assert original_receipt["ingested"] == 500 and len(original_receipt["no_fit"]) == 17
    assert len(entries[:2788]) - 2372 == 416
    assert sum(r.get("tranche") == 16 for r in load_entries(path / "skipped-no-fit.jsonl")) == 101
    assert audit["candidate_count"] == 48 == audit["keep"] + audit["skip"] + audit["pending_review"]
    assert consume["ingested"] == 29 and len(consume["no_fit"]) == 3
    assert consume["continuation"]["remaining"] == 16
    assert consume["continuation"]["journal_events"] == 32
    # Original consumed audit objects remain in append-only journal, even
    # after next tranches drain the work queue. None of the six unresolved
    # audit decisions is counted as a no-fit by this tranche.
    journal = load_entries(path / "audited-continuation-journal.jsonl")[:32]
    assert len(journal) == 32
    kept = [x["audit_row"] for x in journal if x["outcome"] == "kept"]
    assert [r["word"] for r in entries[2788:2817]] == [r["word"] for r in kept]
    assert all(r["source_payload_sha256"] == next(
        (a["corrected_source"] or a["initial_source"])["payload_sha256"]
        for a in audit["entries"] if a["word"] == r["word"]) for r in kept)
    assert all(r["definition_sha256"] == hashlib.sha256(r["definition"].encode()).hexdigest()
               for r in kept)


def test_tranche18_scientific_markup_and_complete_sense_fail_closed():
    from zeref_dictionary_shelf import _source_plain_text
    assert _source_plain_text("10<sup>−10</sup> meters") == "10^-10 meters"
    assert _source_plain_text("a formula <style>.mw-parser-output {display:block}</style>C<sub>16</sub>H<sub>19</sub>") == "a formula C16H19"
    def result(word, *definitions):
        return select_wiktionary_sense(word, {"en": [{"partOfSpeech": "Noun",
            "definitions": [{"definition": d} for d in definitions]}]})
    # The raw REST source itself lost the exponent; its parenthetical
    # contradicts the baseline numeral. A clipping step must not teach it.
    broken = "A unit of length equal to 10 meters (that is, one ten-billionth of a meter), approximately the size of an atom."
    assert result("angstrom", broken)["entry"] is None
    fixed = result("angstrom", "A unit of length equal to 10<sup>−10</sup> meters.")["entry"]
    assert fixed and "10^-10 meters" in fixed["definition"]
    assert result("airbag", "A protective system in automobiles in which when a crash occurs.",
                  "A similar inflated bag used in performing stunts.")["entry"] is None
    assert result("airbag", "A bag in a car that inflates during a crash.")["entry"]
    assert result("amoxicillin", "A beta-lactam antibiotic with the formula.")["entry"] is None
    assert result("amoxicillin", "A beta-lactam antibiotic with formula <style>.mw-parser-output{display:block}</style>C<sub>16</sub>H<sub>19</sub>.")["entry"]


def test_tranche18_audit_preserves_prefix_counts_and_source_hashes():
    path = ENTRIES.parent
    audit = json.loads((path / "receipts/tranche-18-semantic-audit.json").read_text())
    original = json.loads((path / "receipts/dictionary-ingest-52404174917.json").read_text())
    manifest = json.loads((path / "manifest.json").read_text())
    entries = load_entries(ENTRIES)
    assert original["ingested"] == 500
    assert len(audit["decisions"]) == 500 == sum(audit["counts"].values())
    assert len({r["word"] for r in audit["decisions"]}) == 500
    prefix = b"".join(ENTRIES.read_bytes().splitlines(keepends=True)[:audit["prior_entries"]])
    assert hashlib.sha256(prefix).hexdigest() == audit["prior_entries_sha256"]
    retained_prefix = b"".join(ENTRIES.read_bytes().splitlines(keepends=True)[:audit["final_entries"]])
    assert hashlib.sha256(retained_prefix).hexdigest() == audit["retained_entries_sha256"]
    by_word = {e["word"]: e for e in entries[:audit["final_entries"]]}
    skipped = {r["word"] for r in load_entries(path / "skipped-no-fit.jsonl") if r.get("tranche") == 18}
    for row in audit["decisions"]:
        word = row["word"]
        if row["decision"] == "defer":
            assert word not in by_word and word in skipped
        else:
            entry = by_word[word]
            assert entry["definition_sha256"] == row.get("corrected_definition_sha256",row["original_definition_sha256"])
            assert entry["definition_sha256"] == hashlib.sha256(entry["definition"].encode()).hexdigest()
            assert entry["source_url"] == row["source_url"] and entry["license"] == row["license"]
            if row["decision"] == "corrected":
                assert entry["source_payload_sha256"] == row["source_payload_sha256"]
                payload = (path / "receipts" / row["source_payload_file"]).read_bytes()
                assert hashlib.sha256(payload).hexdigest() == row["source_payload_sha256"]
    assert manifest["tranche_18_audit"]["retained"] == audit["retained"]
    assert manifest["tranche_18_audit"]["deferred"] == audit["counts"]["defer"]
    assert "ten-billionth" in by_word["angstrom"]["definition"]
    assert "inflates" in by_word["airbag"]["definition"]
    assert by_word["amoxicillin"]["definition"].endswith("antibiotic.")


def test_tranche19_preserved_candidate_review_and_append_only_admission():
    path = ENTRIES.parent
    audit = json.loads((path / "receipts/tranche-19-semantic-audit.json").read_text())
    original_raw = (path / "receipts/dictionary-ingest-52607334449.json").read_bytes()
    original = json.loads(original_raw)
    manifest = json.loads((path / "manifest.json").read_text())
    assert hashlib.sha256(original_raw).hexdigest() == audit["original_receipt_sha256"]
    assert original["ingested"] == 500 == len(audit["decisions"]) == sum(audit["counts"].values())
    assert len({r["word"] for r in audit["decisions"]}) == 500
    lines = ENTRIES.read_bytes().splitlines(keepends=True)
    assert hashlib.sha256(b"".join(lines[:audit["prior_entries"]])).hexdigest() == audit["prior_entries_sha256"]
    assert hashlib.sha256(b"".join(lines[:audit["final_entries"]])).hexdigest() == audit["retained_entries_sha256"]
    assert audit["final_entries"] == audit["prior_entries"] + audit["retained"]
    admitted = [json.loads(line) for line in lines[audit["prior_entries"]:audit["final_entries"]]]
    kept = [r for r in audit["decisions"] if r["decision"] == "keep"]
    assert [r["word"] for r in admitted] == [r["word"] for r in kept]
    for entry, decision in zip(admitted, kept):
        assert validate_entry(entry)
        assert entry["definition_sha256"] == decision["original_definition_sha256"]
        assert entry["license"] == decision["license"] and entry["source_url"] == decision["source_url"]
    skips = [r for r in load_entries(path / "skipped-no-fit.jsonl") if r.get("tranche") == 19]
    deferred = [r for r in audit["decisions"] if r["decision"] == "defer"]
    assert [r["word"] for r in skips] == original["no_fit"] + [r["word"] for r in deferred]
    assert not {r["word"] for r in skips} & {r["word"] for r in admitted}
    assert manifest["tranche_19_audit"]["retained"] == len(admitted)
    assert manifest["tranche_19_audit"]["deferred"] == len(deferred)


def test_tranche20_preserved_candidate_review_and_append_only_admission():
    path = ENTRIES.parent
    audit = json.loads((path / "receipts/tranche-20-semantic-audit.json").read_text())
    original_raw = (path / "receipts/dictionary-ingest-53264719228.json").read_bytes()
    original = json.loads(original_raw)
    manifest = json.loads((path / "manifest.json").read_text())
    assert hashlib.sha256(original_raw).hexdigest() == audit["original_receipt_sha256"]
    assert original["ingested"] == 500 == len(audit["decisions"]) == sum(audit["counts"].values())
    assert len({r["word"] for r in audit["decisions"]}) == 500
    lines = ENTRIES.read_bytes().splitlines(keepends=True)
    assert hashlib.sha256(b"".join(lines[:audit["prior_entries"]])).hexdigest() == audit["prior_entries_sha256"]
    assert hashlib.sha256(b"".join(lines[:audit["final_entries"]])).hexdigest() == audit["retained_entries_sha256"]
    assert audit["final_entries"] == audit["prior_entries"] + audit["retained"]
    admitted = [json.loads(line) for line in lines[audit["prior_entries"]:audit["final_entries"]]]
    kept = [r for r in audit["decisions"] if r["decision"] == "keep"]
    assert [r["word"] for r in admitted] == [r["word"] for r in kept]
    for entry, decision in zip(admitted, kept):
        assert validate_entry(entry)
        assert entry["definition_sha256"] == decision["original_definition_sha256"]
        assert entry["license"] == decision["license"] and entry["source_url"] == decision["source_url"]
    skips = [r for r in load_entries(path / "skipped-no-fit.jsonl") if r.get("tranche") == 20]
    deferred = [r for r in audit["decisions"] if r["decision"] == "defer"]
    assert [r["word"] for r in skips] == original["no_fit"] + [r["word"] for r in deferred]
    assert not {r["word"] for r in skips} & {r["word"] for r in admitted}
    assert manifest["tranche_20_audit"]["retained"] == len(admitted)
    assert manifest["tranche_20_audit"]["deferred"] == len(deferred)


def test_tranche21_preserved_candidate_review_and_append_only_admission():
    path = ENTRIES.parent
    audit = json.loads((path / "receipts/tranche-21-semantic-audit.json").read_text())
    original_raw = (path / "receipts/dictionary-ingest-53341296133.json").read_bytes()
    original = json.loads(original_raw)
    manifest = json.loads((path / "manifest.json").read_text())
    assert hashlib.sha256(original_raw).hexdigest() == audit["original_receipt_sha256"]
    assert original["ingested"] == 500 == len(audit["decisions"]) == sum(audit["counts"].values())
    assert len({r["word"] for r in audit["decisions"]}) == 500
    lines = ENTRIES.read_bytes().splitlines(keepends=True)
    assert hashlib.sha256(b"".join(lines[:audit["prior_entries"]])).hexdigest() == audit["prior_entries_sha256"]
    assert hashlib.sha256(b"".join(lines[:audit["final_entries"]])).hexdigest() == audit["retained_entries_sha256"]
    assert audit["final_entries"] == audit["prior_entries"] + audit["retained"]
    admitted = [json.loads(line) for line in lines[audit["prior_entries"]:audit["final_entries"]]]
    kept = [r for r in audit["decisions"] if r["decision"] == "keep"]
    assert [r["word"] for r in admitted] == [r["word"] for r in kept]
    for entry, decision in zip(admitted, kept):
        assert validate_entry(entry)
        assert entry["definition_sha256"] == decision["original_definition_sha256"]
        assert entry["license"] == decision["license"] and entry["source_url"] == decision["source_url"]
    skips = [r for r in load_entries(path / "skipped-no-fit.jsonl") if r.get("tranche") == 21]
    deferred = [r for r in audit["decisions"] if r["decision"] == "defer"]
    assert [r["word"] for r in skips] == original["no_fit"] + [r["word"] for r in deferred]
    assert not {r["word"] for r in skips} & {r["word"] for r in admitted}
    assert manifest["tranche_21_audit"]["retained"] == len(admitted)
    assert manifest["tranche_21_audit"]["deferred"] == len(deferred)
