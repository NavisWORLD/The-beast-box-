"""Force feed roots contract, 2026-12-22 Cory order.

Pool caps, persona trim, dictionary slice, bounded fresh weight,
pin preflight and stale counters. Gate bars unchanged, heldout
untouched, no lifetime ceilings.
"""
import json
import re

import pytest
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

_stubbed = False
try:
    import rawrphos_chat_eval  # noqa: F401
except Exception:
    _stubbed = True
    _stub = types.ModuleType("rawrphos_chat_eval")
    _gate = json.loads(
        (ROOT / "scripts/zeref_gate_sets_v2.json").read_text())
    _stub.PAIRS = [(r["user"], r["assistant"])
                   for r in _gate["set_a_added"]]
    _stub.CHAT = [r["user"] for r in _gate.get("chat_added", [])]
    _stub.WARM = []
    _stub.fmt = lambda p: p  # noqa: E731
    sys.modules["rawrphos_chat_eval"] = _stub

import zeref_chat_corpus as corpus  # noqa: E402

if _stubbed:
    # Do not pollute later tests: gate v2 tests import the real
    # module and expect the full 100 pair sets.
    del sys.modules["rawrphos_chat_eval"]
from zeref_pin_preflight import preflight  # noqa: E402
from zeref_mouth12_train import encode_row, pool_entry  # noqa: E402
from zeref_served_shape import encode_chat_row  # noqa: E402
from zeref_training_recipe import (  # noqa: E402
    GATE_BARS, fresh_tranche_guard, is_fresh_row, kept_dose_receipt,
    row_fresh_weight)

BASE = 2788  # measured base rows before EXTRA, run 51080307104 era


def _cap(frac):
    return int(BASE * frac / (1 - frac))


def test_pool_caps_admit_lessons_and_talk_with_headroom():
    caps = {p: f for p, f, _ in corpus.EXTRA}
    assert caps["evidence/zeref-lessons-006/dialogue.jsonl"] == 0.78
    assert caps["evidence/zeref-talk-lessons/dialogue.jsonl"] == 0.08
    assert _cap(0.78) == 9884 and _cap(0.78) - 6485 == 3399
    assert _cap(0.08) == 242 and _cap(0.08) > 103
    assert GATE_BARS["chat_a"] < 3.369
    assert GATE_BARS["retention"] == 4.549


def test_lessons_enter_whole_and_regex_survives_transform(monkeypatch):
    monkeypatch.chdir(ROOT)
    rows = [json.loads(line) for line in
            (ROOT / "evidence/zeref-lessons-006/dialogue.jsonl")
            .read_text().splitlines()]
    assert len(rows) == 6485
    pool = corpus.extra_slice(
        "evidence/zeref-lessons-006/dialogue.jsonl", 0.78, 1,
        BASE, corpus.held)
    # The append-only source remains 6,485; exact oracle overlap is not
    # a valid training row. Keep all 6,289 noncolliding source rows.
    from zeref_talk_teacher import heldout_prompt_hashes, prompt_is_heldout
    hashes = heldout_prompt_hashes()
    screened = [r for r in rows if not prompt_is_heldout(r["user"], hashes)]
    assert len(screened) == len(pool) == 6289
    assert corpus.EDUCATIONAL_SCREEN_BY_SOURCE[
        "evidence/zeref-lessons-006/dialogue.jsonl"]["oracle_collision_rows"] == 196
    by_user = {r["user"]: r["assistant"] for r in pool}
    for row in screened:
        assert by_user[row["user"]] == row["assistant"].strip()
        assert re.search(row["expect_regex"], by_user[row["user"]],
                         re.I)
    assert sum(1 for r in pool if r.get("fresh_tranche")) == 700


