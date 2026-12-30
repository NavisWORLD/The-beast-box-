"""Finite last1 vs last2 native capacity diagnostic; dev chooses cap on TRAIN utility."""
import argparse,hashlib,json,math,random,re,time,sys
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
import zeref_adaptive_consolidation_c129 as A
from zeref_last_block_binding_c129 import PIN,N,STEPS,LR,MAX_TOKENS,frame,batchify,write,hashfile

DS=60061;TS=60067;DEV_W=160;TEST_W=320;RATIOS=(.25,.50);REPLAY=.25
A.FORMS={
 "dev":{"support":("The inventory teaches this value for subject {name}:","Associate this designation with entry {name}:"),
        "query":("What value was stored for {name}?","Give the designation for subject {name}."),
        "wash":"Another training object {name} has this assigned symbol:"},
 "test":{"support":("A class example names {name} using this token:","Learn the secret marker for catalog item {name}:"),
         "query":("Retrieve the label assigned to item {name}.","What marker identifies {name} in the example?"),
         "wash":"On a separate study sheet, the value of record {name} is:"}}
def plan_for(tok,priors):
    dev=A.panel(DS,"Niv","dev");test=A.panel(TS,"Kav","test")
    rows=dev["pairs"]+dev["wash"]+test["pairs"]+test["wash"];prompts=[p for q in (dev,test) for r in q["pairs"] for p in r["support_shapes"]+r["queries"]]+[p for q in (dev,test) for r in q["wash"] for p in [r["support"],*r["queries"]]]
    assert len({r["name"] for r in rows})==64 and len(set(prompts))==len(prompts)
    ids=set().union(*(set(tok.encode(p,add_bos=True)) for p in prompts));old={r["token"] for r in priors}
    assert not {r["name"] for r in priors}.intersection(r["name"] for r in rows)
    candidates=[]
    for i in range(4,tok.vocab_size):
        x=tok.decode([i])
        if i not in ids|old and re.fullmatch(r" [a-z]{4,10}",x) and tok.encode(x)==[i] and not any(re.search(r"\b"+re.escape(x.strip())+r"\b",p.lower()) for p in prompts):candidates.append((i,x))
    rng=random.Random("capacity-dev-test-target-lock-60061-60067");rng.shuffle(candidates);used=[]
    for i,x in candidates:
        w=x.strip()
        if any(w.startswith(v.strip()) or v.strip().startswith(w) for _,v in used):continue
        used.append((i,x))
        if len(used)==64:break
    assert len(used)==64
    for r,(i,x) in zip(rows,used):r.update(token=i,answer=x)
    return dict(schema="zeref-c129-capacity-plan/v1",dev=dev,test=test,prior_target_ids_excluded=sorted(old),
                policy=dict(acquisition_steps=256,dev_interference_steps=DEV_W,test_interference_steps=TEST_W,
                            acquisition_cap_ratio=.25,interference_cap_ratios=list(RATIOS),cap="each active native block min(20,ratio*initial_block_L2)",lr=LR,replay_weight=REPLAY,
                            dev_selection="per depth maximize min(old,new train full teacher-forced exact rate), then sum, then minimize max CE and sum CE, then smaller cap; qualify if both old/new TRAIN full exact >=13/16; no query scoring until selected",
                            query_teacher=False,query_retrieval=False,query_history=False,query_senses=False,query_context_memory=False,
                            abstention_exact_strings=sorted(A.ABSTAIN)))

