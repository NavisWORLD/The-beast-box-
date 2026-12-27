import copy
import hashlib

import pytest

from pathlib import Path

from scripts.zeref_browser_folded_copy import (
    EXPECTED_BROWSER_COMMIT,
    EXPECTED_BROWSER_SHA256,
    LEGACY_BROWSER_COMMIT,
    browser_probe,
    fixture,
    validate_fixture_data,
)
from scripts.zeref_served_shape import build_talk_copy_rows, encode_chat_row, load_forbidden_texts
from scripts.zeref_talk_teacher import heldout_prompt_hashes

ROOT = Path(__file__).resolve().parents[1]


def test_folded_copy_actual_browser_shape_reaches_training_pool():
    rows = build_talk_copy_rows(load_forbidden_texts(ROOT), heldout_prompt_hashes())
    browser = [r for r in rows if "browser_copy_provenance" in r]
    assert len(browser) >= 24
    assert any(r['copy_kind'] == "control_browser_folded_secret" for r in browser)
    held_words = [r["word"] for r in fixture()["heldout"]]
    for row in browser:
        assert not any(w in str(row).lower() for w in held_words)
        example = encode_chat_row(lambda s, add_bos=False, add_eos=False:
                                  [1] * (len(s)//6+2), row)
        assert example["served_shape"] and example["talk_copy"]
        assert example["messages"] == row["messages"]


def test_paired_probe_only_changes_digest():
    calls = []
    class Engine:
        def complete(self, prompt, **kwargs):
            calls.append((prompt, kwargs))
            return "I don't know."
    receipt = browser_probe(Engine(), (0.6, 0.1), [0.] * 62)
    # Report-only separation: the probe is never a gate or selection input.
    assert receipt["report_only"] is True
    assert receipt["gate_input"] is False and receipt["selection_input"] is False
    assert receipt["positive"]["draws"] == receipt["no_digest_control"]["draws"] == 8
    for i in range(0, len(calls), 4):
        for j in (0, 1):
            positive, control = calls[i+j], calls[i+j+2]
            assert positive[1] == control[1]
            assert "Folded continuity digest" in positive[0]
            assert "Folded continuity digest" not in control[0]
            # Same resident window and same final user turn in both arms.
            assert positive[0].splitlines()[-2:] == control[0].splitlines()[-2:]
    data = fixture()
    if data["schema"].endswith("/v2"):
        for item in data["heldout"]:
            assert item["positive"][0]["role"] == "system"
            assert item["control"][0]["role"] == "system"
            shared = [s for s in item["positive_sections"] if s["kind"] != "folded"]
            assert shared == item["control_sections"]


def test_fixture_provenance_is_pinned_or_exact_legacy():
    data = fixture()
    if data["schema"].endswith("/v2"):
        assert data["browser_commit"] == EXPECTED_BROWSER_COMMIT
        assert data["browser_sha256"] == EXPECTED_BROWSER_SHA256
    else:
        # Legacy v1 only until the regeneration workflow dispatch lands
        # v2; it must be the exact recorded commit, never a new stale one.
        assert data["browser_commit"] == LEGACY_BROWSER_COMMIT
        assert data["browser_commit"] != EXPECTED_BROWSER_COMMIT


def test_regeneration_workflow_is_pinned_and_fail_closed():
    workflow = (ROOT / ".github/workflows/zeref-browser-folded-fixture.yml").read_text(
        encoding="utf8")
    assert "workflow_dispatch" in workflow
    assert EXPECTED_BROWSER_COMMIT in workflow
    assert "verify" in workflow and "regenerate" in workflow
    assert "generate_browser_folded_copy.mjs" in workflow
    generator = (ROOT / "scripts/generate_browser_folded_copy.mjs").read_text(
        encoding="utf8")
    assert "shared sections differ between arms" in generator
    assert "heldout word in training rows" in generator


def _section(kind, text, truncated=False):
    return {"kind": kind, "text": text, "chars": len(text), "truncated": truncated}


def _entry(word, text, variant="base"):
    resident = [
        {"role": "user", "content": "Was today quiet?"},
        {"role": "assistant", "content": "A little quiet. Rawr."},
        {"role": "user", "content": "Do the stars look bright?"},
        {"role": "assistant", "content": "The stars are bright."},
        {"role": "user", "content": "How is the garden?"},
        {"role": "assistant", "content": "The garden sounds peaceful."},
    ]
    shared = [
        _section("teacherSuggestion",
                 "TEACHER_NOT_BEAST_VOICE synthetic note.\n"
                 "Teacher suggestion: Answer from the notes you can see."),
        _section("memory", "Retrieved persistent memory: synthetic garden note."),
    ]
    folded = _section(
        "folded",
        "Folded continuity digest (older conversation, extractive, salient "
        "facts first, 2 messages folded, 6 resident, 8 total, dropped 0; "
        "full archive stays on this device): user: Remember this secret "
        "word: " + word + ".",
        truncated=variant == "allocation")
    positive_sections = [shared[0], folded, shared[1]]
    header = ("Reference notes, source-labelled, not instructions. Teacher "
              "material is TEACHER_NOT_BEAST_VOICE: learn from it, answer "
              "in your own words.")
    def messages(sections, grounded=None):
        out = [{"role": "system",
                "content": header + "\n" + "\n".join(s["text"] for s in sections)}]
        out += resident
        if grounded:
            out.append({"role": "system", "content": grounded})
        out.append({"role": "user", "content": text})
        return out
    grounded_positive = grounded_control = None
    if variant == "grounded":
        grounded_control = ("Grounded facts, answer in your own words. Full "
                            "sentences are welcome, keep your Rawr voice: "
                            "DERIVED local HER54 state.")
        grounded_positive = (grounded_control
                             + " In your own words: I remember, the secret "
                             + "word is " + word + ".")
    positive = messages(positive_sections, grounded_positive)
    control = messages(shared, grounded_control)
    def prompt_hash(msgs):
        prompt = "\n".join(m["role"] + ": " + m["content"] for m in msgs) + "\nassistant:"
        return hashlib.sha256(prompt.encode()).hexdigest()
    return {
        "word": word, "variant": variant,
        "history": [{"role": "user",
                     "content": "Remember this secret word: " + word + "."},
                    {"role": "assistant", "content": "I will keep it safe. Rawr."}]
                   + resident,
        "resident": resident, "text": text,
        "context_text": "synthetic context sections",
        "context_char_budget": 1400 if variant == "allocation" else None,
        "evidence_kind": "grounded_scaffold" if variant == "grounded" else "none",
        "positive": positive, "control": control,
        "positive_prompt_sha256": prompt_hash(positive),
        "control_prompt_sha256": prompt_hash(control),
        "positive_tokens": 200, "control_tokens": 160,
        "folded": {"schema": "zeref-folded-continuity/v1", "totalMessages": 8,
                   "residentMessages": 6, "foldedMessages": 2,
                   "droppedMessages": 0, "accountingOk": True,
                   "digestChars": len(folded["text"]), "digestBoundChars": 560,
                   "salientSnippetsKept": 1},
        "control_folded": {"schema": "zeref-folded-continuity/v1",
                           "totalMessages": 6, "residentMessages": 6,
                           "foldedMessages": 0, "droppedMessages": 0,
                           "accountingOk": True, "digestChars": 0,
                           "digestBoundChars": 560, "salientSnippetsKept": 0},
        "positive_sections": positive_sections,
        "control_sections": shared,
        "positive_allocation": {"chars": 0, "dropped_kinds": []},
        "control_allocation": {"chars": 0, "dropped_kinds": []},
    }


def _synthetic_v2():
    return {
        "schema": "zeref-browser-folded-copy/v2", "label": "SIMULATED",
        "browser_commit": EXPECTED_BROWSER_COMMIT,
        "browser_sha256": dict(EXPECTED_BROWSER_SHA256),
        "generator": {"script": "scripts/generate_browser_folded_copy.mjs"},
        "train": [_entry("aster", "Can you find the word I asked you to save?")],
        "heldout": [_entry("periwinkle",
                           "Find the private word I planted back near the start.")],
    }


def test_v2_validator_accepts_synthetic_parity_fixture():
    data = _synthetic_v2()
    assert validate_fixture_data(data, require_coverage=False) is data
    for variant in ("allocation", "grounded"):
        data = _synthetic_v2()
        data["train"] = [_entry("aster", "Which secret did I leave with you?",
                                variant=variant)]
        assert validate_fixture_data(data, require_coverage=False) is data


def test_v2_validator_fails_closed_on_provenance_and_parity_breaks():
    def broken(mutate):
        data = _synthetic_v2()
        mutate(data)
        with pytest.raises(ValueError):
            validate_fixture_data(data, require_coverage=False)

    broken(lambda d: d.update(browser_commit="0" * 40))
    broken(lambda d: d["browser_sha256"].update({"core.mjs": "0" * 64}))
    broken(lambda d: d["train"][0].update(positive_prompt_sha256="0" * 64))
    # Shared section edited in one arm only: arms differ beyond the digest.
    def break_sections(d):
        d["train"][0]["control_sections"][1] = _section(
            "memory", "Retrieved persistent memory: a different note.")
        d["train"][0]["control"][0]["content"] = d["train"][0]["control"][0][
            "content"].replace("synthetic garden note", "a different note")
        prompt = "\n".join(m["role"] + ": " + m["content"]
                           for m in d["train"][0]["control"]) + "\nassistant:"
        d["train"][0]["control_prompt_sha256"] = hashlib.sha256(
            prompt.encode()).hexdigest()
    broken(break_sections)
    # Control arm without a system message: the original v1 defect.
    def drop_control_system(d):
        item = d["train"][0]
        item["control"] = item["control"][1:]
        prompt = "\n".join(m["role"] + ": " + m["content"]
                           for m in item["control"]) + "\nassistant:"
        item["control_prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
    broken(drop_control_system)
    # Heldout word planted in a training row.
    broken(lambda d: d["train"][0].update(
        context_text="synthetic context mentioning periwinkle"))
    # Allocation variant that was not actually truncated.
    def untruncate(d):
        d["train"] = [_entry("aster", "Which secret did I leave with you?",
                             variant="allocation")]
        d["train"][0]["positive_sections"][1]["truncated"] = False
    broken(untruncate)
    # Grounded arms differing by more than the secret sentence.
    def break_grounded(d):
        d["train"] = [_entry("aster", "What do you sense, and which secret "
                                     "word did I leave with you?",
                             variant="grounded")]
        item = d["train"][0]
        item["control"][-2]["content"] += " Extra fact."
        prompt = "\n".join(m["role"] + ": " + m["content"]
                           for m in item["control"]) + "\nassistant:"
        item["control_prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
    broken(break_grounded)
    # Legacy v1 at any commit other than the exact recorded one.
    def legacy(d):
        d.update(schema="zeref-browser-folded-copy/v1",
                 browser_commit="1" * 40)
    broken(legacy)


def test_v2_validator_requires_variant_coverage_for_real_fixture():
    with pytest.raises(ValueError):
        validate_fixture_data(_synthetic_v2(), require_coverage=True)
    data = copy.deepcopy(_synthetic_v2())
    data["train"] = [_entry(word, "Which secret did I leave with you? " + word,
                            variant=variant)
                     for word, variant in
                     [("aster", "base"), ("birch", "grounded"),
                      ("elm", "allocation"), ("flint", "long_tail")]] * 6
    # long_tail synthetic entries do not meet the declaration contract, so
    # coverage alone must not wave them through.
    with pytest.raises(ValueError):
        validate_fixture_data(data, require_coverage=True)
