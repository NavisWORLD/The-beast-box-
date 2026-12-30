"""Matched last-block CE vs selective binding on a disposable native C129 copy."""
import argparse, hashlib, json, math, random, re, time
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine

PIN="3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37"
SEED=60037
N=8
STEPS=256
WASH_STEPS=320
SUPPORT=("In the practice registry, the token for {name} is:",
         "Learn this assigned tag for the record {name}:")
QUERY=("Which label is associated with {name}?",
       "Recover the designated code of {name}.")
WASH="Unrelated rehearsal: the entry for {name} reads:"
MAX_TOKENS=8
LR=.002
ALPHA=.5
MARGIN=math.log(9)


def sha(b): return hashlib.sha256(b).hexdigest()
def frame(s): return "user: "+s+"\nassistant:"
def write(p,o):
    with p.open("xb") as f:f.write(json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()+b"\n")
def hashfile(p):return sha(p.read_bytes())

def make_plan(tok):
    rng=random.Random(SEED)
    templates=" ".join(SUPPORT+QUERY+(WASH,)).lower()
    candidates=[]
    for i in range(4,tok.vocab_size):
        x=tok.decode([i])
        if re.fullmatch(r" [a-z]{3,10}",x) and tok.encode(x)==[i] and not re.search(r"\b"+re.escape(x.strip())+r"\b",templates):
            candidates.append((i,x))
    rng.shuffle(candidates)
    names=set()
    def row(i,role):
        while True:
            name="Yev"+"".join(rng.choices("bcdfghjklmnpqrstvwxyz",k=8))
            if name not in names:names.add(name);break
        token,answer=candidates[i]
        return dict(name=name,token=token,answer=answer,role=role)
    pairs=[]
    for i in range(N):
        t=rng.randrange(2)
        for j in range(2):
            item=row(2*i+j,"taught" if j==t else "control")
            item.update(pair=i,support_shapes=[frame(s.format(name=item["name"])) for s in SUPPORT],
                        queries=[frame(s.format(name=item["name"])) for s in QUERY])
            pairs.append(item)
    wash=[row(2*N+i,"wash") for i in range(16)]
    for r in wash:r["support"]=frame(WASH.format(name=r["name"]))
    schedule=[]
    for _ in range(STEPS):
        ids=rng.sample(range(N),4)
        schedule.append([{"identity":i,"form":rng.randrange(2)} for i in ids])
    wash_schedule=[rng.sample(range(len(wash)),4) for _ in range(WASH_STEPS)]
    all_prompts=[q for r in pairs for q in r["support_shapes"]+r["queries"]]+[r["support"] for r in wash]
    assert len(set(all_prompts))==len(all_prompts)
    assert len({r["token"] for r in pairs+wash})==32
    assert not any(re.search(r"\b"+re.escape(r["answer"].strip())+r"\b",p.lower()) for r in pairs+wash for p in all_prompts)
    return dict(seed=SEED,pairs=pairs,wash=wash,schedule=schedule,wash_schedule=wash_schedule,
                policy=dict(lr=LR,alpha=ALPHA,temperature=1.,margin=MARGIN,steps=STEPS,
                            wash_steps=WASH_STEPS,delta_cap="min(20,0.25*initial_block_L2)",warmup=16,
                            stopping="wash only if either arm gains original-form full exact over its baseline and controls",
                            allowed_parameter_prefix="blocks.45.",query_teacher=False,query_retrieval=False,
                            query_senses=False,query_history=False,query_context_memory=False))

@torch.no_grad()
def capture(e,prompt,target):
    m=e.model
    ids=torch.tensor([e.tokenizer.encode(prompt,add_bos=True)+[target]])
    seen=[]
    hook=m.blocks[-1].register_forward_pre_hook(lambda mod,args:seen.append(tuple(x.detach().clone() for x in args[:3])))
    try: actual=m(ids)["logits"][0,-2:].detach()
    finally: hook.remove()
    assert len(seen)==1
    h,s,mask=seen[0]
    return dict(h=h[0],s=s[0],length=ids.shape[1],y=torch.tensor([target,e.tokenizer.eos_id]),actual=actual)


