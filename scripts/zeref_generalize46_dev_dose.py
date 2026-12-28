"""Development-only continuation after matched-dose AdamW still missed exact.
Only authorized statement support and original train split replay enter optimizer.
No test support or query scoring. Fresh optimizer state is disclosed.
"""

import json, random, sys
from pathlib import Path
import torch
from scripts.zeref_generalize46_dev_adam import Corrective
from scripts.zeref_generalize46 import FORM_ORDER, pair_rows, exposure_rows, eval_groups, score_forms, decode_budget
from beastbox.zeref_loop46_generalize import TRAIN_FORMS, SCORED_FORMS, guard_exposure
from scripts.zeref_acquire46 import tail
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, save_sidecar, load_sidecar


def run(e, source, out):
    torch.set_num_threads(2)
    source = Path(source)
    p = Path(out)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    prior = json.loads((source / "summary.json").read_bytes())
    (p / "plan.json").write_bytes(canonical(plan))
    loop = load_sidecar(source / "dev.pt", prior["weights_sha"])
    trainer = Corrective(e, 4617, None, log, "dev_adam_dose")
    trainer.loop = loop
    trainer.opt = torch.optim.AdamW(
        [
            {
                "params": [p for n, p in trainer.loop.named_parameters() if n in ("w_out", "halt_w", "halt_b")],
                "lr": 0.002,
            },
            {
                "params": [p for n, p in trainer.loop.named_parameters() if n not in ("w_out", "halt_w", "halt_b")],
                "lr": 0.0001,
            },
        ],
        weight_decay=0,
    )
    trainer.step = prior["steps"]
    trainer.opened = 0
    trainer.tau = prior["tau"]
    rng = random.Random(4677)
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            source_sha=prior["weights_sha"],
            plan_sha=digest(canonical(plan)),
            fresh_optimizer_state=True,
            additional_statement_doses=40,
            train_replay_per_support=0.25,
            test_unopened=True,
            reason="matched-dose AdamW margin improved but exact was still zero; increase authorized support dose on dev only",
        )
    )
    train = [{f: pair_rows(e, q, f) for f in TRAIN_FORMS} for q in plan["train"]]
    dev = {(id(q), f): pair_rows(e, q, f) for q in plan["dev"] for f in SCORED_FORMS}
    answers = [m["answer"] for q in plan["train"] for m in q["members"]]
    exposure = [
        (exposure_rows(e, q, answers[(i * 7 + 3) % len(answers)]), answers[(i * 7 + 3) % len(answers)])
        for i, q in enumerate(plan["dev"])
    ]
    n = 0
    for d in range(40):
        order = list(range(8))
        rng.shuffle(order)
        for i in order:
            rows, swap = exposure[i]
            trainer.exposure_step(plan["dev"][i], rows, swap)
            n += 1
            if n % 4 == 0:
                k = rng.randrange(16)
                f, g = rng.sample(FORM_ORDER, 2)
                trainer.multi_form_step(plan["train"][k], [f, g], train[k], "rehearsal", kind="replay")
        if d + 1 in (4, 16, 40):
            print("additional dev dose", d + 1, flush=True)
    log.append(dict(stage="exposure_guard", **guard_exposure(plan, trainer.training_prompts)))
    groups = [dev[(id(q), "original")] for q in plan["dev"]]
    with torch.no_grad():
        cdf = torch.cat(
            [
                tail(e, trainer.loop, r, soft=True)[2].p.cumsum(-1).reshape(-1, 4)[:, :3]
                for group in groups
                for r in group[:2]
            ]
        )
        tau, pred = choose_tau(cdf)
    sc = eval_groups(e, trainer.loop, groups, tau, None)
    cap, lengths = decode_budget(e, {"test": plan["dev"]})
    exact, margins, flags = score_forms(
        e, trainer.loop, plan["dev"], dev, tau, None, log, "dev_adam_dose", "dev_only", cap, lengths
    )
    sha = save_sidecar(trainer.loop, p / "dev.pt", log.head, trainer.step)
    s = dict(
        pin=PIN,
        test_unopened=True,
        tau=tau,
        dev_predicted_mean=pred,
        dev_score=sc,
        dev_exact=exact,
        dev_margins=margins,
        dev_flags=flags,
        weights_sha=sha,
        steps=trainer.step,
    )
    log.append(dict(stage="decision", **s))
    s.update(head=log.head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(s))
    print(json.dumps(s), flush=True)


if __name__ == "__main__":
    run(engine(sys.argv[1]), sys.argv[2], sys.argv[3])
