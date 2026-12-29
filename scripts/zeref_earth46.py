"""Offline native transfer study on verified cycle 128. Run with python -m scripts.zeref_earth46."""

import argparse
import json
import random
import sys
from pathlib import Path

import torch
from torch.nn import functional as F
from torch.nn.utils.rnn import pad_sequence

from beastbox.zeref_loop46 import Loop46, check
from scripts.zeref_acquire46 import Cached, binding_penalty, encode
from scripts.zeref_acquire46_arms import Ordinary46
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_loop46 import Chain, canonical, digest, preflight
from scripts.zeref_loop46_intent_depth import projected_step

ROOT = Path(__file__).resolve().parents[1]
PIN = "9f689ab033dc47ff6f7dcbd7d2978a1b5b00f3672951ff9757cb4ee998043951"
PACK = ROOT / "evidence/zeref-world-onboarding-002"
STAGES = (0, 64, 320, 640, 1280)
TRAIN = (
    "Which code belongs to {}?",
    "Name the code for {}.",
    "{} keeps which code?",
    "Give the parcel code for {}.",
)
QUERIES = (
    "What is the tag on the parcel of {}?",
    "For {}, identify the tag.",
    "Read back the two characters assigned to {}.",
)


def plan(seed):
    rng = random.Random(seed)
    names = rng.sample(range(101, 999), 64)
    answers = rng.sample([a + b for a in "ABCDEFGHJKLMNPQ" for b in "123456789"], 64)
    pairs = [
        (
            ("Kavi" + str(names[i]), answers[i]),
            ("Kavi" + str(names[i + 1]), answers[i + 1]),
        )
        for i in range(0, 64, 2)
    ]
    return {
        "support": pairs[:8],
        "control": pairs[8:16],
        "dev": pairs[16:20],
        "novel": pairs[20:26],
        "cold": pairs[26:],
    }


def schedule():
    # Review each concept at increasing offsets. The old pack remains unchanged.
    lessons = [
        json.loads(x) for x in (PACK / "dialogue.jsonl").read_text().splitlines()
    ]
    check(
        digest((PACK / "dialogue.jsonl").read_bytes())
        == json.loads((PACK / "manifest.json").read_text())["sha256"],
        "curriculum digest",
    )
    check(
        len(lessons) == 110
        and all(
            r["label"] == "TAUGHT"
            and r["split"] == "train"
            and r["source"] == PACK.name
            for r in lessons
        ),
        "source",
    )
    return [
        (r["user"], r["assistant"])
        for _, _, r in sorted(
            (r["stage"] + offset, i, r)
            for i, r in enumerate(lessons)
            for offset in (0, 1, 4, 16)
            if offset == 0 or r["form"] == "review"
        )
    ]


def load(path):
    sys.path.insert(0, str(ROOT / "models"))
    from rawrphos.inference.engine import Engine

    e = Engine(path, expected_sha256=PIN, threads=1)
    info = e.info()
    check(
        info["training_steps"] == 59184
        and info["tokenizer_sha256"]
        == "f704e9b75e816cc4ef203bc6c4afeeb966cbc11f369fb3b5f4d81c1505c8619c"
        and info["parameter_count"] == 23635866
        and e.metadata["approved_cycle_count"] == 128,
        "lineage",
    )
    e.model.eval().requires_grad_(False)
    z = torch.zeros(1, 62)
    preflight(e.model, Loop46(), z, z.bool())
    return e


def batch(e, loop, rows, soft=False, tau=0.75, fixed=None):
    h, s, y = [
        pad_sequence(
            [getattr(r, key)[0] for r in rows],
            batch_first=True,
            padding_value=-100 if key == "target" else 0,
        )
        for key in ("h", "state", "target")
    ]
    c = h.new_zeros(len(rows), 62)
    t = loop(h, s, c, c.bool(), soft=soft, tau=tau, fixed=fixed)
    x, _, _ = e.model.hebbian(t.h)
    sel = y != -100
    logits = F.linear(e.model.norm(x[sel]), e.model.token.weight)
    losses = F.cross_entropy(logits, y[sel], reduction="none")
    n = sel.sum(1)
    sums = torch.stack([part.sum() for part in losses.split(n.tolist())])
    return sums, n, t, logits, y[sel]


