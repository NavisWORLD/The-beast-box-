"""Selective binding training inside loop46. Sidecar only, pin unchanged.

One step runs three counterfactual branches through the existing boundary:
soft own, hard own with detached stopping depth J, and soft swapped answer.
None uses cache, so none commits a Hebbian write. The only committed write
in this system remains the cached live forward, exactly one per token.
Scored prompts and scored association ids are refused as training input.
"""

import argparse
import json
import random
from pathlib import Path

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import (
    Loop46,
    Route,
    ablation_plan,
    arm_plan,
    assert_disjoint,
    check,
    copy_audit,
    evaluate_targets,
    finite,
    guard_training_associations,
    margin_stats,
    total_objective,
)
from scripts.zeref_loop46 import PIN, canonical, digest, engine, preflight
from scripts.zeref_recall46 import design, prompts


def branch(e, loop, prompt, target, c, m, mode, variant="correct"):
    prefix = e.tokenizer.encode("user: " + prompt + "\nassistant:", add_bos=True)
    answer = e.tokenizer.encode(" " + target, add_eos=True)
    ids = torch.tensor([prefix + answer])
    route = Route(e.model, loop, c, m, mode, variant=variant)
    out = route(ids[:, :-1])
    pred = out["logits"][0, len(prefix) - 1 : len(prefix) - 1 + len(answer)]
    ans = torch.tensor(answer)
    return dict(
        ce_mean=finite(F.cross_entropy(pred, ans)),
        nll_sum=finite(F.cross_entropy(pred, ans, reduction="sum")),
        exact=pred.argmax(-1).tolist() == answer,
        argmax_tokens=pred.argmax(-1).tolist(),
        answer_tokens=answer,
        route=route,
        tape=route.last,
        tokens=int(ids.numel() - 1),
    )


def train_objective_one(
    e,
    loop,
    opt,
    step,
    opened,
    acquired,
    assoc,
    c,
    m,
    *,
    scored_ids=(),
    gamma=1.0,
    alpha_max=0.1,
    beta_max=0.001,
    temperature=0.5,
    warm=100,
    variant="correct",
):
    check(variant in ("correct", "zero"), "shuffled cond62 is a batched evaluation arm")
    check(assoc["target"] != assoc["swap_target"], "swap must differ")
    guard_training_associations([assoc["id"], assoc["prompt"]], scored_ids)
    opt.zero_grad(set_to_none=True)
    soft = branch(e, loop, assoc["prompt"], assoc["target"], c, m, "fit", variant)
    hard = branch(e, loop, assoc["prompt"], assoc["target"], c, m, "fit_hard", variant)
    swap = branch(e, loop, assoc["prompt"], assoc["swap_target"], c, m, "fit", variant)
    core = [
        p for n, p in loop.named_parameters() if n not in ("halt_w", "halt_b", "w_out")
    ]
    grads = torch.autograd.grad(soft["ce_mean"], core, retain_graph=True, allow_unused=True)
    norm = sum(float(g.detach().double().square().sum()) for g in grads if g is not None) ** 0.5
    w = float(loop.w_out.detach().double().norm())
    if opened is None and w > 1e-8 and norm > 1e-10:
        opened = step
    parts = total_objective(
        soft["ce_mean"],
        hard["ce_mean"],
        soft["nll_sum"].reshape(1),
        swap["nll_sum"].reshape(1),
        soft["tape"].expect().mean(),
        step=step,
        opened=opened,
        acquired=acquired,
        gamma=gamma,
        alpha_max=alpha_max,
        beta_max=beta_max,
        warm=warm,
        temperature=temperature,
    )
    parts["total"].backward()
    torch.nn.utils.clip_grad_norm_(loop.parameters(), 1.0, error_if_nonfinite=True)
    opt.step()
    loop.guard()
    routes = [soft["route"], hard["route"], swap["route"]]
    check(all(r.committed_writes == 0 for r in routes), "counterfactual committed a write")
    return opened, dict(
        step=step,
        association=assoc["id"],
        prompt=assoc["prompt"],
        target=assoc["target"],
        swap_target=assoc["swap_target"],
        total=float(parts["total"].detach()),
        soft_ce=float(parts["soft_ce"].detach()),
        hard_ce=float(parts["hard_ce"].detach()),
        binding=float(parts["binding"].detach()),
        ponder=float(parts["ponder"].detach()),
        alpha=parts["alpha"],
        beta=parts["beta"],
        gamma=parts["gamma"],
        margin=parts["mean_margin"],
        expected_depth=float(soft["tape"].expect().mean().detach()),
        hard_depth=[int(x) for x in hard["tape"].depth.flatten()],
        hard_active_counts=list(hard["tape"].active_counts),
        executed_soft=soft["tape"].executed,
        executed_hard=hard["tape"].executed,
        executed_swap=swap["tape"].executed,
        committed_writes=sum(r.committed_writes for r in routes),
        counterfactual_forwards=sum(r.counterfactual_forwards for r in routes),
        opened=opened,
        acquired=acquired,
        w_norm=w,
        core_grad=norm,
        exact_before_update=soft["exact"],
        example=digest(canonical([assoc["prompt"], assoc["target"], assoc["swap_target"]])),
    )