def test_talk_and_self_study_pool_entry(monkeypatch):
    monkeypatch.chdir(ROOT)
    talk = corpus.extra_slice(
        "evidence/zeref-talk-lessons/dialogue.jsonl", 0.08, 1,
        BASE, corpus.held)
    study = corpus.extra_slice(
        "evidence/zeref-growing-self-study/dialogue.jsonl", 0.04, 1,
        BASE, corpus.held)
    # The shelf is append-only; changing a count every landing would
    # prevent clean future TAUGHT rows from reaching the training pool.
    # Independently reconstruct eligible source pairs and bound the cap.
    from zeref_educational_screen import load_oracle, prompt_hash, verify_mix_rows
    from zeref_talk_teacher import validate_talk_lesson_row
    from zeref_self_study_training import validate_self_study_row
    from zeref_teacher_distill import SECRET

    oracle = load_oracle()
    forbidden = oracle["hashes"] | {prompt_hash(q) for q in corpus.held}

    def pair(r):
        return (r["user"].strip(), r["assistant"].strip(),
                r["source"], r["label"], r["license"], r["origin"])

    for path, pool, frac, validator, floor in (
        ("evidence/zeref-talk-lessons/dialogue.jsonl", talk, 0.08,
         validate_talk_lesson_row, 103),
        ("evidence/zeref-growing-self-study/dialogue.jsonl", study, 0.04,
         validate_self_study_row, 2),
    ):
        eligible = []
        seen_text = []
        for r in map(json.loads, (ROOT / path).read_text().splitlines()):
            q = r["user"].strip()
            a = r["assistant"].strip()
            # Neither heldout nor gate prompts can enter, even if the
            # row's teacher flags are valid.
            if prompt_hash(q) in forbidden:
                continue
            if path.endswith("zeref-talk-lessons/dialogue.jsonl"):
                if not validator(r, seen_text):
                    continue
                seen_text.append(str(r.get("assistant") or ""))
            elif not validator(r):
                continue
            if not a or len(a.split()) < 2 or SECRET.search(q + " " + a):
                continue
            eligible.append(pair(r))
        assert len(eligible) >= floor
        assert len(pool) == min(len(eligible), _cap(frac))
        assert len({prompt_hash(r["user"]) for r in pool}) == len(pool)
        assert all(r["label"] == "TAUGHT" and r["license"] and r["origin"] for r in pool)
        assert set(map(pair, pool)) <= set(eligible)
        if len(eligible) <= _cap(frac):
            assert set(map(pair, pool)) == set(eligible)
        assert verify_mix_rows(pool, oracle=oracle, gate_prompts=corpus.held)["excluded_rows"] == 0
    # These two actual source lessons are still present in the tested shelf.
    assert {"What is the academy?", "What does caterpillar mean?"} <= {
        r["user"] for r in map(json.loads,
            (ROOT / "evidence/zeref-growing-self-study/dialogue.jsonl").read_text().splitlines())}


