import json
import hashlib
import shutil
import subprocess
import pytest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from zeref_live_learning import (  # noqa: E402
    append_rows,
    rows_from_bundle_text,
    validate_curriculum,
    validate_live_row,
)


def test_live_dialogue_curriculum_valid():
    rows = [json.loads(line) for line in
            (ROOT / "evidence/zeref-live-dialogue/dialogue.jsonl").read_text().splitlines()
            if line.strip()]
    receipt = validate_curriculum(rows)
    assert receipt["valid"], receipt
    assert receipt["rows"] >= 240
    greeting = [r for r in rows if r["topic"] in ("greeting", "greeting_repair")]
    assert all("hello" in r["assistant"].lower() or "heya" in r["assistant"].lower() or "hi " in r["assistant"].lower()
               or "hey " in r["assistant"].lower() or "howdy" in r["assistant"].lower()
               or "good " in r["assistant"].lower() for r in greeting)
    nonidentity = [r for r in rows if r["topic"] not in
                   ("identity_asked", "intent_contrast", "cory_emeth")]
    assert not any("i am zeref" in r["assistant"].lower() for r in nonidentity)


def _bundle(events):
    def stable(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    previous = "0" * 64
    rows = []
    for sequence, (kind, content, metadata) in enumerate(events, 1):
        payload = {"schema": "zeref-memory-event-v1", "identity": "bb-deada969",
                   "sequence": sequence, "previousHash": previous,
                   "timestamp": "2026-12-29T21:00:00.000Z", "type": kind,
                   "content": stable(content), "metadata": metadata}
        previous = hashlib.sha256(stable(payload).encode()).hexdigest()
        rows.append(stable({**payload, "hash": previous}))
    header = stable({"schema": "zeref-git-memory-bundle-v1", "identity": "bb-deada969",
                     "eventCount": len(rows), "head": previous})
    return "\n".join([header, *rows]) + "\n", previous


def _correction(trigger="Heya", answer="Hello Cory."):
    prompt = f"When I say {trigger}, say {answer}"
    data = {"schema": "zeref-live-learning/v1", "trigger": trigger, "user": trigger, "assistant": answer,
            "ownerText": prompt, "kind": "when_i_say",
            "label": "TAUGHT", "source": "zeref-owner-talk",
            "trainingStatus": "queued_training_pool"}
    meta = {"source": "zeref-owner-talk", "trainingStatus": "queued_training_pool",
            "checkpointStep": 59504}
    return ("correction_lesson", data, meta)


def _turn(correction):
    return ("zeref_turn", {"prompt": correction[1]["ownerText"], "response": "Rawr."},
            {"source": "zeref_pinned_brain", "trainingStatus": "experience_record", "checkpointStep": 59504, "checkpointSha256": "b" * 64})


def _linked_correction():
    lesson = _correction()
    source, source_hash = _bundle([_turn(lesson)])
    kind, data, meta = lesson
    fields = {"sourceTurnHash": source_hash, "sourceTurnSequence": 1}
    return [_turn(lesson), (kind, {**data, **fields, "sourceCheckpointSha256": "b" * 64},
                            {**meta, **fields, "checkpointSha256": "b" * 64})]


def test_bundle_landing_extracts_correction_and_screened_study():
    study = {"schema": "zeref-live-learning/v1", "accepted": True, "topic": "greeting repair",
             "candidate": "User: Heya friend. Zeref: Hello Cory. Rawr.",
             "source": "zeref-autonomous-study", "label": "TAUGHT_CANDIDATE"}
    meta = {"source": "zeref-autonomous-study"}
    bundle, head = _bundle([*_linked_correction(), ("self_study_event", study, meta),
                            ("self_study_event", {**study, "accepted": False}, meta)])
    rows, skipped = rows_from_bundle_text(bundle, heldout_prompts=["held secret prompt"],
                                          approved_head=head)
    assert len(rows) == 2
    assert rows[0]["source"] == "zeref-owner-talk"
    assert rows[0]["label"] == "TAUGHT"
    assert rows[0]["approved_memory_head"] == head
    assert rows[0]["source_checkpoint_step"] == 59504
    assert rows[0]["source_checkpoint_sha256"] == "b" * 64
    assert rows[0]["source_turn_link"] == "explicit" and rows[0]["source_turn_sequence"] == 1
    assert rows[1]["source"] == "zeref-autonomous-study"
    assert rows[1]["label"] == "TAUGHT_CANDIDATE"
    assert skipped["study_screened_out"] == 1
    assert all(validate_live_row(r) for r in rows)


def test_bundle_fails_closed_before_any_landing():
    bundle, head = _bundle([_correction(), _correction()])
    for bad in (bundle.replace("Hello Cory", "Forged reply"), bundle.replace('"sequence":1', '"sequence":2'),
                bundle.replace('"eventCount":2', '"eventCount":1'), bundle + "{}\n",
                bundle.replace('"identity":"bb-deada969"', '"identity":"guest"'),
                bundle.replace('"sequence":1', '"sequence":1,"sequence":1')):
        with pytest.raises(ValueError):
            rows_from_bundle_text(bad, approved_head=head)
    with pytest.raises(ValueError):
        rows_from_bundle_text(bundle, approved_head="a" * 64)
    with pytest.raises(ValueError):
        rows_from_bundle_text(bundle, approved_head=None)
    kind, data, meta = _correction()
    bad_label, bad_head = _bundle([(kind, {**data, "label": "TAUGHT_CANDIDATE"}, meta)])
    assert rows_from_bundle_text(bad_label, approved_head=bad_head) == ([], {"untrusted_correction": 1})
    held, held_head = _bundle(_linked_correction())
    assert rows_from_bundle_text(held, ["heya"], approved_head=held_head) == ([], {"heldout": 1})


def test_explicit_single_word_owner_correction_survives():
    lesson = _correction("Favorite color", "Blue")
    bundle, head = _bundle([_turn(lesson), lesson])
    rows, skipped = rows_from_bundle_text(bundle, approved_head=head)
    assert len(rows) == 1 and rows[0]["assistant"] == "Blue" and skipped == {}
    assert rows[0]["source_turn_link"] == "verified_legacy_direct_parent"
    assert not validate_live_row({**rows[0], "approved_memory_head": None})


def test_owner_source_link_rejects_resealed_forgery_and_missing_turn():
    lesson = _correction()
    kind, data, meta = lesson
    linked = _linked_correction()
    bad_pin = [linked[0], (linked[1][0], {**linked[1][1], "sourceCheckpointSha256": "c" * 64}, linked[1][2])]
    for events in (bad_pin, [lesson], [_turn(lesson), (kind, {**data, "assistant": "Forged"}, meta)],
                   [_turn(lesson), (kind, {**data, "sourceTurnHash": "a" * 64, "sourceTurnSequence": 1},
                                    {**meta, "sourceTurnHash": "a" * 64, "sourceTurnSequence": 1})],
                   [("zeref_turn", _turn(lesson)[1], {**_turn(lesson)[2], "checkpointStep": 1}), lesson]):
        bundle, head = _bundle(events)
        assert rows_from_bundle_text(bundle, approved_head=head) == ([], {"unverified_source_turn": 1})


def test_actual_pages_generated_owner_turn_fixture():
    # Generated by Pages scripts/probe_owner_correction_binding.mjs.
    text = (ROOT / "tests/fixtures/zeref-owner-linked-fixture.jsonl").read_text(encoding="utf-8")
    head = json.loads(text.split("\n")[0])["head"]
    rows, skipped = rows_from_bundle_text(text, approved_head=head)
    assert len(rows) == 6 and not skipped
    assert all(row["source_turn_link"] == "explicit" and
               row["source_checkpoint_sha256"] ==
               "3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37"
               for row in rows)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node browser canonical JSON parity")
def test_exact_javascript_canonical_metadata_numbers_and_unicode():
    # Same canonicalization implementation as Pages git-memory.mjs, including
    # exponents, negative zero, line separator and non-ASCII Unicode.
    source = r"""
const crypto = require('node:crypto');
function stableJson(value) {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return '[' + value.map(stableJson).join(',') + ']';
  return '{' + Object.keys(value).sort().map((key) => JSON.stringify(key) + ':' + stableJson(value[key])).join(',') + '}';
}
const event={schema:'zeref-memory-event-v1',identity:'bb-deada969',sequence:1,
  previousHash:'0'.repeat(64),timestamp:'2026-12-29T21:00:00.000Z',type:'correction_lesson',
  content:stableJson({schema:'zeref-live-learning/v1',trigger:'heya',user:'heya',assistant:'Hello \u2028 Zeref 🐈',label:'TAUGHT',
    source:'zeref-owner-talk',trainingStatus:'queued_training_pool'}),
  metadata:{source:'zeref-owner-talk',trainingStatus:'queued_training_pool',
    checkpointStep:59504, tiny:1e-7, huge:1e21, zero:-0, decimal:0.000001}};
const head=crypto.createHash('sha256').update(stableJson(event)).digest('hex');
process.stdout.write(stableJson({schema:'zeref-git-memory-bundle-v1',identity:'bb-deada969',
  eventCount:1, head})+'\n'+stableJson({...event,hash:head})+'\n');
"""
    bundle=subprocess.check_output(["node", "-e", source], text=True, encoding="utf-8")
    head=json.loads(bundle.split("\n")[0])["head"]
    from zeref_memory_bundle_integrity import verify_owner_bundle
    events=verify_owner_bundle(bundle, approved_head=head)
    assert len(events)==1 and "🐈" in events[0]["content"]


def test_append_rows_dedupes(tmp_path):
    row = {
        "topic": "owner_correction", "user": "Heya",
        "assistant": "Hello Cory. Rawr.", "label": "TAUGHT",
        "source": "zeref-owner-talk", "license": "owner Talk correction",
        "origin": "Cory owner Talk correction export",
    }
    path = tmp_path / "dialogue.jsonl"
    assert append_rows(path, [row]) == {"existing": 0, "added": 1, "total": 1}
    assert append_rows(path, [row]) == {"existing": 1, "added": 0, "total": 1}


def test_corpus_recipe_dose_wiring():
    corpus = (ROOT / "scripts/zeref_chat_corpus.py").read_text()
    recipe = (ROOT / "scripts/zeref_training_recipe.py").read_text()
    dose = (ROOT / "scripts/zeref_lesson_dose.py").read_text()
    assert "evidence/zeref-live-dialogue/dialogue.jsonl" in corpus
    assert "evidence/zeref-live-learning/dialogue.jsonl" in corpus
    assert "zeref-live-dialogue" in recipe
    assert "zeref-owner-talk" in recipe
    assert "zeref-autonomous-study" in dose


def _category_bundle(previous_prompt=None, previous_reply="A tree.", forged=False, kind="category_definition"):
    prompt = "A caterpillar is a larva." if previous_prompt is None else "No, it's a larva."
    meta = {"source": "zeref_pinned_brain", "trainingStatus": "experience_record",
            "checkpointStep": 61744, "checkpointSha256": "b" * 64}
    events = []
    fields = {}
    if previous_prompt:
        events.append(("zeref_turn", {"prompt": previous_prompt, "response": previous_reply}, meta))
        _, target_hash = _bundle(events)
        if kind == "category_question_followup":
            fields.update(targetTurnHash="a" * 64 if forged else target_hash, targetTurnSequence=1)
    events.append(("zeref_turn", {"prompt": prompt, "response": "A flower."}, meta))
    _, source_hash = _bundle(events)
    link = {"sourceTurnHash": source_hash, "sourceTurnSequence": len(events)}
    data = {"schema": "zeref-live-learning/v1", "label": "TAUGHT", "source": "zeref-owner-talk",
            "trainingStatus": "queued_training_pool", "user": "What is a caterpillar?",
            "trigger": "caterpillar", "assistant": "a larva", "ownerText": prompt, "kind": kind,
            "sourceCheckpointSha256": "b" * 64, **fields, **link}
    if previous_prompt:
        data["antecedentText"] = previous_prompt
    receipt = {"source": "zeref-owner-talk", "trainingStatus": "queued_training_pool",
               "checkpointStep": 61744, "checkpointSha256": "b" * 64, **fields, **link}
    events.append(("correction_lesson", data, receipt))
    events.append(("cst_retention_attempt", {"nativeRawReply": "Incorrect", "trainingAdmission": False}, {}))
    return _bundle(events)


@pytest.mark.parametrize("previous,kind", [(None, "category_definition"),
    ("A caterpillar is a tree.", "category_followup"),
    ("What is a caterpillar?", "category_question_followup")])
def test_verified_category_landing(previous, kind):
    bundle, head = _category_bundle(previous, kind=kind)
    rows, skipped = rows_from_bundle_text(bundle, approved_head=head)
    assert len(rows) == 1 and skipped == {}
    assert rows[0]["user"] == "What is a caterpillar?" and rows[0]["assistant"] == "a larva"
    if kind == "category_question_followup":
        assert rows[0]["target_turn_sequence"] == 1
    assert rows_from_bundle_text(bundle, ["What is a caterpillar?"], approved_head=head) == ([], {"heldout": 1})


def test_resealed_category_target_wrong_or_ambiguous_rejected():
    for prior, forged in [("What is a caterpillar?", True), ("What is a beetle?", False), ("What is it?", False)]:
        bundle, head = _category_bundle(prior, forged=forged, kind="category_question_followup")
        assert rows_from_bundle_text(bundle, approved_head=head) == ([], {"unverified_source_turn": 1})
