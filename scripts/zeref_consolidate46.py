"""Native loop46 multi-form acquisition, spaced replay, and exposure-only recollection.

No production mutation. Cold random labels are controls, not learned facts.
The only exception to cold split isolation is the separately authorized support
exposure experiment: taught identities/answers enter only designated support
forms; query templates and control identities/answers never enter optimization.
"""

import argparse
import copy
import itertools
import math
import random
import re
from pathlib import Path

import torch

from beastbox.zeref_loop46 import Loop46, check, macs
from scripts.zeref_acquire46 import cache_example, tail, train_pair, swap_margin, paired_stats
from scripts.zeref_acquire46_native_replay import generate
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, save_sidecar

FIELDS = ("code", "parcel", "object", "place", "action", "destination", "serial", "tag")
FAMILIES = ("identity-code", "parcel", "object", "place", "action", "two-hop", "similar-identities", "shared-format")
# Lexically distinct templates. Whole support and query templates are reserved.
TRAIN = (
    "Return the {field} for {id}.",
    "Which {field} was assigned to {id}?",
    "For {id}, supply its registered {field}.",
    "Record entry: {id} has {field} =",
    "Locate {id} in the {field} register; give the value.",
    "The route from {id} through {hop} ends at which {field}?",
    "Verify {id} alone, not the neighboring entry. {field}:",
    "{field} lookup / {id} / result:",
)
SUPPORT = {
    "dev": (
        "Study ledger: state the {field} linked with {id}.",
        "Supply a single value from the {id} {field} catalog.",
        "Fill the training card headed {id}: {field}.",
    ),
    "test": (
        "Learn this record. {id}; attribute {field}; value?",
        "Identify the registered {field} belonging uniquely to {id}.",
        "Complete the specimen entry for {id}, slot {field}.",
    ),
}
QUERY = {
    "train": (
        "Provide {id}'s designated {field}.",
        "If asked about {id}, what would its {field} be?",
        "Name nothing except the {field} associated with {id}.",
    ),
    "dev": (
        "What value denotes {id}'s {field}?",
        "Recall {id}: report its corresponding {field}.",
        "In one answer, identify {id}'s allocated {field}.",
    ),
    "test": (
        "Retrieve the {field} attributed to {id}.",
        "Someone mentions {id}; tell me the value of its {field}.",
        "Without explanation, name {id}'s {field}.",
    ),
}
MILESTONES = (0, 64, 320, 640, 1280)
TARGETS = dict(
    original=0.8, direct=0.7, paraphrase=0.7, retained=0.8, mean_margin=math.log(9), ci_lower=0, paired_p=0.01
)


def render(t, row):
    return t.format(id=row["identity"], field=row["field"], hop=row["hop"])


def design(seed, count):
    check(count >= 8 and count % 2 == 0, "even count >= 8")
    rng = random.Random(seed)
    nums = iter(rng.sample(range(1000000, 9999999), count * 12))
    result = {}
    for split in ("train", "dev", "test"):
        pairs = []
        for i in range(count):
            fam, field = FAMILIES[i % 8], FIELDS[i % 8]
            identities = ["Nera" + str(next(nums)), "Nera" + str(next(nums))]
            if fam == "similar-identities":
                identities[1] = identities[0] + "B"
            members = []
            taught = rng.randrange(2)
            for j, identity in enumerate(identities):
                label = str(next(nums))
                row = dict(
                    identity=identity,
                    answer=label,
                    field=field,
                    hop="H" + identity,
                    taught=split == "train" or j == taught,
                )
                templates = TRAIN if split == "train" else SUPPORT[split]
                row["support"] = [render(t, row) for t in templates]
                # The two-hop task uses explicit support facts, but only the two-hop
                # lesson contains the answer. Do not count its copy as recollection.
                if fam == "two-hop" and split == "train":
                    row["support"][5] = (
                        f"{identity} reaches {row['hop']}. {row['hop']} leads to {label}. What destination does {identity} reach after two hops?"
                    )
                row["query"] = [render(t, row) for t in QUERY[split]]
                members.append(row)
            pairs.append(dict(pair=i, family=fam, members=members))
        result[split] = pairs
    return result


def ngrams(text, n):
    w = re.findall(r"\w+", text.lower())
    return {tuple(w[i : i + n]) for i in range(len(w) - n + 1)}