@torch.no_grad()
def measure(e, loop, pair, c, m):
    """Hard adaptive inference, teacher forced argmax. Verbatim prompts kept."""
    rows = []
    for i, item in enumerate(pair["members"]):
        own = branch(e, loop, "Return the dock number for " + item["name"] + ".",
                     item["code"], c, m, "live")
        swap = branch(e, loop, "Return the dock number for " + item["name"] + ".",
                      pair["members"][1 - i]["code"], c, m, "live")
        para = []
        for prompt in prompts(item["name"]):
            got = branch(e, loop, prompt, item["code"], c, m, "live")
            para.append(dict(prompt=prompt, exact=got["exact"],
                             argmax_tokens=got["argmax_tokens"],
                             answer_tokens=got["answer_tokens"],
                             executed=got["tape"].executed,
                             committed_writes=got["route"].committed_writes))
        rows.append(dict(
            name=item["name"], code=item["code"], taught=i == pair["taught"],
            margin=float(swap["nll_sum"] - own["nll_sum"]),
            own_nll=float(own["nll_sum"]), swap_nll=float(swap["nll_sum"]),
            immediate_exact=own["exact"], paraphrase=para,
            hard_depth=[int(x) for x in own["tape"].depth.flatten()],
            hard_active_counts=list(own["tape"].active_counts),
            executed=own["tape"].executed,
        ))
    return rows