def quad(cache, pair, forms):
    (a, x), (b, y) = pair
    p, q = forms[0].format(a), forms[1].format(b)
    return [cache(p, x), cache(q, y), cache(p, y), cache(q, x)]


def update(e, net, opt, rows, full, opened, i, acquired=False, correct=False):
    opt.zero_grad(set_to_none=True)
    scores, n, t, _, _ = batch(e, net, rows, True)
    ce = scores[:2].sum() / n[:2].sum()
    gap = (scores[2:].sum() - scores[:2].sum()) / 2
    hard, _, _, hl, hy = batch(e, net, rows[:2])
    hce = hard.sum() / n[:2].sum()
    alpha = 0 if opened is None or not full else 0.15 * min(1.0, (i - opened) / 32)
    ponder = 0.0005 * min(1.0, i / 100) if full and acquired else 0.0
    expect = torch.cat(
        [t.expect()[j, : r.tokens] for j, r in enumerate(rows[:2])]
    ).mean()
    # Run the same branches for all arms. Zero coefficients isolate the objectives.
    loss = (
        ce
        + alpha * binding_penalty(gap, 0.5)
        + (0.5 if full else 0.0) * hce
        + ponder * expect
    )
    if correct:
        # Increase pressure where a different first token actually wins free decoding.
        idx = torch.stack([n.new_zeros(()), n[0]])
        target = hy[idx]
        rival = (
            hl[idx]
            .masked_fill(F.one_hot(target, hl.size(-1)).bool(), -torch.inf)
            .amax(-1)
        )
        loss = loss + 0.2 * F.softplus(0.5 + rival - hl[idx, target]).mean()
    if isinstance(net, Ordinary46):
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0, error_if_nonfinite=True)
        opt.step()
        ok, scale, bound = True, 1.0, net.guard()
    else:
        ok, scale, bound = projected_step(net, opt, loss)
    check(ok, "invalid step")
    grad = net.core_grad() if isinstance(net, Loop46) else 0
    if (
        isinstance(net, Ordinary46)
        and opened is None
        and net.input.weight.grad.norm() > 0
    ):
        opened = i
    if opened is None and float(net.w_out.detach().norm()) > 1e-8 and grad > 1e-10:
        opened = i
    return opened, {
        "ce": float(ce.detach()),
        "hard_ce": float(hce.detach()),
        "M": float(gap.detach()),
        "alpha": alpha,
        "beta": ponder,
        "core_grad": grad,
        "bound": bound,
        "scale": scale,
    }


@torch.no_grad()
def calibrate(e, net, rows):
    _, _, t, _, _ = batch(e, net, rows, True)
    cdf = torch.cat([t.p[j, : r.tokens].cumsum(-1)[:, :3] for j, r in enumerate(rows)])
    return choose_tau(cdf)[0]


@torch.no_grad()
def freeze_rows(e, keys):
    cache = {}
    keys = sorted(set(keys))
    for i in range(0, len(keys), 16):
        block = keys[i : i + 16]
        data = [encode(e, p, q) for p, q in block]
        ids = pad_sequence([x[0] for x, _ in data], batch_first=True)
        z = torch.zeros(1, 62)

        def capture(h, state, data=data, block=block, z=z):
            for j, (x, y) in enumerate(data):
                n = x.numel()
                cache[block[j]] = Cached(
                    h[j : j + 1, :n].clone(),
                    state[j : j + 1, :n].clone(),
                    y,
                    z,
                    z.bool(),
                    n,
                )
            return h, {"label": "DERIVED"}

        # Suffixes are causally invisible and never enter a stored example.
        e.model(ids, condition54=z.expand(len(block), 62), loop46=capture)
    check(len(cache) == len(keys), "boundary")
    return lambda p, q: cache[p, q]


def earth_pair(a, b):
    return [a, b, (a[0], b[1]), (b[0], a[1])]


def training_keys(plan0, lessons):
    keys = []
    for i in range(0, len(lessons), 2):
        keys.extend(earth_pair(*lessons[i : i + 2]))
    for a, b in plan0["support"]:
        for name, _ in (a, b):
            for _, answer in (a, b):
                keys.extend((f.format(name), answer) for f in TRAIN)
    return keys


