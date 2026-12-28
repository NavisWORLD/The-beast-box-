"""Audit primary zero-replay and parallel corrected replay journals.
No rows dropped: interrupted prefixes are retained and their partial scores
are identified, never included in the corrected branch's complete aggregate.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check
from scripts.zeref_consolidate46 import audit_plan, distractors, MILESTONES
from scripts.zeref_consolidate46_suite_audit import verify_scores
from scripts.zeref_loop46 import PIN, Chain, canonical, digest


def journal(path):
    raw = (path / "events.jsonl").read_bytes().splitlines()
    last = json.loads(raw[-1])["sha"]
    c = Chain(path / "events.jsonl", last)
    r = [json.loads(x)["event"] for x in raw]
    return c, r


def score_from(row):
    return {k: v for k, v in row.items() if k not in ("stage", "eval_stage", "split")}


def audit(primary, resumes):
    primary = Path(primary)
    plan = json.loads((primary / "plan.json").read_bytes())
    split = json.loads((primary / "split-audit.json").read_bytes())
    audit_plan(plan)
    pc, events = journal(primary)
    lock = events[0]
    check(
        lock["stage"] == "locked"
        and lock["pin"] == PIN
        and lock["plan_sha"] == digest(canonical(plan))
        and lock["audit_sha"] == digest(canonical(split))
        and split["token_sequence_intersections"] == 0,
        "primary lock",
    )
    train = {r["identity"]: r for q in plan["train"] for r in q["members"]}
    taught = {r["identity"]: r for q in plan["test"] for r in q["members"] if r["taught"]}
    allowed = {**train, **taught}
    ds = {r["identity"]: r for pair in distractors(plan, lock["seed"] + 5) for r in pair}
    queries = {p for ps in plan.values() for q in ps for r in q["members"] for p in r["query"]}
    summaries = {}
    rows_total = 0
    partial = []
    streams = {}
    journals = {}
    all_replies = 0
    initial = {}
    training_accepts = {}
    hashes = {}

    def validate(name, p, ev, ch, completed_keys):
        nonlocal rows_total, all_replies
        rows_total += ch.count
        journals[name] = {"head": ch.head, "rows": ch.count, "dropped": 0}
        counts = Counter()
        accepted = Counter()
        schedules = Counter()
        groups = defaultdict(list)
        margins = defaultdict(list)
        by = {s: {r["identity"]: r for q in ps for r in q["members"]} for s, ps in plan.items()}
        for r in ev:
            stage = r["stage"]
            if "identity_a" in r:
                if stage == "multi_train":
                    a = train
                elif stage == "support_exposure":
                    a = taught
                elif stage.endswith("_wash"):
                    a = ds
                elif stage.endswith("_replay"):
                    a = allowed
                else:
                    raise ValueError("unknown optimizer stage")
                for k in ("a", "b"):
                    m = a[r["identity_" + k]]
                    check(
                        m["taught"]
                        and m["answer"] == r["answer_" + k]
                        and m["support"][r["form_" + k]] == r["prompt_" + k]
                        and r["prompt_" + k] not in queries,
                        "exposure or query leak",
                    )
                check(
                    r["logical_canonical_positions"] == r["canonical_tokens"]
                    and r["persistent_writes"] == r["counterfactual_committed_writes"] == 0
                    and r["spectral_bound"] <= 0.999999,
                    "optimizer accounting",
                )
                counts[stage] += 1
                accepted[stage] += int(r["accepted"])
                if stage.endswith("_wash") and stage[:-5] in completed_keys:
                    streams.setdefault(stage[:-5], []).append(
                        tuple(
                            r[k] for k in ("identity_a", "identity_b", "prompt_a", "prompt_b", "answer_a", "answer_b")
                        )
                    )
            elif stage == "replay_schedule":
                schedules[r["arm"]] += 1
            elif stage == "reply":
                m = by[r["split"]][r["identity"]]
                key = r["form"]
                prompt = (
                    m["support"][0] if key == "original" else m["query"][("direct", "paraphrase", "third").index(key)]
                )
                check(
                    prompt == r["prompt"]
                    and r["answer"] == m["answer"]
                    and r["taught"] == m["taught"]
                    and r["match"] == (r["reply"].strip() == m["answer"])
                    and digest(r["reply"].encode()) == r["reply_sha256"],
                    "reply accuracy",
                )
                check(
                    r["writes"] == sum(r["executed_hist"])
                    and r["passes"] == sum((i + 1) * x for i, x in enumerate(r["executed_hist"])),
                    "actual execution",
                )
                groups[r["eval_stage"], r["split"]].append(r)
                all_replies += 1
            elif stage == "margin":
                check(abs(r["margin"] - (sum(r["swap_nll"]) - sum(r["own_nll"])) / 2) < 1e-4, "margin arithmetic")
                margins[r["eval_stage"], r["split"]].append(r)
        full = {(r["eval_stage"], r["split"]) for r in ev if r["stage"] == "score"}
        verify_scores(
            [r for r in ev if r["stage"] not in ("reply", "margin", "score") or (r["eval_stage"], r["split"]) in full],
            plan,
        )
        for key in set(groups) | set(margins):
            if key not in full:
                partial.append(
                    dict(
                        journal=name,
                        stage=key[0],
                        split=key[1],
                        replies_verified=len(groups[key]),
                        margins_verified=len(margins[key]),
                        not_complete=True,
                    )
                )
        training_accepts[name] = {
            "attempted": dict(counts),
            "accepted": dict(accepted),
            "replay_schedule_rows": dict(schedules),
        }
        for x in ev:
            if x["stage"] == "score" and x["eval_stage"] == "immediate":
                initial[x["split"]] = score_from(x)
        return counts

    validate("primary_zero_and_interrupted_legacy_replay", primary, events, pc, {"replay_0p0"})
    check(len(streams["replay_0p0"]) == lock["maximum"], "zero arm incomplete")
    zero = {"0": initial}
    for i in MILESTONES[1:]:
        zero[str(i)] = {
            r["split"]: score_from(r) for r in events if r["stage"] == "score" and r["eval_stage"] == f"replay_0p0_{i}"
        }
        check(set(zero[str(i)]) == {"train", "test"}, "zero milestone")
    for name in ("train.pt", "immediate.pt", "optimizer.pt", "replay_0p0.pt"):
        f = primary / name
        sha = digest(f.read_bytes())
        hashes[name] = sha
        if name != "optimizer.pt":
            obj = torch.load(f, weights_only=True, map_location="cpu")
            check(
                obj["pin"] == PIN
                and obj["source"]
                in {json.loads(x)["sha"] for x in (primary / "events.jsonl").read_bytes().splitlines()},
                "sidecar source",
            )
    summaries["replay_0p0"] = dict(fraction=0, scores=zero, unrelated=lock["maximum"], sha=hashes["replay_0p0.pt"])
    for pp in resumes:
        p = Path(pp)
        c, ev = journal(p)
        l = ev[0]
        s = json.loads((p / "summary.json").read_bytes())
        arm = l["arm"]
        check(
            l["stage"] == "locked_resume"
            and l["independent_replay_rng"]
            and l["source_weight_sha"] == hashes["immediate.pt"]
            and l["source_optimizer_sha"] == hashes["optimizer.pt"]
            and l["plan_sha"] == lock["plan_sha"]
            and l["source_immediate"] == initial,
            "resume provenance",
        )
        check(s["head"] == c.head and s["rows"] == c.count and ev[-1]["stage"] == "decision", "resume completion")
        ct = validate(arm, p, ev, c, {arm})
        check(
            ct[arm + "_wash"] == lock["maximum"]
            and ct[arm + "_replay"] == int(lock["maximum"] * l["fraction"])
            and streams[arm] == streams["replay_0p0"],
            "matched unrelated stream",
        )
        check(digest((p / "delayed.pt").read_bytes()) == s["sha"], "resume sidecar hash")
        summaries[arm] = s
    half = {}
    form_gap = {}
    for arm, s in summaries.items():
        scores = s["scores"]
        half[arm] = {}
        form_gap[arm] = {}
        for f in ("original", "direct", "paraphrase", "third"):
            first = scores["0"]["test"]["stats"][f]["taught"][0]
            t = (
                next(
                    (
                        int(k)
                        for k in sorted(scores, key=int)
                        if int(k) > 0 and scores[k]["test"]["stats"][f]["taught"][0] <= first / 2
                    ),
                    None,
                )
                if first
                else None
            )
            half[arm][f] = {
                "first_observed_at_or_below_half": t,
                "right_censored_at": lock["maximum"] if first and t is None else None,
                "undefined_zero_immediate": first == 0,
            }
        for k in scores:

            def rate(f):
                x = scores[k]["test"]["stats"][f]["taught"]
                return x[0] / x[1]

            form_gap[arm][k] = {f: rate("original") - rate(f) for f in ("direct", "paraphrase", "third")}
    return dict(
        pin=PIN,
        rows=rows_total,
        dropped=0,
        journals=journals,
        verified_reply_rows=all_replies,
        partial_probe_rows=partial,
        training_accepts=training_accepts,
        sidecar_hashes=hashes,
        arms=summaries,
        matched_unrelated_stream_exact=True,
        half_life=half,
        form_transfer_gap=form_gap,
        independent_regeneration=False,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("primary")
    p.add_argument("resumes", nargs="+")
    a = p.parse_args()
    print(json.dumps(audit(a.primary, a.resumes), indent=2))
