"""Recompute exact intersection geometry, dev selection, raw scores and gradient receipts."""
import argparse,hashlib,json,math,re
from pathlib import Path
from rawrphos.tokenizer.tokenizer import RawrphosTokenizer
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def close(a,b,atol=1e-8,rtol=1e-6):return math.isclose(a,b,abs_tol=atol,rel_tol=rtol)

def audit(root,prior,prev_adaptive,checkpoint):
    p=load(root/"locked-plan.json");s=load(root/"summary.json");choice=load(root/"dev-choice.json")
    assert s["checkpoint_sha256"]==sha(checkpoint/"model.safetensors") and s["pin_step"]==59504
    assert s["plan_sha256"]==sha(root/"locked-plan.json") and s["test"]["policy_lock_sha256"]==sha(root/"dev-choice.json")
    assert s["full_before_sha256"]==s["full_after_sha256"] and s["restored_exact"] and not s["production_changed"]
    assert all(s[k]=="off" for k in ("query_teacher","query_retrieval","query_senses","query_history","query_context_memory"))
    assert choice["query_scoring_performed"] is False
    for name,d in s["file_hashes"].items():assert sha(root/name)==d
    dev,test=p["dev"],p["test"];rows=dev["pairs"]+dev["wash"]+test["pairs"]+test["wash"]
    assert len({r["name"] for r in rows})==64 and len({r["token"] for r in rows})==64
    prior_rows=load(prior/"locked-plan.json");pa=load(prev_adaptive/"locked-plan.json");prior_rows=prior_rows["pairs"]+prior_rows["wash"]+pa["dev"]["pairs"]+pa["dev"]["wash"]+pa["test"]["pairs"]+pa["test"]["wash"]
    assert sorted({r["token"] for r in prior_rows})==p["prior_target_ids_excluded"]
    assert s["prior_adaptive_summary_sha256"]==sha(prev_adaptive/"summary.json")
    assert not {r["token"] for r in rows}&{r["token"] for r in prior_rows}
    assert not {r["name"] for r in rows}&{r["name"] for r in prior_rows}
    prompts=[q for panel in (dev,test) for r in panel["pairs"] for q in r["support_shapes"]+r["queries"]]+[q for panel in (dev,test) for r in panel["wash"] for q in [r["support"],*r["queries"]]]
    assert len(prompts)==len(set(prompts))
    tok=RawrphosTokenizer.load(checkpoint/"tokenizer");ids={r["token"] for r in rows}
    assert all(not ids.intersection(tok.encode(q,add_bos=True)) for q in prompts)
    assert all(not re.search(r"\b"+re.escape(r["answer"].strip())+r"\b",q.lower()) for r in rows for q in prompts)
    for panel in (dev,test):
        assert len(panel["schedule"])==256 and len(panel["wash_schedule"])==len(panel["replay_schedule"])==320
        assert all(len(b)==4 and len({x["identity"] for x in b})==4 and all(0<=x["identity"]<8 and x["form"] in (0,1) for x in b) for b in panel["schedule"])
        assert all(len(b)==4 and len(set(b))==4 and all(0<=i<16 for i in b) for b in panel["wash_schedule"])
        for i in range(0,320,8):assert {x["identity"] for x in panel["replay_schedule"][i:i+8]}==set(range(8))
        control=[r for r in panel["pairs"] if r["role"]=="control"];supports=[x for r in panel["pairs"] if r["role"]=="taught" for x in r["support_shapes"]]+[r["support"] for r in panel["wash"]]
        assert all(r["name"] not in x for r in control for x in supports)
    # Verify exact train-only policy selection, before reviewing any test query.
    def key(info,c):
        t=info["train_utility"];old=t["old"]["first_hits"]/t["old"]["samples"];new=t["new"]["first_hits"]/t["new"]["samples"]
        return (min(old,new),old+new,-max(t["old"]["ce"],t["new"]["ce"]),-t["old"]["ce"]-t["new"]["ce"],-c["beta_max"])
    choices=[(key(s["dev"][c["name"]],c),c) for c in p["candidates"]]
    assert choice["selection_key"]==[{"policy":c["name"],"key":list(k)} for k,c in choices]
    assert choice["selected"]==max(choices,key=lambda x:x[0])[1]==s["dev"]["selected_policy"]
    for panel in ("dev","test"):
        logs=load(root/f"{panel}-acquisition.json");assert len(logs)==256
        assert all(r["step"]==i+1 and math.isfinite(r["ce"]) and r["delta_norm"]<=s["cap"]+1e-4 for i,r in enumerate(logs))
    geom=load(root/"geometry-tests.json");assert sha(root/"geometry-tests.json")==s["geometry_tests_sha256"] and len(geom)==5
    for r in geom:
        y,x,g,R,allow,z=r["y"],r["x"],r["g"],r["R"],r["allowance"],r["z"]
        dot=lambda a,b:sum(u*v for u,v in zip(a,b));norm=lambda a:math.sqrt(dot(a,a))
        ball=[v*min(1.,R/max(norm(y),1e-30)) for v in y];sn=norm(g)
        if sn<=1e-12:expected=ball;case="zero_support_gradient"
        else:
            n=[v/sn for v in g];a=max(-R,dot(n,x)+allow/sn)
            if dot(n,ball)<=a:expected=ball;case="ball"
            else:
                h=[v-(dot(n,y)-a)*q for v,q in zip(y,n)]
                if norm(h)<=R:expected=h;case="halfspace"
                else:
                    tangent=[v-dot(n,y)*q for v,q in zip(y,n)];disk=math.sqrt(max(0.,R*R-a*a))
                    expected=[a*q+t*min(1.,disk/max(norm(tangent),1e-30)) for q,t in zip(n,tangent)];case="intersection"
        assert case==r["case"] and all(close(v,w,atol=1e-10) for v,w in zip(z,expected))
        assert norm(z)<=R+1e-10 and dot(g,[v-w for v,w in zip(z,x)])<=allow+1e-10
    projection_max_error=0.
    def gradients(path,mode,c,info):
        nonlocal projection_max_error
        logs=load(path);assert len(logs)==320
        for i,r in enumerate(logs,1):
            assert r["step"]==i and r["delta_norm"]<=s["cap"]+2e-5
            assert all(math.isfinite(v) for v in r.values() if type(v) in (float,int))
            ss=r["support_gradient_norm"]**2;raw=r["raw_gradient_dot"]
            allowance=min(c["slack_budget"],.1*max(0.,c["slack_target"]-r["support_ce"])) if mode=="intersection" else 0.
            coeff=min(0.,raw)/max(ss,1e-12) if mode=="sequential" or (mode=="intersection" and allowance==0.) else 0.
            assert close(r["raw_projection_coeff"],coeff)
            expected=raw-coeff*ss;err=abs(r["projected_gradient_dot"]-expected);projection_max_error=max(err,projection_max_error)
            assert close(r["projected_gradient_dot"],expected,atol=2e-5,rtol=1e-5),err
            beta=0. if mode=="wash_only" else c["beta_max"]*r["support_ce"]/(r["support_ce"]+c["loss_scale"])
            assert close(r["beta"],beta) and close(r["support_direction_allowance"],allowance)
            assert close(r["support_direction_excess"],max(0.,r["support_direction_final"]-allowance))
            assert close(r["cap_excess"],max(0.,r["delta_norm"]-s["cap"]))
            if mode=="intersection":
                assert r["projection_case"] in ("ball","halfspace","intersection","zero_support_gradient")
                assert r["support_direction_excess"]<=2e-5 and r["cap_excess"]<=2e-5
                assert r["support_direction_after_update_guard"]<=allowance+1e-8
        assert info["optimizer_steps"]==320 and info["wash_rows"]==1280 and info["extra_support_grad_rows"]==320
        assert info["wash_tokens"]==sum(r["wash_tokens"] for r in logs) and info["support_forward_tokens"]==sum(r["support_forward_tokens"] for r in logs)
        for k,derived in [("conflict_steps",sum(r["raw_conflict"] for r in logs)),("negative_projected_dot_steps",sum(r["projected_gradient_dot"]< -1e-9 for r in logs)),("positive_adam_direction_before_steps",sum(r["adam_support_direction_before"]>0 for r in logs)),("positive_final_direction_steps",sum(r["support_direction_final"]>1e-9 for r in logs)),("radial_cap_steps",sum(r["radial_cap_applied"] for r in logs)),("support_violation_steps_gt_2e5",sum(r["support_direction_excess"]>2e-5 for r in logs))]:assert info[k]==derived
        assert info["max_support_excess"]==max(r["support_direction_excess"] for r in logs)
        assert info["max_cap_excess"]==max(r["cap_excess"] for r in logs)
        assert info["projection_cases"]=={x:sum(r["projection_case"]==x for r in logs) for x in sorted({r["projection_case"] for r in logs})}
    for c in p["candidates"]:gradients(root/f"dev-{c['name']}-interference.json","intersection",c,s["dev"][c["name"]])
    assert not list(root.glob("dev-*-baseline.json")) and not list(root.glob("dev-*-immediate.json"))
    raw_count=0;scored_count=0
    old={r["answer"].strip() for r in test["pairs"] if r["role"]=="taught"}
    new={r["answer"].strip() for r in test["wash"]};abst=set(p["policy"]["abstention_exact_strings"])
    def scores(arm,stage,summary,include_wash):
        nonlocal raw_count,scored_count
        raw=load(root/f"test-{arm}-{stage}.json")
        expected=[(r,f,q) for r in test["pairs"] for f,q in [("original",r["support_shapes"][0])]+[(f"heldout{i}",q) for i,q in enumerate(r["queries"])]]
        if include_wash:expected.extend((r,f"heldout{i}",q) for r in test["wash"] for i,q in enumerate(r["queries"]))
        assert len(raw)==len(expected)
        for r,(item,form,prompt) in zip(raw,expected):
            assert (r["arm"],r["stage"],r["role"],r["name"],r["pair"],r["form"],r["prompt"],r["target"])==(arm,stage,item["role"],item["name"],item.get("pair"),form,prompt,item["answer"])
            if r["error"] is None:
                reply=r["reply_verbatim"];assert isinstance(reply,str) and r["hit"]==(reply.strip()==r["target"].strip()) and math.isfinite(r["nll"])
                assert r["old_label_intrusion"]==(reply.strip() in old) and r["new_label_intrusion"]==(reply.strip() in new) and r["abstain"]==(reply.strip().lower().rstrip(".!?").strip() in abst)
                scored_count+=1
            else:assert r["reply_verbatim"] is None and r["hit"] is None
        raw_count+=len(raw)
        for role in ("taught","control","wash"):
            if role=="wash" and not include_wash:continue
            for form in ("original","heldout0","heldout1","heldout"):
                group=[r for r in raw if r["role"]==role and (r["form"]==form or form=="heldout" and r["form"].startswith("heldout"))]
                if not group:continue
                valid=[r for r in group if r["error"] is None]
                expected=dict(planned=len(group),scored=len(valid),hits=sum(r["hit"] for r in valid),first=sum(r["first_token_exact"] for r in valid),mean_nll=sum(r["nll"] for r in valid)/len(valid) if valid else None,old_label=sum(r["old_label_intrusion"] for r in valid),new_label=sum(r["new_label_intrusion"] for r in valid),abstain=sum(r["abstain"] for r in valid))
                assert summary[role][form]==expected
        if all(r["hit"] is not None for r in raw):
            pair=[[all(r["hit"] for r in raw if r["pair"]==i and r["role"]==g and r["form"].startswith("heldout")) for g in ("taught","control")] for i in range(8)]
            w=sum(a and not b for a,b in pair);l=sum(b and not a for a,b in pair);n=w+l
            pv=1. if n==0 else min(1.,2*sum(math.comb(n,k) for k in range(min(w,l)+1))/2**n)
            assert summary["paired_old_both_exact"]==dict(wins=w,losses=l,p=pv)
    scores("pin","baseline",s["test"]["baseline"],False)
    scores("shared","immediate",s["test"]["immediate"],False)
    if s["test"]["interference_run"]:
        budgets=set()
        for mode in ("wash_only","sequential","intersection"):
            info=s["test"][mode];gradients(root/f"test-{mode}-interference.json",mode,p["sequential_reference"] if mode=="sequential" else choice["selected"],info)
            scores(mode,"64",info["measurements"]["64"],False);scores(mode,"320",info["measurements"]["320"],True)
            budgets.add((info["wash_tokens"],info["support_forward_tokens"]))
        assert len(budgets)==1 and s["actual_optimizer_steps"]==2112
        budget=list(budgets)[0]
    else:assert s["actual_optimizer_steps"]==1152;budget=None
    return dict(verified_rows=raw_count,scored_rows=scored_count,summary_sha256=sha(root/"summary.json"),plan_sha256=s["plan_sha256"],dev_choice_sha256=s["test"]["policy_lock_sha256"],dev_query_scores=0,disjoint_identities=64,disjoint_target_tokens=64,target_token_prompt_overlap=0,gradient_projection_arithmetic_max_abs_error=projection_max_error,actual_optimizer_steps=s["actual_optimizer_steps"],matched_test_tokens=budget,restored_exact=True,selected=choice["selected"])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("prior",type=Path);p.add_argument("prev_adaptive",type=Path);p.add_argument("checkpoint",type=Path);a=p.parse_args();print(json.dumps(audit(a.root,a.prior,a.prev_adaptive,a.checkpoint),sort_keys=True))
