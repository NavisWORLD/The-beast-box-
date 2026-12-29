"""Pinned CPU diagnostic. No serving writes. Never load this adapter in production."""

import argparse
import copy
import json
import math
import random
import re
import time
from pathlib import Path

import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import parameter_hash
from beastbox.zeref_loop46 import Loop46, Route, check, macs, objective_coeffs
from scripts.zeref_acquire46 import cache_example
from scripts.zeref_acquire46_arms import Ordinary46
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_live_learning import validate_curriculum
from scripts.zeref_loop46 import Chain, canonical, digest
from scripts.zeref_loop46_intent_depth import projected_step

PIN = "d72736d01d699b039d096a9972175c8a7381c4cdefb6d0e63238e184473c5508"
ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "evidence/zeref-live-dialogue/dialogue.jsonl"
SEED = 12646
# Independent wording checks. Exact matches are never required for salutations.
DEV = [
    ("greet", "Morning there, small friend!"),
    ("greet", "Hi there, little pal!"),
    ("why", "Why might a gardener water a flower?"),
    ("why", "Why would a bird need food?"),
    ("question", "Please ask about my afternoon."),
    ("identity", "Say which beast you are."),
]
TEST = [
    ("greet", "Hey there, little buddy!"),
    ("greet", "Howdy there, friend."),
    ("greet", "Good evening to you, my buddy."),
    ("greet", "Hello again from your friend."),
    ("greet", "Sorry, I was just saying hi to you."),
    ("greet", "I meant that as a greeting."),
    ("why", "Why would anyone put on a raincoat?"),
    ("why", "Why do people carry a flashlight at night?"),
    ("why", "Why should I rest when tired?"),
    ("why", "Why do we sit under a tree when it is hot?"),
    ("question", "Can you ask about my favorite animal?"),
    ("question", "Your turn to ask about my plans."),
    ("question", "Ask something about my morning."),
    ("question", "What would you ask a new friend?"),
    ("identity", "Which beast is speaking with me?"),
    ("identity", "How do you introduce yourself by name?"),
]
PATTERNS = dict(
    greet=r"\b(hi|hello|hey|heya|howdy|good (morning|afternoon|evening))\b",
    why=r"\bbecause\b",
    question=r"\?",
    identity=r"\bzeref\b",
)


def norm(text):
    return " ".join("".join(c if c.isalnum() else " " for c in text.lower()).split())


def score(kind, reply):
    # Form proxy only. "Because" by itself does not establish a correct explanation.
    drift = bool(
        re.search(r"\b(scared|tiny universe)\b", reply, re.I)
        or (
            kind != "identity"
            and re.search(r"\b(i am|i'm|my name is) zeref\b", reply, re.I)
        )
    )
    return bool(re.search(PATTERNS[kind], reply, re.I) and not drift), drift


def curriculum():
    rows = [json.loads(line) for line in CORPUS.read_text().splitlines()]
    check(validate_curriculum(rows)["valid"], "invalid TAUGHT corpus")
    blocked = {norm(q) for _, q in TEST + DEV}
    check(len(blocked) == len(TEST) + len(DEV), "split collision")
    hashes = set(
        json.loads(
            (ROOT / "evidence/zeref-self-study/heldout-hashes.json").read_text()
        )["hashes"]
    )
    gates = json.loads((ROOT / "scripts/zeref_gate_sets_v2.json").read_text())

    def visit(x):
        if isinstance(x, list):
            for y in x:
                visit(y)
        elif isinstance(x, dict):
            for y in x.values():
                visit(y)
        elif isinstance(x, str):
            blocked.add(norm(x))

    visit(gates)
    selected = []
    seen = set()
    for row in rows:
        q = norm(row["user"])
        if (
            q in blocked
            or digest(q.encode()) in hashes
            or q in seen
            or "heya" in q.split()
        ):
            continue
        if row["topic"] not in (
            "greeting",
            "greeting_repair",
            "why_how",
            "identity_asked",
            "clarification_humor_question",
            "feelings_safety",
            "senses_labels",
        ):
            continue
        if len(row["assistant"].split()) > 15:
            continue
        seen.add(q)
        selected.append(row)
    return selected


def contrast(own, swapped, rho=0.25, temperature=0.5):
    check(own.shape == swapped.shape == (2,) and temperature > 0 and rho >= 0, "pair")
    margins = swapped - own
    penalty = temperature * F.softplus((math.log(9) - margins) / temperature)
    return penalty.mean() + rho * penalty.max(), margins.mean()