def batchify(rows):
    length=max(r["length"] for r in rows)
    h=torch.stack([F.pad(r["h"],(0,0,0,length-r["length"])) for r in rows])
    s=torch.stack([F.pad(r["s"],(0,0,0,length-r["length"])) for r in rows])
    lengths=torch.tensor([r["length"] for r in rows])
    mask=torch.arange(length)[None,:]<lengths[:,None]
    return h,s,mask,lengths,torch.stack([r["y"] for r in rows])


def logits(m,b):
    h,s,mask,lengths,y=b
    x,*_=m.blocks[-1](h,s,mask)
    x,*_=m.hebbian(x)
    end=x[torch.arange(len(lengths))[:,None],lengths[:,None]+torch.tensor([-2,-1])]
    return m.norm(end)@m.token.weight.T


def hashes(m,exclude=True):
    x=hashlib.sha256()
    for name,p in m.named_parameters():
        if not exclude or not name.startswith("blocks.45."):
            x.update(name.encode()+b"\0");x.update(p.detach().cpu().contiguous().numpy().tobytes())
    return x.hexdigest()


def measure(e,plan,arm,stage,out):
    rows=[];start=time.perf_counter()
    for item in plan["pairs"]:
        prompts=[("original",item["support_shapes"][0])]+[(f"heldout{i}",p) for i,p in enumerate(item["queries"])]
        for form,prompt in prompts:
            row=dict(arm=arm,stage=stage,pair=item["pair"],role=item["role"],name=item["name"],form=form,prompt=prompt,target=item["answer"],seed=SEED+item["pair"])
            try:
                with torch.no_grad():
                    ids=torch.tensor([e.tokenizer.encode(prompt,add_bos=True)])
                    logp=e.model(ids)["logits"][0,-1].log_softmax(-1)
                    pred=int(logp[:e.tokenizer.vocab_size].argmax())
                reply=e.complete(prompt,max_tokens=MAX_TOKENS,temperature=0,seed=row["seed"],timeout=60,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None,context_memory=None)
                assert e.last_metrics["condition54_applied"] is False
                row.update(reply_verbatim=reply,hit=reply.strip()==item["answer"].strip(),first_token_exact=pred==item["token"],nll=float(-logp[item["token"]]),tokens=e.last_metrics["generated_tokens"],error=None)
            except Exception as ex:
                row.update(reply_verbatim=None,hit=None,first_token_exact=None,nll=None,error=type(ex).__name__)
            rows.append(row)
    write(out/f"{arm}-{stage}.json",rows)
    totals={}
    for role in ("taught","control"):
        totals[role]={}
        for group in ("original","heldout0","heldout1","heldout"):
            group_rows=[r for r in rows if r["role"]==role and (r["form"]==group or group=="heldout" and r["form"].startswith("heldout"))]
            scored=[r for r in group_rows if r["hit"] is not None]
            totals[role][group]=dict(planned=len(group_rows),scored=len(scored),hits=sum(r["hit"] is True for r in scored),first=sum(r["first_token_exact"] is True for r in scored),mean_nll=sum(r["nll"] for r in scored)/len(scored) if scored else None)
    if all(r["hit"] is not None for r in rows):
        outcomes=[[all(r["hit"] for r in rows if r["pair"]==i and r["role"]==g and r["form"].startswith("heldout")) for g in ("taught","control")] for i in range(N)]
        wins=sum(a and not b for a,b in outcomes); losses=sum(b and not a for a,b in outcomes)
        n=wins+losses
        p=1. if n==0 else min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n)
        totals["paired_heldout_both_exact"]=dict(wins=wins,losses=losses,p=p)
    totals["wall_seconds"]=time.perf_counter()-start
    print("EVAL",arm,stage,totals,flush=True)
    return totals

