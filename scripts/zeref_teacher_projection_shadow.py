"""C132 post-Adam projection: matched native teacher retention shadow only."""
import argparse,copy,hashlib,json,math,re
from pathlib import Path
import torch
from torch.nn import functional as F
from rawrphos.training.checkpoint import load_checkpoint,parameter_hash
import zeref_teacher_gradient_shadow as A
from zeref_teacher_gradient_plan import make_plan,LR,ANCHOR_KL,BIND
from zeref_teacher_retention_plan import make_retention_plan,N,ACQ,WASH
from zeref_teacher_projection_geometry import conflict_multiplier,segment_scale
ARMS=("naive_reset","combined_reset","projected_combined")
PIN="e7350f7288c0031cadbba1b56e5e461fdc787c2405789a7b32710a864cfdf069"
SEEDS=(73357,73363)
SUPPORT_NEW=("Study record: the label for {name} is", "An exercise associates {name} with the tag")
QUERY_NEW=("Provide the assigned symbol for {name}.", "What designation identifies {name} in the exercise?")

def teach(m,b,items,schedule,swapped=False):
    z=A.tail(m,b)
    right=torch.tensor([items[j^1 if swapped else j]["token"] for j,_ in schedule])
    wrong=torch.tensor([items[j if swapped else j^1]["token"] for j,_ in schedule])
    assert torch.equal(right,b[-1][:,0])
    margin=z[torch.arange(len(schedule)),0,right]-z[torch.arange(len(schedule)),0,wrong]
    return A.ce(z,b[-1])+BIND*F.softplus(math.log(9.)-margin).mean(),margin.mean()
def preserve(m,b,rows):
    z=A.tail(m,b);ref=torch.stack([r["actual"] for r in rows])
    return .25*A.ce(z,b[-1])+ANCHOR_KL*A.kl(z,ref),A.kl(z,ref)
def moments(opt):
    states=opt.state.values()
    return dict(entries=len(opt.state),step_max=max([float(x["step"]) for x in states if "step" in x]+[0.]),
                first_norm=A.norm([x["exp_avg"] for x in states if "exp_avg" in x]),
                second_norm=A.norm([x["exp_avg_sq"] for x in states if "exp_avg_sq" in x]))
def restore(params,values):
    with torch.no_grad():
        for p,v in zip(params,values):p.copy_(v)
def fisher_diag(m,params,rows):
    values=[torch.zeros_like(p) for p in params]
    # Each old support example independently, no scored queries or new items.
    for row in rows:
        b=A.batchify([row]);loss=A.ce(A.tail(m,b),b[-1]);g=torch.autograd.grad(loss,params,allow_unused=True)
        for v,x in zip(values,g):
            if x is not None:v.add_(x.detach().square()/len(rows))
    mean=sum(float(v.double().sum()) for v in values)/sum(v.numel() for v in values)
    assert math.isfinite(mean) and mean>0.
    values=[(v/mean).clamp(max=100.) for v in values]
    assert all(bool(torch.isfinite(v).all()) for v in values)
    return values,dict(samples=len(rows),raw_mean=mean,normalized_mean=sum(float(v.double().sum()) for v in values)/sum(v.numel() for v in values),
                       max=float(max(v.max() for v in values)),nonzero=sum(int(v.count_nonzero()) for v in values),params=sum(v.numel() for v in values))
def penalty(params,anchor,fisher,lam):
    return .5*lam*sum((f*(p-v).square()).sum() for p,v,f in zip(params,anchor,fisher))
def geometry(params,pin,acquired):
    cur=[p.detach()-o for p,o in zip(params,pin)];old=[v-o for v,o in zip(acquired,pin)]
    dot=sum(float((a.double()*b.double()).sum()) for a,b in zip(cur,old));n=A.norm(cur);d=A.norm(old)
    return dict(cosine=dot/(n*d) if n*d else None,old_projection=dot/(d*d) if d else None,
                distance_from_acquired=A.norm([p.detach()-v for p,v in zip(params,acquired)]))
