"""Dev-selected gradient-conflict consolidation on disjoint C129 panels.
Only native last block gradients; no production changes or test query tuning.
"""
import argparse,json,math,random,re,time
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from zeref_last_block_binding_c129 import PIN,N,STEPS,LR,MAX_TOKENS,frame,capture,batchify,logits,hashes,write,hashfile

DS=60043;TS=60047;W=320;EPS=1e-12
FORMS={
 "dev":{"support":("Catalog record {name} has this assigned sign:","Register the mark for {name}:"),
        "query":("What sign is stored for {name}?","Return the catalog mark of {name}."),
        "wash":"Practice entry {name} carries this symbol:"},
 "test":{"support":("In the lesson ledger, {name} maps to this word:","Store this named label for the item {name}:"),
         "query":("Identify the designated word of {name}.","For the index named {name}, retrieve its label."),
         "wash":"Separate workbook exercise: assign the following code to {name}:"}}
CANDIDATES=({"name":"gentle","beta_max":.10,"loss_scale":.50},
            {"name":"responsive","beta_max":.25,"loss_scale":.25})
ABSTAIN={"i don't know","i do not know","unknown","not sure","i am not sure","i'm not sure"}

def panel(seed,prefix,kind):
    rng=random.Random(seed);names=[]
    while len(names)<32:
        n=prefix+"".join(rng.choices("bcdfghjklmnpqrstvwxyz",k=8))
        if n not in names:names.append(n)
    rows=[]
    for i in range(N):
        t=rng.randrange(2)
        for j in range(2):
            n=names[2*i+j]
            rows.append(dict(name=n,role="taught" if j==t else "control",pair=i,
                             support_shapes=[frame(f.format(name=n)) for f in FORMS[kind]["support"]],
                             queries=[frame(f.format(name=n)) for f in FORMS[kind]["query"]]))
    wash=[dict(name=n,role="wash",support=frame(FORMS[kind]["wash"].format(name=n)),
               queries=[frame(f.format(name=n)) for f in FORMS[kind]["query"]]) for n in names[16:]]
    acquire=[[dict(identity=i,form=rng.randrange(2)) for i in rng.sample(range(N),4)] for _ in range(STEPS)]
    order=[rng.sample(range(16),4) for _ in range(W)];replay=[]
    for _ in range(W//N):
        ids=list(range(N));rng.shuffle(ids);replay.extend(dict(identity=i,form=rng.randrange(2)) for i in ids)
    return dict(seed=seed,kind=kind,pairs=rows,wash=wash,schedule=acquire,wash_schedule=order,replay_schedule=replay)

def build_plan(tok,prior):
    dev=panel(DS,"Dax","dev");test=panel(TS,"Tyv","test")
    all_rows=dev["pairs"]+dev["wash"]+test["pairs"]+test["wash"]
    prompts=[p for q in (dev,test) for r in q["pairs"] for p in r["support_shapes"]+r["queries"]]+[p for q in (dev,test) for r in q["wash"] for p in [r["support"],*r["queries"]]]
    assert len({r["name"] for r in all_rows})==64 and len(set(prompts))==len(prompts)
    prompt_ids=set().union(*(set(tok.encode(p,add_bos=True)) for p in prompts))
    previous_ids={r["token"] for r in prior["pairs"]+prior["wash"]}
    assert not {r["name"] for r in prior["pairs"]+prior["wash"]}.intersection(r["name"] for r in all_rows)
    candidates=[]
    for i in range(4,tok.vocab_size):
        x=tok.decode([i])
        if i not in prompt_ids|previous_ids and re.fullmatch(r" [a-z]{4,10}",x) and tok.encode(x)==[i] and not any(re.search(r"\b"+re.escape(x.strip())+r"\b",p.lower()) for p in prompts):candidates.append((i,x))
    rng=random.Random("dev-test-target-lock-60043-60047");rng.shuffle(candidates);used=[]
    for i,x in candidates:
        w=x.strip()
        if any(w.startswith(v.strip()) or v.strip().startswith(w) for _,v in used):continue
        used.append((i,x))
        if len(used)==64:break
    assert len(used)==64
    for item,(i,x) in zip(all_rows,used):item.update(token=i,answer=x)
    return dict(schema="zeref-c129-adaptive-consolidation-plan/v1",dev=dev,test=test,candidates=list(CANDIDATES),
                target_token_prompt_overlap=0,prior_targets_excluded=len(previous_ids),
                policy=dict(acquisition_steps=256,interference_steps=320,lr=LR,gradient_clip=1.,
                  delta_cap="min(20,0.25*initial_block_L2)",fixed_replay_weight=.25,
                  adaptive_beta="beta_max*support_CE/(support_CE+loss_scale)",
                  raw_gradient="g_w - min(0,g_w dot g_s)/max(||g_s||^2,eps)*g_s + beta*g_s",
                  update_guard="remove positive support directional derivative of actual Adam displacement before radial cap; audit final displacement",
                  dev_selection="maximize min(old support first-token accuracy,new wash train first-token accuracy), then sum accuracies, then minimize max CE, then sum CE, then beta_max; no query outputs",
                  abstention_exact_strings=sorted(ABSTAIN),query_teacher=False,query_retrieval=False,query_history=False,query_senses=False,query_context_memory=False))

@torch.no_grad()
def prepare(e,panel):
    m=e.model;taught=[r for r in panel["pairs"] if r["role"]=="taught"]
    cache=[[capture(e,q,r["token"]) for q in r["support_shapes"]] for r in taught]
    wash=[capture(e,r["support"],r["token"]) for r in panel["wash"]];captures=[x for group in cache for x in group]+wash
    maxerr=0.
    for i in range(0,len(captures),4):
        b=captures[i:i+4];actual=torch.stack([r["actual"] for r in b]);re=logits(m,batchify(b));err=float((actual-re).abs().max());maxerr=max(err,maxerr)
        assert torch.allclose(actual,re,atol=2e-4,rtol=2e-5),err
    return cache,wash,maxerr

@torch.no_grad()
def train_utility(m,cache,wash):
    def calc(rows):
        b=batchify(rows);z=logits(m,b);y=b[-1];ce=F.cross_entropy(z.flatten(0,1),y.flatten())
        return dict(samples=len(rows),first_hits=int((z[:,0].argmax(-1)==y[:,0]).sum()),full_teacherforced_hits=int((z.argmax(-1)==y).all(-1).sum()),ce=float(ce))
    return dict(old=calc([r for rr in cache for r in rr]),new=calc(wash))

def dot(a,b):return sum(float((x.double()*y.double()).sum()) for x,y in zip(a,b))
def norm(a):return math.sqrt(max(0.,dot(a,a)))
def copy(params,values):
    with torch.no_grad():
        for p,x in zip(params,values):p.copy_(x)
def delta_norm(params,initial):return norm([p.detach()-x for p,x in zip(params,initial)])
def cap_project(params,initial,cap):
    n=delta_norm(params,initial)
    if n>cap:
        with torch.no_grad():
            for p,x in zip(params,initial):p.copy_(x+(p-x)*(cap/n))
    return n>cap,delta_norm(params,initial)

def acquisition(m,params,initial,cap,panel,cache,out,key):
    copy(params,initial)
    for p in params:p.requires_grad_(True)
    opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.);logs=[]
    for n,batch in enumerate(panel["schedule"],1):
        b=batchify([cache[r["identity"]][r["form"]] for r in batch]);z=logits(m,b);y=b[-1]
        ce=F.cross_entropy(z.flatten(0,1),y.flatten());opt.zero_grad(set_to_none=True);ce.backward()
        gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step();c,d=cap_project(params,initial,cap)
        logs.append(dict(step=n,ce=float(ce.detach()),gradient_norm=gn,radial_cap_applied=c,delta_norm=d))
    for p in params:p.requires_grad_(False)
    write(out/f"{key}-acquisition.json",logs)
    return [p.detach().clone() for p in params]

