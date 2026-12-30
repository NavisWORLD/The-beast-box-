"""C129 bounded isolated support exposure, no query-time support or retrieval.

Only the existing native Hebbian output projection receives optimizer updates.
Never serve or save the adapted model. Record all raw generations and errors.
"""
import argparse
import hashlib
import json
import math
import random
import re
import time
from pathlib import Path

import torch
from rawrphos.inference.engine import Engine

PIN = "3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37"
SEED = 60031
PAIRS = 8
ACQUISITION = 128
DELAY = (0, 64, 320, 640, 1280)
SUPPORT = "In the isolated training register, the code assigned to {name} is:"
QUERIES = ("Which code belongs to {name}?", "Retrieve the assigned label for record {name}.")
WASH = "For unrelated practice, the tag of {name} is:"
MAX_TOKENS = 8
LEARNING_RATE = .015
DELTA_CAP = 40.0


def canonical(doc):
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def framed(text):
    return "user: " + text + "\nassistant:"


def write(path, doc):
    with path.open("xb") as f:
        f.write(canonical(doc) + b"\n")


def plan_for(tok):
    rng = random.Random(SEED)
    candidates = []
    for token in range(4, tok.vocab_size):
        text = tok.decode([token])
        if re.fullmatch(r" [a-z]{3,10}", text) and tok.encode(text) == [token]:
            candidates.append((text, token))
    rng.shuffle(candidates)
    assert len(candidates) >= 32
    names = set()

    def member(i, kind):
        while True:
            name = "Zor" + "".join(rng.choices("bcdfghjklmnpqrstvwxyz", k=8))
            if name not in names:
                names.add(name)
                break
        answer, token = candidates[i]
        return dict(name=name, answer=answer, token=token, role=kind)

    pairs = []
    for i in range(PAIRS):
        pair = [member(2 * i + j, "test") for j in range(2)]
        taught = rng.randrange(2)
        for j, item in enumerate(pair):
            item["role"] = "taught" if j == taught else "control"
            item["pair"] = i
            item["queries"] = [framed(q.format(name=item["name"])) for q in QUERIES]
            if j == taught:
                item["support"] = framed(SUPPORT.format(name=item["name"]))
        pairs.extend(pair)
    wash = [member(2 * PAIRS + j, "wash") for j in range(16)]
    for item in wash:
        item["support"] = framed(WASH.format(name=item["name"]))
    taught = [item for item in pairs if item["role"] == "taught"]
    control = [item for item in pairs if item["role"] == "control"]
    assert len(taught) == len(control) == PAIRS
    assert len({item["token"] for item in pairs + wash}) == 2 * PAIRS + 16
    assert not any(c["name"] in item["support"] for item in taught + wash for c in control)
    assert not any(q == item["support"] for member in pairs for q in member["queries"] for item in taught + wash)
    # All updates selected and locked before any model output is read.
    batches = [[rng.randrange(PAIRS) for _ in range(4)] for _ in range(ACQUISITION)]
    wash_batches = [[rng.randrange(len(wash)) for _ in range(4)] for _ in range(DELAY[-1])]
    return dict(seed=SEED, pairs=pairs, wash=wash, acquisition_batches=batches,
                interference_batches=wash_batches, policy=dict(lr=LEARNING_RATE,delta_cap=DELTA_CAP,
                acquisition=ACQUISITION,delay=list(DELAY),max_tokens=MAX_TOKENS,
                temperature=0,query_teacher=False,query_retrieval=False,
                query_senses=False,query_history=False,query_context_memory=False,
                train_scope="native Hebbian output projection only, all other weights frozen"))


@torch.no_grad()
def capture(e, item):
    m, tok = e.model, e.tokenizer
    prefix = tok.encode(item["support"], add_bos=True)
    ids = torch.tensor([prefix + [item["token"]]])
    h, r = [], []
    th = m.hebbian.register_forward_pre_hook(lambda mod, args: h.append(args[0].detach().clone()))
    tr = m.hebbian.out.register_forward_pre_hook(lambda mod, args: r.append(args[0].detach().clone()))
    try:
        actual = m(ids)["logits"][0, -2:]
    finally:
        th.remove()
        tr.remove()
    assert len(h) == len(r) == 1
    hidden, read = h[0][0,-2:], r[0][0,-2:]
    rebuilt = m.norm(hidden + torch.sigmoid(m.hebbian.gate_logit)*m.hebbian.out(read)) @ m.token.weight.T
    assert torch.allclose(actual, rebuilt, atol=5e-5, rtol=1e-5)
    return hidden, read, torch.tensor([item["token"],tok.eos_id]), float((actual-rebuilt).abs().max())


def weights_hash(m, except_name=None):
    acc=hashlib.sha256()
    for name, value in m.named_parameters():
        if name != except_name:
            acc.update(name.encode()+b"\0")
            acc.update(value.detach().cpu().contiguous().numpy().tobytes())
    return acc.hexdigest()


