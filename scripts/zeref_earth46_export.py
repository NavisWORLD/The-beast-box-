"""Local, non-releasable export probe. No production manifest or history writes."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from scripts.zeref_earth46 import PIN, check, digest, load
from scripts.zeref_earth46_score import restore


class ActiveStep(torch.nn.Module):
    """Keep dynamic active indices in the trace, including zero survivors."""

    def __init__(self, base, loop, tau):
        super().__init__()
        self.base = base
        self.loop = loop
        self.tau = tau

    def boundary(self, h0, s0, c):
        w = self.loop
        origin = h0[0]
        ah = F.linear(origin, w.a_input)
        h, s = origin, s0[0]
        alive = torch.arange(origin.size(0), device=h.device)
        depth = torch.zeros_like(alive)
        survival = torch.ones_like(h[:, 0])
        for k in range(4):
            x = (
                h.index_select(0, alive)
                + ah.index_select(0, alive)
                + w.pass_embeddings[k]
            )
            prev = s.index_select(0, alive)
            a = torch.tanh(x + F.linear(x, w.w_hh) + F.linear(prev, w.w_hs, w.bias_h))
            b = torch.tanh(F.linear(prev, w.w_ss) + F.linear(a, w.w_sh, w.bias_s))
            omega = torch.tanh(F.linear(a, w.w_oh) + F.linear(b, w.w_os, w.bias_o))
            norm = a * torch.rsqrt(a.square().mean(-1, keepdim=True) + 1e-8)
            z = (
                torch.cat((norm, b, omega, c.expand(a.size(0), 62)), 1) @ w.halt_w
                + w.halt_b
            )
            survival = survival * (1 - z.sigmoid())
            h = h.scatter(0, alive[:, None].expand_as(a), a)
            s = s.scatter(0, alive[:, None].expand_as(b), b)
            depth = depth.scatter(0, alive, torch.full_like(alive, k + 1))
            keep = torch.nonzero(1 - survival < self.tau).flatten()
            alive = alive.index_select(0, keep)
            survival = survival.index_select(0, keep)
        return h0 + F.linear(h - origin, w.w_out)[None], depth[None]

    def forward(self, ids, pk, pv, ps, fast, c):
        mask = torch.ones((1, pk.shape[3]), dtype=torch.bool)
        past = [
            {"key": pk[j], "value": pv[j], "state": ps[j], "key_mask": mask}
            for j in range(46)
        ]
        past[-1]["hebbian_fast"] = fast
        depths = []

        def apply(h, s):
            out, d = self.boundary(h, s, c)
            depths.append(d)
            return out, {}

        out = self.base(
            ids, past_key_values=past, use_cache=True, condition54=c, loop46=apply
        )
        cache = out["past_key_values"]
        return (
            out["logits"][:, -1],
            torch.stack([v["key"] for v in cache]),
            torch.stack([v["value"] for v in cache]),
            torch.stack([v["state"] for v in cache]),
            cache[-1]["hebbian_fast"],
            depths[0],
        )


@torch.no_grad()
def run(e, source, out):
    import onnx
    from onnx.reference import ReferenceEvaluator

    from beastbox.zeref_loop46 import Route
    from scripts.zeref_onnx_export import _hebbian_forward_for_export

    net, tau = restore(source, 0)
    step = ActiveStep(e.model, net, tau).eval()
    out.mkdir(parents=True, exist_ok=False)
    path = out / "experimental.onnx"
    c = torch.zeros(1, 62)

    def empty(n):
        return (
            torch.zeros(46, 1, 4, n, 64),
            torch.zeros(46, 1, 4, n, 64),
            torch.zeros(46, 1, n, 54),
            torch.zeros(1, 32, 32),
        )

    args = (torch.tensor([[1, 2, 3]]), *empty(2), c)
    names = ["ids", "pk", "pv", "ps", "fast", "condition62"]
    axes = {
        "ids": {1: "T"},
        "pk": {3: "S"},
        "pv": {3: "S"},
        "ps": {2: "S"},
        "nk": {3: "N"},
        "nv": {3: "N"},
        "ns": {2: "N"},
        "loop46_depth": {1: "T"},
    }
    mem = step.base.hebbian
    mem.forward = _hebbian_forward_for_export.__get__(mem)
    try:
        torch.onnx.export(
            step,
            args,
            str(path),
            input_names=names,
            output_names=["logits", "nk", "nv", "ns", "nfast", "loop46_depth"],
            dynamic_axes=axes,
            opset_version=17,
            dynamo=False,
        )
    finally:
        del mem.forward
    graph = onnx.load(str(path))
    onnx.checker.check_model(graph)
    session = ReferenceEvaluator(graph)
    cases = []
    for prompt in ["A", "How do shadows form?", "Is this a story or an observation?"]:
        route = Route(e.model, net, c, c.bool(), "live", tau=tau)
        past = None
        cache = [v.numpy() for v in empty(0)]
        ids = e.tokenizer.encode("user: " + prompt + "\nassistant:", add_bos=True)
        for j in range(3):
            x = torch.tensor([ids])
            target = route(x, past_key_values=past, use_cache=True)
            past = target["past_key_values"]
            res = session.run(None, dict(zip(names, [x.numpy(), *cache, c.numpy()])))
            logits = res[0]
            cache = res[1:5]
            expected = target["logits"][:, -1].numpy()
            diff = float(np.max(abs(logits - expected)))
            fast_error = float(
                np.max(abs(cache[-1] - past[-1]["hebbian_fast"].numpy()))
            )
            check(
                np.array_equal(res[5], route.last.depth.numpy())
                and diff < 0.001
                and fast_error < 0.001
                and logits.argmax() == expected.argmax(),
                "probe parity",
            )
            cases.append(
                {
                    "prompt": prompt,
                    "step": j,
                    "depth": res[5].tolist(),
                    "logit_error": diff,
                    "fast_error": fast_error,
                    "greedy": int(logits.argmax()),
                }
            )
            ids = [int(logits.argmax())]
    receipt = {
        "base": PIN,
        "sidecar": digest((source / "0.pt").read_bytes()),
        "tau": tau,
        "onnx": digest(path.read_bytes()),
        "size": path.stat().st_size,
        "cases": cases,
        "runtime": "onnx.reference",
        "release": False,
        "condition": "absent",
    }
    (out / "probe.json").write_text(json.dumps(receipt, indent=2))
    print(receipt["onnx"], len(cases))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    run(load(args.checkpoint), args.source, args.out)
