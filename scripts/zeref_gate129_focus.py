"""Confirm the owner read is inactive for every general probe, then reuse exact bare outputs."""

import json
import sys
from pathlib import Path

import torch

from beastbox.zeref_retention_v1 import Native, features
from scripts.zeref_gate129 import SEEDS, STAGES, check, engine, fmt, save


@torch.no_grad()
def focus(e, root):
    tok = e.tokenizer
    base = e.model.hebbian.out.weight
    original = base.clone()
    for k in STAGES:
        parent = root if k == 0 else root / f"chat{k}"
        prompts = [
            r[0]
            for t in ["nll", "chat", "doors"]
            for r in json.loads((parent / f"{t}.json").read_text())
        ]
        base.copy_(original + torch.load(root / f"delta{k}.pt", weights_only=True))
        copy = []
        for i in range(16):
            code = f"{i + 40}"
            p = fmt(f"Copy exactly this number and nothing else: {code}")
            r = e.complete(p, temperature=0, max_tokens=8)
            prompts.append(p)
            copy.append([p, code, r])
        seq = [torch.tensor(tok.encode(p, add_bos=True)) for p in prompts]
        ids = torch.nn.utils.rnn.pad_sequence(seq, batch_first=True)
        xs = features(e.model.token.weight, ids)
        powers = {}
        for s in SEEDS:
            path = root / str(s)
            net = Native(*torch.load(path / f"native-{k}.pt", weights_only=True), "")
            # Projection is arm-independent, calculated solely from adjacent embeddings.
            for arm in ("shuffle", "absent"):
                check(
                    torch.equal(
                        net.projector,
                        torch.load(path / f"{arm}-{k}.pt", weights_only=True)[0],
                    ),
                    "projector",
                )
            p = ((xs @ net.projector) * xs).sum(-1)
            powers[s] = [float(v[: len(t) - 1].max()) for v, t in zip(p, seq)]
            check(max(powers[s]) <= 0.5, "owner read active on chat, rerun with read")
        save(root / f"focus{k}.json", {"powers": powers, "copy": copy})
    base.copy_(original)


if __name__ == "__main__":
    focus(engine(sys.argv[1]), Path(sys.argv[2]))
