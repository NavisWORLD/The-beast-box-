"""Native loop46 acquisition pilot. No production writes or scored-example training."""

import argparse
import json
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import Loop46, Route, beta, check, finite, macs
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, preflight, save_sidecar

FAMILIES = (
    "identity-code",
    "object",
    "place",
    "action",
    "two-hop",
    "similar-identities",
    "shared-format",
    "paraphrase",
)
TARGET = math.log(9)


def swap_margin(own_a, own_b, swap_ab, swap_ba):
    return (swap_ab + swap_ba - own_a - own_b) / 2


def binding_penalty(margin, temperature):
    check(math.isfinite(temperature) and temperature > 0, "temperature")
    return temperature * F.softplus((TARGET - margin) / temperature)


def objective(ce, margin, expected, hard_ce, *, alpha, temperature, ponder, gamma):
    check(all(math.isfinite(v) and v >= 0 for v in (alpha, ponder, gamma)), "coefficients")
    return finite(ce + alpha * binding_penalty(margin, temperature) + ponder * expected + gamma * hard_ce)


def design(seed, count):
    """Disjoint synthetic identities, complete answer strings and prompt strings per split.

    Random mappings in cold dev/test are unknowable without exposure. They are an honest
    negative control, not an independent-recall claim. In-context transfer is separate.
    """
    check(count >= len(FAMILIES), "at least one pair per family")
    rng = random.Random(seed)
    numbers = iter(rng.sample(range(1000000, 9999999), count * 3 * 4))
    out = {}
    fields = ("code", "object", "place", "action", "destination", "code", "tag", "code")
    for split in ("train", "dev", "test"):
        pairs = []
        for i in range(count):
            family = FAMILIES[i % len(FAMILIES)]
            field = fields[i % len(fields)]
            members = []
            for j in range(2):
                identity = ("Navo" if family == "similar-identities" else "Zavi") + str(next(numbers))
                # Same answer format in each pair, but no repeated complete answer.
                label = str(next(numbers)) if field in ("code", "tag") else field + str(next(numbers))
                direct = f"What is the {field} assigned to {identity}? Reply with the exact value."
                paraphrase = f"For {identity}, give only its registered {field}."
                lesson = f"Return the {field} for {identity}."
                members.append(
                    {
                        "identity": identity,
                        "answer": label,
                        "lesson": lesson,
                        "direct": direct,
                        "paraphrase": paraphrase,
                    }
                )
            pairs.append({"family": family, "field": field, "members": members, "taught": rng.randrange(2)})
        out[split] = pairs
    validate_design(out)
    return out


def validate_design(plan):
    sets = {}
    for split, pairs in plan.items():
        rows = [member for pair in pairs for member in pair["members"]]
        sets[split] = [{row[k] for row in rows} for k in ("identity", "answer")]
        sets[split].append({row[k] for row in rows for k in ("lesson", "direct", "paraphrase")})
        check(len(sets[split][0]) == len(sets[split][1]) == len(rows), "duplicate items")
        check(len(sets[split][2]) == 3 * len(rows), "duplicate prompts")
    for a, left in sets.items():
        for b, right in sets.items():
            if a != b:
                check(not any(x & y for x, y in zip(left, right)), "split overlap")


def encode(e, prompt, answer):
    prefix = e.tokenizer.encode("user: " + prompt + "\nassistant:", add_bos=True)
    response = e.tokenizer.encode(" " + answer, add_eos=True)
    ids = torch.tensor([prefix + response])
    y = ids[:, 1:].clone()
    y[:, : len(prefix) - 1] = -100
    return ids[:, :-1], y


@dataclass
class Cached:
    h: torch.Tensor
    state: torch.Tensor
    target: torch.Tensor
    c: torch.Tensor
    mask: torch.Tensor
    tokens: int


def cache_example(e, prompt, answer, c=None, mask=None):
    """Capture actual frozen native block-46 activations. No alternate trunk. No writeback."""
    ids, target = encode(e, prompt, answer)
    if c is None:
        c = torch.zeros(1, 62)
        mask = c.bool()
    check(not any(p.requires_grad for p in e.model.parameters()), "frozen trunk only")
    captured = []

    def capture(h, state):
        captured.append((h.detach().clone(), state.detach().clone()))
        return h, {"loop46": "capture", "label": "DERIVED"}

    with torch.no_grad():
        e.model(ids, condition54=c, loop46=capture)
    check(len(captured) == 1, "exact native boundary")
    return Cached(*captured[0], target, c, mask, ids.numel())


