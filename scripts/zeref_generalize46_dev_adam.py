"""Measured response to corrected #1578 local immediate 0/16: development-only AdamW/dose pilot.
Frozen test split never scored or trained. No competing PR or production change.
"""

import json, random, sys
from pathlib import Path
import torch
from scripts.zeref_generalize46 import (
    Trainer,
    FORM_ORDER,
    design,
    pair_rows,
    exposure_rows,
    eval_groups,
    score_forms,
    decode_budget,
)
from beastbox.zeref_loop46_generalize import TRAIN_FORMS, SCORED_FORMS, curriculum_schedule, guard_exposure
from scripts.zeref_acquire46 import cache_example, tail
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, save_sidecar


class Corrective(Trainer):
    def __init__(self, e, seed, fixed, journal, arm):
        super().__init__(e, seed, fixed, journal, arm)
        self.opt = torch.optim.AdamW(
            [
                {
                    "params": [p for n, p in self.loop.named_parameters() if n in ("w_out", "halt_w", "halt_b")],
                    "lr": 0.002,
                },
                {
                    "params": [p for n, p in self.loop.named_parameters() if n not in ("w_out", "halt_w", "halt_b")],
                    "lr": 0.0001,
                },
            ],
            weight_decay=0,
        )

    def _alpha(self):
        return 0.0 if self.opened is None else 4 * min(1.0, (self.step - self.opened) / 16)


def run(e, p):
    torch.set_num_threads(2)
    p = Path(p)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    seed = 4617
    plan = design(seed, 16, 8, 16)
    (p / "plan.json").write_bytes(canonical(plan))
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            plan_sha=digest(canonical(plan)),
            seed=seed,
            optimizer="projected AdamW",
            alpha_max=4,
            train_pairs=16,
            dev_pairs=8,
            acquire_epochs=24,
            consolidate=256,
            exposure_doses=24,
            test_unopened=True,
            reason="corrected #1578 actual local adaptive initial margin near zero; independent projected AdamW earlier support transfer",
        )
    )
    train = [{form: pair_rows(e, q, form) for form in TRAIN_FORMS} for q in plan["train"]]
    dev = {(id(q), f): pair_rows(e, q, f) for q in plan["dev"] for f in SCORED_FORMS}
    answers = [m["answer"] for q in plan["train"] for m in q["members"]]
    exposure = [
        (exposure_rows(e, q, answers[(i * 7 + 3) % len(answers)]), answers[(i * 7 + 3) % len(answers)])
        for i, q in enumerate(plan["dev"])
    ]
    interference = [
        (cache_example(e, f"What is {i} plus 19?", str(i + 19)), f"What is {i} plus 19?") for i in range(20)
    ]
    trainer = Corrective(e, seed, None, log, "dev_adam")
    rng = random.Random("generalize46-arm:" + str(seed))
    schedule = curriculum_schedule(seed, 384, 256, 640)
    for epoch in range(24):
        order = list(range(16))
        rng.shuffle(order)
        for i in order:
            trainer.multi_form_step(
                plan["train"][i], [FORM_ORDER[(epoch + i) % 5], FORM_ORDER[(epoch + i + 2) % 5]], train[i], "acquire"
            )
        if epoch + 1 in (4, 16, 24):
            print("acquire", epoch + 1, flush=True)
    for j, entry in enumerate(s for s in schedule if s["phase"] == "consolidate"):
        if entry["kind"] == "replay":
            i = rng.randrange(16)
            trainer.multi_form_step(
                plan["train"][i],
                [FORM_ORDER[(j + i) % 5], FORM_ORDER[(j + i + 3) % 5]],
                train[i],
                "consolidate",
                kind="replay",
            )
        else:
            row, prompt = interference[j % 20]
            trainer.interference_step(row, prompt, "consolidate")
    for d in range(24):
        order = list(range(8))
        rng.shuffle(order)
        for i in order:
            rows, swap = exposure[i]
            trainer.exposure_step(plan["dev"][i], rows, swap)
        if d + 1 in (4, 16, 24):
            print("dev exposure", d + 1, flush=True)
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
    score = eval_groups(e, trainer.loop, groups, tau, None)
    cap, lengths = decode_budget(e, {"test": plan["dev"]})
    exact, margins, flags = score_forms(
        e, trainer.loop, plan["dev"], dev, tau, None, log, "dev_adam", "dev_only", cap, lengths
    )
    sha = save_sidecar(trainer.loop, p / "dev.pt", log.head, trainer.step)
    s = dict(
        pin=PIN,
        test_unopened=True,
        tau=tau,
        dev_predicted_mean=pred,
        dev_score=score,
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
    run(engine(sys.argv[1]), sys.argv[2])
