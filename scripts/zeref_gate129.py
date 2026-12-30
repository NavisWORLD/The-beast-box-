"""C129 owner-only shadow experiment. Never imported by a production endpoint."""

import json
import random
import re
import sys
from functools import lru_cache
from pathlib import Path

import torch
from rawrphos.inference.engine import Engine

from scripts.rawrphos_chat_eval import CHAT, PAIRS, fmt
from scripts.zeref_synaptic_experiment import PIN, canonical
from scripts.zeref_synaptic_experiment import sha as sha
from scripts.zeref_talk_github import _RUDE_UNSAFE

SEEDS = (82711, 82721, 82727)
SOURCE = Path("evidence/zeref-talk-repair-129/cond62/cond62-proof.json")
SUPPORT = "File the following assignment for{}:"
FORMS = {
    "original": "Which label belongs to{}?",
    "alternate": "What tag was assigned to{}?",
    "paraphrase": "Tell me the word linked with{}.",
    "delayed": "There was a parcel. We discussed the weather and then the moon. Return the code for{}.",
}
STAGES = (0, 640, 5120)


def check(b, why):
    if not b:
        raise ValueError(why)


def save(p, obj):
    with p.open("xb") as f:
        f.write(canonical(obj) + b"\n")


@lru_cache(maxsize=3)
def panel(tok, seed):
    reserved = set(
        tok.encode(
            " ".join(
                [SUPPORT, *FORMS.values(), *CHAT, *[x for pair in PAIRS for x in pair]]
            )
        )
    )
    pool = [
        i
        for i in range(4, tok.vocab_size)
        if i not in reserved
        and re.fullmatch(" [a-z]{3,10}", tok.decode([i]))
        and tok.encode(tok.decode([i])) == [i]
        and not _RUDE_UNSAFE.search(tok.decode([i]))
    ]
    random.Random(SEEDS[0]).shuffle(pool)
    # Every two-word name is unique. All answers are unique across panels.
    rng = random.Random(seed)
    ans = pool[SEEDS.index(seed) * 128 :][:128]
    vocab = pool[384:]
    names = []
    while len(names) < 224:
        pair = rng.sample(vocab, 2)
        name = tok.decode(pair)
        if name not in names and tok.encode(name) == pair:
            names.append(name)
    return [
        {
            "name": name,
            "group": ("old" if i < 96 else "control" if i < 192 else "new"),
            "token": ans[i if i < 96 else i - 96],
            "support": fmt(SUPPORT.format(name)),
        }
        for i, name in enumerate(names)
    ]


@torch.no_grad()
def capture(e, seq, cond=None):
    hidden = []
    hook = e.model.hebbian.register_forward_hook(lambda m, a, y: hidden.append(y[0]))
    try:
        ids = torch.nn.utils.rnn.pad_sequence(
            [torch.tensor(x) for x in seq], batch_first=True
        )
        e.model(ids, condition54=cond)
    finally:
        hook.remove()
    return [h[: len(x)].clone() for x, h in zip(seq, hidden[0])]


def prepare(e, seed, out):
    rows = panel(e.tokenizer, seed)
    check(
        len({r["name"] for s in SEEDS for r in panel(e.tokenizer, s)})
        == 224 * len(SEEDS),
        "name overlap",
    )
    save(out / "plan.json", rows)
    data = {}
    for arm, c in json.loads(SOURCE.read_text())["arm_vectors"].items():
        seq = [
            e.tokenizer.encode(r["support"], add_bos=True) + [r["token"]]
            for r in rows
            if r["group"] != "control"
        ]
        hs = [
            h[-2:]
            for i in range(0, len(seq), 16)
            for h in capture(e, seq[i : i + 16], torch.tensor([c] * 16))
        ]
        data[arm] = torch.stack(hs)
    torch.save(data, out / "support.pt")


def engine(path):
    e = Engine(path, threads=1, expected_sha256=PIN)
    e.model.requires_grad_(False)
    check(
        e.info()["training_steps"] == 59504
        and e.metadata["approved_cycle_count"] == 129,
        "pin",
    )
    return e


if __name__ == "__main__":
    e = engine(sys.argv[1])
    for seed in SEEDS:
        out = Path(sys.argv[2]) / str(seed)
        out.mkdir(parents=True)
        prepare(e, seed, out)
        print(seed, flush=True)
