"""Development-only exact hard-depth calibration; test once on an untouched split."""

import argparse
import itertools
import json
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check
from scripts.zeref_acquire46 import evaluate, tail
from scripts.zeref_acquire46_arms import condition_pair, design_v2
from scripts.zeref_acquire46_budget import variants
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar


def choose_tau(cdf, target=2.0):
    """Choose a threshold in an open interval between observed dev CDF boundaries.

    For tau in (0,1], J=1+sum_{k<4} [F_k<tau]. Sorting all boundaries
    gives every achievable count; ties move together. Choose nearest dev budget.
    """
    check(cdf.ndim == 2 and cdf.shape[1] == 3 and len(cdf) > 0 and 1 <= target <= 4, "calibration shape/budget")
    check(
        torch.isfinite(cdf).all() and (cdf >= 0).all() and (cdf <= 1).all() and (cdf[:, 1:] >= cdf[:, :-1]).all(),
        "valid cdf",
    )
    values = torch.sort(cdf.detach().double().flatten())[0]
    boundaries = torch.unique(values).tolist()
    candidates = [0.000001, 1.0]
    edges = [0.0] + boundaries + [1.0]
    candidates += [(a + b) / 2 for a, b in itertools.pairwise(edges) if b > a and 0 < (a + b) / 2 <= 1]
    probes = torch.tensor(candidates, dtype=torch.double)
    mean = 1 + torch.searchsorted(values, probes, right=False).double() / len(cdf)
    idx = min(range(len(candidates)), key=lambda i: (abs(float(mean[i]) - target), candidates[i]))
    return float(candidates[idx]), float(mean[idx])


@torch.no_grad()
def calibration(e, loop, rows):
    cdfs = []
    for group in rows:
        for r in group[:2]:
            tape = tail(e, loop, r, soft=True)[2]
            cdfs.append(tape.p.cumsum(-1).reshape(-1, 4)[:, :3])
    return torch.cat(cdfs)


def run(e, source, directory, seed, count):
    source = Path(source)
    p = Path(directory)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    previous = json.loads((source / "summary.json").read_bytes())
    loop = load_sidecar(source / "weights.pt", previous["weights_sha"])
    plan = design_v2(seed, count)
    (p / "plan.json").write_bytes(canonical(plan))
    log.append(
        {
            "stage": "locked",
            "pin": PIN,
            "seed": seed,
            "count": count,
            "doses": 0,
            "plan_sha": digest(canonical(plan)),
            "source_head": previous["head"],
            "weight_sha": previous["weights_sha"],
            "target": 2.0,
            "no_training": True,
            "no_test_selection": True,
            "cond_label": "SIMULATED",
        }
    )

    def data(split):
        return [condition_pair(e, x, 1.0 if i % 2 == 0 else -1.0, "direct") for i, x in enumerate(plan[split])]

    dev = data("dev")
    frozen = {}
    for name, rr in variants(dev).items():
        tau, pred = choose_tau(calibration(e, loop, rr))
        real = evaluate(e, loop, plan["dev"], rr, tau=tau)
        frozen[name] = {
            "tau": tau,
            "predicted_mean": pred,
            "actual_dev_mean": real["mean_passes"],
            "dev_nll": real["nll"],
        }
    log.append({"stage": "dev_frozen", "frozen": frozen})
    test = data("test")
    result = {name: evaluate(e, loop, plan["test"], rr, tau=frozen[name]["tau"]) for name, rr in variants(test).items()}
    same = {
        name: evaluate(e, loop, plan["test"], rr, tau=frozen["correct"]["tau"]) for name, rr in variants(test).items()
    }
    fixed = evaluate(e, loop, plan["test"], test, tau=frozen["correct"]["tau"], fixed=2)
    summary = {
        "pin": PIN,
        "frozen": frozen,
        "test": result,
        "same_tau": same,
        "fixed2_same_weights": fixed,
        "production_changed": False,
        "no_training": True,
    }
    head = log.append(dict(stage="decision", **summary))
    summary.update(head=head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(summary))
    print("complete", head, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("weights_source")
    ap.add_argument("output")
    ap.add_argument("--seed", required=True, type=int)
    ap.add_argument("--pairs", default=8, type=int)
    a = ap.parse_args()
    run(engine(a.checkpoint), a.weights_source, a.output, a.seed, a.pairs)
