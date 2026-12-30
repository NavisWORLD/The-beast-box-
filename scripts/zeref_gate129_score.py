"""Paired, free-running owner benchmark. Share only identical causal prefixes."""

import json
import math
import sys
from pathlib import Path

import torch
import torch.nn.functional as F

from beastbox.zeref_retention_v1 import Native, features, phase
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead, PhaseMemoryRead
from scripts.zeref_gate129 import (
    FORMS,
    SEEDS,
    STAGES,
    canonical,
    check,
    engine,
    fmt,
    save,
    sha,
)
from scripts.zeref_gate129_native import ARMS
from scripts.zeref_synaptic_phase_memory import fit


def support(e, folder, rows):
    h = torch.load(folder / "support.pt", weights_only=True)["zero"][:96]
    t = torch.tensor([r["token"] for r in rows[:96]])
    keys, values = fit(e, (None, None, None, t, h[:, 0], h[:, 1], None, None, None))
    v = torch.nn.Parameter(torch.zeros_like(h[:, 0]))
    opt = torch.optim.AdamW([v], lr=0.04, weight_decay=0.0)
    radius = 0.5 * h[:, 0].norm(dim=-1, keepdim=True)
    for _ in range(128):
        opt.zero_grad()
        loss = F.cross_entropy(e.model.norm(h[:, 0] + v) @ e.model.token.weight.T, t)
        loss.backward()
        opt.step()
        with torch.no_grad():
            v.mul_((radius / v.norm(dim=-1, keepdim=True).clamp_min(1e-9)).clamp(max=1))
    docs = [set(e.tokenizer.encode(r["support"])) for r in rows[:96]]
    df = {i: sum(i in s for s in docs) for i in set.union(*docs)}

    def embed(seqs):
        return F.normalize(
            torch.tensor(
                [
                    [math.log(96 / n) if i in d else 0.0 for i, n in df.items()]
                    for d in seqs
                ]
            ),
            dim=1,
        )

    def read(ids):
        sim = embed(ids.tolist()) @ embed(docs).T
        top = sim.topk(2).values
        g = ((top[:, 0] >= 0.15) & (top[:, 0] - top[:, 1] >= 0.03)).float()[:, None]
        w = (sim / 0.05).softmax(1)
        return (
            g * (w @ v.detach()),
            (w @ keys.flatten(1)).reshape(-1, 2, 256),
            (w @ values.flatten(1)).reshape(-1, 2, 256),
            g,
        )

    return read


def select(arm, b, i, digest):
    if arm == "bare":
        return None
    if arm == "frozen":
        return ContextMemoryRead(b[0][i], "owner", "TAUGHT", digest)
    if arm == "explicit":
        return PhaseMemoryRead(*(x[i] for x in b[1:]), "owner", "TAUGHT", digest)
    return phase(*(x[i] for x in b[:3]), digest)


@torch.no_grad()
def decode(e, ids, settings, delta, targets, budget):
    m = e.model
    tok = e.tokenizer
    count = len(ids)
    records = [[[], False, None] for _ in range(count * len(settings))]
    active = list(range(len(records)))
    pos = torch.arange(count).repeat(len(settings))
    cache = None
    limit = tok.vocab_size
    for step in range(budget):
        hidden = []
        inputs = []
        h = m.hebbian.register_forward_hook(
            lambda mod, a, o: hidden.append(o[0][:, -1])
        )
        p = m.hebbian.out.register_forward_pre_hook(
            lambda mod, a: inputs.append(a[0][:, -1])
        )
        try:
            out = m(ids, past_key_values=cache, use_cache=True)
        finally:
            h.remove()
            p.remove()
        h0 = hidden[0]
        states = {
            k: h0 + m.hebbian.gate_logit.sigmoid() * F.linear(inputs[0], v)
            for k, v in delta.items()
        }
        batch = torch.tensor(active)
        logits = []
        for a, (arm, k, b, digest) in enumerate(settings):
            mask = batch // count == a
            if not mask.any():
                continue
            i = batch[mask] % count
            state = states[k][pos[mask]]
            mem = select(arm, b, i, digest)
            if mem is not None:
                state = mem.apply(state[:, None])[:, 0]
            logits.append(m.norm(state) @ m.token.weight[:limit].T)
        z = torch.cat(logits)
        next_token = z.argmax(1)
        nxt = []
        paths = {}
        for l, (a, parent, j) in enumerate(
            zip(active, pos.tolist(), next_token.tolist())
        ):
            r = records[a]
            if step == 0:
                u, v = targets[a % count]
                r[2] = [float(z[l, u]), float(z[l, v])]
            if j == tok.eos_id:
                r[1] = True
            else:
                r[0].append(j)
                nxt.append((a, paths.setdefault((parent, j), len(paths))))
        if not nxt or step == budget - 1:
            break
        active, ix = zip(*nxt)
        pos = torch.tensor(ix)
        parents, words = zip(*paths)
        idx = torch.tensor(parents)
        ids = torch.tensor(words)[:, None]
        cache = [
            {k: v.index_select(0, idx) for k, v in block.items()}
            for block in out["past_key_values"]
        ]
    return records