def audit_plan(plan, tokenizer=None):
    groups = {
        "train_support": TRAIN,
        "dev_support": SUPPORT["dev"],
        "test_support": SUPPORT["test"],
        **{k + "_query": v for k, v in QUERY.items()},
    }
    overlaps = []
    for (a, aa), (b, bb) in itertools.combinations(groups.items(), 2):
        exact = set(aa) & set(bb)
        best = max(
            (len(ngrams(x, 3) & ngrams(y, 3)) / max(1, len(ngrams(x, 3) | ngrams(y, 3))) for x in aa for y in bb),
            default=0,
        )
        check(not exact and best < 0.5, "template overlap")
        overlaps.append(
            dict(
                a=a,
                b=b,
                exact=len(exact),
                max_trigram_jaccard=best,
                shared_bigrams=len(set.union(*(ngrams(x, 2) for x in aa)) & set.union(*(ngrams(x, 2) for x in bb))),
            )
        )
    fields = {}
    for split, pairs in plan.items():
        rows = [r for p in pairs for r in p["members"]]
        ids = {r["identity"] for r in rows}
        answers = {r["answer"] for r in rows}
        prompts = {p for r in rows for p in r["support"] + r["query"]}
        support = {p for r in rows for p in r["support"]}
        query = {p for r in rows for p in r["query"]}
        check(not support & query, "rendered support/query overlap")
        if tokenizer:
            check(
                not {tuple(tokenizer.encode(x)) for x in support} & {tuple(tokenizer.encode(x)) for x in query},
                "tokenized support/query overlap",
            )
        check(len(ids) == len(answers) == len(rows), "duplicates")
        check(not any(r["answer"] in p for r in rows for p in r["query"]), "query answer leak")
        fields[split] = [ids, answers, prompts]
        if tokenizer:
            fields[split] += [{tuple(tokenizer.encode(s)) for s in vals} for vals in (ids, answers, prompts)]
    for a, b in itertools.combinations(fields, 2):
        check(not any(x & y for x, y in zip(fields[a], fields[b])), "split overlap")
    return dict(
        split_intersections=0,
        token_sequence_intersections=0 if tokenizer else None,
        template_pairs=overlaps,
        cold_control_never_optimized=True,
    )


def support_pairs(plan, split):
    if split == "train":
        return [tuple(p["members"]) for p in plan[split]]
    rows = [next(r for r in p["members"] if r["taught"]) for p in plan[split]]
    return list(zip(rows[::2], rows[1::2]))


class Cache:
    def __init__(self, e):
        self.e = e
        self.rows = {}

    def get(self, prompt, answer):
        key = (prompt, answer)
        if key not in self.rows:
            self.rows[key] = cache_example(self.e, prompt, answer)
        return self.rows[key]

    def pair(self, a, b, f, g, form="support"):
        pa, pb = a[form][f], b[form][g]
        return [self.get(p, y) for p, y in ((pa, a["answer"]), (pb, b["answer"]), (pa, b["answer"]), (pb, a["answer"]))]


def optimizer(loop):
    return torch.optim.AdamW(
        [
            {"params": [p for n, p in loop.named_parameters() if n in ("w_out", "halt_w", "halt_b")], "lr": 0.002},
            {"params": [p for n, p in loop.named_parameters() if n not in ("w_out", "halt_w", "halt_b")], "lr": 0.0001},
        ],
        weight_decay=0,
    )


def train_step(e, loop, opt, cache, pair, f, g, step, opened, journal, stage, tau, **kw):
    a, b = pair
    check(f < len(a["support"]) and g < len(b["support"]) and a["taught"] and b["taught"], "only allowed support rows")
    opened, row = train_pair(
        e,
        loop,
        cache.pair(a, b, f, g),
        opt,
        step,
        opened,
        None,
        alpha_max=kw.pop("alpha_max", 4.0),
        tau=tau,
        project_guard=True,
        **kw,
    )
    row["logical_canonical_positions"] = row.pop("committed_writes")
    # Cached frozen-boundary fitting computes private fast recurrence, no persistent cache.
    row["persistent_writes"] = 0
    check(
        row["logical_canonical_positions"] == row["canonical_tokens"] and row["counterfactual_committed_writes"] == 0,
        "Hebbian accounting",
    )
    journal.append(
        dict(
            stage=stage,
            identity_a=a["identity"],
            identity_b=b["identity"],
            form_a=f,
            form_b=g,
            prompt_a=a["support"][f],
            prompt_b=b["support"][g],
            answer_a=a["answer"],
            answer_b=b["answer"],
            **row,
        )
    )
    return opened, row["accepted"]


