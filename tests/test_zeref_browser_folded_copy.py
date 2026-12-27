from pathlib import Path

from scripts.zeref_browser_folded_copy import fixture, browser_probe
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
    assert receipt["gate_input"] is False and receipt["selection_input"] is False
    assert receipt["positive"]["draws"] == receipt["no_digest_control"]["draws"] == 8
    for i in range(0, len(calls), 4):
        for j in (0, 1):
            a, b = calls[i+j], calls[i+j+2]
            assert a[1] == b[1]
            assert a[0].split("\n", 2)[2] == b[0]
            assert "Folded continuity digest" in a[0]
            assert "Folded continuity digest" not in b[0]