def tail(e, loop, row, *, soft, fixed=None, tau=0.75, variant="correct", commit=False):
    """Same native recurrence, Hebbian functional update and tied output head as Route.

    Counterfactual rows use a private fast state, never consume or return a KV cache.
    The committed count records only the canonical optimizer path, once per position.
    """
    from beastbox.zeref_loop46 import intervention

    c, m = intervention(row.c, row.mask, variant)
    tape = loop(row.h, row.state, c, m, soft=soft, fixed=fixed, tau=tau)
    x, _, _ = e.model.hebbian(tape.h)
    logits = F.linear(e.model.norm(x), e.model.token.weight)
    n = int((row.target != -100).sum())
    loss = F.cross_entropy(logits.float().flatten(0, 1), row.target.flatten(), ignore_index=-100, reduction="sum")
    return loss, n, tape, logits, row.tokens if commit else 0


def pair_cache(e, pair, key="lesson", grounded=False):
    a, b = pair["members"]
    pa, pb = a[key], b[key]
    if grounded:
        # Only one randomized fact is in the current prompt, no history or retrieval.
        # This is explicitly an in-context transfer test, never independent recollection.
        taught = pair["members"][pair["taught"]]
        hint = f"Fact: {taught['identity']} has {pair['field']} {taught['answer']}. "
        pa, pb = hint + pa, hint + pb
    return [
        cache_example(e, p, q) for p, q in ((pa, a["answer"]), (pb, b["answer"]), (pa, b["answer"]), (pb, a["answer"]))
    ]


def form_js(logits_a, targets_a, logits_b, targets_b):
    """Bounded Jensen-Shannon divergence of aligned answer-token distributions.

    Correct answer tokens (including EOS) must be identical across forms.
    Each KL to the mixture is at most ln 2; averaging retains this bound.
    """
    a, b = targets_a != -100, targets_b != -100
    check(torch.equal(targets_a[a], targets_b[b]) and int(a.sum()) > 0, "same answer token sequence")
    lp, lq = F.log_softmax(logits_a[a].float(), -1), F.log_softmax(logits_b[b].float(), -1)
    lm = torch.logaddexp(lp, lq) - math.log(2)
    js = 0.5 * ((lp.exp() * (lp - lm)).sum(-1) + (lq.exp() * (lq - lm)).sum(-1)).mean()
    check(-1e-6 <= float(js.detach()) <= math.log(2) + 1e-6, "form JS bound")
    return finite(js.clamp_min(0))


