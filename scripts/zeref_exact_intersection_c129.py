"""Exact support halfspace / radial trust-ball intersection corrective.
Fresh disjoint dev/test panels. Reuses tested native last-block harness.
"""
import argparse,json,math,random,re,time
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
import zeref_adaptive_consolidation_c129 as A
from zeref_last_block_binding_c129 import PIN,N,STEPS,LR,MAX_TOKENS,frame,batchify,logits,hashes,write,hashfile

DS=60053;TS=60059
CANDIDATES=({"name":"hard-responsive","beta_max":.25,"loss_scale":.25,"slack_budget":0.,"slack_target":.5},
            {"name":"slack-gentle","beta_max":.10,"loss_scale":.5,"slack_budget":.05,"slack_target":.5})
SEQUENTIAL={"name":"previous-responsive","beta_max":.25,"loss_scale":.25}
ORIGINAL_STEP=A.one_step
A.FORMS={
 "dev":{"support":("The sample notebook assigns the marker to {name} as:","Save the key for training item {name}:"),
        "query":("Name the marker stored for {name}.","What key was given to entry {name}?"),
        "wash":"For a different exercise, write the designation of {name}:"},
 "test":{"support":("A lesson assigns this secret sign to identity {name}:","Record a learning association for subject {name}:"),
         "query":("Which learned sign should identify {name}?","Report the saved designation belonging to {name}."),
         "wash":"Separate practice card for {name}, label:"}}
def build_plan(tok,priors):
    dev=A.panel(DS,"Vaz","dev");test=A.panel(TS,"Qel","test")
    rows=dev["pairs"]+dev["wash"]+test["pairs"]+test["wash"]
    prompts=[p for q in (dev,test) for r in q["pairs"] for p in r["support_shapes"]+r["queries"]]+[p for q in (dev,test) for r in q["wash"] for p in [r["support"],*r["queries"]]]
    assert len({r["name"] for r in rows})==64 and len(set(prompts))==len(prompts)
    ids=set().union(*(set(tok.encode(p,add_bos=True)) for p in prompts));old_ids={r["token"] for r in priors}
    assert not {r["name"] for r in priors}.intersection(r["name"] for r in rows)
    candidates=[]
    for i in range(4,tok.vocab_size):
        x=tok.decode([i])
        if i not in ids|old_ids and re.fullmatch(r" [a-z]{4,10}",x) and tok.encode(x)==[i] and not any(re.search(r"\b"+re.escape(x.strip())+r"\b",p.lower()) for p in prompts):candidates.append((i,x))
    rng=random.Random("intersection-dev-test-target-lock-60053-60059");rng.shuffle(candidates);used=[]
    for i,x in candidates:
        w=x.strip()
        if any(w.startswith(v.strip()) or v.strip().startswith(w) for _,v in used):continue
        used.append((i,x))
        if len(used)==64:break
    assert len(used)==64
    for row,(i,x) in zip(rows,used):row.update(token=i,answer=x)
    return dict(schema="zeref-c129-intersection-plan/v1",dev=dev,test=test,candidates=list(CANDIDATES),
                sequential_reference=SEQUENTIAL,target_token_prompt_overlap=0,prior_target_ids_excluded=sorted(old_ids),
                policy=dict(acquisition_steps=256,interference_steps=320,lr=LR,gradient_clip=1.,delta_cap="min(20,0.25*initial_block_L2)",
                candidate_slack="min(slack_budget,0.1*max(0,slack_target-support_train_CE)); raw gradient projection only when slack=0",
                halfspace="g_s dot (theta_next-theta_previous) <= allowance; normal n=g_s/||g_s||; a=n dot x+allowance/||g_s||",
                projection="ball if feasible; else halfspace if inside ball; else plane-disk intersection exact Euclidean projection",
                numeric_tolerance_cap=2e-5,numeric_tolerance_support=2e-5,
                dev_selection="maximize min(old support train first accuracy,new wash train first accuracy), then sum, then minimize max CE then sum CE then beta_max; no query scores",
                abstention_exact_strings=sorted(A.ABSTAIN),query_teacher=False,query_retrieval=False,query_history=False,query_senses=False,query_context_memory=False))

