"""Evidence audit for the loop46 generalizable binding corrective.

Recomputes from the locked plan and the hash-chained journal: split
disjointness, authorized exposure guard over every journaled binding
training prompt, Hebbian write accounting, verbatim reply hashes,
per-form exact counts, preregistered verdicts, compute-matched inputs
and cond62 label separation. A summary that disagrees with the journal
fails the audit.
"""

import argparse
import json
from pathlib import Path

from beastbox.zeref_loop46 import check
from beastbox.zeref_loop46_generalize import (
    SCORED_FORMS,
    audit_disjoint,
    evaluate_generalization,
    guard_exposure,
)
from scripts.zeref_loop46 import PIN, Chain, canonical, digest


def audit(directory):
    path = Path(directory)
    summary = json.loads((path / "summary.json").read_bytes())
    plan = json.loads((path / "plan.json").read_bytes())
    journal = Chain(path / "events.jsonl", head=summary["head"])
    check(journal.count == summary["rows"], "journal row count")
    events = [json.loads(line)["event"]
              for line in (path / "events.jsonl").read_bytes().splitlines()]
    locked = events[0]
    check(locked["stage"] == "locked", "first event locks the plan")
    check(locked["plan_sha"] == digest(canonical(plan)), "plan hash")
    check(locked["pin"] == PIN == summary["pin"], "pin")
    check(summary["production_pin_changed"] is False, "pin unchanged")
    check(summary["live_routing_earned"] is False, "no live routing claim")
    disjoint = audit_disjoint(plan)
    check(disjoint == locked["disjoint_audit"], "disjoint audit recompute")

    training_prompts = []
    committed = counterfactual = accepted = train_rows = 0
    for event in events:
        if event["stage"] == "train":
            train_rows += 1
            if event["kind"] != "interference":
                training_prompts += event["prompts"]
            check(event["counterfactual_committed_writes"] == 0,
                  "counterfactual branch committed a Hebbian write")
            check(event["committed_writes"] > 0, "canonical write missing")
            check(event["spectral_bound"] <= 0.999999, "guard bound")
            committed += event["committed_writes"]
            counterfactual += event["counterfactual_forwards"]
            accepted += bool(event["accepted"])
    guard = guard_exposure(plan, training_prompts)
    check(guard["clean"], "exposure guard")

    def counts(stage, arm):
        out, flags = {}, {}
        for form in SCORED_FORMS:
            rows = [e for e in events
                    if e["stage"] == stage and e["arm"] == arm and e["form"] == form]
            check(rows, f"missing scoring rows {stage} {arm} {form}")
            for row in rows:
                check(row["reply_sha256"] == digest(row["reply"].encode()),
                      "verbatim reply hash")
                check(row["counterfactual_committed_writes"] == 0,
                      "scoring counterfactual write")
            taught = [r for r in rows if r["taught"]]
            control = [r for r in rows if not r["taught"]]
            check(len(taught) == len(control), "paired scoring rows")
            out[form] = (sum(r["match"] for r in taught), len(taught))
            by_pair = {}
            for row in rows:
                by_pair.setdefault(row["pair"], {})[row["taught"]] = row["match"]
            flags[form] = [(by_pair[i][True], by_pair[i][False])
                           for i in sorted(by_pair)]
        return out, flags

    immediate, flags = counts("immediate", "adaptive")
    delayed, _ = counts("delayed", "adaptive_replay")
    noreplay, _ = counts("delayed", "adaptive_noreplay")
    check({f: list(v) for f, v in immediate.items()} == summary["immediate"],
          "immediate counts recompute")
    check({f: list(v) for f, v in delayed.items()} == summary["delayed_replay"],
          "delayed replay counts recompute")
    check({f: list(v) for f, v in noreplay.items()} == summary["delayed_noreplay"],
          "delayed no-replay counts recompute")
    margins = {}
    for form in SCORED_FORMS:
        rows = [e for e in events
                if e["stage"] == "immediate_teacher_forced"
                and e["arm"] == "adaptive" and e["form"] == form]
        check(len(rows) == 1, "teacher-forced margin rows")
        margins[form] = rows[0]["margins"]
    verdict = evaluate_generalization(immediate, delayed, margins, flags)
    check(verdict["targets_met"] == summary["verdict"]["targets_met"],
          "verdict recompute")
    check(verdict["growth_blocker"] is False, "targets are measurements")

    cond62 = summary["cond62"]
    check(cond62["real_absent"]["label"] == "ABSENT", "real cond62 label")
    for name in ("synthetic_correct", "synthetic_shuffled", "synthetic_zero"):
        check(cond62[name]["label"] == "SIMULATED", "synthetic cond62 label")
    matched = summary["compute_matched"]
    check(abs(matched["fixed2_mean_passes"] - 2.0) < 1e-9, "fixed2 passes")
    if matched["adaptive_better"]:
        check(matched["compute_matched"], "adaptive claim needs matched compute")
        check(matched["adaptive_nll"] < matched["fixed2_nll"], "adaptive NLL")

    report = dict(
        schema="zeref-loop46-generalize-audit/v1", pin=PIN,
        head=summary["head"], rows=journal.count, train_rows=train_rows,
        accepted=accepted, committed_writes=committed,
        counterfactual_forwards=counterfactual,
        counterfactual_committed_writes=0, disjoint_audit=disjoint,
        exposure_guard=guard,
        immediate={f: list(v) for f, v in immediate.items()},
        delayed_replay={f: list(v) for f, v in delayed.items()},
        delayed_noreplay={f: list(v) for f, v in noreplay.items()},
        all_targets_met=verdict["all_targets_met"], dropped=0)
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory")
    audit(ap.parse_args().directory)
