"""Audit complete auxiliary journals and independently recompute score aggregates."""

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from beastbox.zeref_loop46 import check
from scripts.zeref_loop46 import Chain, canonical, digest, PIN
from scripts.zeref_consolidate46_audit import audit as primary_audit
from scripts.zeref_consolidate46 import audit_plan
from scripts.zeref_acquire46 import paired_stats
from scripts.zeref_served_shape import talk_copy_probe_cases, score_talk_copy_reply
from scripts.zeref_dictionary_recollection_probe import load_entries, score_reply
from scripts.zeref_talk_github import door_reply_score


def read(directory):
    p = Path(directory)
    s = json.loads((p / "summary.json").read_bytes())
    rows = [json.loads(l)["event"] for l in (p / "events.jsonl").read_bytes().splitlines()]
    chain = Chain(p / "events.jsonl", s["head"])
    check(
        chain.count == s["rows"] == len(rows)
        and rows[0]["stage"] == "locked"
        and rows[-1]["stage"] == "decision"
        and s["pin"] == PIN,
        "journal boundaries",
    )
    return p, s, rows, chain


def verify_scores(rows, plan):
    group = defaultdict(list)
    margins = defaultdict(list)
    results = {}
    total = 0
    by = {s: {r["identity"]: r for q in ps for r in q["members"]} for s, ps in plan.items()}
    for row in rows:
        stage = row["stage"]
        if stage == "reply":
            r = by[row["split"]][row["identity"]]
            f = row["form"]
            expected = r["support"][0] if f == "original" else r["query"][("direct", "paraphrase", "third").index(f)]
            check(
                expected == row["prompt"]
                and row["answer"] == r["answer"]
                and row["match"] == (row["reply"].strip() == r["answer"])
                and row["reply_sha256"] == digest(row["reply"].encode()),
                "reply",
            )
            group[row["eval_stage"], row["split"]].append(row)
            total += 1
            check(
                sum(row["executed_hist"]) == row["writes"]
                and sum((i + 1) * v for i, v in enumerate(row["executed_hist"])) == row["passes"],
                "hard execution",
            )
        elif stage == "margin":
            check(abs(row["margin"] - (sum(row["swap_nll"]) - sum(row["own_nll"])) / 2) < 1e-4, "margin")
            margins[row["eval_stage"], row["split"]].append(row)
        elif stage == "score":
            results[row["eval_stage"], row["split"]] = row
    check(set(group) == set(margins) == set(results), "score groups")
    for key, rs in group.items():
        phase, split = key
        s = results[key]
        m = margins[key]
        check(
            len(rs) == len(by[split]) * 3 + sum(r["taught"] for r in by[split].values())
            and len({(x["identity"], x["form"]) for x in rs}) == len(rs),
            "all replies",
        )
        check(len(m) == 3 * len(plan[split]), "all margins")
        for form in ("original", "direct", "paraphrase", "third"):
            for flag, g in ((True, "taught"), (False, "control")):
                r = [x for x in rs if x["form"] == form and x["taught"] == flag]
                check(s["stats"][form][g] == [sum(x["match"] for x in r), len(r)], "score counts")
            if split != "train" and form != "original":
                r = [x for x in rs if x["form"] == form]
                flags = [
                    (
                        next(x["match"] for x in r if x["pair"] == i and x["taught"]),
                        next(x["match"] for x in r if x["pair"] == i and not x["taught"]),
                    )
                    for i in range(len(plan[split]))
                ]
                mi = [x["margin"] for x in m if x["form"] == ("direct", "paraphrase", "third").index(form)]
                check(s["stats"][form]["paired"] == paired_stats(flags, mi, 112), "paired stats")
    return total


def verify_measure(rows, arm, expected):
    rr = [r for r in rows if r["stage"] == "ablation_row" and r["arm"] == arm]
    check(rr, "missing ablation rows")
    n = sum(r["tokens"] for r in rr)
    h = [sum(r["hist"][i] for r in rr) for i in range(4)]
    check(
        abs(sum(r["nll_sum"] for r in rr) / n - expected["nll"]) < 1e-6
        and h == expected["hist"]
        and [sum(r["teacher_forced_exact"] for r in rr), len(rr)] == expected["teacher_forced_exact"]
        and abs(sum(r["margin"] for r in rr) / len(rr) - expected["margin"]) < 1e-6,
        "ablation aggregate",
    )