def paramhash(m,excluded=()):
    h=hashlib.sha256()
    for name,p in m.named_parameters():
        if any(name.startswith(f"blocks.{i}.") for i in excluded):continue
        h.update(name.encode()+b"\0");h.update(p.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()

@torch.no_grad()
def capture_both(e,prompt,target):
    m=e.model;ids=torch.tensor([e.tokenizer.encode(prompt,add_bos=True)+[target]]);seen={}
    hs=[]
    for i in (44,45):
        hs.append(m.blocks[i].register_forward_pre_hook(lambda mod,args,i=i:seen.update({i:tuple(x.detach().clone() for x in args[:3])})))
    try:actual=m(ids)["logits"][0,-2:].detach()
    finally:
        for h in hs:h.remove()
    assert set(seen)=={44,45}
    return {depth:dict(h=seen[46-depth][0][0],s=seen[46-depth][1][0],length=ids.shape[1],
                       y=torch.tensor([target,e.tokenizer.eos_id]),actual=actual) for depth in (1,2)}

def native_tail(m,b,depth):
    h,s,mask,lengths,y=b
    for block in m.blocks[-depth:]:h,s,*_=block(h,s,mask)
    h,*_=m.hebbian(h)
    end=h[torch.arange(len(lengths))[:,None],lengths[:,None]+torch.tensor([-2,-1])]
    return m.norm(end)@m.token.weight.T

@torch.no_grad()
def prepare(e,panel):
    taught=[r for r in panel["pairs"] if r["role"]=="taught"]
    captures=[[capture_both(e,q,r["token"]) for q in r["support_shapes"]] for r in taught]
    washers=[capture_both(e,r["support"],r["token"]) for r in panel["wash"]]
    results={}
    for depth in (1,2):
        cache=[[x[depth] for x in group] for group in captures];wash=[x[depth] for x in washers]
        all_rows=[x for group in cache for x in group]+wash;err=0.
        for i in range(0,len(all_rows),4):
            b=all_rows[i:i+4];native=torch.stack([x["actual"] for x in b]);other=native_tail(e.model,batchify(b),depth)
            er=float((native-other).abs().max());err=max(err,er);assert torch.allclose(native,other,atol=2e-4,rtol=2e-5),er
        results[depth]=(cache,wash,err)
    return results

def copy(values,params):
    with torch.no_grad():
        for x,p in zip(values,params):p.copy_(x)

def cap_block(params,initial,ratio):
    R=min(20.,ratio*math.sqrt(sum(float(x.double().square().sum()) for x in initial)))
    delta=math.sqrt(sum(float((p.detach()-x).double().square().sum()) for p,x in zip(params,initial)))
    if delta>R:
        with torch.no_grad():
            for p,x in zip(params,initial):p.copy_(x+(p-x)*(R/delta))
    final=math.sqrt(sum(float((p.detach()-x).double().square().sum()) for p,x in zip(params,initial)))
    assert final<=R+2e-5
    return dict(cap=R,delta=final,clipped=delta>R)

@torch.no_grad()
def utility(m,cache,wash,depth):
    def calc(rows):
        b=batchify(rows);z=native_tail(m,b,depth);y=b[-1]
        ce=F.cross_entropy(z.flatten(0,1),y.flatten())
        return dict(samples=len(rows),first_hits=int((z[:,0].argmax(-1)==y[:,0]).sum()),full_teacherforced_hits=int((z.argmax(-1)==y).all(-1).sum()),ce=float(ce))
    return dict(old=calc([x for rr in cache for x in rr]),new=calc(wash))

def fit(m,active,anchors,panel,cache,wash,depth,ratio,out,key,stage,steps):
    params=[p for group in active for p in group]
    for p in params:p.requires_grad_(True)
    opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.);journal=[];t0=time.perf_counter()
    for j in range(steps):
        if stage=="acquisition":
            rows=[cache[r["identity"]][r["form"]] for r in panel["schedule"][j]];b=batchify(rows);z=native_tail(m,b,depth);y=b[-1]
            ce=F.cross_entropy(z.flatten(0,1),y.flatten());loss=ce;rep=None;wash_tokens=0;support_tokens=sum(r["length"] for r in rows)
        else:
            x=panel["replay_schedule"][j];rows=[wash[i] for i in panel["wash_schedule"][j]]+[cache[x["identity"]][x["form"]]]
            b=batchify(rows);z=native_tail(m,b,depth);y=b[-1]
            ce=F.cross_entropy(z[:4].flatten(0,1),y[:4].flatten());rep=F.cross_entropy(z[4:].flatten(0,1),y[4:].flatten());loss=ce+REPLAY*rep
            wash_tokens=sum(r["length"] for r in rows[:4]);support_tokens=rows[-1]["length"]
        opt.zero_grad(set_to_none=True);loss.backward()
        g=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
        caps=[cap_block(ps,x,ratio) for ps,x in zip(active,anchors)]
        journal.append(dict(step=j+1,ce=float(ce.detach()),replay_ce=float(rep.detach()) if rep is not None else None,gradient_norm=g,blocks=caps,wash_tokens=wash_tokens,support_tokens=support_tokens,padded_positions=int(b[0].shape[0]*b[0].shape[1])))
    for p in params:p.requires_grad_(False)
    write(out/f"{key}.json",journal)
    return dict(steps=steps,wall_seconds=time.perf_counter()-t0,wash_tokens=sum(r["wash_tokens"] for r in journal),support_tokens=sum(r["support_tokens"] for r in journal),padded_positions=sum(r["padded_positions"] for r in journal),
                clipped_steps=[sum(r["blocks"][i]["clipped"] for r in journal) for i in range(depth)],final_blocks=journal[-1]["blocks"],train_utility=utility(m,cache,wash,depth))