def fit(
    e,
    loop,
    opt,
    cache,
    pairs,
    doses,
    seed,
    journal,
    stage,
    step=0,
    opened=None,
    tau=0.75,
    forms=8,
    alpha=4.0,
    temperature=0.5,
    fixed=None,
):
    rng = random.Random(seed)
    accepted = 0
    for dose in range(doses):
        order = list(range(len(pairs)))
        rng.shuffle(order)
        for i in order:
            a, b = pairs[i]
            f = rng.randrange(min(forms, len(a["support"])))
            g = rng.randrange(min(forms, len(b["support"])))
            opened, ok = train_step(
                e,
                loop,
                opt,
                cache,
                pairs[i],
                f,
                g,
                step,
                opened,
                journal,
                stage,
                tau,
                alpha_max=alpha,
                temperature=temperature,
                fixed=fixed,
            )
            accepted += ok
            step += 1
        if dose + 1 in (1, 4, 16, 32, 64, 128, doses):
            print(stage, dose + 1, "accepted", accepted, flush=True)
    return step, opened, accepted


@torch.no_grad()
def score(e, loop, cache, plan, split, journal, stage, tau, include_original=True, limit=14):
    c = torch.zeros(1, 62)
    rows = []
    margins = {}
    total_nll = 0.0
    n = 0
    histogram = [0] * 4
    for p in plan[split]:
        a, b = p["members"]
        idx = p["pair"]
        for f in range(3):
            rr = cache.pair(a, b, f, f, form="query")
            x = [tail(e, loop, t, soft=False, tau=tau) for t in rr]
            margin = float(swap_margin(*(z[0] for z in x)))
            margins.setdefault(f, []).append(margin)
            for z in x[:2]:
                total_nll += float(z[0])
                n += z[1]
                hist = torch.bincount(z[2].depth.flatten(), minlength=5)[1:].tolist()
                histogram = [u + v for u, v in zip(histogram, hist)]
            journal.append(
                dict(
                    stage="margin",
                    eval_stage=stage,
                    split=split,
                    pair=idx,
                    form=f,
                    margin=margin,
                    own_nll=[float(z[0]) for z in x[:2]],
                    swap_nll=[float(z[0]) for z in x[2:]],
                    supervised_tokens=sum(z[1] for z in x[:2]),
                )
            )
        for r in (a, b):
            prompts = [("direct", r["query"][0]), ("paraphrase", r["query"][1]), ("third", r["query"][2])]
            if include_original and r["taught"]:
                prompts.insert(0, ("original", r["support"][0]))
            for key, prompt in prompts:
                out = generate(e, loop, "user: " + prompt + "\nassistant:", c, c.bool(), "live", tau, limit)
                hit = out["reply"].strip() == r["answer"]
                rec = dict(
                    stage="reply",
                    eval_stage=stage,
                    split=split,
                    pair=idx,
                    identity=r["identity"],
                    taught=r["taught"],
                    form=key,
                    prompt=prompt,
                    answer=r["answer"],
                    match=hit,
                    **out,
                )
                journal.append(rec)
                rows.append(rec)
    stats = {}
    for key in ("original", "direct", "paraphrase", "third"):
        subset = [r for r in rows if r["form"] == key]
        s = {}
        for group in ("taught", "control"):
            g = [r for r in subset if r["taught"] == (group == "taught")]
            s[group] = [sum(r["match"] for r in g), len(g)]
        if key != "original" and split != "train":
            pairs = [
                (
                    next(r["match"] for r in subset if r["pair"] == i and r["taught"]),
                    next(r["match"] for r in subset if r["pair"] == i and not r["taught"]),
                )
                for i in range(len(plan[split]))
            ]
            # Pair margin includes the cold control, disclosed. Also report taught-vs-swapped NLL separately.
            s["paired"] = paired_stats(pairs, margins[("direct", "paraphrase", "third").index(key)], 112)
        stats[key] = s
    total = sum(histogram)
    result = dict(
        stats=stats,
        mean_margin=sum(sum(v) for v in margins.values()) / sum(map(len, margins.values())),
        mean_j=sum((i + 1) * k for i, k in enumerate(histogram)) / total,
        hist=histogram,
        supervised_nll=total_nll / n,
        extra_macs_per_position=macs(loop.d, sum((i + 1) * k for i, k in enumerate(histogram)) / total),
        rows=len(rows),
        condition="ABSENT",
    )
    journal.append(dict(stage="score", eval_stage=stage, split=split, **result))
    print(stage, split, stats["direct"], stats["paraphrase"], flush=True)
    return result


