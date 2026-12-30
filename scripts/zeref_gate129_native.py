"""Write ledger and fold transient coordinates into native matrices on a disposable Engine."""

import json
import math
import struct
import sys
from pathlib import Path

import torch

from beastbox.zeref_retention_v1 import (
    FAST,
    FLUSH,
    Native,
    Trace,
    dual,
    encode_post,
    features,
    shutter,
)
from scripts.zeref_gate129 import (
    SEEDS,
    SOURCE,
    STAGES,
    canonical,
    check,
    engine,
    save,
    sha,
)

EVID = Path("evidence/zeref-retention-gate-v1")
ARMS = {"native": "authentic", "shuffle": "within_block_shuffled", "absent": "zero"}


def signals(arm):
    frame = json.loads((EVID / "frame.json").read_text())
    meta = json.loads(SOURCE.read_text())
    name = ARMS[arm]
    c = meta["arm_vectors"][name]
    mask = meta["signal_present_mask"] if arm != "absent" else [False] * 62
    digest = sha(struct.pack("<62f", *c))
    check(
        digest == meta["arm_hashes"][name + "_sha256"]
        and frame["source"] == meta["metadata_source"]["sha"],
        "frame",
    )
    check(
        all(
            ok and 0 <= age and (limit is None or age <= limit)
            for age, limit, ok in frame["blocks"].values()
        ),
        "stale replay",
    )
    p = frame["ones"] / frame["bits"]
    entropy = -sum(q * math.log2(q) for q in (p, 1 - p) if q)
    return {
        **frame,
        "arm": arm,
        "vector": digest,
        "mask": sha(bytes(mask)),
        "present": sum(mask),
        "H": entropy if any(mask) else 0.0,
        "energy_used": frame["energy"] if any(mask) else 0.0,
        "freshness": "archival only, as of source clock",
        "label": "IBM RECORDED-derived, Rigetti SIMULATED",
    }, torch.tensor(c, dtype=torch.double)


@torch.no_grad()
def build(e, folder, arm, events):
    signal, c = signals(arm)
    rows = json.loads((folder / "plan.json").read_text())
    rows = [r for r in rows if r["group"] != "control"]
    ids = torch.tensor([e.tokenizer.encode(r["name"]) for r in rows])
    x = features(e.model.token.weight, ids)[:, 0]
    h = torch.load(folder / "support.pt", weights_only=True)[ARMS[arm]]
    y = torch.tensor([[r["token"], e.tokenizer.eos_id] for r in rows])
    post = encode_post(e.model, h, y)
    z = e.model.norm(h) @ e.model.token.weight.T
    err = 1 - z.softmax(-1).gather(-1, y[..., None]).squeeze(-1).mean(1).double()
    header = {
        "frame": signal,
        "support": sha(canonical(rows)),
        "features": sha(x.numpy().tobytes()),
        "post": sha(post.numpy().tobytes()),
        "errors": err.tolist(),
        "pin": e.info()["checkpoint_sha256"],
    }
    root = sha(canonical(header))
    trace = Trace(len(x))
    zeros = torch.zeros_like(trace.e)
    n = torch.zeros(54, dtype=torch.double)
    stats = {}
    journal = []
    overlap = (x.double() @ x.double().T).abs().clamp(max=1)
    check(float(overlap.fill_diagonal_(0).max()) < 0.5, "interference bound")
    for t in range(96 + FLUSH + 5120):
        k = t + 1 - 96 - FLUSH
        j = t if t < 96 else 95 + k if 1 <= k <= 32 else -1
        impulse = zeros.clone()
        if j >= 0:
            impulse[j] = 1
        # N is a shadow cyclic shift (orthogonal P), driven by the recorded bus.
        n = torch.sin(n.roll(1) + c[:54])
        novelty = 1 - trace.s.clamp(0, 1)
        load = (
            trace.s.clamp(0, 1)
            if j < 0
            else torch.maximum(trace.s.clamp(0, 1), overlap[j])
        )
        gate = shutter(
            novelty,
            err,
            trace.e * (1 - FAST),
            load,
            zeros + signal["H"],
            zeros + signal["energy_used"],
        )
        credit = gate * trace.e
        trace.advance(impulse, gate)
        opt = events[k - 1][-1] if k > 0 else None
        body = [
            trace.tick,
            j,
            sha(n.numpy().tobytes()),
            float(n.abs().max()),
            float(trace.e.norm()),
            float(credit.sum()),
            float(trace.f.norm()),
            float(trace.s.norm()),
            float(load.mean()),
            float(novelty.mean()),
            float(gate.mean()),
            opt,
        ]
        root = sha(canonical([root, body]))
        journal.append(body + [root])
        if k in STAGES:
            count = 96 if k == 0 else 128
            strength = (trace.s + trace.f)[:count].clone()
            net = Native.form(x[:count], post[:count], strength, root)
            # Store only compiled weights, never identity/answer pairs for inference.
            mats = (net.projector, net.synapses)
            file = folder / f"{arm}-{k}.pt"
            torch.save(mats, file)
            readback = torch.load(file, weights_only=True)
            check(all(torch.equal(u, v) for u, v in zip(mats, readback)), "reload")
            stats[k] = {
                "head": root,
                "min_sv": dual(x[:count])[1],
                "weights": sha(file.read_bytes()),
                "gain": strength.tolist(),
                "rank": count,
                "slow": trace.s[:count].tolist(),
                "fast": trace.f[:count].tolist(),
            }
    save(
        folder / (arm + ".json"), {"header": header, "states": stats, "ticks": journal}
    )


if __name__ == "__main__":
    root = Path(sys.argv[2])
    e = engine(sys.argv[1])
    events = json.loads((root / "optimizer.json").read_text())["events"]
    for seed in SEEDS:
        for a in ARMS:
            build(e, root / str(seed), a, events)
            print(seed, a, flush=True)