@torch.no_grad()
def support_stats(m,cache):
    ce=[]; first=[]; margin=[]
    for form in range(2):
        b=batchify([x[form] for x in cache])
        z=logits(m,b);y=b[-1]
        logp=z.log_softmax(-1)
        p=logp[:,0]; target=y[:,0];a=p[torch.arange(N),target]
        loss=F.cross_entropy(z.flatten(0,1),y.flatten(),reduction="none").reshape(N,2)
        ce.extend(loss.mean(1).tolist())
        first.extend(z[:,0].argmax(-1).eq(target).tolist())
        for i in range(N):
            for j in range(i+1,N):
                margin.append(float((a[i]+a[j]-p[i,target[j]]-p[j,target[i]])/2))
    return dict(mean_ce=sum(ce)/len(ce),first_hits=sum(first),first_n=len(first),mean_same_form_swap_margin=sum(margin)/len(margin))

def main():
    p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("out",type=Path);a=p.parse_args()
    out=a.out;out.mkdir(parents=True,exist_ok=False)
    torch.manual_seed(SEED);torch.set_num_threads(2)
    e=Engine(a.checkpoint,max_new_tokens=MAX_TOKENS,threads=2,expected_sha256=PIN);m=e.model
    assert e.metadata["training_steps"]==59504 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    m.eval();m.requires_grad_(False)
    params=list(m.blocks[-1].parameters());initial=[v.detach().clone() for v in params]
    initial_norm=math.sqrt(sum(v.double().square().sum().item() for v in initial));cap=min(20.,.25*initial_norm)
    unchanged=hashes(m);full_before=hashes(m,False)
    plan=make_plan(e.tokenizer);write(out/"locked-plan.json",plan)
    taught=[r for r in plan["pairs"] if r["role"]=="taught"]
    cache=[[capture(e,p,r["token"]) for p in r["support_shapes"]] for r in taught]
    wash=[capture(e,r["support"],r["token"]) for r in plan["wash"]]
    captures=[x for group in cache for x in group]+wash
    max_error=0.
    with torch.no_grad():
        for i in range(0,len(captures),4):
            subset=captures[i:i+4]
            actual=torch.stack([r["actual"] for r in subset])
            rebuilt=logits(m,batchify(subset))
            err=float((actual-rebuilt).abs().max());max_error=max(max_error,err)
            assert torch.allclose(actual,rebuilt,atol=2e-4,rtol=2e-5),err
    summary=dict(schema="zeref-c129-matched-last-block-binding/v1",pin_step=59504,checkpoint_sha256=PIN,
                 plan_sha256=hashfile(out/"locked-plan.json"),parameter_count=sum(x.numel() for x in params),
                 parameter_prefix="blocks.45.",initial_block_norm=initial_norm,delta_cap=cap,
                 native_cached_logit_max_error=max_error,frozen_parameter_sha256=unchanged,full_before_sha256=full_before,
                 exact_query_teacher="off",exact_query_retrieval="off",exact_query_history="off",exact_query_senses="off",
                 production_changed=False,arms={})
    baseline=measure(e,plan,"pin","baseline",out);summary["baseline"]=baseline
    support_baseline=support_stats(m,cache)
    def reset():
        with torch.no_grad():
            for v,w in zip(params,initial):v.copy_(w)
    def delta_norm():
        return math.sqrt(sum((v.detach()-w).double().square().sum().item() for v,w in zip(params,initial)))
    def project():
        n=delta_norm()
        if n>cap:
            with torch.no_grad():
                for v,w in zip(params,initial):v.copy_(w+(v-w)*(cap/n))
        return delta_norm()
    arm_weights={};opt_states={}
    for arm in ("ce_only","ce_binding"):
        reset()
        for v in params:v.requires_grad_(True)
        opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
        logs=[]
        for n,items in enumerate(plan["schedule"],1):
            b=batchify([cache[r["identity"]][r["form"]] for r in items])
            z=logits(m,b);y=b[-1];ce=F.cross_entropy(z.flatten(0,1),y.flatten())
            lp=z[:,0].log_softmax(-1);targets=y[:,0];own=lp[torch.arange(4),targets]
            margins=(own[0::2]+own[1::2]-lp[torch.tensor([0,2]),targets[1::2]]-lp[torch.tensor([1,3]),targets[0::2]])/2
            binding=F.softplus(MARGIN-margins).mean()
            alpha=0. if arm=="ce_only" else ALPHA*min(1.,max(0.,(n-16)/16.))
            l=ce+alpha*binding
            opt.zero_grad(set_to_none=True);l.backward()
            gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step();d=project()
            logs.append(dict(step=n,ce=float(ce.detach()),swap_margin=float(margins.detach().mean()),binding=float(binding.detach()),alpha=alpha,gradient_norm=gn,delta_norm=d))
        for v in params:v.requires_grad_(False)
        assert hashes(m)==unchanged
        write(out/f"{arm}-acquisition-train.json",logs)
        stats=support_stats(m,cache);score=measure(e,plan,arm,"immediate",out)
        summary["arms"][arm]=dict(optimizer_steps=STEPS,support_baseline=support_baseline,support_immediate=stats,immediate=score,delta_norm=delta_norm())
        summary["arms"][arm]["teaching_draws"]={r["name"]:sum(sum(x["identity"]==i for x in b) for b in plan["schedule"]) for i,r in enumerate(taught)}
        arm_weights[arm]=[x.detach().clone() for x in params]
        # Only native parameter values are restored; fresh identical wash optimizer in both arms.
        write(out/f"{arm}-progress.json",summary)
    # Fixed pre-experiment decision: wash neither if neither demonstrated original-form acquisition.
    def acquired(score):
        t=score["taught"]["original"];c=score["control"]["original"]
        return t["scored"]==t["planned"] and c["scored"]==c["planned"] and t["hits"]>max(c["hits"],baseline["taught"]["original"]["hits"])
    keep_wash=any(acquired(summary["arms"][arm]["immediate"]) for arm in arm_weights)
    summary["wash_run"]=keep_wash
    if keep_wash:
        for arm,values in arm_weights.items():
            with torch.no_grad():
                for v,w in zip(params,values):v.copy_(w)
            for v in params:v.requires_grad_(True)
            opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
            logs=[]
            for n,idx in enumerate(plan["wash_schedule"],1):
                b=batchify([wash[i] for i in idx]);z=logits(m,b);y=b[-1]
                ce=F.cross_entropy(z.flatten(0,1),y.flatten())
                opt.zero_grad(set_to_none=True);ce.backward()
                gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step();d=project()
                logs.append(dict(step=n,ce=float(ce.detach()),gradient_norm=gn,delta_norm=d))
            for v in params:v.requires_grad_(False)
            assert hashes(m)==unchanged
            write(out/f"{arm}-wash-train.json",logs)
            summary["arms"][arm]["optimizer_steps"]+=WASH_STEPS
            summary["arms"][arm]["support_delayed"]=support_stats(m,cache)
            summary["arms"][arm]["delayed"]=measure(e,plan,arm,"320",out)
    else:
        summary["stop_reason"]="neither arm showed exact original-form acquisition above both matched controls and baseline"
    reset();summary["full_after_sha256"]=hashes(m,False);summary["restored_exact"]=summary["full_after_sha256"]==full_before
    assert summary["restored_exact"]
    summary["file_hashes"]={r.name:hashfile(r) for r in out.glob("*.json")}
    write(out/"summary.json",summary);print("FINAL",summary,flush=True)

if __name__=="__main__":main()