def project_bounded_step(params,before,pin,old_grad,cap,enabled):
    # All matched arms calculate the same actual bounded proposal and old
    # support gradient. Only the projected arm alters that proposal.
    # A per-batch aggregate first-order constraint is not a global proof.
    dot=lambda xs,ys:sum(float((x.detach().double()*y.detach().double()).sum()) for x,y in zip(xs,ys))
    offsets=[b-p for b,p in zip(before,pin)]
    proposed=[p.detach()-b for p,b in zip(params,before)]
    g=[torch.zeros_like(p) if v is None else v.detach() for p,v in zip(params,old_grad)]
    g2=dot(g,g);before_dot=dot(g,proposed)
    k=conflict_multiplier(before_dot,g2) if enabled else 0.
    alpha=1.
    if enabled and k>0.:
        candidate=[d-k*v for d,v in zip(proposed,g)]
        alpha=segment_scale(dot(offsets,offsets),dot(offsets,candidate),dot(candidate,candidate),cap)
        with torch.no_grad():
            for p,b,d in zip(params,before,candidate):p.copy_(b+alpha*d)
    applied=[p.detach()-b for p,b in zip(params,before)]
    norm=A.norm([p.detach()-v for p,v in zip(params,pin)])
    assert math.isfinite(norm) and norm<=cap+2e-5,(norm,cap)
    after_dot=dot(g,applied)
    assert math.isfinite(after_dot)
    return dict(projection_enabled=enabled,old_gradient_norm=math.sqrt(g2),proposal_old_dot=before_dot,
                applied_old_dot=after_dot,projection_multiplier=k,segment_scale=alpha,
                proposed_step_norm=A.norm(proposed),applied_step_norm=A.norm(applied),applied_delta=norm)