def measure(e, plan, stage, out):
    start = time.perf_counter()
    rows = []
    for item in plan["pairs"]:
        for form, prompt in enumerate(item["queries"]):
            rec = dict(stage=stage,role=item["role"],pair=item["pair"],name=item["name"],
                       form=form,prompt=prompt,target=item["answer"],seed=SEED+2*item["pair"]+form)
            try:
                reply = e.complete(prompt,max_tokens=MAX_TOKENS,temperature=0,seed=rec["seed"],timeout=60,
                                   repetition_penalty=1.,no_repeat_ngram=0,
                                   condition54=None,control_vector=None,context_memory=None)
                rec.update(reply_verbatim=reply,hit=reply.strip()==item["answer"].strip(),
                           tokens=e.last_metrics["generated_tokens"],error=None)
                assert e.last_metrics["condition54_applied"] is False
            except Exception as exc:
                rec.update(reply_verbatim=None,hit=None,error=type(exc).__name__)
            rows.append(rec)
    write(out / f"query-{stage}.json",rows)
    result={}
    for group in ("taught","control"):
        subset=[r for r in rows if r["role"]==group]
        result[group]={"planned":len(subset),"scored":sum(r["hit"] is not None for r in subset),
                       "hits":sum(r["hit"] is True for r in subset),
                       "by_form":[sum(r["hit"] is True for r in subset if r["form"]==i) for i in range(len(QUERIES))]}
    # Pair at identity level: both held-out forms exact, not treating correlated prompts as independent.
    if all(result[g]["planned"]==result[g]["scored"] for g in result):
        outcomes={}
        for i in range(PAIRS):
            outcomes[i]=[all(r["hit"] for r in rows if r["pair"]==i and r["role"]==g)
                         for g in ("taught","control")]
        wins=sum(a and not b for a,b in outcomes.values())
        losses=sum(b and not a for a,b in outcomes.values())
        n=wins+losses
        p=1. if not n else min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n)
        result["paired_both_form_exact"]={"wins":wins,"losses":losses,"p":p}
    else:
        result["paired_both_form_exact"]=None
    result["seconds"]=time.perf_counter()-start
    print(stage,result,flush=True)
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("out",type=Path)
    a=p.parse_args()
    out=a.out
    out.mkdir(parents=True,exist_ok=False)
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    e=Engine(a.checkpoint,max_new_tokens=MAX_TOKENS,threads=2,expected_sha256=PIN)
    assert e.metadata["checkpoint_sha256"]==PIN and e.metadata["training_steps"]==59504
    m=e.model
    assert (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    m.requires_grad_(False)
    target=m.hebbian.out.weight
    name=next(n for n,v in m.named_parameters() if v is target)
    initial=target.detach().clone()
    unchanged_before=weights_hash(m,except_name=name)
    plan=plan_for(e.tokenizer)
    write(out/"locked-plan.json",plan)
    summary=dict(schema="zeref-bounded-independent-support-exposure/v1",checkpoint_sha256=PIN,
                 pin_step=59504,plan_sha256=sha((out/"locked-plan.json").read_bytes()),
                 scope="isolated output projection diagnostic, not production or full-model training",
                 model_parameter=name,actual_optimizer_steps=0,production_changed=False,
                 query_teacher="off",query_retrieval="off",query_senses="off",query_history="off",
                 query_context_memory="off",measurements={},training_segments={})
    summary["measurements"]["baseline"]=measure(e,plan,"baseline",out)
    taught = [r for r in plan["pairs"] if r["role"]=="taught"]
    captures=[capture(e,x) for x in taught+plan["wash"]]
    h,r,y=[torch.stack([x[i] for x in captures]) for i in range(3)]
    summary["max_native_head_capture_error"]=max(x[3] for x in captures)
    assert unchanged_before==weights_hash(m,except_name=name)
    target.requires_grad_(True)
    opt=torch.optim.AdamW([target],lr=LEARNING_RATE,weight_decay=0)
    def fit(order, offset):
        losses=[]
        for batch in order:
            idx=torch.tensor(batch)+offset
            opt.zero_grad(set_to_none=True)
            z=m.norm(h[idx]+torch.sigmoid(m.hebbian.gate_logit)*m.hebbian.out(r[idx])) @ m.token.weight.T
            loss=torch.nn.functional.cross_entropy(z.flatten(0,1),y[idx].flatten())
            loss.backward()
            torch.nn.utils.clip_grad_norm_([target],1.,error_if_nonfinite=True)
            opt.step()
            with torch.no_grad():
                delta=target-initial
                target.copy_(initial+delta*min(1.,DELTA_CAP/max(1e-9,delta.norm().item())))
            losses.append(float(loss.detach()))
            summary["actual_optimizer_steps"]+=1
        return dict(updates=len(losses),first_loss=losses[0],last_loss=losses[-1],max_loss=max(losses),
                    weight_delta_norm=float((target.detach()-initial).norm()))
    summary["training_segments"]["acquisition"]=fit(plan["acquisition_batches"],0)
    assert summary["training_segments"]["acquisition"]["weight_delta_norm"]>0
    # Explicit actual per-identity support draws; controls never in optimizer.
    summary["teaching_draws"]={item["name"]:sum(batch.count(i) for batch in plan["acquisition_batches"])
                                for i,item in enumerate(taught)}
    assert min(summary["teaching_draws"].values())>0
    target.requires_grad_(False)
    summary["measurements"]["0"]=measure(e,plan,"0",out)
    write(out/"progress-0.json",summary)
    last=0
    for stage in DELAY[1:]:
        target.requires_grad_(True)
        summary["training_segments"][str(stage)]=fit(plan["interference_batches"][last:stage],PAIRS)
        target.requires_grad_(False)
        summary["measurements"][str(stage)]=measure(e,plan,str(stage),out)
        last=stage
        write(out/f"progress-{stage}.json",summary)
    summary["frozen_parameter_hash_before"]=unchanged_before
    summary["frozen_parameter_hash_after"]=weights_hash(m,except_name=name)
    assert summary["frozen_parameter_hash_before"]==summary["frozen_parameter_hash_after"]
    # Restore the one locally modified parameter and verify exact bytes before exit.
    with torch.no_grad(): target.copy_(initial)
    summary["restored_projection_exact"]=bool(torch.equal(target,initial))
    summary["live_candidate_created"]=False
    summary["all_receipts"]={p.name:sha(p.read_bytes()) for p in out.glob("query-*.json")}
    write(out/"summary.json",summary)
    print("FINAL",summary["measurements"],flush=True)


if __name__=="__main__":
    main()