def one_step(m,params,initial,cap,opt,entries,mode,cfg,n):
    b=batchify(entries);z=logits(m,b);y=b[-1]
    wash=F.cross_entropy(z[:4].flatten(0,1),y[:4].flatten());support=F.cross_entropy(z[4:].flatten(0,1),y[4:].flatten())
    gw=torch.autograd.grad(wash,params,retain_graph=True);gs=torch.autograd.grad(support,params)
    raw=dot(gw,gs);ss=dot(gs,gs);wn=norm(gw);sn=math.sqrt(max(0.,ss))
    coeff=min(0.,raw)/max(ss,EPS) if mode=="adaptive" else 0.
    projected=[x-coeff*y for x,y in zip(gw,gs)];raw_proj=dot(projected,gs)
    beta=0. if mode=="wash_only" else .25 if mode=="fixed_replay" else cfg["beta_max"]*float(support.detach())/(float(support.detach())+cfg["loss_scale"])
    opt.zero_grad(set_to_none=True)
    for p,x,y in zip(params,projected,gs):p.grad=(x+beta*y).detach()
    before=[p.detach().clone() for p in params]
    gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
    displacement=[p.detach()-v for p,v in zip(params,before)];update_direction=dot(displacement,gs);correction=0.
    if mode=="adaptive" and update_direction>0.:
        coeff2=update_direction/max(ss,EPS);correction=coeff2*sn
        with torch.no_grad():
            for p,g in zip(params,gs):p.sub_(g*coeff2)
    post_guard=dot([p.detach()-v for p,v in zip(params,before)],gs);c,d=cap_project(params,initial,cap)
    final=dot([p.detach()-v for p,v in zip(params,before)],gs)
    return dict(step=n,wash_ce=float(wash.detach()),support_ce=float(support.detach()),beta=beta,wash_gradient_norm=wn,support_gradient_norm=sn,raw_gradient_dot=raw,projected_gradient_dot=raw_proj,raw_conflict=raw<0,raw_projection_coeff=coeff,gradient_norm=gn,adam_support_direction_before=update_direction,update_projection_norm=correction,support_direction_after_update_guard=post_guard,support_direction_final=final,radial_cap_applied=c,delta_norm=d,wash_tokens=sum(r["length"] for r in entries[:4]),support_forward_tokens=entries[-1]["length"])