def run(root,checkpoint,out,seed):
    torch.set_num_threads(2);torch.manual_seed(seed)
    source,source_sha=A.sources(root)
    bundle=load_checkpoint(checkpoint,expected_checkpoint_sha256=PIN,load_training_state=False)
    m,tok=bundle["model"],bundle["tokenizer"];m.eval();m.requires_grad_(False)
    assert bundle["metadata"]["training_steps"]==60464 and m.parameter_count()==49994832 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    assert seed in SEEDS
    earlier={r["token"] for s in (73103,73119) for r in make_plan(s,tok,source)["items"]}
    prior=set(earlier)
    for previous in (73141,73149):
        historical=make_retention_plan(previous,tok,source,earlier)
        prior.update(r["token"] for panel in historical["panels"].values() for r in panel["items"])
    for previous in (73217,73231):
        prior.update(r["token"] for r in make_plan(previous,tok,source)["items"])
    forbidden=" ".join(SUPPORT_NEW+QUERY_NEW).lower()
    prior.update(i for i in range(4,tok.vocab_size) if re.fullmatch(r" [a-z]{3,10}",tok.decode([i])) and re.search(r"\b"+re.escape(tok.decode([i]).strip())+r"\b",forbidden))
    # The second new panel excludes all first-panel labels; no scored
    # questions or labels from any earlier experiment become train rows.
    if seed==SEEDS[1]:
        first=make_retention_plan(SEEDS[0],tok,source,prior)
        prior.update(r["token"] for panel in first["panels"].values() for r in panel["items"])
    plan=make_retention_plan(seed,tok,source,prior)
    for panel in plan["panels"].values():
        for item in panel["items"]:
            item["support"]=[q.format(name=item["name"]) for q in SUPPORT_NEW]
            item["query"]=[q.format(name=item["name"]) for q in QUERY_NEW]
    plan["policy"].update(arms=list(ARMS),projection="post-Adam bounded proposal; aggregate old support gradient; conflict removal then segment limit")
    out.mkdir(parents=True,exist_ok=False)
    pp=out/"plan.json";pp.write_text(json.dumps(plan,sort_keys=True,indent=2)+"\n")
    pin_hash=parameter_hash(m);frozen=A.frozen_hash(m);params=list(m.blocks[-1].parameters());pin=[p.detach().clone() for p in params]
    old=plan["panels"]["old"]["items"];new=plan["panels"]["new"]["items"]
    language=[json.loads(l)["text"] for l in (root/"evidence/zeref-english-001/clarity-heldout.jsonl").read_text().splitlines()][:8]
    support={}
    for group,items in (("old",old),("new",new)):
        for j,r in enumerate(items[:N]):
            for form,q in enumerate(r["support"]):
                for swapped in (False,True) if group=="old" else (False,):
                    target=items[j^1]["token"] if swapped else r["token"]
                    support[group,j,form,swapped]=A.capture(m,tok,q,[target,tok.eos_id])
    anchors={}
    for j in plan["anchor_ids"]:
        row=source[j];targets=tok.encode(" "+row["assistant"],add_eos=True)[:2];assert len(targets)==2
        anchors[j]=A.capture(m,tok,row["user"],targets)
    cached=list(support.values())+list(anchors.values());err=0.
    for i in range(0,len(cached),4):
        rr=cached[i:i+4];z=A.tail(m,A.batchify(rr));ref=torch.stack([r["actual"] for r in rr]);err=max(err,float((z-ref).abs().max()))
        assert torch.allclose(z,ref,atol=2e-4,rtol=2e-5),err
    def teacher_batch(group,schedule,swapped=False):return A.batchify([support[group,j,f,swapped] for j,f in schedule])
    def anchor_batch(ids):
        rows=[anchors[i] for i in ids];return A.batchify(rows),rows
    with (out/"journal.jsonl").open("x") as f:
        prior_hash="0"*64
        def emit(row):
            nonlocal prior_hash
            row=dict(row,previous_sha256=prior_hash);prior_hash=A.sha(json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False).encode());row["entry_sha256"]=prior_hash
            f.write(json.dumps(row,sort_keys=True,allow_nan=False)+"\n");f.flush()
        def score(group,arm,stage):
            return A.evaluate(m,tok,plan["panels"][group],language,lambda r:emit(dict(r,panel=group)),arm,stage)
        def pair_score(arm,stage):return {g:score(g,arm,stage) for g in ("old","new")}
        def update(opt,loss):
            opt.zero_grad(set_to_none=True);loss.backward();gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
            pre,d,cap=A.cap(params,pin);return dict(gradient_norm=gn,uncapped_delta=pre,applied_delta=d,cap=cap)
        emit(dict(kind="start",seed=seed,pin=60464,checkpoint=PIN,params=m.parameter_count(),trainable=sum(p.numel() for p in params),
                  source_sha256=source_sha,plan_sha256=A.sha(pp.read_bytes()),cached_tail_max_error=err,pin_parameter_sha256=pin_hash,
                  frozen_sha256=frozen,durable_writes=0))
        results={"baseline":pair_score("baseline","initial"),"acquisition":{},"retention":{}}
        # Repeat acquisition causal controls on this previously unscored panel.
        for arm in ("shuffled","zero","authentic"):
            restore(params,pin);assert parameter_hash(m)==pin_hash
            for p in params:p.requires_grad_(True)
            opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
            for i,step in enumerate(plan["acquisition"]):
                tb=teacher_batch("old",step["old"],arm=="shuffled");ab,ar=anchor_batch(step["anchors"])
                tl,mar=teach(m,tb,old,step["old"],arm=="shuffled");pl,ak=preserve(m,ab,ar)
                weight=0. if arm=="zero" else 1.
                d=update(opt,weight*tl+pl)
                emit(dict(kind="update",arm=arm,phase="acquisition",i=i+1,teacher_rows=step["old"],anchor_rows=step["anchors"],teacher_weight=weight,teacher_loss=float(tl.detach()),margin=float(mar.detach()),anchor_kl=float(ak.detach()),**d,durable_writes=0))
            results["acquisition"][arm]={"old":score("old",arm,"immediate")}
            if arm=="authentic":
                results["acquisition"][arm]["new"]=score("new",arm,"immediate")
                acquired=[p.detach().clone() for p in params];acq_hash=parameter_hash(m);opt_state=copy.deepcopy(opt.state_dict());acq_moments=moments(opt)
                emit(dict(kind="acquired",parameter_sha256=acq_hash,moments=acq_moments,displacement=A.norm([p-o for p,o in zip(acquired,pin)])))
            assert A.frozen_hash(m)==frozen
            del opt
        # Fisher estimates only original support CE gradient squares at the
        # immutable acquired state. Calibrate coefficient using one new
        # train-only batch, not evaluation responses.
        fisher,fi=fisher_diag(m,params,[support["old",j,f,False] for j in range(N) for f in range(2)])
        step=plan["interference"][0];tb=teacher_batch("new",step["new"]);ab,ar=anchor_batch(step["anchors"])
        tl,_=teach(m,tb,new,step["new"]);pl,_=preserve(m,ab,ar)
        g=torch.autograd.grad(tl+pl,params,allow_unused=True);gn=A.norm([x for x in g if x is not None])
        weighted=A.norm([v*(a-p) for v,a,p in zip(fisher,acquired,pin)])
        lam=max(1e-4,min(10.,.5*gn/max(weighted,1e-12)))
        assert math.isfinite(lam)
        fi.update(lambda_=lam,reference_train_gradient_norm=gn,weighted_acquisition_displacement=weighted)
        emit(dict(kind="fisher",**fi,durable_writes=0))
        for arm in ARMS:
            restore(params,acquired);assert parameter_hash(m)==acq_hash
            opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
            phase_moments=moments(opt)
            assert phase_moments["step_max"]==0.
            emit(dict(kind="branch",arm=arm,initial_parameter_sha256=acq_hash,initial_moments=phase_moments,durable_writes=0))
            replay_weight=.5 if arm in ("combined_reset","projected_combined") else 0.
            fisher_weight=lam if arm in ("combined_reset","projected_combined") else 0.
            outcome={}
            for i,step in enumerate(plan["interference"]):
                nb=teacher_batch("new",step["new"]);rb=teacher_batch("old",step["replay"]);ab,ar=anchor_batch(step["anchors"])
                nl,nm=teach(m,nb,new,step["new"]);rl,rm=teach(m,rb,old,step["replay"]);pl,ak=preserve(m,ab,ar)
                ep=penalty(params,acquired,fisher,fisher_weight)
                # Extra VJP and snapshot also in controls, not a hidden
                # compute advantage. Adam's intended proposal is clipped
                # before correction; only candidate changes its direction.
                old_grad=torch.autograd.grad(rl,params,retain_graph=True,allow_unused=True)
                before=[p.detach().clone() for p in params]
                d=update(opt,nl+replay_weight*rl+pl+ep)
                projection=project_bounded_step(params,before,pin,old_grad,d["cap"],arm=="projected_combined")
                d.update(projection);geo=geometry(params,pin,acquired)
                emit(dict(kind="update",arm=arm,phase="interference",i=i+1,new_rows=step["new"],replay_rows=step["replay"],anchors=step["anchors"],
                          replay_weight=replay_weight,fisher_lambda=fisher_weight,new_loss=float(nl.detach()),old_replay_loss=float(rl.detach()),
                          old_margin=float(rm.detach()),new_margin=float(nm.detach()),anchor_kl=float(ak.detach()),fisher_penalty=float(ep.detach()),**d,**geo,durable_writes=0))
                if i+1 in (64,320):
                    outcome[str(i+1)]={**pair_score(arm,"after_"+str(i+1)),"geometry":geo,"moments":moments(opt)}
                    assert A.frozen_hash(m)==frozen
            results["retention"][arm]=outcome;del opt
        restore(params,pin);assert parameter_hash(m)==pin_hash
        counts=lambda x:sum(x["taught"])
        peak=counts(results["acquisition"]["authentic"]["old"]);comparisons={}
        for arm,outcomes in results["retention"].items():
            comparisons[arm]={}
            for k,v in outcomes.items():
                comparisons[arm][k]=dict(old=counts(v["old"]),old_retention=counts(v["old"])/peak if peak else None,
                    new=counts(v["new"]),new_baseline=counts(results["baseline"]["new"]),
                    old_cold=sum(v["old"]["cold"]),new_cold=sum(v["new"]["cold"]),
                    english_drift=v["old"]["heldout_english_nll"]-results["baseline"]["old"]["heldout_english_nll"],
                    old_vs_naive_reset=A.compare(v["old"]["both"],results["retention"]["naive_reset"][k]["old"]["both"],seed),
                    new_vs_naive_reset=A.compare(v["new"]["both"],results["retention"]["naive_reset"][k]["new"]["both"],seed),
                    old_vs_combined=A.compare(v["old"]["both"],results["retention"]["combined_reset"][k]["old"]["both"],seed),
                    new_vs_combined=A.compare(v["new"]["both"],results["retention"]["combined_reset"][k]["new"]["both"],seed),
                    old_margin=v["old"]["mean_margin"],new_margin=v["new"]["mean_margin"],geometry=v["geometry"])
        summary=dict(kind="summary",seed=seed,method="post_adam_aggregate_support_projection_v1",peak_old=peak,fisher=fi,acq_moments=acq_moments,
                     results=results,comparisons=comparisons,restored_exact=True,production_routed=False,durable_writes=0)
        emit(summary)
    (out/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps(summary,sort_keys=True,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--checkpoint",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--seed",type=int,required=True)
    a=p.parse_args();run(a.root,a.checkpoint,a.out,a.seed)