def flatten(values):return torch.cat([v.detach().reshape(-1).double() for v in values])
def unflatten_copy(params,value):
    offset=0
    with torch.no_grad():
        for p in params:
            p.copy_(value[offset:offset+p.numel()].reshape_as(p).to(p));offset+=p.numel()
    assert offset==len(value)

def intersection(y,x,gs,R,allowance):
    """Exact Euclidean projection onto B(0,R) ∩ {g·(z-x)≤allowance}."""
    sn=float(gs.norm());yn=float(y.norm())
    ball=y*min(1.,R/max(yn,1e-30))
    if sn<=1e-12:return ball,"zero_support_gradient",0.
    n=gs/sn;a=float(n@x)+allowance/sn
    assert a>=-R-2e-5, (a,R)
    a=max(-R,a)
    by=float(n@ball)
    if by<=a:return ball,"ball",a
    h=y-(float(n@y)-a)*n
    if float(h.norm())<=R:return h,"halfspace",a
    tangent=y-float(n@y)*n
    disk=math.sqrt(max(0.,R*R-a*a))
    z=a*n+tangent*min(1.,disk/max(float(tangent.norm()),1e-30))
    assert float(z.norm())<=R+1e-10 and float(n@z)<=a+1e-10
    return z,"intersection",a

def geometry_tests():
    # Two active boundaries, slack, feasible ball, halfspace and zero gradient.
    cases=[([2.,2.],[0.,0.],[1.,0.],1.,0.),([2.,.2],[0.,0.],[1.,0.],1.,0.),
           ([.2,.1],[.1,0.],[-1.,0.],1.,0.),([2.,2.],[.1,0.],[1.,0.],1.,.2),
           ([2.,2.],[0.,0.],[0.,0.],1.,0.)]
    report=[]
    for y,x,g,R,allow in cases:
        y,x,g=[torch.tensor(r,dtype=torch.float64) for r in (y,x,g)]
        z,kind,a=intersection(y,x,g,R,allow)
        assert float(z.norm())<=R+1e-10 and float(g@(z-x))<=allow+1e-10
        report.append(dict(y=y.tolist(),x=x.tolist(),g=g.tolist(),R=R,allowance=allow,z=z.tolist(),case=kind,cap_norm=float(z.norm()),support_direction=float(g@(z-x))))
    return report