def padded_batch(rows):
    # Causal tail: right padding cannot affect any earlier read. Padding is
    # excluded from all statistics and no training cache is ever published.
    def pad(key, fill=0):
        return torch.nn.utils.rnn.pad_sequence(
            [getattr(r, key)[0] for r in rows], batch_first=True, padding_value=fill
        )

    return pad("h"), pad("state"), pad("target", -100), torch.cat([r.c for r in rows])


def losses(base, loop, rows, soft, fixed=None, tau=0.75):
    h, s, y, c = padded_batch(rows)
    tape = loop(h, s, c, c.bool(), soft=soft, fixed=fixed, tau=tau)
    x = base.hebbian(tape.h)[0]
    keep = y != -100
    lg = F.linear(base.norm(x[keep]), base.token.weight)
    ce = F.cross_entropy(lg, y[keep], reduction="none")
    group = keep.nonzero()[:, 0]
    nll = ce.new_zeros(len(rows)).index_add(0, group, ce)
    return nll, keep.sum(1), tape, keep


@torch.no_grad()
def respond(e, loop, split, name, tau, fixed, chain, mode="live"):
    hist = [0] * 4
    success = drift = elapsed = peak = 0
    by_type = {}
    for kind, q in split:
        c = torch.zeros(1, 62)
        model = Route(e.model, loop, c, c.bool(), mode, fixed=fixed, tau=tau)
        local = copy.copy(e)
        local.model = model
        start = time.perf_counter_ns()
        reply = local.complete(
            "user: " + q + "\nassistant:", temperature=0, max_tokens=24
        )
        duration = time.perf_counter_ns() - start
        ok, bad = score(kind, reply)
        success += ok
        drift += bad
        elapsed += duration
        peak = max(peak, model.peak_loop_cache_bytes)
        bins = model.executed_histogram
        if mode != "off":
            check(
                sum(bins) == model.committed_writes
                and sum((i + 1) * x for i, x in enumerate(bins)) == model.total_passes,
                "skips",
            )
        hist = [a + b for a, b in zip(hist, bins)]
        sub = by_type.setdefault(kind, [0] * 4)
        by_type[kind] = [a + b for a, b in zip(sub, bins)]
        chain.append(
            dict(
                stage="decode",
                arm=name,
                kind=kind,
                prompt=q,
                reply=reply,
                form_hit=ok,
                drift=bad,
                hist=bins,
                latency_ns=duration,
                committed=model.committed_writes,
                counterfactual_writes=0,
            )
        )
    j = sum((i + 1) * x for i, x in enumerate(hist)) / max(1, sum(hist))
    cost = (
        0
        if mode == "off"
        else (512 * loop.width if isinstance(loop, Ordinary46) else macs(256, j))
    )
    return dict(
        form_hits=success,
        drift=drift,
        rows=len(split),
        hist=hist,
        by_type=by_type,
        mean_j=j,
        extra_macs=cost,
        ms_per_prompt=elapsed / 1e6 / len(split),
        peak_loop_bytes=peak,
    )


class OrdinaryControl(Ordinary46):
    def forward(self, h, s, c, mask, **kwargs):
        tape = super().forward(h, s, c, mask, **kwargs)
        tape.executed = h.size(0) * h.size(1)
        tape.active_counts = (tape.executed, 0, 0, 0)
        return tape