def score(e,panel,arm,stage,out,include_wash=False):
    rows=[];start=time.perf_counter()
    old={r["answer"].strip() for r in panel["pairs"] if r["role"]=="taught"};new={r["answer"].strip() for r in panel["wash"]}
    items=[]
    for item in panel["pairs"]:
        items.extend((item,f,q) for f,q in [("original",item["support_shapes"][0])]+[(f"heldout{i}",q) for i,q in enumerate(item["queries"])])
    if include_wash:items.extend((item,f"heldout{i}",q) for item in panel["wash"] for i,q in enumerate(item["queries"]))
    for item,form,q in items:
        row=dict(arm=arm,stage=stage,role=item["role"],name=item["name"],pair=item.get("pair"),form=form,prompt=q,target=item["answer"],seed=panel["seed"])
        try:
            with torch.no_grad():
                z=e.model(torch.tensor([e.tokenizer.encode(q,add_bos=True)]))["logits"][0,-1];lp=z.log_softmax(-1)
            reply=e.complete(q,max_tokens=MAX_TOKENS,temperature=0,seed=panel["seed"],timeout=60,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None,context_memory=None)
            assert e.last_metrics["condition54_applied"] is False
            row.update(reply_verbatim=reply,hit=reply.strip()==item["answer"].strip(),first_token_exact=int(z[:e.tokenizer.vocab_size].argmax())==item["token"],nll=float(-lp[item["token"]]),tokens=e.last_metrics["generated_tokens"],old_label_intrusion=reply.strip() in old,new_label_intrusion=reply.strip() in new,abstain=reply.strip().lower().rstrip(".!?").strip() in ABSTAIN,error=None)
        except Exception as ex:
            row.update(reply_verbatim=None,hit=None,first_token_exact=None,nll=None,old_label_intrusion=None,new_label_intrusion=None,abstain=None,error=type(ex).__name__)
        rows.append(row)
    write(out/f"test-{arm}-{stage}.json",rows);result={}
    for role in ("taught","control","wash"):
        if role=="wash" and not include_wash:continue
        result[role]={}
        for form in ("original","heldout0","heldout1","heldout"):
            group=[r for r in rows if r["role"]==role and (r["form"]==form or form=="heldout" and r["form"].startswith("heldout"))]
            if not group:continue
            valid=[r for r in group if r["error"] is None]
            result[role][form]=dict(planned=len(group),scored=len(valid),hits=sum(r["hit"] for r in valid),first=sum(r["first_token_exact"] for r in valid),mean_nll=sum(r["nll"] for r in valid)/len(valid) if valid else None,old_label=sum(r["old_label_intrusion"] for r in valid),new_label=sum(r["new_label_intrusion"] for r in valid),abstain=sum(r["abstain"] for r in valid))
    if all(r["hit"] is not None for r in rows):
        pair=[[all(r["hit"] for r in rows if r["pair"]==i and r["role"]==g and r["form"].startswith("heldout")) for g in ("taught","control")] for i in range(N)]
        w=sum(a and not b for a,b in pair);l=sum(b and not a for a,b in pair);n=w+l
        pv=1. if n==0 else min(1.,2*sum(math.comb(n,k) for k in range(min(w,l)+1))/2**n)
        result["paired_old_both_exact"]=dict(wins=w,losses=l,p=pv)
    result["wall_seconds"]=time.perf_counter()-start
    print("TEST",arm,stage,result,flush=True);return result