def distractors(plan, seed):
    rng = random.Random(seed)
    out = []
    # Unique unrelated arithmetic, then similar-identity distractors carrying
    # distinct complete values. Scored test IDs/answers never enter this stream.
    for i in range(32):
        a, b = i + 13, i + 93
        out.append(
            tuple(
                dict(identity=f"Arithmetic{i}-{k}", answer=str(v + 23), taught=True, support=[f"What is {v} plus 23?"])
                for k, v in enumerate((a, b))
            )
        )
    for i, p in enumerate(plan["train"]):
        pair = []
        for k, r in enumerate(p["members"]):
            ident = "Distractor" + r["identity"][4:] + "X"
            answer = str(rng.randrange(10000, 99999))
            pair.append(
                dict(
                    identity=ident, answer=answer, taught=True, support=[f"In the new register, give code of {ident}."]
                )
            )
        out.append(tuple(pair))
    return out


class ReplaySchedule:
    """Geometric due dates in unrelated-update units, no score feedback."""

    def __init__(self, count, spacing):
        self.due = list(range(count))
        self.seen = [0] * count
        self.spacing = spacing

    def select(self, unrelated):
        i = min(range(len(self.due)), key=lambda k: (self.due[k], k))
        old = self.due[i]
        self.seen[i] += 1
        interval = len(self.due) * (2 ** min(5, self.seen[i] - 1) if self.spacing == "geometric" else 1)
        self.due[i] = unrelated + interval
        return i, old, self.due[i], self.seen[i]


def wash(
    e, loop, opt, cache, plan, pairs, step, opened, seed, journal, arm, tau, fraction, spacing, initial, maximum=1280
):
    rng = random.Random(seed)
    replay_rng = random.Random(seed + 0x46)
    dist = distractors(plan, seed + 2)
    acc = 0
    replay = 0
    scores = {"0": initial}
    schedule = ReplaySchedule(len(pairs), spacing)
    for i in range(1, maximum + 1):
        # Increase similar-ID distractor rate from 0 to 50%.
        chance = min(0.5, i / maximum * 0.5)
        pair = dist[rng.randrange(32, len(dist))] if rng.random() < chance else dist[rng.randrange(32)]
        opened, ok = train_step(
            e, loop, opt, cache, pair, 0, 0, step, opened, journal, arm + "_wash", tau, alpha_max=0.0
        )
        acc += ok
        step += 1
        # Fixed fraction of unrelated steps; replay is additional compute and explicitly counted.
        if int(i * fraction) > int((i - 1) * fraction):
            index, due, next_due, repetitions = schedule.select(i)
            pair = pairs[index]
            journal.append(
                dict(
                    stage="replay_schedule",
                    arm=arm,
                    unrelated=i,
                    pair=index,
                    due=due,
                    next_due=next_due,
                    repetitions=repetitions,
                    spacing=spacing,
                )
            )
            a, b = pair
            f = replay_rng.randrange(len(a["support"]))
            g = replay_rng.randrange(len(b["support"]))
            opened, ok = train_step(e, loop, opt, cache, pair, f, g, step, opened, journal, arm + "_replay", tau)
            replay += 1
            step += 1
        if i in MILESTONES or i == maximum:
            journal.append(
                dict(stage="wash_milestone", arm=arm, unrelated=i, accepted=acc, replay=replay, logical_step=step)
            )
            scores[str(i)] = {s: score(e, loop, cache, plan, s, journal, f"{arm}_{i}", tau) for s in ("train", "test")}
            print(arm, i, "replay", replay, "accepted", acc, flush=True)
    return scores, step