def one_step(m,params,initial,cap,opt,entries,mode,cfg,n):
    if mode in ("wash_only","sequential"):
        r=ORIGINAL_STEP(m,params,initial,cap,opt,entries,"wash_only" if mode=="wash_only" else "adaptive",SEQUENTIAL,n)
        r.update(support_direction_allowance=0.,support_direction_excess=max(0.,r["support_direction_final"]),projection_case="ball_only" if mode=="wash_only" else "sequential",cap_excess=max(0.,r["delta_norm"]-cap),joint_projection_error=None)
        return r
    b=batchify(entries);z=logits(m,b);y=b[-1]
    lw=F.cross_entropy(z[:4].flatten(0,1),y[:4].flatten());ls=F.cross_entropy(z[4:].flatten(0,1),y[4:].flatten())
    gw=torch.autograd.grad(lw,params,retain_graph=True);gs=torch.autograd.grad(ls,params)
    raw=A.dot(gw,gs);ss=A.dot(gs,gs);sn=math.sqrt(max(0.,ss));wn=A.norm(gw)
    allowance=min(cfg["slack_budget"],.1*max(0.,cfg["slack_target"]-float(ls.detach())))
    coeff=min(0.,raw)/max(ss,1e-12) if allowance==0. else 0.
    projected=[x-coeff*y for x,y in zip(gw,gs)];projected_dot=A.dot(projected,gs)
    beta=cfg["beta_max"]*float(ls.detach())/(float(ls.detach())+cfg["loss_scale"])
    opt.zero_grad(set_to_none=True)
    for p,x,y in zip(params,projected,gs):p.grad=(x+beta*y).detach()
    anchor=flatten(initial);previous=flatten(params);g=flatten(gs)
    gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
    proposal=flatten(params);direction=float(g@(proposal-previous))
    chosen,kind,a=intersection(proposal-anchor,previous-anchor,g,cap,allowance)
    exact_norm=float(chosen.norm());exact_dir=float(g@(anchor+chosen-previous))
    assert exact_norm<=cap+1e-9 and exact_dir<=allowance+1e-8,(exact_norm,exact_dir,allowance,kind)
    unflatten_copy(params,anchor+chosen);actual=flatten(params);actual_norm=float((actual-anchor).norm());actual_dir=float(g@(actual-previous))
    cap_excess=max(0.,actual_norm-cap);excess=max(0.,actual_dir-allowance)
    assert cap_excess<=2e-5 and excess<=2e-5,(cap_excess,excess,kind)
    return dict(step=n,wash_ce=float(lw.detach()),support_ce=float(ls.detach()),beta=beta,wash_gradient_norm=wn,support_gradient_norm=sn,
                raw_gradient_dot=raw,projected_gradient_dot=projected_dot,raw_conflict=raw<0,raw_projection_coeff=coeff,gradient_norm=gn,
                adam_support_direction_before=direction,update_projection_norm=float((anchor+chosen-proposal).norm()),
                support_direction_after_update_guard=exact_dir,support_direction_final=actual_dir,support_direction_allowance=allowance,support_direction_excess=excess,
                projection_case=kind,halfspace_anchor_coordinate=a,cap_excess=cap_excess,joint_projection_error=abs(actual_dir-exact_dir),
                radial_cap_applied=float((proposal-anchor).norm())>cap,delta_norm=actual_norm,wash_tokens=sum(r["length"] for r in entries[:4]),support_forward_tokens=entries[-1]["length"])

def run_interference(m,params,initial,cap,panel,cache,wash,acquired,mode,cfg,out,key,score_fn=None):
    A.one_step=one_step
    d=A.interference(m,params,initial,cap,panel,cache,wash,acquired,mode,cfg,out,key,score_fn)
    r=json.loads((out/f"{key}-interference.json").read_text())
    d.update(projection_cases={x:sum(a["projection_case"]==x for a in r) for x in sorted({a["projection_case"] for a in r})},
             support_violation_steps_gt_2e5=sum(a["support_direction_excess"]>2e-5 for a in r),max_support_excess=max(a["support_direction_excess"] for a in r),
             max_cap_excess=max(a["cap_excess"] for a in r),mean_allowance=sum(a["support_direction_allowance"] for a in r)/len(r),
             max_joint_projection_error=max((a["joint_projection_error"] or 0.) for a in r))
    print("JOINT",key,{k:d[k] for k in ("projection_cases","support_violation_steps_gt_2e5","max_support_excess","max_cap_excess","mean_allowance")},flush=True)
    return d

