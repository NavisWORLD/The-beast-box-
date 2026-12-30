"""Unrelated optimizer stream. No evaluation inputs or answers."""

import math
import sys
from pathlib import Path

import torch
import torch.nn.functional as F

from scripts.zeref_gate129 import STAGES, check, engine, fmt, save, sha


def stream(e, out):
    m = e.model
    base = m.hebbian.out.weight
    delta = torch.nn.Parameter(torch.zeros_like(base))
    stepper = torch.optim.AdamW([delta], lr=0.015, weight_decay=0.0)
    data = []
    for i in range(32):
        ids = e.tokenizer.encode(
            fmt(f"Repeat digit {i % 10} on slip {i}."), add_bos=True
        )
        y = e.tokenizer.encode(" " + str(i % 10), add_eos=True)
        x = []
        r = []
        h = m.hebbian.register_forward_hook(lambda mod, a, b: x.append(b[0]))
        g = m.hebbian.out.register_forward_pre_hook(lambda mod, a: r.append(a[0]))
        try:
            m(torch.tensor([(ids + y)[:-1]]))
        finally:
            h.remove()
            g.remove()
        data.append((x[0][0, -len(y) :], r[0][0, -len(y) :], torch.tensor(y)))
    gain = m.hebbian.gate_logit.sigmoid()
    # trust radius 1/sqrt(5120) of initial projection norm, below legacy cap
    radius = min(40.0, float(base.norm()) / math.sqrt(STAGES[-1]))
    proof = []
    for k in range(5121):
        if k in STAGES:
            torch.save(delta.detach(), out / f"delta{k}.pt")
            print(k, radius, float(delta.detach().norm()), flush=True)
        if k == 5120:
            break
        x, r, y = data[k % 32]
        stepper.zero_grad(set_to_none=True)
        logits = m.norm(x + gain * F.linear(r, delta)) @ m.token.weight.T
        loss = F.cross_entropy(logits, y)
        loss.backward()
        stepper.step()
        with torch.no_grad():
            delta.mul_(min(1.0, radius / max(float(delta.norm()), 1e-12)))
            check(torch.isfinite(delta).all(), "optimizer")
            proof.append(
                [
                    k + 1,
                    k % 32,
                    float(loss.detach()),
                    float(delta.norm()),
                    sha(delta.numpy().tobytes()),
                ]
            )
    save(out / "optimizer.json", {"radius": radius, "events": proof})


if __name__ == "__main__":
    stream(engine(sys.argv[1]), Path(sys.argv[2]))
