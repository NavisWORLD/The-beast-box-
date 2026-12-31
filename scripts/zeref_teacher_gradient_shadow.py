"""Disposable C131 teacher-answer last-block acquisition. No model serving or durable writes."""
import argparse,hashlib,json,math,random,time
from pathlib import Path
import torch
from torch.nn import functional as F
from rawrphos.training.checkpoint import load_checkpoint,parameter_hash
from rawrphos.architecture.generation import generate
from zeref_teacher_gradient_plan import make_plan,N,STEPS,WASH,LR,ANCHOR_KL,BIND,CAP_RATIO

PIN="78b074e5281512264f0e82ae85925f7dd7ee0b17a8e8d265b46126d190fee554"
ARMS=("authentic","shuffled","zero")
def sha(b):return hashlib.sha256(b).hexdigest()
def frame(q):return "user: "+q+"\nassistant:"
def frozen_hash(m):
    h=hashlib.sha256()
    for n,p in m.named_parameters():
        if not n.startswith("blocks.45."):
            h.update(n.encode()+b"\0");h.update(p.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()
def sources(root):
    d=root/"evidence/zeref-world-onboarding-001"
    raw=(d/"dialogue.jsonl").read_bytes()
    man=json.loads((d/"manifest.json").read_text())
    assert sha(raw)==man["sha256"]=="941ade2175f645c811f818c126532dbea583c620c2e498aa7ff90165ed975059"
    rows=[json.loads(x) for x in raw.splitlines()]
    assert len(rows)==man["train_rows"]==96 and all(r["split"]=="train" and r["label"]=="TAUGHT" and r["license"]=="original" for r in rows)
    return rows,sha(raw)
@torch.no_grad()
def capture(m,tok,q,targets):
    ids=torch.tensor([tok.encode(frame(q),add_bos=True)+[targets[0]]]);seen=[]
    hook=m.blocks[-1].register_forward_pre_hook(lambda _,args:seen.append(tuple(x.detach().clone() for x in args[:3])))
    try:actual=m(ids)["logits"][0,-2:].detach()
    finally:hook.remove()
    assert len(seen)==1
    h,s,_=seen[0]
    return dict(h=h[0],s=s[0],length=ids.shape[1],y=torch.tensor(targets),actual=actual)
def batchify(rows):
    length=max(r["length"] for r in rows)
    h=torch.stack([F.pad(r["h"],(0,0,0,length-r["length"])) for r in rows])
    s=torch.stack([F.pad(r["s"],(0,0,0,length-r["length"])) for r in rows])
    lens=torch.tensor([r["length"] for r in rows]);mask=torch.arange(length)[None,:]<lens[:,None]
    return h,s,mask,lens,torch.stack([r["y"] for r in rows])
def tail(m,b):
    h,s,mask,lens,y=b
    x,*_=m.blocks[-1](h,s,mask)
    x,*_=m.hebbian(x)
    end=x[torch.arange(len(lens))[:,None],lens[:,None]+torch.tensor([-2,-1])]
    return m.norm(end)@m.token.weight.T
def ce(z,y):return F.cross_entropy(z.flatten(0,1),y.flatten())
def kl(z,ref):
    return F.kl_div(z.log_softmax(-1),ref.softmax(-1),reduction="batchmean")/z.shape[1]
def norm(xs):return math.sqrt(sum(float(x.detach().double().square().sum()) for x in xs))
def cap(params,original):
    r=min(20.,CAP_RATIO*norm(original));d=norm([p.detach()-o for p,o in zip(params,original)])
    if d>r:
        with torch.no_grad():
            for p,o in zip(params,original):p.copy_(o+(p-o)*(r/d))
    after=norm([p.detach()-o for p,o in zip(params,original)])
    assert math.isfinite(after) and after<=r+2e-5
    return d,after,r
@torch.no_grad()
def evaluate(m,tok,plan,language,emit,arm,stage):
    m.eval();rows=[]
    for i,r in enumerate(plan["items"]):
        wrong=plan["items"][i^1]["token"]
        for j,q in enumerate(r["query"]):
            ids=torch.tensor([tok.encode(frame(q),add_bos=True)])
            logit=m(ids)["logits"][0,-1]
            margin=float(logit[r["token"]]-logit[wrong])
            gen=[t for t,_ in generate(m,ids,max_new_tokens=8,temperature=0,eos_token_id=tok.eos_id,use_cache=True,repetition_penalty=1.15,no_repeat_ngram=3,vocab_limit=tok.vocab_size)]
            text=tok.decode(gen);exact=text.strip()==r["answer"].strip()
            row=dict(kind="query",arm=arm,stage=stage,name=r["name"],taught=r["taught"],form=j,query=q,target=r["answer"],wrong_token=wrong,
                     reply_verbatim=text,token_ids=gen,exact=exact,wrong=text.strip()==tok.decode([wrong]).strip(),margin=margin,durable_writes=0)
            assert math.isfinite(margin);emit(row);rows.append(row)
    total=nt=0
    for text in language:
        seq=tok.encode(text,add_bos=True)[:65];x=torch.tensor([seq[:-1]]);y=torch.tensor([seq[1:]])
        total+=float(F.cross_entropy(m(x)["logits"].transpose(1,2),y,reduction="sum"));nt+=y.numel()
    assert nt
    group=lambda t,j:sum(int(r["exact"]) for r in rows if r["taught"]==t and r["form"]==j)
    both={r["name"]:all(q["exact"] for q in rows if q["name"]==r["name"]) for r in plan["items"] if r["taught"]}
    out=dict(kind="score",stage=stage,arm=arm,taught=[group(True,j) for j in range(2)],cold=[group(False,j) for j in range(2)],
             per_form_n=N,mean_margin=sum(r["margin"] for r in rows if r["taught"])/(2*N),both=both,
             heldout_english_nll=total/nt,heldout_tokens=nt)
    emit(out);return out
def compare(a,b,seed):
    diffs=[int(a[k])-int(b[k]) for k in a];wins=diffs.count(1);losses=diffs.count(-1);n=wins+losses
    p=min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n) if n else 1.
    rng=random.Random(seed);bs=sorted(sum(rng.choice(diffs) for _ in diffs)/len(diffs) for _ in range(2000))
    return dict(wins=wins,losses=losses,exact_p=p,mean_delta=sum(diffs)/len(diffs),paired_bootstrap_ci95=[bs[50],bs[1949]])