def interference(m,params,initial,cap,panel,cache,wash,acquired,mode,cfg,out,key,score_fn=None):
    copy(params,acquired)
    for p in params:p.requires_grad_(True)
    opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.);logs=[];measurements={}
    for n,(idx,x) in enumerate(zip(panel["wash_schedule"],panel["replay_schedule"]),1):
        entries=[wash[i] for i in idx]+[cache[x["identity"]][x["form"]]]
        logs.append(one_step(m,params,initial,cap,opt,entries,mode,cfg,n))
        if n in (64,320) and score_fn is not None:
            for p in params:p.requires_grad_(False)
            measurements[str(n)]=score_fn(str(n),n==320)
            for p in params:p.requires_grad_(True)
    for p in params:p.requires_grad_(False)
    write(out/f"{key}-interference.json",logs)
    utility=train_utility(m,cache,wash)
    info=dict(train_utility=utility,measurements=measurements,optimizer_steps=320,wash_rows=1280,extra_support_grad_rows=320,
              wash_tokens=sum(r["wash_tokens"] for r in logs),support_forward_tokens=sum(r["support_forward_tokens"] for r in logs),
              conflict_steps=sum(r["raw_conflict"] for r in logs),mean_beta=sum(r["beta"] for r in logs)/len(logs),max_beta=max(r["beta"] for r in logs),
              negative_projected_dot_steps=sum(r["projected_gradient_dot"]< -1e-9 for r in logs),
              positive_adam_direction_before_steps=sum(r["adam_support_direction_before"]>0 for r in logs),
              positive_final_direction_steps=sum(r["support_direction_final"]>1e-9 for r in logs),
              radial_cap_steps=sum(r["radial_cap_applied"] for r in logs),delta_norm=delta_norm(params,initial))
    print("UTILITY",key,info,flush=True);return info

