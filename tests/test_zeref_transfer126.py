import gzip
import json
from difflib import SequenceMatcher
from pathlib import Path

import pytest
from scripts.zeref_transfer_audit126 import ROOT, events, main


def test_full_evidence_recount():
    assert main() == json.loads((ROOT / "audit.json").read_bytes())


def test_stream_rejects_truncation_and_mutation():
    info = json.loads((ROOT / "mix.json").read_bytes())
    with gzip.open(ROOT / "mix.jsonl.gz", "rb") as stream:
        lines = stream.readlines()
    with pytest.raises(ValueError, match="truncation"):
        list(events(lines[:-1], info))
    lines[0] = lines[0].replace(b'"live":false', b'"live":true')
    with pytest.raises(ValueError, match="chain"):
        list(events(lines, info))


def test_shadow_budget_controls():
    torch = pytest.importorskip("torch")
    from beastbox.zeref_loop46 import paired_budget, Loop46

    for n in range(1, 32):
        lam = torch.linspace(0.01, 0.99, n)
        result = paired_budget(lam, 0.6)
        assert result.sum() == 2 * n
        assert (result[1:] <= result[:-1]).all()
    assert paired_budget(torch.tensor([0.96, 0.97, 0.21, 0.5]), 0.9).tolist() == [
        1,
        1,
        4,
        2,
    ]
    assert paired_budget(torch.ones(7), 0.8).tolist() == [2] * 7
    loop = Loop46(d=8)
    h = torch.randn(7, 1, 8)
    s = torch.zeros(7, 1, 54)
    c = torch.zeros(7, 62)
    with pytest.raises(ValueError):
        loop(h, s, c, c.bool(), matched=True)
    with torch.no_grad():
        with pytest.raises(ValueError):
            loop(h, s, c, c.bool(), matched=True, soft=True)
        with pytest.raises(ValueError):
            loop(
                h.transpose(0, 1), s.transpose(0, 1), c[:1], c[:1].bool(), matched=True
            )
        loop.halt_w[-1] = 10
        loop.w_out.copy_(0.1 * torch.eye(8))
        c[:3, -1] = 1.0
        out = loop(h, s, c, c.bool(), matched=True)
        assert out.executed == sum(out.active_counts) == 14
        assert sorted(out.depth.flatten().tolist()) == [1, 1, 2, 2, 2, 2, 4]
        for i in range(7):
            d = int(out.depth[i].item())
            ref = loop(
                h[i : i + 1], s[i : i + 1], c[i : i + 1], c[i : i + 1].bool(), fixed=d
            )
            torch.testing.assert_close(out.h[i], ref.h[0])
            torch.testing.assert_close(out.s[i], ref.s[0])


def test_contrast_curriculum_and_reply_scores(monkeypatch):
    torch = pytest.importorskip("torch")
    pytest.importorskip("safetensors")
    pytest.importorskip("tokenizers")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "models"))
    from scripts.zeref_intent_transfer126 import (
        contrast,
        curriculum,
        norm,
        TEST,
        DEV,
        score,
    )
    from scripts.zeref_depth_distill126 import target_depth

    rows = curriculum()
    assert len(rows) == 153
    assert not any("heya" in norm(r["user"]).split() for r in rows)
    assert (
        max(
            SequenceMatcher(None, norm(r["user"]), norm(q)).ratio()
            for r in rows
            for _, q in DEV + TEST
        )
        < 0.85
    )
    own = torch.tensor([4.0, 1.0], requires_grad=True)
    swap = torch.tensor([1.0, 4.0], requires_grad=True)
    loss, margin = contrast(own, swap)
    assert margin == 0
    loss.backward()
    assert (own.grad > 0).all() and (swap.grad < 0).all() and own.grad.sum() <= 1.250001
    with pytest.raises(ValueError):
        contrast(own, swap, temperature=0)
    assert target_depth(
        *[
            torch.tensor(x)
            for x in (
                [1.0, 3.0, 6.0],
                [2.0, 1.0, 0.1],
                [0.01, 0.2, 0.2],
                [0.0, 0.0, 0.2],
            )
        ]
    ).tolist() == [1, 2, 4]
    assert score("greet", " I am Zeref. Rawr.") == (False, True)
    assert score("identity", " I am Zeref. Rawr.") == (True, False)
    with gzip.open(ROOT / "intent.jsonl.gz", "rb") as stream:
        for line in stream:
            e = json.loads(line)["event"]
            if e["stage"] == "decode":
                assert score(e["kind"], e["reply"]) == (e["form_hit"], e["drift"])