def main(root,checkpoint,out,seed):
    torch.set_num_threads(2);torch.manual_seed(seed)
    rows,source_sha=sources(root)
    b=load_checkpoint(checkpoint,expected_checkpoint_sha256=PIN,load_training_state=False)
    m,tok=b["model"],b["tokenizer"];m.eval();m.requires_grad_(False)
    assert b["metadata"]["training_steps"]==60144 and m.parameter_count()==49994832 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    plan=make_plan(seed,tok,rows);out.mkdir(parents=True,exist_ok=False)
    plan_file=out/"plan.json";plan_file.write_text(json.dumps(plan,sort_keys=True,indent=2)+"\n")
    original_hash=parameter_hash(m);frozen=frozen_hash(m)
    params=list(m.blocks[-1].parameters());original=[p.detach().clone() for p in params]
    assert sum(p.numel() for p in params)>0
    language=[json.loads(l)["text"] for l in (root/"evidence/zeref-english-001/clarity-heldout.jsonl").read_text().splitlines()][:8]
    # Cache the exact frozen prefix activations once. Both label assignments
    # are computed from the identical native graph before any update.
    support={}
    for j,r in enumerate(plan["items"][:N]):
        for f,q in enumerate(r["support"]):
            for w in (False,True):
                target=plan["items"][j^1]["token"] if w else r["token"]
                support[j,f,w]=capture(m,tok,q,[target,tok.eos_id])
    anchors={}
    for j in plan["anchor_ids"]:
        item=rows[j];targets=tok.encode(" "+item["assistant"],add_eos=True)[:2]
        assert len(targets)==2
        anchors[j]=capture(m,tok,item["user"],targets)
    e=0.;all_rows=list(support.values())+list(anchors.values())
    for i in range(0,len(all_rows),4):
        rr=all_rows[i:i+4];z=tail(m,batchify(rr));expected=torch.stack([r["actual"] for r in rr]);e=max(e,float((z-expected).abs().max()))
        assert torch.allclose(z,expected,atol=2e-4,rtol=2e-5),e
    with (out/"journal.jsonl").open("x") as f:
        prior="0"*64
        def emit(row):
            nonlocal prior
            row=dict(row,previous_sha256=prior);prior=sha(json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False).encode());row["entry_sha256"]=prior
            f.write(json.dumps(row,sort_keys=True,allow_nan=False)+"\n");f.flush()
        emit(dict(kind="start",seed=seed,pin=60144,checkpoint=PIN,parameter_count=m.parameter_count(),trainable=sum(p.numel() for p in params),
                  parent_parameter_hash=original_hash,frozen_hash=frozen,plan_sha256=sha(plan_file.read_bytes()),source_sha256=source_sha,
                  cached_tail_max_error=e,policy=plan["policy"],durable_writes=0))
        scores={"baseline":evaluate(m,tok,plan,language,emit,"baseline","initial")}
        for arm in ARMS:
            with torch.no_grad():
                for p,o in zip(params,original):p.copy_(o)
            assert parameter_hash(m)==original_hash
            for p in params:p.requires_grad_(True)
            opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.)
            for i,step in enumerate(plan["schedule"]):
                ss=[support[j,k,arm=="shuffled"] for j,k in step["items"]];aa=[anchors[j] for j in step["anchors"]]
                sb=batchify(ss);ab=batchify(aa);sz=tail(m,sb);az=tail(m,ab);ref=torch.stack([r["actual"] for r in aa])
                right=torch.tensor([plan["items"][j^1 if arm=="shuffled" else j]["token"] for j,_ in step["items"]])
                wrong=torch.tensor([plan["items"][j if arm=="shuffled" else j^1]["token"] for j,_ in step["items"]])
                assert torch.equal(right,sb[-1][:,0])
                margin=sz[torch.arange(len(ss)),0,right]-sz[torch.arange(len(ss)),0,wrong]
                teaching=ce(sz,sb[-1])+BIND*F.softplus(math.log(9.)-margin).mean()
                preserve=kl(az,ref)
                loss=(0. if arm=="zero" else 1.)*teaching+.25*ce(az,ab[-1])+ANCHOR_KL*preserve
                opt.zero_grad(set_to_none=True);loss.backward();g=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
                pre,delta,lim=cap(params,original)
                emit(dict(kind="update",arm=arm,phase="acquisition",i=i+1,teacher_rows=step["items"],anchor_rows=step["anchors"],
                          teacher_gradient_weight=0. if arm=="zero" else 1.,teacher_loss=float(teaching.detach()),anchor_kl=float(preserve.detach()),
                          gradient_norm=g,uncapped_delta=pre,applied_delta=delta,cap=lim,durable_writes=0))
            scores[arm]={"immediate":evaluate(m,tok,plan,language,emit,arm,"immediate")}
            for i,ids in enumerate(plan["wash"]):
                aa=[anchors[j] for j in ids];ab=batchify(aa);az=tail(m,ab);ref=torch.stack([r["actual"] for r in aa]);preserve=kl(az,ref)
                loss=ce(az,ab[-1])+ANCHOR_KL*preserve
                opt.zero_grad(set_to_none=True);loss.backward();g=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
                pre,delta,lim=cap(params,original)
                emit(dict(kind="update",arm=arm,phase="wash",i=i+1,teacher_rows=[],anchor_rows=ids,teacher_gradient_weight=0.,
                          anchor_kl=float(preserve.detach()),gradient_norm=g,uncapped_delta=pre,applied_delta=delta,cap=lim,durable_writes=0))
            scores[arm]["delayed"]=evaluate(m,tok,plan,language,emit,arm,"after_64")
            assert frozen_hash(m)==frozen
            scores[arm]["parameter_sha256"]=parameter_hash(m)
            for p in params:p.requires_grad_(False)
            del opt
        with torch.no_grad():
            for p,o in zip(params,original):p.copy_(o)
        assert parameter_hash(m)==original_hash
        comparisons={}
        for stage in ("immediate","delayed"):
            comparisons[stage]={arm:compare(scores["authentic"][stage]["both"],scores[arm][stage]["both"],seed) for arm in ("shuffled","zero")}
        summary=dict(kind="summary",seed=seed,scores=scores,comparisons=comparisons,restored_exact=True,
                     optimizer_updates_per_arm=STEPS+WASH,production_routed=False,durable_writes=0)
        emit(summary)
    (out/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps(summary,sort_keys=True,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--checkpoint",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--seed",type=int,required=True)
    a=p.parse_args();main(a.root,a.checkpoint,a.out,a.seed)