def train(e, rows, cache, dev, arm, chain, steps):
    torch.manual_seed(SEED)
    loop = OrdinaryControl() if arm == "ordinary" else Loop46()
    opt = torch.optim.AdamW(
        [
            dict(params=[loop.w_out], lr=0.002),
            dict(
                params=[p for n, p in loop.named_parameters() if n != "w_out"],
                lr=0.00012,
            ),
        ],
        weight_decay=0.0,
    )
    rng = random.Random(SEED)
    opened = acquired = None
    baseline = respond(e, loop, DEV, arm + "_start", 0.75, None, chain)["form_hits"]
    for step in range(steps):
        a = rng.randrange(len(rows))
        b = rng.choice(
            [
                i
                for i, r in enumerate(rows)
                if r["topic"] != rows[a]["topic"]
                and r["assistant"] != rows[a]["assistant"]
            ]
        )
        own = [cache[a], cache[b]]
        # Reuse the frozen answer prefix only for the exact same Q/A.
        negatives = [
            cache_example(e, rows[i]["user"], rows[j]["assistant"])
            for i, j in ((a, b), (b, a))
        ]
        opt.zero_grad(set_to_none=True)
        n, counts, tape, mask = losses(e.model, loop, own + negatives, True)
        ce = n[:2].sum() / counts[:2].sum()
        hard, _, _, _ = losses(
            e.model, loop, own, False, fixed=2 if arm == "fixed2" else None
        )
        hc = hard.sum() / counts[:2].sum()
        binding, margin = contrast(n[:2], n[2:])
        if opened is None and loop.w_out.detach().norm() > 1e-8:
            core = [
                p
                for k, p in loop.named_parameters()
                if k not in ("w_out", "halt_w", "halt_b", "bias_out")
            ]
            grads = torch.autograd.grad(ce, core, retain_graph=True, allow_unused=True)
            if sum(float(g.square().sum()) for g in grads if g is not None) > 1e-20:
                opened = step
        if opened is not None and acquired is None and step % 64 == 0:
            hits = respond(e, loop, DEV, arm + "_dev", 0.75, None, chain)["form_hits"]
            if hits > baseline:
                acquired = step
        coeff = objective_coeffs(step, opened, acquired, warm=32)
        alpha = coeff["alpha"] if arm != "ce" else 0.0
        beta = coeff["beta"] if arm == "full" else 0.0
        expected = tape.expect()[:2][mask[:2]].mean()
        obj = (
            ce + alpha * binding + beta * expected + (0.5 * hc if arm != "ce" else 0.0)
        )
        if isinstance(loop, Ordinary46):
            obj.backward()
            torch.nn.utils.clip_grad_norm_(
                loop.parameters(), 1.0, error_if_nonfinite=True
            )
            opt.step()
            bound = loop.guard()
        else:
            accepted, _, bound = projected_step(loop, opt, obj)
            check(accepted, "invalid optimizer proposal")
        chain.append(
            dict(
                stage="update",
                arm=arm,
                step=step,
                ids=[a, b],
                alpha=alpha,
                beta=beta,
                opened=opened,
                acquired=acquired,
                bound=bound,
                ce=ce.item(),
                hard=hc.item(),
                margin=margin.item(),
                committed=0,
                counterfactual_writes=0,
            )
        )
    return loop


@torch.no_grad()
def calibrate(loop, dev):
    cdf = torch.cat(
        [loop(x.h, x.state, x.c, x.mask, soft=True).p.cumsum(-1)[0, :, :3] for x in dev]
    )
    return choose_tau(cdf, 2.0)


def run(checkpoint, out, steps=192):
    out.mkdir(parents=True, exist_ok=False)
    e = Engine(checkpoint, threads=1, expected_sha256=PIN)
    e.model.requires_grad_(False)
    base = parameter_hash(e.model)
    chain = Chain(out / "events.jsonl")
    rows = curriculum()
    chain.append(
        dict(
            stage="lock",
            pin=PIN,
            seed=SEED,
            steps=steps,
            dev=DEV,
            test=TEST,
            corpus=digest(CORPUS.read_bytes()),
            selected=digest(canonical(rows)),
            size=len(rows),
        )
    )
    cache = [cache_example(e, r["user"], r["assistant"]) for r in rows]
    dev = [cache_example(e, q, "") for _, q in DEV]
    results = {"bypass": respond(e, Loop46(), TEST, "bypass", 0.75, None, chain, "off")}
    for arm in ("full", "fixed2", "ce", "ordinary"):
        loop = train(e, rows, cache, dev, arm, chain, steps)
        tau, j = calibrate(loop, dev) if arm in ("full", "ce") else (0.75, None)
        chain.append(dict(stage="freeze", arm=arm, tau=tau, dev_j=j))
        fixed = 2 if arm == "fixed2" else None
        results[arm] = respond(e, loop, TEST, arm, tau, fixed, chain)
        if arm == "full":
            for d in (1, 2, 4):
                name = "same_weights_" + str(d)
                results[name] = respond(e, loop, TEST, name, tau, d, chain)
        print(arm, results[arm], flush=True)
    check(parameter_hash(e.model) == base, "base mutated")
    Chain(out / "events.jsonl", head=chain.head)
    summary = dict(
        pin=PIN,
        rows=chain.count,
        head=chain.head,
        results=results,
        steps_per_arm=steps,
        trained_arms=4,
        base_parameter_sha256=base,
        live=False,
        form_proxy_only=True,
    )
    (out / "summary.json").write_bytes(canonical(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.checkpoint, args.out)
