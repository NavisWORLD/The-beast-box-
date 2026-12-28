"""Post hoc teacher-forced score on the original lesson form. Never used to select a model."""

import argparse
import json
from collections import defaultdict

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import Loop46, Route
from scripts.zeref_loop46 import engine, load_sidecar
from scripts.zeref_recall46 import design


@torch.inference_mode()
def score(e, loop, mode, seed):
    groups = defaultdict(list)
    for pair in design(seed):
        for i, item in enumerate(pair["members"]):
            prefix = e.tokenizer.encode(
                "user: Return the dock number for " + item["name"] + ".\nassistant:",
                add_bos=True,
            )
            own = e.tokenizer.encode(" " + item["code"], add_eos=True)
            swapped = e.tokenizer.encode(
                " " + pair["members"][1 - i]["code"], add_eos=True
            )
            for kind, ans in [("own", own), ("swap", swapped)]:
                groups[len(prefix) + len(ans)].append(
                    (i == pair["taught"], kind, prefix, ans)
                )
    scores = defaultdict(list)
    for group in groups.values():
        for j in range(0, len(group), 16):
            batch = group[j : j + 16]
            c = torch.zeros(len(batch), 62)
            route = Route(e.model, loop, c, c.bool(), mode)
            ids = torch.tensor([prefix + ans for _, _, prefix, ans in batch])
            logits = route(ids[:, :-1])["logits"]
            for row, (taught, kind, prefix, ans) in enumerate(batch):
                pred = logits[row, len(prefix) - 1 :]
                loss = float(F.cross_entropy(pred, torch.tensor(ans), reduction="sum"))
                exact = pred.argmax(-1).tolist() == ans
                scores[("taught" if taught else "control") + "_" + kind].append(
                    (loss, exact)
                )
    return {
        k: {
            "mean_code_nll_with_eos": sum(v[0] for v in rows) / len(rows),
            "all_tokens_argmax": sum(v[1] for v in rows),
            "count": len(rows),
        }
        for k, rows in scores.items()
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("immediate")
    ap.add_argument("immediate_sha")
    ap.add_argument("delayed")
    ap.add_argument("delayed_sha")
    ap.add_argument("--seed", type=int, required=True)
    args = ap.parse_args()
    e = engine(args.checkpoint)
    result = {"base": score(e, Loop46(), "off", args.seed)}
    for name in ("immediate", "delayed"):
        loop = load_sidecar(getattr(args, name), getattr(args, name + "_sha"))
        result[name] = score(e, loop, "live", args.seed)
    print(json.dumps(result, indent=2))
