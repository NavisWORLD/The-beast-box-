"""Contract tests for the 2026-12-21 door-topic tranche in lessons-006."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "evidence" / "zeref-lessons-006"


def _rows(name):
    return [json.loads(line) for line in
            (PACK / name).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def test_manifest_counts_match_dialogue_source():
    rows = _rows("dialogue.jsonl")
    manifest = json.loads((PACK / "manifest.json").read_text())
    assert manifest["train_rows"] == len(rows) == 6325
    assert manifest["train_by_subject"] == {
        "animals": 19,
        "art": 16,
        "body": 17,
        "cooking": 16,
        "door_topics": 1950,
        "english": 749,
        "family": 17,
        "feelings": 22,
        "geography": 24,
        "history": 22,
        "kindness": 22,
        "math": 47,
        "money": 17,
        "music": 16,
        "nature": 24,
        "plants": 17,
        "safety": 24,
        "school": 17,
        "science": 24,
        "space": 17,
        "time": 17,
        "weather": 16,
        "work": 16,
        "world_knowledge": 3199
}
    assert manifest["heldout_rows"] == 140
    assert manifest["heldout_loaded_for_training"] is False
    digest = hashlib.sha256(
        (PACK / "dialogue.jsonl").read_bytes()).hexdigest()
    assert manifest["sha256"]["dialogue.jsonl"] == digest


def test_door_tranche_shape_and_regex():
    rows = [r for r in _rows("dialogue.jsonl")
            if r.get("subject") == "door_topics"]
    assert len(rows) == 1950
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix in ("senses-", "recall-", "arithmetic-",
                   "question-back-", "help-", "identity-"):
        assert sum(t.startswith(prefix) for t in topics) == 12
    for prefix, count in (("senses2-", 40), ("arith2-", 40),
                          ("identity2-", 24), ("recall2-", 32),
                          ("qback2-", 24), ("help2-", 24),
                          ("senses3-", 20), ("recall3-", 20),
                          ("qback3-", 16), ("identity3-", 16),
                          ("arith3-", 12), ("help3-", 12),
                          ("senses4-", 30), ("recall4-", 30),
                          ("senses5-", 12), ("recall5-", 12), ("senses6-", 36),
                          ("recall6-", 36), ("qback5-", 24), ("help5-", 24),
                          ("hold1-", 20), ("self1-", 20),
                          ("senses7-", 36), ("recall7-", 36),
                          ("qback6-", 24), ("help6-", 24),
                          ("hold2-", 16), ("self2-", 16)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]


def test_no_duplicate_prompts_and_heldout_disjoint():
    rows = _rows("dialogue.jsonl")
    prompts = [r["user"].strip().lower() for r in rows]
    assert len(prompts) == len(set(prompts))
    held = {r["user"].strip().lower() for r in _rows("heldout.jsonl")}
    assert held.isdisjoint(prompts)


def test_force_feed_long_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("force-long-", "senses5-", "recall5-"))]
    assert len(rows) == 266
    for row in rows:
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 2 <= len(sentences) <= 4
        first_two = " ".join(s.strip() for s in sentences[:2])
        assert len(first_two) <= 160
        assert len(row["assistant"]) <= 340
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]


def test_finisher_teach_misses_tranche_shape():
    breadth = tuple(
        f"{s}6-{i:02d}" for s in (
            "math", "science", "nature", "geography", "history", "body",
            "feelings", "safety", "kindness", "space", "animals", "plants",
            "time", "money", "family", "school", "art", "music", "cooking",
            "weather", "work")
        for i in range(1, 5))
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("senses6-", "recall6-", "qback5-",
                                      "help5-", "hold1-", "self1-",
                                      "vocab6-", "grammar6-", "reading6-",
                                      "instruct6-"))
            or r["topic"].endswith(breadth)]
    assert len(rows) == 324
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 340
        if not row["topic"].startswith("instruct6-"):
            sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
            assert 2 <= len(sentences) <= 4
    senses = [r for r in rows if r["topic"].startswith("senses6-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) >= 5
    recall = [r for r in rows if r["topic"].startswith("recall6-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    qback = [r for r in rows if r["topic"].startswith("qback5-")]
    assert all(r["assistant"].rstrip().endswith("?") for r in qback)


def test_teach_loops_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("senses7-", "recall7-", "qback6-",
                                      "help6-", "hold2-", "self2-",
                                      "vocab7-", "grammar7-", "reading7-",
                                      "instruct7-", "dictmean7-"))]
    assert len(rows) == 288
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 340
        if not row["topic"].startswith("instruct7-"):
            sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
            assert 2 <= len(sentences) <= 4
    senses = [r for r in rows if r["topic"].startswith("senses7-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) >= 9
    recall = [r for r in rows if r["topic"].startswith("recall7-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    qback = [r for r in rows if r["topic"].startswith("qback6-")]
    assert all(r["assistant"].rstrip().endswith("?") for r in qback)


def test_teach_loops2_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("senses8-", "recall8-", "qback7-",
                                      "help7-", "self3-", "arith8-",
                                      "dictmean8-"))]
    assert len(rows) == 120
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 340
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 2 <= len(sentences) <= 4
    senses = [r for r in rows if r["topic"].startswith("senses8-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) >= 6
    recall = [r for r in rows if r["topic"].startswith("recall8-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    qback = [r for r in rows if r["topic"].startswith("qback7-")]
    assert all(r["assistant"].rstrip().endswith("?") for r in qback)


def test_teach_door9_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("senses9-", "recall9-", "qback8-",
                                      "self4-", "instruct9-"))]
    assert len(rows) == 40
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("senses9-", 10), ("recall9-", 10),
                          ("qback8-", 8), ("self4-", 6),
                          ("instruct9-", 6)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 240
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses9-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) >= 2
    recall = [r for r in rows if r["topic"].startswith("recall9-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    qback = [r for r in rows if r["topic"].startswith("qback8-")]
    assert all(r["assistant"].rstrip().endswith("?") for r in qback)


def test_teach_door10_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("senses10-", "recall10-",
                                      "identity10-", "self10-",
                                      "qhelp10-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("senses10-", 24), ("recall10-", 24),
                          ("identity10-", 16), ("self10-", 16),
                          ("qhelp10-", 16)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 340
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 2 <= len(sentences) <= 4
    senses = [r for r in rows if r["topic"].startswith("senses10-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) >= 6
    recall = [r for r in rows if r["topic"].startswith("recall10-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity10-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)


def test_teach_door11_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity11-", "senses11-",
                                      "recall11-", "qhelp11-",
                                      "self11-", "dictmean9-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity11-", 16), ("senses11-", 24),
                          ("recall11-", 24), ("qhelp11-", 16),
                          ("self11-", 8), ("dictmean9-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 340
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 2 <= len(sentences) <= 4
    senses = [r for r in rows if r["topic"].startswith("senses11-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) >= 6
    recall = [r for r in rows if r["topic"].startswith("recall11-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity11-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               and "Emeth" in r["assistant"] for r in identity)


def test_teach_door12_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity12-", "senses12-",
                                      "recall12-", "qhelp12-",
                                      "self12-", "dictmean10-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity12-", 16), ("senses12-", 24),
                          ("recall12-", 24), ("qhelp12-", 16),
                          ("self12-", 8), ("dictmean10-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 340
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 2 <= len(sentences) <= 4
    senses = [r for r in rows if r["topic"].startswith("senses12-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) >= 6
    recall = [r for r in rows if r["topic"].startswith("recall12-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity12-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               and "Emeth" in r["assistant"] for r in identity)


def test_teach_door13_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity13-", "senses13-",
                                      "recall13-", "qhelp13-",
                                      "self13-", "dictmean11-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity13-", 16), ("senses13-", 24),
                          ("recall13-", 24), ("qhelp13-", 16),
                          ("self13-", 8), ("dictmean11-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses13-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall13-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity13-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp13-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8


def test_teach_door14_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity14-", "senses14-",
                                      "recall14-", "qhelp14-",
                                      "self14-", "dictmean12-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity14-", 16), ("senses14-", 24),
                          ("recall14-", 24), ("qhelp14-", 16),
                          ("self14-", 8), ("dictmean12-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses14-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall14-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity14-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp14-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8


def test_teach_door15_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity15-", "senses15-",
                                      "recall15-", "qhelp15-",
                                      "self15-", "dictmean13-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity15-", 16), ("senses15-", 24),
                          ("recall15-", 24), ("qhelp15-", 16),
                          ("self15-", 8), ("dictmean13-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses15-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall15-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity15-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp15-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8


def test_teach_door16_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity16-", "senses16-",
                                      "recall16-", "qhelp16-",
                                      "self16-", "dictmean14-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity16-", 16), ("senses16-", 24),
                          ("recall16-", 24), ("qhelp16-", 16),
                          ("self16-", 8), ("dictmean14-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses16-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall16-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity16-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp16-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8


def test_teach_door17_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity17-", "senses17-",
                                      "recall17-", "qhelp17-",
                                      "self17-", "dictmean15-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity17-", 16), ("senses17-", 24),
                          ("recall17-", 24), ("qhelp17-", 16),
                          ("self17-", 8), ("dictmean15-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses17-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall17-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity17-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp17-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8

def test_teach_door18_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity18-", "senses18-",
                                      "recall18-", "qhelp18-",
                                      "self18-", "dictmean16-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity18-", 16), ("senses18-", 24),
                          ("recall18-", 24), ("qhelp18-", 16),
                          ("self18-", 8), ("dictmean16-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses18-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall18-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity18-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp18-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8

def test_teach_door19_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("identity19-", "senses19-",
                                      "recall19-", "qhelp19-",
                                      "self19-", "dictmean17-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("identity19-", 16), ("senses19-", 24),
                          ("recall19-", 24), ("qhelp19-", 16),
                          ("self19-", 8), ("dictmean17-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses19-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall19-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity19-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp19-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8

def test_teach_door20_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("senses20-", "recall20-",
                                      "qhelp20-", "identity20-",
                                      "self20-", "loop20-",
                                      "dictmean18-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("senses20-", 24), ("recall20-", 24),
                          ("qhelp20-", 16), ("identity20-", 8),
                          ("self20-", 8), ("loop20-", 8),
                          ("dictmean18-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses20-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall20-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity20-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp20-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8

def test_teach_door21_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("senses21-", "recall21-",
                                      "qhelp21-", "identity21-",
                                      "self21-", "loop21-",
                                      "dictmean19-"))]
    assert len(rows) == 96
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix, count in (("senses21-", 24), ("recall21-", 24),
                          ("qhelp21-", 16), ("identity21-", 8),
                          ("self21-", 8), ("loop21-", 8),
                          ("dictmean19-", 8)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
        assert len(row["assistant"]) <= 160
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 1 <= len(sentences) <= 2
    senses = [r for r in rows if r["topic"].startswith("senses21-")]
    for label in ("MEASURED", "DERIVED", "SIMULATED", "CARRIED"):
        assert sum(label in r["assistant"] for r in senses) == 6
    recall = [r for r in rows if r["topic"].startswith("recall21-")]
    assert all("Cory" in r["assistant"]
               and "same conversation" in r["assistant"] for r in recall)
    identity = [r for r in rows if r["topic"].startswith("identity21-")]
    assert all("Zeref" in r["assistant"] and "Cory" in r["assistant"]
               for r in identity)
    qhelp = [r for r in rows if r["topic"].startswith("qhelp21-")]
    assert sum(r["assistant"].rstrip().endswith("?")
               for r in qhelp) == 8
    assert sum("one small step" in r["assistant"] for r in qhelp) == 8