def train_pair(
    e,
    loop,
    rows,
    opt,
    step,
    opened,
    dev_opened,
    *,
    alpha_max=1.0,
    gamma=0.5,
    temperature=0.5,
    warm=16,
    tau=0.75,
    fixed=None,
    project_guard=False,
    cross_form_rows=None,
    consistency_weight=0.0,
    suffix_weight=0.0,
):
    opt.zero_grad(set_to_none=True)
    soft = [tail(e, loop, r, soft=True, fixed=fixed, tau=tau, commit=i < 2) for i, r in enumerate(rows)]
    own = soft[:2]
    ce = sum(x[0] for x in own) / sum(x[1] for x in own)
    margin = swap_margin(*(x[0] for x in soft))
    hard = [tail(e, loop, r, soft=False, fixed=fixed, tau=tau) for r in rows[:2]]
    hard_ce = sum(x[0] for x in hard) / sum(x[1] for x in hard)
    core = [p for name, p in loop.named_parameters() if name not in ("w_out", "halt_w", "halt_b")]
    grad = torch.autograd.grad(ce, core, retain_graph=True, allow_unused=True)
    core_norm = math.sqrt(sum(float(g.detach().double().square().sum()) for g in grad if g is not None))
    w_norm = float(loop.w_out.detach().norm())
    if opened is None and w_norm > 1e-8 and core_norm > 1e-10:
        opened = step
    alpha = 0.0 if opened is None else alpha_max * min(1.0, (step - opened) / warm)
    ponder = beta(step, dev_opened, maximum=0.001, warm=warm)
    expected = torch.cat([x[2].expect().flatten() for x in own]).mean()
    loss = objective(ce, margin, expected, hard_ce, alpha=alpha, temperature=temperature, ponder=ponder, gamma=gamma)
    suffix = None
    if suffix_weight:
        check(math.isfinite(suffix_weight) and 0 < suffix_weight <= 4, "suffix weight")
        terms = []
        for result, row in zip(own, rows[:2]):
            chosen = row.target != -100
            logits, target = result[3][chosen], row.target[chosen]
            check(len(target) >= 2, "answer with continuation")
            # Bound the added cost by 20 nats; gradient is smooth and never
            # excludes a token. First-answer token is trained by canonical CE.
            costs = F.cross_entropy(logits[1:].float(), target[1:], reduction="none")
            terms.append((20 * torch.tanh(costs / 20)).mean())
        suffix = torch.stack(terms).mean()
        loss = finite(loss + suffix_weight * suffix)
    extra = []
    js = None
    if cross_form_rows is not None:
        check(
            len(cross_form_rows) == 2 and math.isfinite(consistency_weight) and 0 <= consistency_weight <= 4,
            "cross-form configuration",
        )
        extra = [tail(e, loop, r, soft=True, fixed=fixed, tau=tau) for r in cross_form_rows]
        js = sum(form_js(own[i][3], rows[i].target, extra[i][3], cross_form_rows[i].target) for i in range(2)) / 2
        weight = 0.0 if opened is None else consistency_weight * min(1.0, (step - opened) / warm)
        loss = finite(loss + weight * js)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(loop.parameters(), 1.0, error_if_nonfinite=True)
    # Preserve the existing spectral guard. Reject an update that would violate it.
    before = {k: v.detach().clone() for k, v in loop.state_dict().items()}
    opt.step()
    accepted = True
    projection = 1.0
    intended_bound = None
    try:
        if project_guard and isinstance(loop, Loop46):
            intended_bound = loop.bound()
            check(math.isfinite(intended_bound), "nonfinite recurrence proposal")
            # Projection to an interior feasible envelope, not a looser guard. If
            # B,U,R,V are scaled by r<=1, every nonnegative comparison-matrix
            # term scales by r or r^2, so q_new <= r*q_old.
            if intended_bound > 0.95:
                projection = 0.95 / intended_bound
                with torch.no_grad():
                    identity = torch.eye(loop.d, device=loop.w_hh.device, dtype=loop.w_hh.dtype)
                    loop.w_hh.copy_(projection * (identity + loop.w_hh) - identity)
                    for k in ("w_hs", "w_sh", "w_ss"):
                        getattr(loop, k).mul_(projection)
        bound = loop.guard()
    except ValueError:
        loop.load_state_dict(before)
        opt.state.clear()
        accepted = False
        projection = 0.0
        bound = loop.guard()
    hist = torch.bincount(torch.cat([x[2].depth.flatten() for x in hard]), minlength=5)[1:].tolist()
    return opened, {
        "step": step,
        "ce": float(ce.detach()),
        "margin": float(margin.detach()),
        "hard_ce": float(hard_ce.detach()),
        "expected": float(expected.detach()),
        "loss": float(loss.detach()),
        "alpha": alpha,
        "beta": ponder,
        "gamma": gamma,
        "w_norm": w_norm,
        "core_grad": core_norm,
        "opened": opened,
        "accepted": accepted,
        "guard_projection_fraction": projection,
        "guard_proposal_bound": intended_bound,
        "spectral_bound": bound,
        "hard_hist": hist,
        "committed_writes": sum(x[4] for x in soft),
        "canonical_tokens": sum(r.tokens for r in rows[:2]),
        "counterfactual_committed_writes": sum(x[4] for x in soft[2:] + hard),
        "counterfactual_local_positions": sum(r.tokens for r in rows[2:] + rows[:2])
        + sum(r.tokens for r in (cross_form_rows or [])),
        **({"suffix_bounded_ce": float(suffix.detach()), "suffix_weight": suffix_weight} if suffix is not None else {}),
        **(
            {
                "cross_form_js": float(js.detach()),
                "consistency_weight": weight,
                "cross_form_persistent_writes": sum(x[4] for x in extra),
            }
            if js is not None
            else {}
        ),
    }