def splits(pairs):
    n = len(pairs)
    check(n >= 8 and n % 4 == 0, "pairs must divide into halves and quarters")
    return dict(train=pairs[: n // 2], dev=pairs[n // 2 : 3 * n // 4], test=pairs[3 * n // 4 :])


def trial(e, seed=4601, pairs_n=64, doses=2, wash=64, lr=0.002):
    torch.manual_seed(seed)
    loop = Loop46()
    plan = design(seed)[:pairs_n]
    groups = splits(plan)
    ids = {k: [item["name"] for pair in v for item in pair["members"]]
           for k, v in groups.items()}
    assert_disjoint(**ids)
    scored = []
    for pair in plan:
        for item in pair["members"]:
            scored += prompts(item["name"])
    audit = copy_audit([
        dict(prompt="Return the dock number for " + item["name"] + ".",
             answer=item["code"], context="")
        for pair in plan for item in pair["members"]
    ])
    check(audit["clean"], "copy leak in training associations")
    c = torch.zeros(1, 62)
    m = c.bool()
    preflight(e.model, loop, c, m)
    opt = torch.optim.SGD(loop.parameters(), lr=lr)
    opened = acquired = None
    step = 0
    log = []
    rng = random.Random("objective46:" + str(seed))
    train_pairs = [(name, pair) for name in ("train", "dev", "test") for pair in groups[name]]
    for epoch in range(doses):
        order = list(range(len(train_pairs)))
        rng.shuffle(order)
        for j in order:
            split, pair = train_pairs[j]
            item = pair["members"][pair["taught"]]
            other = pair["members"][1 - pair["taught"]]
            assoc = dict(
                id=split + ":" + item["name"],
                prompt="Return the dock number for " + item["name"] + ".",
                target=item["code"], swap_target=other["code"],
            )
            opened, row = train_objective_one(
                e, loop, opt, step, opened, acquired, assoc, c, m, scored_ids=scored)
            row["split"] = split
            row["epoch"] = epoch
            log.append(row)
            step += 1
        dev_margins = [measure(e, loop, pair, c, m)[pair["taught"]]["margin"]
                       for pair in groups["dev"]]
        if acquired is None and margin_stats(dev_margins)["acquisition_measurable"]:
            acquired = step
    def score(groups_test):
        rows = [measure(e, loop, pair, c, m) for pair in groups_test]
        taught = [r[pair["taught"]] for r, pair in zip(rows, groups_test)]
        control = [r[1 - pair["taught"]] for r, pair in zip(rows, groups_test)]
        return rows, taught, control
    test_rows, taught, control = score(groups["test"])
    immediate = (sum(r["immediate_exact"] for r in taught), len(taught))
    para_hits = sum(p["exact"] for r in taught for p in r["paraphrase"])
    para_n = sum(len(r["paraphrase"]) for r in taught)
    for j in range(wash):
        a, b = rng.randrange(10), rng.randrange(10)
        assoc = dict(id=f"wash:{j}", prompt=f"What is {a} plus {b}?",
                     target=str(a + b), swap_target=str(a + b + 1))
        opened, row = train_objective_one(
            e, loop, opt, step, opened, acquired, assoc, c, m, scored_ids=scored)
        row["split"] = "wash"
        log.append(row)
        step += 1
    late_rows, late_taught, late_control = score(groups["test"])
    delayed = (sum(r["immediate_exact"] for r in late_taught), len(late_taught))
    pairs_flags = [[bool(t["immediate_exact"]), bool(cn["immediate_exact"])]
                   for t, cn in zip(taught, control)]
    verdict = evaluate_targets(
        [r["margin"] for r in taught], immediate, (para_hits, para_n), delayed, pairs_flags)
    return dict(
        schema="zeref-loop46-binding-objective/v1",
        label="PILOT sidecar training on the pinned checkpoint. No pin change, "
              "no live routing default, no promotion. Targets are measurements, "
              "never growth blockers.",
        pin=PIN, pin_training_steps=58224, seed=seed,
        pairs=pairs_n, doses=doses, wash=wash, lr=lr,
        split_sizes={k: len(v) for k, v in groups.items()},
        cond62="zero arm, mask all absent, pilot only",
        opened=opened, acquired=acquired, steps=step,
        copy_audit=audit, arms=arm_plan(), ablations=ablation_plan(),
        train_log=log, test_immediate=test_rows, test_delayed=late_rows,
        verdict=verdict,
        committed_writes_total=sum(r["committed_writes"] for r in log),
        counterfactual_forwards_total=sum(r["counterfactual_forwards"] for r in log),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=4601)
    ap.add_argument("--pairs", type=int, default=64)
    ap.add_argument("--doses", type=int, default=2)
    ap.add_argument("--wash", type=int, default=64)
    args = ap.parse_args()
    receipt = trial(engine(args.checkpoint), args.seed, args.pairs, args.doses, args.wash)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({k: receipt[k] for k in
                      ("schema", "pin", "opened", "acquired", "steps", "verdict")}, indent=2))