def train(e, arm, output, seed=816):
    torch.manual_seed(seed)
    plan0 = plan(seed)
    lessons = schedule()
    net = Ordinary46() if arm == "ordinary" else Loop46()
    opt = torch.optim.AdamW(
        [
            {"params": [net.w_out], "lr": 0.001},
            {
                "params": [p for k, p in net.named_parameters() if k != "w_out"],
                "lr": 0.00008,
            },
        ],
        weight_decay=0.0,
    )
    chain = Chain(output / "steps.jsonl")
    chain.append(
        {
            "arm": arm,
            "plan": digest(canonical(plan0)),
            "pin": PIN,
            "seed": seed,
            "stages": STAGES,
            "optimizer": "AdamW",
            "persist_hebbian": False,
        }
    )
    dev_keys = [
        (f"Slip {name} reads {a}. Repeat only its code.", a)
        for pair in plan0["dev"]
        for name, a in pair
    ]
    cache = freeze_rows(e, training_keys(plan0, lessons) + dev_keys)
    dev = [cache(*r) for r in dev_keys]
    # Keep the interference stream identical, independent of support scheduling.
    interferer = random.Random(seed + 1)
    distractors = [
        i for i in range(0, len(lessons), 2) if lessons[i][1] != lessons[i + 1][1]
    ]
    forms_rng = random.Random(seed + 2)
    exposure = 0
    opened = None
    full = arm in ("full", "corrective", "ordinary")
    tau = 0.75
    acquired = False
    for i in range(88 + 192 + 1280):
        k = i - 280
        if k in STAGES:
            if k == 0:
                tau = calibrate(e, net, dev) if arm != "ordinary" else 0.75
            if k == 0:
                with torch.no_grad():
                    _, n, _, l, y = batch(e, net, dev, tau=tau)
                    hits = sum(
                        bool(t.all()) for t in (l.argmax(-1) == y).split(n.tolist())
                    )
                    acquired = hits > 0
                    chain.append(
                        {"dev_all_argmax": hits, "dev_size": len(dev), "tau": tau}
                    )
            save(net, output, chain, k, tau, i)
        if i < 88:
            a, b = lessons[2 * i : 2 * i + 2]
            rows = [cache(q, x) for q, x in (a, b, (a[0], b[1]), (b[0], a[1]))]
            source = ("Earth", a[0], b[0])
        elif k < 0 and ((i - 88 < 128) if arm == "ce" else (i - 88) % 3 != 2):
            j = exposure % 8
            exposure += 1
            forms = forms_rng.choices(TRAIN, k=2)
            rows = quad(cache, plan0["support"][j], forms)
            source = ("support" if exposure <= 64 else "review", j, forms)
        else:
            # Different, unrelated concepts at identical step budgets.
            j = interferer.choice(distractors)
            a, b = lessons[j : j + 2]
            rows = [cache(q, x) for q, x in (a, b, (a[0], b[1]), (b[0], a[1]))]
            source = ("interference", a[0], b[0])
        opened, metrics = update(
            e, net, opt, rows, full, opened, i, acquired, arm == "corrective"
        )
        chain.append(
            dict(
                step=i + 1,
                source=source,
                token_count=sum(r.tokens for r in rows[:2]),
                **metrics,
            )
        )
        if i % 100 == 0:
            print(arm, i, metrics["ce"], flush=True)
    save(net, output, chain, 1280, tau, 1560)


def save(net, out, chain, k, tau, i):
    file = out / f"{k}.pt"
    torch.save(net.state_dict(), file)
    chain.append({"k": k, "tau": tau, "steps": i, "sha": digest(file.read_bytes())})
    (out / f"{k}.json").write_bytes(
        canonical(
            {
                "k": k,
                "tau": tau,
                "steps": i,
                "sha": digest(file.read_bytes()),
                "head": chain.head,
                "pin": PIN,
            }
        )
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "arm", choices=["ce", "replay", "full", "corrective", "ordinary"]
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    e = load(args.checkpoint)
    train(e, args.arm, args.output)


if __name__ == "__main__":
    main()