def run(e, folder, prefix="v2-"):
    budget = 2 if prefix else 8
    rows = json.loads((folder / "plan.json").read_text())
    ref = support(e, folder, rows)
    digest = sha(canonical(rows[:96]))
    nets = {}
    for a in ARMS:
        states = json.loads((folder / (prefix + a + ".json")).read_text())["states"]
        for k in STAGES:
            path = folder / f"{prefix}{a}-{k}.pt"
            check(sha(path.read_bytes()) == states[str(k)]["weights"], "archive")
            nets[a, k] = Native(
                *torch.load(path, weights_only=True), states[str(k)]["head"]
            )
    delta = {
        k: torch.load(folder.parent / f"delta{k}.pt", weights_only=True) for k in STAGES
    }
    tok = e.tokenizer
    for name, form in FORMS.items():
        file = folder / (prefix + name + ".json")
        if file.exists():
            continue
        prompts = [fmt(form.format(r["name"])) for r in rows]
        sequences = [tok.encode(p, add_bos=True) for p in prompts]
        outputs = []
        samples = []
        for length in sorted(set(map(len, sequences))):
            group = [i for i, s in enumerate(sequences) if len(s) == length]
            chunk = 64 if prefix else 32
            for start in range(0, len(group), chunk):
                indices = group[start : start + chunk]
                ids = torch.tensor([sequences[i] for i in indices])
                x = features(e.model.token.weight, ids)
                supp = ref(ids)
                settings = []
                for k in STAGES:
                    for arm in ("bare", "frozen", "explicit"):
                        settings.append((arm, k, supp, digest))
                    for arm in ARMS:
                        net = nets[arm, k]
                        settings.append((arm, k, net.read(x, scope="owner"), net.sha))
                targets = [(rows[i]["token"], rows[i ^ 1]["token"]) for i in indices]
                results = decode(e, ids, settings, delta, targets, budget)
                for j, (arm, k, b, d) in enumerate(settings):
                    if start == 0 and arm == "native":
                        mem = select(arm, b, [0], d)
                        base = e.model.hebbian.out.weight
                        old = base.clone()
                        try:
                            base.add_(delta[k])
                            reply = e.complete(
                                prompts[indices[0]],
                                temperature=0,
                                max_tokens=budget,
                                repetition_penalty=1,
                                no_repeat_ngram=0,
                                context_memory=mem,
                            )
                        finally:
                            base.copy_(old)
                        samples.append(
                            [indices[0], k, reply, tok.decode(results[j * len(ids)][0])]
                        )
                    for l, i in enumerate(indices):
                        seq, end, z = results[j * len(ids) + l]
                        power = float(b[-1][l]) if arm in ARMS else None
                        outputs.append(
                            [i, arm, k, seq, tok.decode(seq), end, *z, power]
                        )
        save(
            file,
            dict(
                prompts=prompts,
                answers=[tok.decode([r["token"]]) for r in rows],
                engine=samples,
                rows=outputs,
            ),
        )
        print(
            folder,
            name,
            len(outputs),
            sum(a == b for _, _, a, b in samples),
            len(samples),
            flush=True,
        )


if __name__ == "__main__":
    e = engine(sys.argv[1])
    for seed in SEEDS[:1] if "--pilot" in sys.argv else SEEDS:
        run(e, Path(sys.argv[2]) / str(seed), "" if "--pilot" in sys.argv else "v2-")