def main():
    p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("previous_last",type=Path);p.add_argument("previous_adaptive",type=Path);p.add_argument("out",type=Path);a=p.parse_args()
    out=a.out;out.mkdir(parents=True,exist_ok=False)
    write(out/"geometry-tests.json",geometry_tests())
    torch.manual_seed(DS);torch.set_num_threads(2)
    e=Engine(a.checkpoint,max_new_tokens=MAX_TOKENS,threads=2,expected_sha256=PIN);m=e.model;m.eval();m.requires_grad_(False)
    assert e.metadata["training_steps"]==59504 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    params=list(m.blocks[-1].parameters());initial=[p.detach().clone() for p in params];cap=min(20.,.25*A.norm(initial));frozen=hashes(m);full=hashes(m,False)
    old=json.loads((a.previous_last/"locked-plan.json").read_text());adapt=json.loads((a.previous_adaptive/"locked-plan.json").read_text())
    prior=old["pairs"]+old["wash"]+adapt["dev"]["pairs"]+adapt["dev"]["wash"]+adapt["test"]["pairs"]+adapt["test"]["wash"]
    plan=build_plan(e.tokenizer,prior);write(out/"locked-plan.json",plan)
    summary=dict(schema="zeref-c129-exact-intersection-consolidation/v1",pin_step=59504,checkpoint_sha256=PIN,plan_sha256=hashfile(out/"locked-plan.json"),frozen_parameter_sha256=frozen,full_before_sha256=full,parameter_count=sum(p.numel() for p in params),cap=cap,production_changed=False,
                 prior_adaptive_summary_sha256=hashfile(a.previous_adaptive/"summary.json"),geometry_tests_sha256=hashfile(out/"geometry-tests.json"),
                 query_teacher="off",query_retrieval="off",query_history="off",query_senses="off",query_context_memory="off",dev={},test={})
    dev=plan["dev"];cache,wash,err=A.prepare(e,dev);summary["dev"]["cached_native_max_error"]=err
    acquired=A.acquisition(m,params,initial,cap,dev,cache,out,"dev");summary["dev"]["acquired_train_utility"]=A.train_utility(m,cache,wash)
    def key(info,c):
        t=info["train_utility"];old=t["old"]["first_hits"]/t["old"]["samples"];new=t["new"]["first_hits"]/t["new"]["samples"]
        return (min(old,new),old+new,-max(t["old"]["ce"],t["new"]["ce"]),-t["old"]["ce"]-t["new"]["ce"],-c["beta_max"])
    choices=[]
    for cfg in CANDIDATES:
        info=run_interference(m,params,initial,cap,dev,cache,wash,acquired,"intersection",cfg,out,"dev-"+cfg["name"])
        assert hashes(m)==frozen;summary["dev"][cfg["name"]]=info;choices.append((key(info,cfg),cfg))
    selected=max(choices,key=lambda x:x[0])[1];summary["dev"]["selected_policy"]=selected
    write(out/"dev-choice.json",dict(selected=selected,selection_key=[{"policy":c["name"],"key":list(k)} for k,c in choices],query_scoring_performed=False,dev_seed=DS,test_seed=TS))
    A.copy(params,initial);assert hashes(m,False)==full;summary["test"]["policy_lock_sha256"]=hashfile(out/"dev-choice.json")
    test=plan["test"];cache,wash,err=A.prepare(e,test);summary["test"]["cached_native_max_error"]=err
    summary["test"]["baseline"]=A.score(e,test,"pin","baseline",out)
    acquired=A.acquisition(m,params,initial,cap,test,cache,out,"test");summary["test"]["acquired_train_utility"]=A.train_utility(m,cache,wash)
    immediate=A.score(e,test,"shared","immediate",out);summary["test"]["immediate"]=immediate;write(out/"test-shared-progress.json",summary)
    complete=all(immediate[g]["original"]["scored"]==immediate[g]["original"]["planned"] for g in ("taught","control"))
    proceed=complete and immediate["taught"]["original"]["hits"]>max(immediate["control"]["original"]["hits"],summary["test"]["baseline"]["taught"]["original"]["hits"])
    summary["test"]["interference_run"]=proceed
    if proceed:
        for mode in ("wash_only","sequential","intersection"):
            summary["test"][mode]=run_interference(m,params,initial,cap,test,cache,wash,acquired,mode,selected,out,"test-"+mode,lambda stage,new:A.score(e,test,mode,stage,out,new))
            assert hashes(m)==frozen;write(out/f"test-{mode}-progress.json",summary)
        budget={(summary["test"][mode]["wash_tokens"],summary["test"][mode]["support_forward_tokens"]) for mode in ("wash_only","sequential","intersection")};assert len(budget)==1
    else:summary["test"]["stop_reason"]="test original acquisition not demonstrated"
    A.copy(params,initial);summary["restored_exact"]=hashes(m,False)==full;summary["full_after_sha256"]=hashes(m,False);assert summary["restored_exact"]
    summary["actual_optimizer_steps"]=256+2*320+256+(3*320 if proceed else 0);summary["file_hashes"]={f.name:hashfile(f) for f in out.glob("*.json")}
    write(out/"summary.json",summary);print("FINAL",summary,flush=True)
if __name__=="__main__":main()