def dev_key(info,ratio):
    u=info["train_utility"];old=u["old"]["full_teacherforced_hits"]/u["old"]["samples"];new=u["new"]["full_teacherforced_hits"]/u["new"]["samples"]
    return (min(old,new),old+new,-max(u["old"]["ce"],u["new"]["ce"]),-u["old"]["ce"]-u["new"]["ce"],-ratio)
def qualified(info):return all(info["train_utility"][g]["full_teacherforced_hits"]>=13 for g in ("old","new"))

@torch.no_grad()
def english_nll(e,rows):
    # Same public 64-token fixed English clarity measure as existing report-only script.
    nll=0.;n=0;groups={}
    for kind in sorted({r.get("kind","all") for r in rows}):
        ids=[e.tokenizer.encode(r["text"],add_bos=True,add_eos=False)[:65] for r in rows if r.get("kind","all")==kind]
        ids=[r for r in ids if len(r)==65]
        if not ids:continue
        x=torch.tensor([r[:-1] for r in ids]);y=torch.tensor([r[1:] for r in ids])
        val=float(e.model(x,targets=y)["loss"]);nll+=val*y.numel();n+=y.numel();groups[kind]=dict(nll=val,tokens=y.numel())
    assert n>0
    return dict(mean_nll=nll/n,predicted_tokens=n,by_kind=groups)

