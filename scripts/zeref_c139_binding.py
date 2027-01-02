"""Source-balanced native shadow. No gate, routing, archive or production writes.

Run with a local C139 checkpoint, exact public source, and new output directory.
Weights are private temporary scratch. Counters refer to this experiment only.
"""
import argparse
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from torch.nn import functional as F

import zeref_c139_fact_retention_guard as core
import zeref_c139_public_full_trainer_assay as public
from rawrphos.training.checkpoint import load_checkpoint, save_checkpoint, rng_state
from zeref_educational_screen import verify_mix_rows
from zeref_self_study_training import validate_self_study_row

SEED = 10180139
QUERIES = ("I came across {name} in a book. What does the term signify?",
           "How should a beginner understand the word {name}?")
SECOND = {"taught": [("eraser", 12), ("cour", 21), ("goofy", 25)],
          "wash": [("call", 26), ("fly", 32), ("make", 39)],
          "control": [("several", 33), ("tabs", 14), ("earth", 38)]}


def panels(source):
    first = public.plan(source)["plan"]  # checks exact bytes
    lines = source.read_bytes().splitlines()
    by_hash = {public.digest(l): json.loads(l) for l in lines if l.strip()}
    second = {}
    for role, items in SECOND.items():
        second[role] = []
        for term, i in items:
            h = public.digest(lines[i])
            original = by_hash[h]
            assert term in original["user"].lower()
            second[role].append(dict(name=term, role=role, source_row_sha256=h,
                answer=" " + original["assistant"].strip(), keywords=[term],
                license=original["license"], origin=original["origin"]))
    train, probes = [], set()
    for panel in (first, second):
        for role, rows in panel.items():
            for row in rows:
                original = by_hash[row["source_row_sha256"]]
                assert validate_self_study_row(original)
                assert row["answer"].strip() == original["assistant"].strip()
                row["queries"] = [public.frame(q.format(**row)) for q in QUERIES]
                probes.update(map(public.norm, row["queries"]))
                row["support"] = []
                if role == "control":
                    continue
                for form in public.SUPPORT:
                    q = form.format(**row)
                    row["support"].append(public.frame(q))
                    train.append(dict(original, user=q))
    assert not probes.intersection(public.norm(public.frame(r["user"])) for r in train)
    verify_mix_rows(train)
    return first, second


def binding_loss(model, batch):
    """Emphasize ambiguous branch points without exposing other answers as inputs."""
    h, s, mask, pos, y = batch
    logits = core.logits(model, batch)
    ce = F.cross_entropy(logits.transpose(1, 2), y, reduction="none")
    # Penalize a different source's continuation only where the answer
    # prefix is identical. No held-out negatives or added vocabulary.
    alt = y.roll(1, 0)
    first = (alt != y) & ((alt != y).cumsum(1) == 1) & (y >= 0) & (alt >= 0)
    i, j = first.nonzero(as_tuple=True)
    own = logits[i, j, y[i, j]]
    wrong = logits[i, j, alt[i, j]]
    margin = F.softplus(1.0 + wrong - own).sum() / max(1, len(i))
    return (ce.sum(1) / (y >= 0).sum(1)).mean() + .15 * margin


