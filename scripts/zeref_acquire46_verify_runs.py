"""Audit auxiliary experiment journals; no inference or training, no claimed independent regeneration."""

import argparse
import json
from pathlib import Path

from beastbox.zeref_loop46 import check
from scripts.zeref_acquire46 import validate_design
from scripts.zeref_loop46 import PIN, Chain, canonical, digest


def verify(directory):
    p = Path(directory)
    plan = json.loads((p / "plan.json").read_bytes())
    validate_design(plan)
    s = json.loads((p / "summary.json").read_bytes())
    chain = Chain(p / "events.jsonl", s["head"])
    r = [json.loads(x)["event"] for x in (p / "events.jsonl").read_bytes().splitlines()]
    check(
        chain.count == s["rows"] and r[0]["stage"] == "locked" and r[-1]["stage"] == "decision",
        "journal count or endpoints",
    )
    check(r[0]["pin"] == s["pin"] == PIN and r[0]["plan_sha"] == digest(canonical(plan)), "locked plan")
    train = [x for x in r if x["stage"] in ("train", "train_arm")]
    groups = {}
    for x in train:
        name = x.get("arm", x.get("mode", "default"))
        groups.setdefault(name, []).append(x)
        check(
            0 <= x["pair"] < len(plan["train"]) and x["counterfactual_committed_writes"] == 0,
            "train provenance or commit",
        )
        check(x["committed_writes"] == x["canonical_tokens"], "write count")
        if "bound" in x:
            check(x["bound"] <= 0.999999, "guard")
        if "spectral_bound" in x:
            check(x["spectral_bound"] <= 0.999999, "guard")
    doses = r[0]["doses"]
    n = len(plan["train"])
    for name, items in groups.items():
        check(
            len(items) == doses * n
            and {(x["dose"], x["pair"]) for x in items} == {(d, i) for d in range(1, doses + 1) for i in range(n)},
            "missing training row " + name,
        )
    # The exact number of arms is fixed in the plan. Bypass must not train.
    if "arms" in r[0]:
        check(set(groups) == set(r[0]["arms"]) - {"bypass"}, "arm completeness")
    if "modes" in r[0]:
        check(set(groups) == set(r[0]["modes"]), "mode completeness")
    if any(x["stage"] in ("all_dev_frozen", "dev_frozen", "frozen") for x in r):
        frozen = next(i for i, x in enumerate(r) if x["stage"] in ("all_dev_frozen", "dev_frozen", "frozen"))
        check(not any(x["stage"] in ("train", "train_arm") for x in r[frozen + 1 :]), "training after test unlock")
    return {
        "pin": PIN,
        "rows": chain.count,
        "dropped": 0,
        "head": chain.head,
        "groups": {
            k: {
                "attempts": len(v),
                "accepted": sum(x.get("accepted", True) for x in v),
                "committed_positions": sum(x["committed_writes"] for x in v),
                "counterfactual_committed_writes": sum(x["counterfactual_committed_writes"] for x in v),
            }
            for k, v in groups.items()
        },
        "chain_and_train_accounting_verified": True,
        "independent_regeneration": False,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory")
    a = ap.parse_args()
    print(json.dumps(verify(a.directory), indent=2))
