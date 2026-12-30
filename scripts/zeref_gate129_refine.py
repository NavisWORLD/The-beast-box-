"""Compile the competitor-aware variant from the exact same support and traces."""

import json
import sys
from pathlib import Path

import torch

from beastbox.zeref_retention_v1 import Native, contrast_post, features
from scripts.zeref_gate129 import SEEDS, STAGES, canonical, check, engine, save, sha
from scripts.zeref_gate129_native import ARMS


@torch.no_grad()
def refine(e, folder):
    rows = [
        r
        for r in json.loads((folder / "plan.json").read_text())
        if r["group"] != "control"
    ]
    ids = torch.tensor([e.tokenizer.encode(r["name"]) for r in rows])
    x = features(e.model.token.weight, ids)[:, 0]
    y = torch.tensor([[r["token"], e.tokenizer.eos_id] for r in rows])
    data = torch.load(folder / "support.pt", weights_only=True)
    for arm, name in ARMS.items():
        result = {}
        old = json.loads((folder / f"{arm}.json").read_text())
        check(sha(x.numpy().tobytes()) == old["header"]["features"], "lift")
        post, lo, hi = contrast_post(e.model, data[name], y)
        for k in STAGES:
            state = old["states"][str(k)]
            n = state["rank"]
            header = {
                "previous": state["head"],
                "post": sha(post[:n].numpy().tobytes()),
                "lo": lo[: 2 * n].tolist(),
                "hi": hi[: 2 * n].tolist(),
            }
            digest = sha(canonical(header))
            net = Native.form(
                x[:n], post[:n], torch.tensor(state["gain"], dtype=torch.double), digest
            )
            path = folder / f"v2-{arm}-{k}.pt"
            check(
                torch.equal(
                    net.projector,
                    torch.load(folder / f"{arm}-{k}.pt", weights_only=True)[0],
                ),
                "same admission",
            )
            torch.save((net.projector, net.synapses), path)
            result[str(k)] = {
                "head": digest,
                "weights": sha(path.read_bytes()),
                "header": header,
            }
        save(folder / f"v2-{arm}.json", {"states": result})
        print(folder, arm, float(lo.min()), float((hi - lo).max()), flush=True)


if __name__ == "__main__":
    e = engine(sys.argv[1])
    for seed in SEEDS:
        refine(e, Path(sys.argv[2]) / str(seed))