def run(a):
    torch.manual_seed(SEED)
    random.seed(SEED)
    data = panels(a.source)
    a.out.mkdir(exist_ok=False, parents=True)
    core.save(a.out / "plan.json", dict(seed=SEED, panels=data, pin=core.PIN,
              attempts=[192, 320], residual=a.residual, diagnostic_only=True, promotion_allowed=False))
    e = core.Engine(a.checkpoint, threads=1, max_new_tokens=24, expected_sha256=core.PIN)
    m = e.model.eval().requires_grad_(False)
    assert m.parameter_count() == 49994832 and len(m.blocks) == 46
    if a.residual:
        import zeref_c139_residual as preserve
        from zeref_c139_broad_check import evaluate
        anchors = preserve.guards(e, a.source, data)
    params = list(m.blocks[-1].parameters())
    base = core.linear(params)
    for index, panel in enumerate(data):
        folder = a.out / str(index)
        folder.mkdir()
        core.restore(params, base)
        rows = sum(panel.values(), [])
        bank = {r["name"]: [core.capture(e, q, r["answer"]) for q in r["support"]] for r in rows}
        if a.residual:
            for examples in bank.values():
                for case in examples:
                    preserve.cache(m,case)
        for p in params:
            p.requires_grad_(True)
        def draw(role, n, rng):
            return [rng.choice(bank[r["name"]]) for r in rng.sample(panel[role], n)]
        def phase(label, steps, replay=False):
            # Three new + three matched old, or the same three new +
            # three additional new. Identical number of rows, attempts, seeds.
            rng = random.Random(SEED + (steps == 320))
            guard_rng = random.Random(SEED+3)
            extra = random.Random(SEED + 2)
            opt = torch.optim.AdamW(params, lr=.002, weight_decay=0)
            limit = float(base.norm()) * (.25 if steps == 192 else .5)
            log = []
            for i in range(steps):
                batch = draw("taught" if steps == 192 else "wash", 3, rng)
                if steps == 320:
                    batch += draw("taught" if replay else "wash", 3, extra)
                loss = (preserve.objective(m, batch, anchors, guard_rng) if a.residual else binding_loss(m, core.batchify(batch)))
                opt.zero_grad(set_to_none=True)
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True)
                opt.step()
                core.restore(params, core.cap(core.linear(params), base, limit))
                if (i+1) % 32 == 0:
                    st = next(iter(opt.state.values()))
                    log.append(dict(step=int(st["step"]), ce_margin=loss.item(), grad=norm.item(),
                        displacement=float((core.linear(params)-base).norm()),
                        first_moment=float(st["exp_avg"].norm()), second_moment=float(st["exp_avg_sq"].norm())))
                    print(index, label, log[-1], flush=True)
            # Check a real native save and reload before scoring. No
            # initialized parent optimizer is represented as a continued one.
            with TemporaryDirectory() as tmp:
                dest = Path(tmp) / "scratch"
                meta = save_checkpoint(dest, m, e.tokenizer,
                    dict(training_steps=e.metadata["training_steps"] + (192 if steps == 192 else 512),
                         shadow=True, parent=core.PIN, phase=label),
                    dict(optimizer=opt.state_dict(), rng=rng_state(), data_rng=rng.getstate(),
                         extra_rng=extra.getstate(), guard_rng=guard_rng.getstate()))
                ck = meta["checkpoint_sha256"]
                loaded = load_checkpoint(dest, expected_checkpoint_sha256=ck)
                state = loaded["state"]
                assert core.parameter_hash(loaded["model"]) == core.parameter_hash(m)
                assert state["data_rng"] == rng.getstate()
                assert state["extra_rng"] == extra.getstate() and state["guard_rng"] == guard_rng.getstate()
                for k, v in opt.state_dict()["state"].items():
                    assert all(torch.equal(t, state["optimizer"]["state"][k][n]) for n,t in v.items())
                del loaded, state
                core.save(folder / (label+"-commit.json"), dict(checkpoint=ck, updates=log,
                          reload_equal=True, optimizer_reset_at_phase=True, promoted=False))
                fresh = core.Engine(dest, threads=1, max_new_tokens=24, expected_sha256=ck)
                core.score(fresh, rows if steps == 320 else panel["taught"]+panel["control"], label, folder)
                if a.residual:
                    guard = preserve.measure(fresh.model, anchors)
                    core.save(folder/(label+"-anchors.json"),guard)
                    print("GUARD", guard, flush=True)
                    if replay:
                        core.save(folder/(label+"-broad.json"), evaluate(dest, ck))
        if not a.residual:
            core.score(e, rows, "baseline", folder)
        phase("acquire", 192)
        acquired = core.linear(params)
        for replay in (False, True):
            core.restore(params, acquired)
            phase("matched" if replay else "no_replay", 320, replay)
    assert core.hash_file(a.checkpoint / "model.safetensors") == core.PIN


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("checkpoint", "source", "out"):
        parser.add_argument("--"+key, required=True, type=Path)
    parser.add_argument("--residual", action="store_true")
    run(parser.parse_args())