@torch.no_grad()
def evaluate(e, loop, pairs, prepared, *, tau, fixed=None, journal=None, stage="dev", variant="correct"):
    margins, hits, nll, ntokens, hist, ns, peak = [], [], 0.0, 0, [0] * 4, 0, 0
    for i, (pair, rows) in enumerate(zip(pairs, prepared, strict=True)):
        result = []
        for j, r in enumerate(rows):
            t0 = time.perf_counter_ns()
            x = tail(e, loop, r, soft=False, fixed=fixed, tau=tau, variant=variant)
            elapsed = time.perf_counter_ns() - t0
            result.append(x)
            if j < 2:
                nll += float(x[0])
                ntokens += x[1]
                ns += elapsed
                bins = torch.bincount(x[2].depth.flatten(), minlength=5)[1:].tolist()
                hist = [a + b for a, b in zip(hist, bins)]
                stores = {
                    v.untyped_storage().data_ptr(): v.untyped_storage().nbytes() for snap in x[2].cache for v in snap
                }
                peak = max(peak, sum(stores.values()))
        margin = float(swap_margin(*(x[0] for x in result)))
        margins.append(margin)
        flags = []
        for r, x in zip(rows[:2], result[:2]):
            selected = r.target[0] != -100
            flags.append(bool((x[3][0, selected].argmax(-1) == r.target[0, selected]).all()))
        hits.append(flags)
        if journal:
            journal.append(
                {
                    "stage": stage,
                    "pair": i,
                    "family": pair["family"],
                    "margin": margin,
                    "argmax_teacher_forced": flags,
                    "nlls": [float(x[0]) for x in result],
                }
            )
    return {
        "margin": sum(margins) / len(margins),
        "margins": margins,
        "teacher_forced_hits": hits,
        "nll": nll / ntokens,
        "supervised_tokens": ntokens,
        "hist": hist,
        "mean_passes": sum((j + 1) * n for j, n in enumerate(hist)) / sum(hist),
        "loop_dense_macs_per_token": macs(loop.d, sum((j + 1) * n for j, n in enumerate(hist)) / sum(hist)),
        "cached_tail_latency_ms": ns / 1e6,
        "peak_loop_cache_bytes": peak,
    }


def paired_stats(flags, margins, seed):
    wins = sum(a and not b for a, b in flags)
    losses = sum(b and not a for a, b in flags)
    discord = wins + losses
    p = sum(math.comb(discord, i) for i in range(wins, discord + 1)) / 2**discord
    rng = random.Random(seed)
    boot = sorted(sum(rng.choices(margins, k=len(margins))) / len(margins) for _ in range(2000))
    return {
        "wins": wins,
        "losses": losses,
        "p_one_sided": p,
        "taught": sum(a for a, b in flags),
        "control": sum(b for a, b in flags),
        "pairs": len(flags),
        "pair_clustered_ci95": [boot[50], boot[1949]],
    }


