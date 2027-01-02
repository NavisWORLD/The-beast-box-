"""Read-only C139 ledger-to-release audit and isolated lesson gradient probe.

Pass a local checkout of the talk ledger and the original observed training
report ZIP. Never emit teacher memory, owner text or the historical ledger.
The isolated gradient is not an attribution of historical optimizer moments.
"""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import torch
import zeref_c139_fact_retention_guard as core
from zeref_chat_corpus import extra_slice, held
from zeref_served_shape import encode_chat_row
from zeref_lesson_dose import link
from zeref_talk_teacher import canonical, validate_talk_lesson_row

SOURCE = "evidence/zeref-talk-lessons/dialogue.jsonl"
LESSON = "997637e8f49a02521b972ca9d5f3c71505c9dd9a4bc321dc283a4dfeb6787122"


def sha(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def audit(ledger, report):
    previous = "genesis"
    matches = []
    for line in ledger.read_text().splitlines():
        row = json.loads(line)
        assert row["prev"] == previous
        h = sha({k:v for k,v in row.items() if k not in ("hash", "id")})
        assert row["hash"] == h and row["id"] == h[:16]
        previous = h
        if row["lesson_hash"] == LESSON:
            matches.append(row)
    entry, = matches
    assert entry["status"] == "admitted" and entry["gate_verdict"] == "PASS"
    lesson, = [r for r in map(json.loads, Path(SOURCE).read_text().splitlines())
               if r["provenance"].get("lesson_hash") == LESSON]
    assert validate_talk_lesson_row(lesson)
    assert lesson["origin"] == "talk-turn:" + entry["turn_id"]
    assert lesson["assistant"] and entry["question"] == lesson["user"]
    assert sha(dict(topic=lesson["topic"],question=lesson["user"],lesson=lesson["assistant"])) == LESSON
    with ZipFile(report) as z:
        log = json.loads(z.read("report.json"))
        manifest = json.loads(z.read("chat-mix.manifest.json"))
    assert log["candidate_checkpoint_sha256"] == core.PIN and log["candidate_training_steps"] == 62704
    cid = log["selected_candidate"]
    chosen, = [r for r in log["candidates"] if r["index"] == cid]
    receipt = log["study_training"]["lesson_exposure"]
    assert receipt["kept_through_attempt"] == chosen["kept_step"]
    rows = receipt["rows"]
    key = sha(lesson)
    assert rows[key]["origin"] == lesson["origin"]
    exposure = {}
    for src in ("zeref-talk-teacher", "zeref-self-study-taught", "zeref-live-dialogue"):
        records = [r for r in rows.values() if r["source"] == src]
        exposure[src] = dict(encoded=len(records), applied=sum(r["applied_draws"] for r in records),
                             kept=sum(r["kept_draws"] for r in records),
                             unique_kept=sum(r["kept_draws"] > 0 for r in records))
    return key, dict(lesson_hash=LESSON, ledger=entry["hash"], step=entry["pin_step"],
        hebbian_delta=entry["hebbian_delta_norm"], received_once=True, admission_sha256=key,
        draws=rows[key]["applied_draws"], kept=rows[key]["kept_draws"],
        exposure=exposure, public_candidates=manifest["public_training"]["committed_candidates"],
        checkpoint=core.PIN, candidate=cid, applied=chosen["applied_optimizer_steps"],
        selected=chosen["best_in_cycle"], workflow=53301721340)


def probe(ckpt, key):
    # Replay only an existing already-reviewed public lesson.
    example, = [r for r in extra_slice(SOURCE, .08, 1, 2788, held)
                if r.get("admission_sha256") == key]
    engine = core.Engine(ckpt, expected_sha256=core.PIN, max_new_tokens=48, threads=1)
    encoded = encode_chat_row(engine.tokenizer.encode, example)
    link(example, encoded)
    assert encoded["lesson_id"] == key
    m = engine.model.eval().requires_grad_(False)
    block = m.blocks[-1].requires_grad_(True)
    params = list(block.parameters())
    initial = core.linear(params)
    prompt = core.frame("Which object shields a flame so that it can light the area? Explain a lantern.")
    generated = engine.complete(prompt, max_tokens=48, temperature=0, seed=67, timeout=180)
    assert not engine.last_metrics["condition54_applied"]
    opt = torch.optim.AdamW(params, lr=.00005, weight_decay=0)
    x, y = (torch.tensor([encoded[k]]) for k in ("input","target"))
    loss = m(x,targets=y)["loss"]
    loss.backward()
    grad = torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True)
    opt.step()
    delta = float((core.linear(params)-initial).norm())
    moment = {k:float(torch.cat([v[k].flatten() for v in opt.state.values()]).norm())
              for k in ("exp_avg","exp_avg_sq")}
    assert delta > 0 and min(moment.values()) > 0
    core.restore(params, initial)
    assert core.parameter_hash(m) == engine.metadata["parameter_sha256"]
    return dict(prompt=prompt, native_verbatim=generated, exact=core.norm(generated)==core.norm(example["assistant"]),
                mode="isolated last-block replay, fresh AdamW", loss=loss.item(), gradient=float(grad),
                actual_displacement=delta, moments=moment, restored=True, production_changed=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for name in ("ledger", "report", "checkpoint"):
        ap.add_argument("--"+name, type=Path, required=True)
    args = ap.parse_args()
    key, history = audit(args.ledger, args.report)
    print(json.dumps(dict(history=history, diagnostic=probe(args.checkpoint, key)), indent=2))