def main():
    q=argparse.ArgumentParser();q.add_argument("checkpoint");q.add_argument("prior_last",type=Path);q.add_argument("prior_adaptive",type=Path);q.add_argument("prior_intersection",type=Path);q.add_argument("english",type=Path);q.add_argument("out",type=Path);a=q.parse_args()
    out=a.out;out.mkdir(parents=True,exist_ok=False);torch.manual_seed(DS);torch.set_num_threads(2)
    e=Engine(a.checkpoint,max_new_tokens=MAX_TOKENS,threads=2,expected_sha256=PIN);m=e.model;m.eval();m.requires_grad_(False)
    assert e.metadata["training_steps"]==59504 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    original=[list(m.blocks[i].parameters()) for i in (44,45)];anchors=[[p.detach().clone() for p in ps] for ps in original];full=paramhash(m)
    def reset():
        for vals,params in zip(anchors,original):copy(vals,params)
        assert paramhash(m)==full
    old=json.loads((a.prior_last/"locked-plan.json").read_text());ad=json.loads((a.prior_adaptive/"locked-plan.json").read_text());inter=json.loads((a.prior_intersection/"locked-plan.json").read_text())
    priors=old["pairs"]+old["wash"]+ad["dev"]["pairs"]+ad["dev"]["wash"]+ad["test"]["pairs"]+ad["test"]["wash"]+inter["dev"]["pairs"]+inter["dev"]["wash"]+inter["test"]["pairs"]+inter["test"]["wash"]
    plan=plan_for(e.tokenizer,priors);write(out/"locked-plan.json",plan)
    blockinfo={}
    for depth in (1,2):
        ps=original[-depth:]
        linear=sum(v.in_features*v.out_features for block in m.blocks[-depth:] for v in block.modules() if isinstance(v,torch.nn.Linear))
        blockinfo[str(depth)]=dict(native_block_indices=list(range(46-depth,46)),trainable_parameters=sum(p.numel() for group in ps for p in group),
                                  block_linear_weight_MAC_per_token=linear,block_norms=[math.sqrt(sum(float(x.double().square().sum()) for x in group)) for group in anchors[-depth:]])
    summary=dict(schema="zeref-c129-native-capacity-diagnostic/v1",pin_step=59504,checkpoint_sha256=PIN,plan_sha256=hashfile(out/"locked-plan.json"),full_before_sha256=full,production_changed=False,blockinfo=blockinfo,
                 query_teacher="off",query_retrieval="off",query_history="off",query_senses="off",query_context_memory="off",dev={},test={},optimizer_steps_executed=0,
                 general_language_source=dict(path=str(a.english.name),sha256=hashfile(a.english),scope="existing public English clarity 64-token next-token NLL; not universal history disjoint proof; measurement only"),
                 compute_note="Matched optimizer steps and token schedules; last2 has more trainable parameters, attention/transition/linear operations and backward compute than last1. Linear weight MAC component only, not total MACs or measured compute-match.")
    dev=plan["dev"];captures=prepare(e,dev);choices={}
    for depth in (1,2):
        reset();cache,wash,err=captures[depth];active=original[-depth:];anc=anchors[-depth:]
        frozen=paramhash(m,tuple(range(46-depth,46)))
        acquired=fit(m,active,anc,dev,cache,wash,depth,.25,out,f"dev-last{depth}-acquisition","acquisition",256)
        summary["optimizer_steps_executed"]+=256
        saved=[[p.detach().clone() for p in ps] for ps in active]
        d=dict(cached_native_max_error=err,frozen_sha256=frozen,acquisition=acquired,candidates={})
        trials=[]
        for ratio in RATIOS:
            reset()
            for vals,ps in zip(saved,active):copy(vals,ps)
            assert paramhash(m,tuple(range(46-depth,46)))==frozen
            key=f"dev-last{depth}-cap{int(ratio*100)}"
            info=fit(m,active,anc,dev,cache,wash,depth,ratio,out,key,"interference",DEV_W)
            assert paramhash(m,tuple(range(46-depth,46)))==frozen
            summary["optimizer_steps_executed"]+=DEV_W
            d["candidates"][str(ratio)]=info;trials.append((dev_key(info,ratio),ratio))
            print("DEV",depth,ratio,info,flush=True)
        selected=max(trials,key=lambda x:x[0])[1];d["selected_ratio"]=selected;d["qualified"]=qualified(d["candidates"][str(selected)])
        d["selection_keys"]=[{"ratio":r,"key":list(k)} for k,r in trials];choices[depth]=selected
        summary["dev"][str(depth)]=d
        write(out/f"dev-last{depth}-progress.json",summary)
    reset()
    lock=dict(selected={str(d):r for d,r in choices.items()},qualified={str(d):summary["dev"][str(d)]["qualified"] for d in choices},
              query_scoring_performed=False,dev_seed=DS,test_seed=TS)
    write(out/"dev-choice.json",lock);summary["test"]["policy_lock_sha256"]=hashfile(out/"dev-choice.json")
    proceed=any(lock["qualified"].values());summary["test"]["run"]=proceed
    if proceed:
        test=plan["test"];captures=prepare(e,test);english=[json.loads(l) for l in a.english.read_text().splitlines() if l.strip()]
        summary["test"]["baseline"]=A.score(e,test,"pin","baseline",out)
        summary["test"]["english_baseline"]=english_nll(e,english)
        for depth in (1,2):
            reset();cache,wash,err=captures[depth];active=original[-depth:];anc=anchors[-depth:]
            frozen=paramhash(m,tuple(range(46-depth,46)))
            d=dict(selected_ratio=choices[depth],dev_qualified=lock["qualified"][str(depth)],cached_native_max_error=err,frozen_sha256=frozen)
            d["acquisition"]=fit(m,active,anc,test,cache,wash,depth,.25,out,f"test-last{depth}-acquisition","acquisition",256);summary["optimizer_steps_executed"]+=256
            d["immediate"]=A.score(e,test,f"last{depth}","immediate",out)
            d["english_immediate"]=english_nll(e,english)
            baseline=summary["test"]["baseline"];imm=d["immediate"]
            learned=all(imm[g]["original"]["scored"]==imm[g]["original"]["planned"] for g in ("taught","control")) and imm["taught"]["original"]["hits"]>max(imm["control"]["original"]["hits"],baseline["taught"]["original"]["hits"])
            d["interference_run"]=learned
            if learned:
                d["interference"]=fit(m,active,anc,test,cache,wash,depth,choices[depth],out,f"test-last{depth}-interference","interference",TEST_W);summary["optimizer_steps_executed"]+=TEST_W
                d["delayed"]=A.score(e,test,f"last{depth}","320",out,True);d["english_delayed"]=english_nll(e,english)
            else:d["stop_reason"]="no measurable original-form acquisition"
            assert paramhash(m,tuple(range(46-depth,46)))==frozen
            summary["test"][str(depth)]=d;write(out/f"test-last{depth}-progress.json",summary);print("TEST_END",depth,d,flush=True)
    else:summary["test"]["stop_reason"]="neither last1 nor last2 dev candidate qualified for both old/new train utility; no test query scored"
    reset();summary["full_after_sha256"]=paramhash(m);summary["restored_exact"]=summary["full_after_sha256"]==full;assert summary["restored_exact"]
    summary["file_hashes"]={f.name:hashfile(f) for f in out.glob("*.json")}
    write(out/"summary.json",summary);print("FINAL",summary,flush=True)
if __name__=="__main__":main()