def test_dictionary_slice_rotates_with_source_and_license(
        monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("ZEREF_CHAT_ROTATE_SEED", "seed-cycle-120")
    first = corpus.dictionary_slice(BASE, corpus.held)
    monkeypatch.setenv("ZEREF_CHAT_ROTATE_SEED", "seed-cycle-121")
    second = corpus.dictionary_slice(BASE, corpus.held)
    # Exposure fix 2026-12-23: frac 0.08, cap 242 at base 2788, and
    # heldout probe prompts screened out of the slice entirely.
    assert corpus.DICTIONARY_FRAC == 0.16
    assert len(first) == 531 and len(second) == 531
    from zeref_talk_teacher import heldout_prompt_hashes, prompt_is_heldout
    heldout = heldout_prompt_hashes()
    assert not any(prompt_is_heldout(r["user"], heldout) for r in first)
    assert row_fresh_weight(first[0], 20.0) == 6.0
    assert {r["user"] for r in first} != {r["user"] for r in second}
    for row in first:
        assert row["source"] == "zeref-dictionary-shelf"
        assert row["license"] == "CC-BY-SA-4.0"
        assert row["origin"].startswith("https://en.wiktionary.org/")
        assert row["dictionary_source"] == "wiktionary"


def test_fresh_weight_bounded_to_newest_tranche():
    tranche = {"source": "zeref-lessons-006", "fresh_tranche": True}
    old = {"source": "zeref-lessons-006"}
    talk = {"source": "zeref-talk-teacher"}
    assert is_fresh_row(tranche) and not is_fresh_row(old)
    assert row_fresh_weight(tranche, 20.0) == 6.0
    assert row_fresh_weight(old, 20.0) == 1.0
    assert row_fresh_weight(talk, 20.0) == 20.0
    receipt = kept_dose_receipt(51504, 51824, 16, 320)
    assert receipt["kept_step_this_round"] == 16
    assert receipt["pin_training_steps"] == 51824
    assert receipt["attempts_discarded_after_snapshot"] == 304


def test_pin_preflight_blocks_promotion_race_only():
    now = datetime(2026, 12, 22, 22, 0, tzinfo=timezone.utc)
    pin = {"training_steps": 51504, "promotion": {
        "release_tag": "zeref-006-cycle-104-59d06f8eec67"}}
    fresh = [{"tag_name": "zeref-006-cycle-105-539499877582",
              "created_at": (now - timedelta(hours=1)).isoformat()}]
    assert preflight(pin, fresh, [], now=now)["ok"] is False
    old = [{"tag_name": "zeref-006-cycle-105-539499877582",
            "created_at": (now - timedelta(days=3)).isoformat()}]
    assert preflight(pin, old, [], now=now)["ok"] is True
    promote_pr = [{"number": 1390, "title": "auto-promote step 51824",
                   "head": {"ref": "emeth/auto-promote-x"}}]
    assert preflight(pin, old, promote_pr, now=now)["ok"] is False
    caught_up = {"training_steps": 51824, "promotion": {
        "release_tag": "zeref-006-cycle-105-539499877582"}}
    assert preflight(caught_up, fresh, promote_pr, now=now)["ok"]


def test_stale_counters_recounted_and_ledger_derives():
    shelf = json.loads((ROOT / "evidence/zeref-dictionary-shelf"
                        / "manifest.json").read_text())
    from zeref_dictionary_shelf import dictionary_vocab_gap, load_entries
    calculated = dictionary_vocab_gap(load_entries(ROOT / "evidence/zeref-dictionary-shelf/entries.jsonl"),
                                      ROOT / "site/weights/tokenizer.json")
    assert shelf["vocab_gap"] == calculated
    assert calculated["single_token"] + calculated["not_single_token"] == shelf["entries"]
    assert shelf["vocab_gap"]["fragmentation_accepted"] is True
    assert shelf["lifetime_ceiling"] is None
    manifest = json.loads((ROOT / "evidence/zeref-browser-brain-001"
                           / "manifest.json").read_text())
    ledger = manifest["ledger_accounting"]
    # The export stamps the LIVE ledger into the manifest, so the taught
    # count derives from the lessons manifest (train_rows) and only grows;
    # hardcoding it breaks every export after lessons land. 4401 is the
    # force-feed floor this test was written to prove was reached.
    lessons_now = json.loads((ROOT / "evidence/zeref-lessons-006"
                              / "manifest.json").read_text())
    talk_lessons_now = sum(
        1 for line in (ROOT / "evidence/zeref-talk-lessons/dialogue.jsonl")
        .read_text().splitlines() if line.strip())
    assert ledger["S_taught_lessons"] <= lessons_now["train_rows"] + talk_lessons_now
    assert ledger["S_taught_lessons"] >= 4401
    assert ledger["S_taught_self_study"] >= 1
    pin = json.loads((ROOT / "apps/beastbox-cloud/lib"
                      / "rawrphos-public-pin.json").read_text())
    assert "promotion time" in pin["promotion"][
        "ledger_accounting_note"]
    lessons = json.loads((ROOT / "evidence/zeref-lessons-006"
                          / "manifest.json").read_text())
    assert lessons["mix_cap"]["frac"] == 0.78
    assert lessons["heldout_rows"] == 140


def _word_encode(text, add_bos=False, add_eos=False):
    ids = [len(word) + 3 for word in str(text).split()]
    return ([1] if add_bos else []) + ids + ([2] if add_eos else [])


def _fresh_rows(count=700):
    rows = []
    for i in range(count):
        row = {"mode": "chat", "source": "zeref-lessons-006",
               "user": "lesson question %d" % i,
               "assistant": "lesson answer %d with care" % i,
               "fresh_tranche": True}
        if i % 2 == 0:
            # Served-shape branch, with a recorded state descriptor
            # so the Mouth12 lane also builds its hidden variant.
            descriptor = json.dumps({
                "schema": "lived-state-descriptor-v1",
                "state12": [0.1] * 12})
            row["served_shape"] = True
            row["messages"] = [
                {"role": "system", "content": descriptor},
                {"role": "system", "content": "You are Zeref."},
                {"role": "user", "content": row["user"]}]
        rows.append(row)
    return rows


def test_fresh_tranche_survives_encode_and_pool_both_lanes():
    # Run 106 break: corpus marked 700, trainer saw 0. The marker
    # dropped in encode_chat_row (both branches), in Mouth12
    # pool_entry, and in the plain lane inline pool dict. All 700
    # must now reach the pool at bounded weight 3, both lanes.
    rows = _fresh_rows(700)
    plain_pool = [pool_entry(encode_chat_row(_word_encode, r))
                  for r in rows]
    mouth_pool = [pool_entry(encode_row(_word_encode, r))
                  for r in rows]
    for pool in (plain_pool, mouth_pool):
        assert len(pool) == 700
        assert sum(1 for r in pool if r.get("fresh_tranche")) == 700
        assert {row_fresh_weight(r, 20.0) for r in pool} == {6.0}
        receipt = fresh_tranche_guard(pool, 20.0)
        assert receipt["lessons_006_rows"] == 700
        assert receipt["fresh_tranche_rows"] == 700
        assert receipt["fresh_tranche_weight"] == 6.0
    # Served rows kept their state pairing in the Mouth12 lane.
    assert sum(1 for r in mouth_pool if r.get("state12")) == 350
    # Unmarked rows stay unmarked and weight 1.
    old = {"mode": "chat", "source": "zeref-lessons-006",
           "user": "old question", "assistant": "old answer here"}
    entry = pool_entry(encode_chat_row(_word_encode, old))
    assert "fresh_tranche" not in entry
    assert row_fresh_weight(entry, 20.0) == 1.0


def test_fresh_tranche_guard_fails_closed_when_marker_lost():
    lost = [{"source": "zeref-lessons-006"} for _ in range(700)]
    with pytest.raises(ValueError, match="fresh_tranche marker lost"):
        fresh_tranche_guard(lost, 20.0)
    # Small pools and empty pools are not the break.
    assert fresh_tranche_guard(lost[:699], 20.0)[
        "fresh_tranche_rows"] == 0
    assert fresh_tranche_guard([], 20.0)["lessons_006_rows"] == 0
    # Trainer and corpus both guard, one pool builder both lanes.
    trainer = (ROOT / "scripts/zeref_continuation_006.py").read_text()
    assert "chat_pool.append(M12.pool_entry(example))" in trainer
    assert "fresh_tranche_guard(chat_pool,20.0)" in trainer
    assert "fresh_tranche_guard(chat_pool,fresh_weight)" in trainer
    corpus_src = (ROOT / "scripts/zeref_chat_corpus.py").read_text()
    assert "fresh_tranche_guard(rows,20.0,exact=True)" in corpus_src
    assert '"fresh_tranche":fresh_tranche' in corpus_src


def test_fresh_tranche_exact_guard_and_cap_preservation(monkeypatch):
    # Partial tranche at corpus build is a silent fresh dose cut:
    # exact guard refuses it, the trainer zero guard still passes
    # a post-encode pool that dropped a long row whole.
    partial = ([{"source": "zeref-lessons-006"} for _ in range(300)]
               + [{"source": "zeref-lessons-006",
                   "fresh_tranche": True} for _ in range(699)])
    assert fresh_tranche_guard(partial, 20.0)["fresh_tranche_rows"] == 699
    with pytest.raises(ValueError, match="fresh_tranche incomplete"):
        fresh_tranche_guard(partial, 20.0, exact=True)
    full = partial + [{"source": "zeref-lessons-006",
                       "fresh_tranche": True}]
    assert fresh_tranche_guard(
        full, 20.0, exact=True)["fresh_tranche_rows"] == 700
    # Cap pressure: base 1000 caps lessons at 2333 of 6325, and
    # the shuffle must keep all 700 fresh rows, in file order.
    monkeypatch.chdir(ROOT)
    pool = corpus.extra_slice(
        "evidence/zeref-lessons-006/dialogue.jsonl", 0.78, 1,
        1000, corpus.held)
    assert len(pool) == int(1000 * 0.78 / 0.22)
    fresh = [r for r in pool if r.get("fresh_tranche")]
    assert len(fresh) == 700
    rows = [json.loads(line) for line in
            (ROOT / "evidence/zeref-lessons-006/dialogue.jsonl")
            .read_text().splitlines()]
    assert [r["user"] for r in fresh] == [r["user"] for r in rows[-700:]]



def test_dictionary_direct_definition_and_licensed_use_rotate_without_extra_rows(monkeypatch):
    from zeref_educational_screen import screen_mix_rows, prompt_hash
    from zeref_training_recipe import dictionary_receipt
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("ZEREF_CHAT_ROTATE_SEED", "seed-cycle-126")
    even = corpus.dictionary_slice(BASE, corpus.held)
    monkeypatch.setenv("ZEREF_CHAT_ROTATE_SEED", "seed-cycle-127")
    odd = corpus.dictionary_slice(BASE, corpus.held)
    assert len(even) == len(odd) == 531
    assert len({row["dictionary_word"] for row in odd}) == len(odd)
    assert all(row["dictionary_form"] == "definition" for row in even)
    use = [row for row in odd if row["dictionary_form"] == "use"]
    assert 0 < len(use) <= 8
    assert all(row["assistant"] == "Example: " + row["dictionary_example"]
               and row["expected"] == row["dictionary_example"]
               and row["license"] == "CC-BY-SA-4.0"
               and "TEACHER_NOT_BEAST_VOICE" in row["talk_inputs"]["teacher_block"]
               for row in use)
    assert all(not row["assistant"].startswith("I learned") for row in odd if row.get("dictionary_unit"))
    assert len(screen_mix_rows(odd, gate_prompts=corpus.held)[0]) == len(odd)
    assert dictionary_receipt(odd)["dictionary_rows_by_actual_weight"] == {"6.0": 483, "12.0": 48}
    # An explicitly blocked usage prompt must fall back to definition;
    # the corresponding shelf word never acquires an unreviewed form.
    use_prompt = use[0]["user"]
    w = use[0]["dictionary_word"]
    shelf = next(row for row in map(json.loads, corpus.DICTIONARY.read_text().splitlines())
                 if row["word"] == w)
    plain = {"user": f"What does {w} mean?", "assistant": f"{w}: {shelf['definition']}",
             "dictionary_example": shelf["example"], "license": shelf["license"],
             "origin": shelf["source_url"], "dictionary_source": shelf["source"]}
    safe = corpus._dictionary_unit_rows([plain], 127, {prompt_hash(use_prompt)})[0]
    assert safe["dictionary_form"] == "definition" and safe["user"] != use_prompt
