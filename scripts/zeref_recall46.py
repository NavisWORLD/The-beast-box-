"""One locked, paired, delayed transfer trial. Never writes the house checkpoint."""

import argparse
from math import comb
from pathlib import Path
import random
import torch
from beastbox.zeref_loop46 import Loop46, Route, beta, check, finite
from scripts.zeref_loop46 import (
    Chain,
    PIN,
    canonical,
    digest,
    engine,
    preflight,
    reply,
    save_sidecar,
    load_sidecar,
)

N = 64
WASH = 640
DOSES = 5


def design(seed):
    # Assignment uses a separate random stream from identifiers, labels and replay order.
    rng = random.Random("items:" + str(seed))
    flip = random.Random("assignment:" + str(seed))
    names = rng.sample(range(100000, 1000000), 2 * N)
    codes = rng.sample(range(1000, 10000), 2 * N)
    return [
        dict(
            taught=flip.getrandbits(1),
            members=[
                dict(name="Kivu" + str(names[j]), code=str(codes[j]))
                for j in (2 * i, 2 * i + 1)
            ],
        )
        for i in range(N)
    ]


def prompts(name):
    return [
        f"Which dock serves {name}? Give only its four digits.",
        f"A parcel for {name} needs a shipping label. Print only the four digits of its destination dock.",
    ]


def train_one(e, loop, opt, step, opened, prompt, target, c, m, *, fixed=None):
    """One optimizer update in a private sidecar. Only answer and EOS carry CE."""
    prefix = e.tokenizer.encode("user: " + prompt + "\nassistant:", add_bos=True)
    answer = e.tokenizer.encode(" " + target, add_eos=True)
    ids = torch.tensor([prefix + answer])
    y = ids[:, 1:].clone()
    y[:, : len(prefix) - 1] = -100
    route = Route(e.model, loop, c, m, "fit", fixed=fixed)
    opt.zero_grad(set_to_none=True)
    out = route(ids[:, :-1], targets=y)
    lm = finite(out["loss"])
    expected = route.last.expect().mean()
    # Measure the LM-only core gradient before the ponder penalty.
    core = [
        p for n, p in loop.named_parameters() if n not in ("halt_w", "halt_b", "w_out")
    ]
    grads = torch.autograd.grad(lm, core, retain_graph=True, allow_unused=True)
    norm = (
        sum(float(g.detach().double().square().sum()) for g in grads if g is not None)
        ** 0.5
    )
    w = float(loop.w_out.detach().double().norm())
    if opened is None and w > 1e-8 and norm > 1e-10:
        opened = step
    coeff = beta(step, opened)
    (lm + coeff * expected).backward()
    torch.nn.utils.clip_grad_norm_(loop.parameters(), 1.0, error_if_nonfinite=True)
    opt.step()
    loop.guard()
    return opened, dict(
        step=step,
        loss=float(lm.detach()),
        expected=float(expected.detach()),
        beta=coeff,
        opened=opened,
        w_norm=w,
        core_grad=norm,
        example=digest(canonical([prompt, target])),
    )


def decide(pairs):
    """Pairs are binary triple-success flags in randomized taught,control order."""
    check(
        len(pairs) == N
        and all(len(row) == 2 and all(type(x) is bool for x in row) for row in pairs),
        "missing or invalid trial",
    )
    wins = sum(a and not b for a, b in pairs)
    losses = sum(b and not a for a, b in pairs)
    d = wins + losses
    p = sum(comb(d, k) for k in range(wins, d + 1)) / (2**d)
    t = sum(a for a, b in pairs)
    c = sum(b for a, b in pairs)
    passed = t >= 52 and c <= 6 and t - c >= 32 and p <= 0.01
    return dict(
        taught=t,
        control=c,
        n=N,
        discordant_wins=wins,
        discordant_losses=losses,
        p_one_sided=p,
        qualified=passed,
        corrective_education=not passed,
    )


def trial(e, seed, outdir):
    outdir = Path(outdir)
    outdir.mkdir(exist_ok=False)
    journal = Chain(outdir / "events.jsonl")
    torch.manual_seed(seed)
    loop = Loop46()
    plan = design(seed)
    lock = dict(
        pin=PIN,
        seed=seed,
        pairs=plan,
        wash=WASH,
        doses=DOSES,
        version="transfer46/v1",
        script=digest(Path(__file__).read_bytes()),
    )
    head = journal.append(lock)
    print("plan", head, flush=True)
    # No mask bits, sensors, teacher, retrieval, history, chain or judge enter generation.
    c = torch.zeros(1, 62)
    m = c.bool()
    preflight(e.model, loop, c, m)

    def test(stage, adapter):
        results = {}
        for pair in plan:
            for item in pair["members"]:
                name = item["name"]
                outcomes = []
                for prompt in prompts(name):
                    text, metrics = reply(
                        e,
                        adapter,
                        "user: " + prompt + "\nassistant:",
                        c,
                        m,
                        "off" if stage == "before" else "live",
                        limit=12,
                    )
                    match = text.strip() == item["code"]
                    journal.append(
                        dict(
                            stage=stage,
                            name=name,
                            prompt=prompt,
                            reply=text,
                            match=match,
                            **metrics,
                        )
                    )
                    outcomes.append(match)
                results[name] = outcomes
        return results

    before = test("before", loop)
    # A pre-hit invalidates the whole run. No replacing items or rerolling after scores.
    check(
        not any(any(x) for x in before.values()),
        "baseline collision, trial inconclusive",
    )
    opt = torch.optim.SGD(loop.parameters(), lr=0.002)
    opened = None
    order = list(range(N))
    rng = random.Random("order:" + str(seed))
    for epoch in range(DOSES):
        rng.shuffle(order)
        for j, i in enumerate(order):
            pair = plan[i]
            item = pair["members"][pair["taught"]]
            opened, row = train_one(
                e,
                loop,
                opt,
                epoch * N + j,
                opened,
                "Return the dock number for " + item["name"] + ".",
                item["code"],
                c,
                m,
            )
            journal.append(dict(phase="teach", pair=i, epoch=epoch, **row))

    def persist(stage, step):
        file = outdir / (stage + ".pt")
        sha = save_sidecar(loop, file, journal.head, step)
        journal.append(dict(stage=stage, sha=sha, step=step))
        print(stage, sha, flush=True)
        return load_sidecar(file, sha)

    immediate = test("immediate", persist("immediate", DOSES * N))
    for j in range(WASH):
        # Disjoint synthetic interference, no dock, identifier or four-digit output.
        a, b = rng.randrange(10), rng.randrange(10)
        opened, row = train_one(
            e,
            loop,
            opt,
            DOSES * N + j,
            opened,
            f"What is {a} plus {b}?",
            str(a + b),
            c,
            m,
        )
        journal.append(dict(phase="wash", **row))
    late = test("delayed", persist("delayed", DOSES * N + WASH))
    pairs = []
    for pair in plan:
        flags = []
        for i in (pair["taught"], 1 - pair["taught"]):
            name = pair["members"][i]["name"]
            flags.append(all(immediate[name]) and all(late[name]))
        pairs.append(flags)
    result = decide(pairs)
    result["head"] = journal.append(dict(stage="decision", pairs=pairs, **result))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("new_directory")
    ap.add_argument("--seed", required=True, type=int)
    args = ap.parse_args()
    print(trial(engine(args.checkpoint), args.seed, args.new_directory))
