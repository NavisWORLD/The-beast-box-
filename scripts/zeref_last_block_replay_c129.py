"""Measured C129 last-block replay continuation; exact matched wash dose/steps.

The null arm forwards the identical fifth support row with zero loss weight.
Only wash rows contribute gradients there. The replay arm adds 0.25 times its
support CE, matching one support example's weight among four wash examples.
"""
import argparse, hashlib, json, math, random, time
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from zeref_last_block_binding_c129 import (PIN,N,SEED,STEPS,MAX_TOKENS,LR,QUERY,frame,make_plan,
                              capture,batchify,logits,hashes,measure,support_stats,write,hashfile)

REPLAY_SEED=60039
REPLAY_WEIGHT=.25
STAGES=(64,320)

def intrusions(path,plan):
    data=json.loads(path.read_text());labels={r["answer"].strip() for r in plan["pairs"] if r["role"]=="taught"}
    out={}
    for group in ("original","heldout"):
        rows=[r for r in data if r["role"]=="control" and (r["form"]==group or group=="heldout" and r["form"].startswith("heldout"))]
        valid=[r for r in rows if r["error"] is None]
        out[group]=dict(scored=len(valid),planned=len(rows),taught_label_exact=sum(r["reply_verbatim"].strip() in labels for r in valid))
    return out

def measure_wash(e,plan,arm,out):
    rows=[]
    for item in plan["wash"]:
        for form,template in enumerate(QUERY):
            prompt=frame(template.format(name=item["name"]))
            rec=dict(arm=arm,stage="320",name=item["name"],form=form,prompt=prompt,target=item["answer"])
            try:
                with torch.no_grad():
                    z=e.model(torch.tensor([e.tokenizer.encode(prompt,add_bos=True)]))["logits"][0,-1]
                    lp=z.log_softmax(-1)
                reply=e.complete(prompt,max_tokens=MAX_TOKENS,temperature=0,seed=REPLAY_SEED+form,timeout=60,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None,context_memory=None)
                assert e.last_metrics["condition54_applied"] is False
                rec.update(reply_verbatim=reply,hit=reply.strip()==item["answer"].strip(),first_token_exact=int(z[:e.tokenizer.vocab_size].argmax())==item["token"],nll=float(-lp[item["token"]]),error=None)
            except Exception as ex:
                rec.update(reply_verbatim=None,hit=None,first_token_exact=None,nll=None,error=type(ex).__name__)
            rows.append(rec)
    write(out/f"{arm}-wash-new-heldout.json",rows)
    scored=[r for r in rows if r["hit"] is not None]
    return dict(planned=len(rows),scored=len(scored),hits=sum(r["hit"] is True for r in scored),
                first_hits=sum(r["first_token_exact"] is True for r in scored),
                by_form=[sum(r["hit"] is True for r in scored if r["form"]==i) for i in range(2)],
                mean_nll=sum(r["nll"] for r in scored)/len(scored) if scored else None)