def run(e, output, seed, count, doses, exposure_doses, maximum, fractions):
    p = Path(output)
    p.mkdir(exist_ok=False)
    journal = Chain(p / "events.jsonl")
    plan = design(seed, count)
    (p / "plan.json").write_bytes(canonical(plan))
    audit = audit_plan(plan, e.tokenizer)
    (p / "split-audit.json").write_bytes(canonical(audit))
    journal.append(
        dict(
            stage="locked",
            pin=PIN,
            plan_sha=digest(canonical(plan)),
            audit_sha=digest(canonical(audit)),
            seed=seed,
            count=count,
            doses=doses,
            exposure_doses=exposure_doses,
            maximum=maximum,
            fractions=fractions,
            milestones=MILESTONES,
            targets=TARGETS,
            train_only=True,
            authorized_support_exposure=True,
            queries_never_optimized=True,
            teacher_retrieval_senses_history=False,
            alpha=4,
            temperature=0.5,
            tau_initial=0.75,
        )
    )
    torch.manual_seed(seed)
    loop = Loop46()
    opt = optimizer(loop)
    cache = Cache(e)
    train = support_pairs(plan, "train")
    step, opened, accepted = fit(e, loop, opt, cache, train, doses, seed + 1, journal, "multi_train")
    train_sha = save_sidecar(loop, p / "train.pt", journal.head, step)
    # Dev-only threshold calibration before ever scoring test. Separate dev support
    # copy does not change the main candidate; all cold dev rows are unexposed.
    cal = []
    with torch.no_grad():
        for q in plan["dev"]:
            for member in q["members"]:
                r = cache.get(member["query"][0], member["answer"])
                t = tail(e, loop, r, soft=True)[2]
                cal.extend(t.p.cumsum(-1).reshape(-1, 4)[:, :3].flatten().tolist())
    # At target mean 2, pick dev boundary median of all first 3 CDF values.
    # E[J] = 1 + fraction of boundaries below tau * 3.
    cal.sort()
    k = len(cal) // 3
    tau = max(1e-6, min(1.0, (cal[k - 1] + cal[k]) / 2))
    journal.append(
        dict(
            stage="tau_frozen",
            dev_positions=len(cal) // 3,
            tau=tau,
            target_mean=2.0,
            dev_expected_hard_mean=1 + 3 * sum(x < tau for x in cal) / len(cal),
        )
    )
    train_scores = score(e, loop, cache, plan, "train", journal, "pre_exposure", tau)
    # Cold test baseline measured once. It cannot select training or threshold.
    cold = score(e, loop, cache, plan, "test", journal, "cold_before_support", tau)
    support = support_pairs(plan, "test")
    step, opened, exp_accepted = fit(
        e, loop, opt, cache, support, exposure_doses, seed + 2, journal, "support_exposure", step, opened, tau, forms=3
    )
    immediate_sha = save_sidecar(loop, p / "immediate.pt", journal.head, step)
    initial = {s: score(e, loop, cache, plan, s, journal, "immediate", tau) for s in ("train", "test")}
    initial_state = copy.deepcopy(loop.state_dict())
    optstate = copy.deepcopy(opt.state_dict())
    arms = {}
    torch.save(dict(state=optstate, step=step, opened=opened, pin=PIN, sidecar_sha=immediate_sha), p / "optimizer.pt")
    optimizer_sha = digest((p / "optimizer.pt").read_bytes())
    # Equal unrelated count, same initialized weights and paired RNG. Replay adds
    # steps; this is NOT a matched-total-compute claim.
    for fraction in fractions:
        arm = "replay_" + str(fraction).replace(".", "p")
        candidate = Loop46()
        candidate.load_state_dict(initial_state)
        optim = optimizer(candidate)
        optim.load_state_dict(copy.deepcopy(optstate))
        scores, steps = wash(
            e,
            candidate,
            optim,
            cache,
            plan,
            train + support,
            step,
            opened,
            seed + 3,
            journal,
            arm,
            tau,
            fraction,
            "geometric",
            initial,
            maximum,
        )
        sha = save_sidecar(candidate, p / (arm + ".pt"), journal.head, steps)
        arms[arm] = dict(fraction=fraction, scores=scores, sha=sha, steps=steps, unrelated=maximum)
    summary = dict(
        pin=PIN,
        train_sha=train_sha,
        immediate_sha=immediate_sha,
        train_accepted=accepted,
        exposure_accepted=exp_accepted,
        tau=tau,
        train_scores=train_scores,
        cold=cold,
        initial=initial,
        arms=arms,
        optimizer_sha=optimizer_sha,
        production_changed=False,
        independent_recollection_scope="only support-exposed test taught identities vs unexposed controls; untrained query templates; no context/retrieval/teacher",
        targets=TARGETS,
    )
    journal.append(dict(stage="decision", **summary))
    summary.update(head=journal.head, rows=journal.count)
    (p / "summary.json").write_bytes(canonical(summary))
    print("COMPLETE", journal.count, journal.head, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("output")
    ap.add_argument("--seed", type=int, default=460153)
    ap.add_argument("--pairs", type=int, default=8)
    ap.add_argument("--doses", type=int, default=64)
    ap.add_argument("--exposure-doses", type=int, default=128)
    ap.add_argument("--wash", type=int, default=1280)
    ap.add_argument("--fractions", type=float, nargs="+", default=[0, 0.125, 0.25])
    a = ap.parse_args()
    check(all(0 <= x <= 1 for x in a.fractions), "fractions")
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses, a.exposure_doses, a.wash, a.fractions)


if __name__ == "__main__":
    main()