def run(e, directory, seed, count, doses, wash, lr):
    path = Path(directory)
    path.mkdir(exist_ok=False)
    journal = Chain(path / "events.jsonl")
    plan = design(seed, count)
    (path / "plan.json").write_bytes(canonical(plan))
    journal.append(
        {
            "stage": "locked",
            "pin": PIN,
            "plan_sha": digest(canonical(plan)),
            "seed": seed,
            "count": count,
            "doses": doses,
            "wash": wash,
            "lr": lr,
            "temperature": 0.5,
            "alpha_max": 1.0,
            "gamma": 0.5,
            "initial_tau": 0.75,
            "tau_grid": [0.5, 0.75, 0.875, 0.99],
            "targets": {
                "margin": TARGET,
                "ci_lower_gt": 0,
                "exact": 0.8,
                "paired_p_lt": 0.01,
                "paraphrase": 0.7,
                "retention": 0.8,
            },
            "no_scored_identity_answer_prompt_training": True,
            "cold_random_mapping_unidentifiable": True,
        }
    )
    torch.manual_seed(seed)
    loop = Loop46()
    c = torch.zeros(1, 62)
    preflight(e.model, loop, c, c.bool())
    train = [pair_cache(e, p) for p in plan["train"]]
    dev = [pair_cache(e, p, "direct") for p in plan["dev"]]
    # Verify that cached training tail is exactly the same actual native path.
    ids, y = encode(e, plan["train"][0]["members"][0]["lesson"], plan["train"][0]["members"][0]["answer"])
    with torch.no_grad():
        for soft in (True, False):
            r = Route(e.model, loop, c, c.bool(), "fit" if soft else "fit_hard", tau=0.75)
            native = r(ids, targets=y)["logits"]
            cached = tail(e, loop, train[0][0], soft=soft, tau=0.75)[3]
            check(torch.equal(native, cached), "native/cached exact parity")
    journal.append({"stage": "native_parity", "exact": True, "production_pin_changed": False})
    opt = torch.optim.SGD(loop.parameters(), lr=lr)
    rng = random.Random(seed + 1)
    opened = dev_opened = None
    steps = 0
    for dose in range(1, doses + 1):
        order = list(range(count))
        rng.shuffle(order)
        for i in order:
            opened, row = train_pair(e, loop, train[i], opt, steps, opened, dev_opened)
            check(
                row["committed_writes"] == row["canonical_tokens"] and row["counterfactual_committed_writes"] == 0,
                "write accounting",
            )
            journal.append(dict(stage="train", split="train", pair=i, dose=dose, **row))
            steps += 1
        if dose in (1, 4, 16, 64, doses):
            v = evaluate(e, loop, plan["dev"], dev, tau=0.75)
            # Cold validation cannot legitimately teach any dev identity or answer.
            exact = sum(sum(x) for x in v["teacher_forced_hits"]) / (count * 2)
            actual_dev_hits = None
            if dev_opened is None and v["margin"] >= TARGET and exact >= 0.8:
                # A teacher-forced hit is not free-generation proof. Only run this
                # dev-only check after the cheaper preregistered criterion passes.
                from copy import copy

                actual_dev_hits = 0
                for pair in plan["dev"]:
                    for item in pair["members"]:
                        local = copy(e)
                        local.model = Route(e.model, loop, c, c.bool(), "live", tau=0.75)
                        text = local.complete(
                            "user: " + item["direct"] + "\nassistant:", max_tokens=12, temperature=0, use_cache=True
                        )
                        match = text.strip() == item["answer"]
                        actual_dev_hits += match
                        journal.append(
                            {
                                "stage": "dev_verbatim",
                                "dose": dose,
                                "identity": item["identity"],
                                "reply": text,
                                "reply_sha256": digest(text.encode()),
                                "match": match,
                            }
                        )
                if actual_dev_hits / (count * 2) >= 0.8:
                    dev_opened = steps
            journal.append(
                dict(stage="dev_diagnostic", dose=dose, dev_opened=dev_opened, actual_dev_hits=actual_dev_hits, **v)
            )
            print(
                "dose",
                dose,
                "dev margin",
                v["margin"],
                "dev teacher forced",
                exact,
                "beta opened",
                dev_opened,
                flush=True,
            )
    # Freeze tau using development NLL, then lower executed cost as deterministic tie-break.
    grid = {str(t): evaluate(e, loop, plan["dev"], dev, tau=t) for t in (0.5, 0.75, 0.875, 0.99)}
    tau = float(min(grid, key=lambda t: (grid[t]["nll"], grid[t]["mean_passes"], float(t))))
    journal.append({"stage": "tau_frozen", "tau": tau, "dev_grid": grid})
    sha = save_sidecar(loop, path / "immediate.pt", journal.head, steps)
    journal.append({"stage": "immediate_weights", "sha": sha})
    # Train telemetry is not a held-out score, and never used to tune against test.
    fit = evaluate(e, loop, plan["train"], train, tau=tau, journal=journal, stage="train_only_diagnostic")
    test = [pair_cache(e, p, "direct") for p in plan["test"]]
    test_para = [pair_cache(e, p, "paraphrase") for p in plan["test"]]
    immediate = evaluate(e, loop, plan["test"], test, tau=tau, journal=journal, stage="cold_immediate")
    para = evaluate(e, loop, plan["test"], test_para, tau=tau, journal=journal, stage="cold_paraphrase")
    grounded = evaluate(
        e,
        loop,
        plan["test"],
        [pair_cache(e, p, "direct", True) for p in plan["test"]],
        tau=tau,
        journal=journal,
        stage="grounded_transfer",
    )
    # Verbatim free generation on the actual native serving path, not teacher-forced argmax.
    from copy import copy

    def replies(stage):
        flags = []
        for i, p in enumerate(plan["test"]):
            pair = []
            for row in p["members"]:
                result = []
                for key in ("direct", "paraphrase"):
                    local = copy(e)
                    route = Route(e.model, loop, c, c.bool(), "live", tau=tau)
                    local.model = route
                    started = time.perf_counter_ns()
                    reply = local.complete(
                        "user: " + row[key] + "\nassistant:", max_tokens=12, temperature=0, use_cache=True
                    )
                    dt = time.perf_counter_ns() - started
                    hit = reply.strip() == row["answer"]
                    result.append(hit)
                    journal.append(
                        {
                            "stage": stage,
                            "pair": i,
                            "identity": row["identity"],
                            "form": key,
                            "prompt": row[key],
                            "reply": reply,
                            "reply_sha256": digest(reply.encode()),
                            "match": hit,
                            "writes": route.writes,
                            "executed_hist": route.executed_histogram,
                            "executed_passes": route.total_passes,
                            "latency_ns": dt,
                            "peak_loop_cache_bytes": route.peak_loop_cache_bytes,
                        }
                    )
                pair.append(result)
            flags.append(pair)
        return flags

    actual = replies("cold_verbatim_immediate")
    # Interference changes only the sidecar. No held-out identity, prompt or answer enters this stream.
    interference = []
    for j in range(20):
        prompt = f"What is {j} plus 19?"
        answer = str(j + 19)
        interference.append(cache_example(e, prompt, answer))
    for j in range(wash):
        row = interference[j % len(interference)]
        opt.zero_grad(set_to_none=True)
        a = tail(e, loop, row, soft=True, commit=True, tau=tau)
        b = tail(e, loop, row, soft=False, tau=tau)
        loss = a[0] / a[1] + 0.5 * b[0] / b[1]
        loss.backward()
        torch.nn.utils.clip_grad_norm_(loop.parameters(), 1.0, error_if_nonfinite=True)
        before = {k: v.detach().clone() for k, v in loop.state_dict().items()}
        opt.step()
        accepted = True
        try:
            loop.guard()
        except ValueError:
            loop.load_state_dict(before)
            opt.state.clear()
            accepted = False
        journal.append(
            {
                "stage": "wash",
                "step": j,
                "accepted": accepted,
                "loss": float(loss.detach()),
                "committed_writes": a[4],
                "counterfactual_committed_writes": b[4],
            }
        )
        steps += 1
    delayed = evaluate(e, loop, plan["test"], test, tau=tau, journal=journal, stage="cold_delayed")
    late = replies("cold_verbatim_delayed")
    sha2 = save_sidecar(loop, path / "delayed.pt", journal.head, steps)
    # Labels are randomized and entirely unexposed; not taught/control independent recollection.
    flags = [(all(row[p["taught"]]), all(row[1 - p["taught"]])) for p, row in zip(plan["test"], actual)]
    summary = {
        "pin": PIN,
        "tau": tau,
        "train_diagnostic": fit,
        "cold_immediate": immediate,
        "cold_paraphrase": para,
        "grounded_transfer": grounded,
        "cold_delayed": delayed,
        "randomized_cold_labels": paired_stats(flags, immediate["margins"], seed),
        "actual_immediate": actual,
        "actual_delayed": late,
        "independent_recollection": "NOT_IDENTIFIABLE_WITHOUT_EXPOSURE",
        "selective_acquisition_claim": False,
        "checkpoint_changed": False,
        "live_routing_earned": False,
        "immediate_sha": sha,
        "delayed_sha": sha2,
        "dev_beta_opened": dev_opened,
        "ablation_status": "INCOMPLETE",
    }
    head = journal.append(dict(stage="decision", **summary))
    summary.update(head=head, rows=journal.count)
    (path / "summary.json").write_bytes(canonical(summary))
    print(json.dumps(summary), flush=True)
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("output")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--pairs", type=int, default=64)
    ap.add_argument("--doses", type=int, default=16)
    ap.add_argument("--wash", type=int, default=640)
    ap.add_argument("--lr", type=float, default=0.002)
    a = ap.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses, a.wash, a.lr)