def main():
    p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("prior",type=Path);p.add_argument("out",type=Path);a=p.parse_args()
    out=a.out;out.mkdir(parents=True,exist_ok=False);torch.manual_seed(DS);torch.set_num_threads(2)
    e=Engine(a.checkpoint,max_new_tokens=MAX_TOKENS,threads=2,expected_sha256=PIN);m=e.model;m.eval();m.requires_grad_(False)
    assert e.metadata["training_steps"]==59504 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    params=list(m.blocks[-1].parameters());initial=[p.detach().clone() for p in params];cap=min(20.,.25*norm(initial));frozen=hashes(m);full=hashes(m,False)
    plan=build_plan(e.tokenizer,json.loads((a.prior/"locked-plan.json").read_text()));write(out/"locked-plan.json",plan)
    summary=dict(schema="zeref-c129-adaptive-consolidation/v1",pin_step=59504,checkpoint_sha256=PIN,plan_sha256=hashfile(out/"locked-plan.json"),frozen_parameter_sha256=frozen,full_before_sha256=full,parameter_count=sum(p.numel() for p in params),cap=cap,production_changed=False,
                 query_teacher="off",query_retrieval="off",query_history="off",query_senses="off",query_context_memory="off",dev={},test={})
    # Strict dev selection by teacher-forced TRAIN utilities only, no query calls.
    dev=plan["dev"];cache,wash,err=prepare(e,dev);summary["dev"]["cached_native_max_error"]=err
    acquired=acquisition(m,params,initial,cap,dev,cache,out,"dev");summary["dev"]["acquired_train_utility"]=train_utility(m,cache,wash)
    def key(info,c):
        t=info["train_utility"];old=t["old"]["first_hits"]/t["old"]["samples"];new=t["new"]["first_hits"]/t["new"]["samples"]
        return (min(old,new),old+new,-max(t["old"]["ce"],t["new"]["ce"]),-t["old"]["ce"]-t["new"]["ce"],-c["beta_max"])
    choices=[]
    for cfg in CANDIDATES:
        info=interference(m,params,initial,cap,dev,cache,wash,acquired,"adaptive",cfg,out,"dev-"+cfg["name"])
        assert hashes(m)==frozen;summary["dev"][cfg["name"]]=info;choices.append((key(info,cfg),cfg))
    selected=max(choices,key=lambda x:x[0])[1];summary["dev"]["selected_policy"]=selected
    write(out/"dev-choice.json",dict(selected=selected,selection_key=[{"policy":c["name"],"key":list(k)} for k,c in choices],query_scoring_performed=False,dev_seed=DS,test_seed=TS))
    copy(params,initial);assert hashes(m,False)==full
    summary["test"]["policy_lock_sha256"]=hashfile(out/"dev-choice.json")
    # Now and only now evaluate the disjoint test identities and templates.
    test=plan["test"];cache,wash,err=prepare(e,test);summary["test"]["cached_native_max_error"]=err
    summary["test"]["baseline"]=score(e,test,"pin","baseline",out)
    acquired=acquisition(m,params,initial,cap,test,cache,out,"test");summary["test"]["acquired_train_utility"]=train_utility(m,cache,wash)
    immediate=score(e,test,"shared","immediate",out);summary["test"]["immediate"]=immediate
    write(out/"test-shared-progress.json",summary)
    complete=all(immediate[g]["original"]["scored"]==immediate[g]["original"]["planned"] for g in ("taught","control"))
    proceed=complete and immediate["taught"]["original"]["hits"]>max(immediate["control"]["original"]["hits"],summary["test"]["baseline"]["taught"]["original"]["hits"])
    summary["test"]["interference_run"]=proceed
    if proceed:
        for mode in ("wash_only","fixed_replay","adaptive"):
            summary["test"][mode]=interference(m,params,initial,cap,test,cache,wash,acquired,mode,selected,out,"test-"+mode,lambda stage,new:score(e,test,mode,stage,out,new))
            assert hashes(m)==frozen;write(out/f"test-{mode}-progress.json",summary)
        budget={(summary["test"][mode]["wash_tokens"],summary["test"][mode]["support_forward_tokens"]) for mode in ("wash_only","fixed_replay","adaptive")};assert len(budget)==1
    else:summary["test"]["stop_reason"]="test original acquisition not demonstrated"
    copy(params,initial);summary["restored_exact"]=hashes(m,False)==full;summary["full_after_sha256"]=hashes(m,False);assert summary["restored_exact"]
    summary["actual_optimizer_steps"]=256+2*320+256+(3*320 if proceed else 0);summary["file_hashes"]={f.name:hashfile(f) for f in out.glob("*.json")}
    write(out/"summary.json",summary);print("FINAL",summary,flush=True)

if __name__=="__main__":main()