def main():
    p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("prior",type=Path);p.add_argument("out",type=Path);a=p.parse_args()
    out=a.out;out.mkdir(parents=True,exist_ok=False)
    torch.manual_seed(SEED);torch.set_num_threads(2)
    e=Engine(a.checkpoint,max_new_tokens=MAX_TOKENS,threads=2,expected_sha256=PIN)
    m=e.model;m.eval();m.requires_grad_(False)
    assert e.metadata["training_steps"]==59504 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    plan=make_plan(e.tokenizer)
    prior_plan=json.loads((a.prior/"locked-plan.json").read_text())
    assert plan==prior_plan
    prior_summary=json.loads((a.prior/"summary.json").read_text())
    assert prior_summary["restored_exact"] and prior_summary["arms"]["ce_only"]["immediate"]["taught"]["heldout"]["hits"]==16
    assert prior_summary["arms"]["ce_only"]["delayed"]["taught"]["heldout"]["hits"]==0
    rng=random.Random(REPLAY_SEED);schedule=[]
    for i in range(40):
        order=list(range(N));rng.shuffle(order)
        schedule.extend({"identity":j,"form":rng.randrange(2)} for j in order)
    assert len(schedule)==320
    replay_plan=dict(prior_plan_sha256=hashfile(a.prior/"locked-plan.json"),prior_summary_sha256=hashfile(a.prior/"summary.json"),
                     original_plan=plan,replay_seed=REPLAY_SEED,replay_schedule=schedule,
                     rule="one support row every four unrelated rows; null arm identical support forward with zero support loss weight",
                     matched_acquisition_steps=256,matched_unrelated_steps=320,matched_wash_rows_per_step=4,
                     matched_extra_support_forward_rows_per_step=1,support_loss_weight={"wash_only":0.,"replay":REPLAY_WEIGHT},
                     wash_new_query_forms=list(QUERY))
    write(out/"locked-replay-plan.json",replay_plan)
    taught=[r for r in plan["pairs"] if r["role"]=="taught"]
    cache=[[capture(e,q,r["token"]) for q in r["support_shapes"]] for r in taught]
    wash=[capture(e,r["support"],r["token"]) for r in plan["wash"]]
    # Check no answer target token appears in new wash query text either.
    targets={r["token"] for r in plan["pairs"]+plan["wash"]}
    for item in plan["wash"]:
        for q in QUERY: assert not targets.intersection(e.tokenizer.encode(frame(q.format(name=item["name"])),add_bos=True))
    params=list(m.blocks[-1].parameters());initial=[v.detach().clone() for v in params]
    cap=min(20.,.25*math.sqrt(sum(v.double().square().sum().item() for v in initial)))
    frozen=hashes(m);full=hashes(m,False)
    def delta_norm():return math.sqrt(sum((v.detach()-w).double().square().sum().item() for v,w in zip(params,initial)))
    def project():
        n=delta_norm()
        if n>cap:
            with torch.no_grad():
                for v,w in zip(params,initial):v.copy_(w+(v-w)*(cap/n))
        return delta_norm()
    def copy(values):
        with torch.no_grad():
            for v,w in zip(params,values):v.copy_(w)
    for v in params:v.requires_grad_(True)
    opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
    logs=[]
    for n,items in enumerate(plan["schedule"],1):
        b=batchify([cache[x["identity"]][x["form"]] for x in items])
        z=logits(m,b);y=b[-1];ce=F.cross_entropy(z.flatten(0,1),y.flatten())
        opt.zero_grad(set_to_none=True);ce.backward()
        gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step();delta=project()
        logs.append(dict(step=n,ce=float(ce.detach()),gradient_norm=gn,delta_norm=delta))
    write(out/"shared-acquisition-train.json",logs)
    for v in params:v.requires_grad_(False)
    assert hashes(m)==frozen
    acquired=[v.detach().clone() for v in params]
    immediate=measure(e,plan,"shared","immediate",out)
    immediate_intrusion=intrusions(out/"shared-immediate.json",plan)
    summary=dict(schema="zeref-c129-matched-support-replay/v1",pin_step=59504,checkpoint_sha256=PIN,
                 plan_sha256=hashfile(out/"locked-replay-plan.json"),frozen_sha256=frozen,full_before_sha256=full,
                 parameter_count=sum(v.numel() for v in params),cap=cap,production_changed=False,
                 shared_acquisition_steps=256,immediate=immediate,immediate_control_intrusions=immediate_intrusion,
                 query_teacher="off",query_retrieval="off",query_senses="off",query_history="off",
                 scope="same locked panel retest, no new statistical generalization claim; ongoing replay is repeated exposure",
                 arms={})
    assert immediate["taught"]["heldout"]["hits"]==prior_summary["arms"]["ce_only"]["immediate"]["taught"]["heldout"]["hits"]
    write(out/"shared-progress.json",summary)
    # Prove the zero-weight support row has no optimizer influence compared with wash-only.
    for v in params:v.requires_grad_(True)
    first=plan["wash_schedule"][0];extra=schedule[0]
    four=batchify([wash[i] for i in first]);five=batchify([wash[i] for i in first]+[cache[extra["identity"]][extra["form"]]])
    z4=logits(m,four);y4=four[-1];l4=F.cross_entropy(z4.flatten(0,1),y4.flatten())
    g4=torch.autograd.grad(l4,params)
    z5=logits(m,five);y5=five[-1]
    l5=F.cross_entropy(z5[:4].flatten(0,1),y5[:4].flatten())+0.*F.cross_entropy(z5[4:].flatten(0,1),y5[4:].flatten())
    g5=torch.autograd.grad(l5,params)
    diff=max(float((x-y).abs().max()) for x,y in zip(g4,g5))
    assert all(torch.allclose(x,y,atol=2e-5,rtol=1e-4) for x,y in zip(g4,g5)),diff
    summary["zero_weight_support_gradient_max_abs_difference"]=diff
    for v in params:v.requires_grad_(False)
    # Equal number of actual optimizer steps, same wash data, same extra support batch shapes.
    for arm,beta in (("wash_only",0.),("replay",REPLAY_WEIGHT)):
        copy(acquired)
        for v in params:v.requires_grad_(True)
        opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
        journal=[];arm_summary={"support_ce_weight":beta,"measurements":{},"extra_forward_tokens":0,"wash_tokens":0}
        for n,(idx,extra) in enumerate(zip(plan["wash_schedule"],schedule),1):
            entries=[wash[i] for i in idx]+[cache[extra["identity"]][extra["form"]]]
            b=batchify(entries);z=logits(m,b);y=b[-1]
            l_wash=F.cross_entropy(z[:4].flatten(0,1),y[:4].flatten())
            l_rep=F.cross_entropy(z[4:].flatten(0,1),y[4:].flatten())
            loss=l_wash+beta*l_rep
            opt.zero_grad(set_to_none=True);loss.backward()
            gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step();d=project()
            journal.append(dict(step=n,wash_ce=float(l_wash.detach()),replay_ce=float(l_rep.detach()),gradient_norm=gn,delta_norm=d,extra_forward_tokens=entries[-1]["length"],wash_tokens=sum(r["length"] for r in entries[:4])))
            arm_summary["extra_forward_tokens"]+=entries[-1]["length"];arm_summary["wash_tokens"]+=sum(r["length"] for r in entries[:4])
            if n in STAGES:
                for v in params:v.requires_grad_(False)
                s=measure(e,plan,arm,str(n),out)
                arm_summary["measurements"][str(n)]=dict(scores=s,control_intrusions=intrusions(out/f"{arm}-{n}.json",plan),support_stats=support_stats(m,cache))
                for v in params:v.requires_grad_(True)
        for v in params:v.requires_grad_(False)
        assert hashes(m)==frozen
        write(out/f"{arm}-train.json",journal)
        arm_summary.update(optimizer_steps=320,total_optimizer_steps_including_shared_acquisition=576,
                           unrelated_rows=1280,extra_support_forward_rows=320,support_rows_with_loss=320 if beta>0 else 0,
                           replay_draws={r["name"]:sum(x["identity"]==i for x in schedule) if beta>0 else 0 for i,r in enumerate(taught)})
        arm_summary["new_unrelated_heldout"]=measure_wash(e,plan,arm,out)
        scores=[(0,immediate["taught"]["heldout"]["hits"])]
        scores.extend((n,arm_summary["measurements"][str(n)]["scores"]["taught"]["heldout"]["hits"]) for n in STAGES)
        peak=scores[0][1]
        half=None
        if peak>0:
            first_below=next((i for i in range(1,len(scores)) if scores[i][1]<peak/2),None)
            half=dict(kind="sample_interval",lower_exclusive_updates=scores[first_below-1][0],upper_inclusive_updates=scores[first_below][0]) if first_below else dict(kind="not_reached",greater_than_updates=scores[-1][0])
        arm_summary["first_below_half_peak_exact_sample"]=half
        summary["arms"][arm]=arm_summary
        write(out/f"{arm}-progress.json",summary)
    assert summary["arms"]["wash_only"]["wash_tokens"]==summary["arms"]["replay"]["wash_tokens"]
    assert summary["arms"]["wash_only"]["extra_forward_tokens"]==summary["arms"]["replay"]["extra_forward_tokens"]
    copy(initial);summary["full_after_sha256"]=hashes(m,False);summary["restored_exact"]=summary["full_after_sha256"]==full;assert summary["restored_exact"]
    summary["file_hashes"]={r.name:hashfile(r) for r in out.glob("*.json")}
    write(out/"summary.json",summary);print("FINAL",summary,flush=True)

if __name__=="__main__":main()