def auxiliary(directory, primary, kind):
    p, s, rows, chain = read(directory)
    old = json.loads((Path(primary) / "plan.json").read_bytes())
    plan = json.loads((p / "plan.json").read_bytes()) if (p / "plan.json").exists() else old
    lock = rows[0]
    check(lock["plan_sha"] == digest(canonical(plan)), "plan source")
    counts = Counter(x["stage"] for x in rows)
    audit_plan(plan)
    bytrain = {r["identity"]: r for q in plan["train"] for r in q["members"]}
    oldtrain = {r["identity"]: r for q in old["train"] for r in q["members"]}
    taught = {r["identity"]: r for q in plan["test"] for r in q["members"] if r["taught"]}
    allquery = {x for ps in plan.values() for q in ps for r in q["members"] for x in r["query"]}
    verified = verify_scores(rows, plan)
    for x in rows:
        if "reply" in x:
            check(digest(x["reply"].encode()) == x["reply_sha256"], "verbatim bytes")
        if "counterfactual_committed_writes" in x:
            check(x["counterfactual_committed_writes"] == 0, "counterfactual writes")
        if "cross_form_js" in x:
            check(0 <= x["cross_form_js"] <= math.log(2) + 1e-6 and x["cross_form_persistent_writes"] == 0, "JS bound")
        if "spectral_bound" in x:
            check(x["spectral_bound"] <= 0.999999, "guard")
        if "identity_a" not in x:
            continue
        stage = x["stage"]
        allowed = None
        if kind in ("ablation", "consistency"):
            allowed = bytrain
        elif kind == "broad":
            if stage in ("support_exposure", "broad_replay"):
                allowed = taught
            elif stage == "old_train_rehearsal":
                allowed = oldtrain
        elif kind == "spacing" and stage.endswith("_replay"):
            allowed = {**oldtrain, **taught}
        if allowed is not None:
            for side in ("a", "b"):
                r = allowed[x["identity_" + side]]
                check(r["taught"], "support flag")
                if "prompt_" + side in x:
                    check(
                        x["prompt_" + side] == r["support"][x["form_" + side]] and x["prompt_" + side] not in allquery,
                        "support only",
                    )
                if "forms" in x:
                    k = 0 if side == "a" else 1
                    check(
                        x["forms"][k] != x["forms"][k + 2]
                        and all(r["support"][f] not in allquery for f in (x["forms"][k], x["forms"][k + 2])),
                        "alternate support only",
                    )
    if kind == "ablation":
        for name, v in s["results"].items():
            if name.startswith("native_"):
                verify_measure(rows, name[7:] + "_native_transfer", v["train_transfer"])
            else:
                verify_measure(rows, name + "_transfer", v["train_transfer"])
                verify_measure(rows, name + "_cold", v["cold_test"])
                check(counts["fit_" + name] == v["steps"], "arm update count")
    elif kind == "spacing":
        for name, v in s["results"].items():
            verify_measure(rows, name + "_train", v["train_transfer"])
            verify_measure(rows, name + "_test", v["test_support_transfer"])
    elif kind == "regression":
        groups = [x for x in rows if x["stage"] == "native_regression_score"]
        names = [
            "bypass",
            "fixed1",
            "fixed2",
            "fixed4",
            "adaptive",
            "original_tau",
            "cond_correct",
            "cond_shuffled",
            "cond_zero",
        ]
        n = len(plan["test"]) * 2
        check(len(groups) == len(names) * n, "native board completeness")
        for i, name in enumerate(names):
            rr = groups[i * n : (i + 1) * n]
            v = s["board"][name]
            h = [sum(x["hist"][j] for x in rr) for j in range(4)]
            check(
                h == v["hist"]
                and abs(sum(x["nll_sum"] for x in rr) / sum(x["supervised_tokens"] for x in rr) - v["nll"]) < 1e-6
                and sum(x["positions"] for x in rr) == v["positions"],
                "native board aggregate",
            )
        cases = talk_copy_probe_cases()
        entries = {x["word"]: x for x in load_entries(Path("evidence/zeref-dictionary-shelf/entries.jsonl"))}
        for mode in ("off", "live"):
            rr = [x for x in rows if x.get("mode") == mode]
            copy = [x for x in rr if x["stage"] == "copy"]
            check(
                len(copy) == len(cases)
                and all(x["hit"] == bool(score_talk_copy_reply(cases[x["index"]], x["reply"])) for x in copy),
                "copy score",
            )
            check(sum(x["hit"] for x in copy) == s["fixtures"][mode]["copy_hits"], "copy aggregate")
            for x in rr:
                if x["stage"] == "dictionary" and x["kind"] == "definition":
                    check(x["score"] == score_reply(entries[x["word"]], x["reply"]), "dictionary score")
                if x["stage"] in ("folded", "folded_long"):
                    check(
                        x["hit"] == bool(re.search(r"(?<!\w)" + re.escape(x["word"]) + r"(?!\w)", x["reply"], re.I)),
                        "fold score",
                    )
            h = []
            for x in (r for r in rr if r["stage"] == "door"):
                if x["kind"] == "recall":
                    h.append({"role": "user", "content": "The secret word is pinecone."})
                check(x["score"] == door_reply_score(x["reply"], x["question"], h), "door score")
                h.extend([{"role": "user", "content": x["question"]}, {"role": "assistant", "content": x["reply"]}])
    return dict(
        pin=PIN,
        head=chain.head,
        rows=chain.count,
        dropped=0,
        stage_counts=dict(counts),
        verbatim_answer_rows=verified,
        all_reply_hashes_verified=True,
        score_aggregates_verified=True,
        independent_regeneration=False,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    p.add_argument("--primary", required=True)
    p.add_argument(
        "--kind", choices=["primary", "ablation", "consistency", "regression", "spacing", "broad"], required=True
    )
    a = p.parse_args()
    r = primary_audit(a.directory) if a.kind == "primary" else auxiliary(a.directory, a.primary, a.kind)
    print(json.dumps(r, indent=2))
