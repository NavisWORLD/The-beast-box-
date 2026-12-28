"""Measure whether failure is association margin, first-token competition, or EOS.
Native full forward at frozen weights; no constrained decoding or corrected reply.
"""

import argparse
import json
from pathlib import Path

import torch

from beastbox.zeref_loop46 import Route, check
from scripts.zeref_acquire46 import encode
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar


@torch.no_grad()
def run(e, primary, replay125, replay25, output):
    primary = Path(primary)
    out = Path(output)
    out.mkdir(exist_ok=False)
    log = Chain(out / "events.jsonl")
    plan = json.loads((primary / "plan.json").read_bytes())
    tau = next(
        json.loads(l)["event"]["tau"]
        for l in (primary / "events.jsonl").open()
        if json.loads(l)["event"]["stage"] == "tau_frozen"
    )
    paths = {
        "immediate": primary / "immediate.pt",
        "zero1280": primary / "replay_0p0.pt",
        "replay125_1280": Path(replay125) / "delayed.pt",
        "replay25_1280": Path(replay25) / "delayed.pt",
    }
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            plan_sha=digest(canonical(plan)),
            tau=tau,
            weights={a: digest(p.read_bytes()) for a, p in paths.items()},
            no_training=True,
        )
    )
    result = {}
    z = torch.zeros(1, 62)
    token = e.tokenizer.eos_id
    for stage, path in paths.items():
        loop = load_sidecar(path, digest(path.read_bytes()))
        rows = []
        for q in plan["test"]:
            for r in q["members"]:
                for form, prompt in [("direct", r["query"][0]), ("paraphrase", r["query"][1])] + (
                    [("original", r["support"][0])] if r["taught"] else []
                ):
                    ids, y = encode(e, prompt, r["answer"])
                    route = Route(e.model, loop, z, z.bool(), "fit_hard", tau=tau, commit_hebbian=False)
                    x = route(ids, targets=y)["logits"]
                    mask = y[0] != -100
                    logits = x[0, mask].float()
                    target = y[0, mask]
                    lp = torch.log_softmax(logits, -1)
                    first = lp[0]
                    correct = int(target[0])
                    rank = int((first > first[correct]).sum()) + 1
                    top = int(first.argmax())
                    eos_rank = int((first > first[token]).sum()) + 1
                    row = dict(
                        stage="decode",
                        candidate=stage,
                        identity=r["identity"],
                        taught=r["taught"],
                        form=form,
                        first_correct_token=correct,
                        first_top_token=top,
                        first_top_text=e.tokenizer.decode([top]),
                        first_correct_rank=rank,
                        first_correct_probability=float(first[correct].exp()),
                        eos_rank=eos_rank,
                        eos_probability=float(first[token].exp()),
                        first_eos=top == token,
                        sequence_nll=float(-lp.gather(1, target[:, None]).sum()),
                        answer_tokens=len(target),
                        all_teacher_forced_correct=bool((logits.argmax(-1) == target).all()),
                        durable_writes=route.committed_writes,
                    )
                    check(route.committed_writes == 0, "counterfactual write")
                    log.append(row)
                    rows.append(row)
        result[stage] = {}
        for form in ("original", "direct", "paraphrase"):
            rr = [x for x in rows if x["taught"] and x["form"] == form]
            result[stage][form] = dict(
                n=len(rr),
                first_eos=sum(x["first_eos"] for x in rr),
                first_correct=sum(x["first_correct_rank"] == 1 for x in rr),
                mean_target_probability=sum(x["first_correct_probability"] for x in rr) / len(rr),
                mean_eos_probability=sum(x["eos_probability"] for x in rr) / len(rr),
                mean_sequence_nll=sum(x["sequence_nll"] for x in rr) / len(rr),
            )
        print(stage, result[stage], flush=True)
    s = dict(pin=PIN, results=result, production_changed=False)
    log.append(dict(stage="decision", **s))
    s.update(head=log.head, rows=log.count)
    (out / "summary.json").write_bytes(canonical(s))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("primary")
    p.add_argument("replay125")
    p.add_argument("replay25")
    p.add_argument("output")
    a = p.parse_args()
    run(engine(a.checkpoint), a.primary, a.replay125, a.replay25, a.output)
