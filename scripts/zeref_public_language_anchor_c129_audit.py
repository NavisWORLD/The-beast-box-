"""Audit approved language-anchor provenance, dev-only choice, exact raw scores, and matched token budgets."""
import argparse,hashlib,json,math,re
from pathlib import Path
from rawrphos.tokenizer.tokenizer import RawrphosTokenizer
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def close(a,b,atol=1e-8,rtol=1e-6):return math.isclose(a,b,abs_tol=atol,rel_tol=rtol)

def audit(root,previous,repo,train_gz,full_holdout,checkpoint):
    p=load(root/"locked-plan.json");s=load(root/"summary.json");choice=load(root/"dev-choice.json")
    assert s["checkpoint_sha256"]==sha(checkpoint/"model.safetensors") and s["pin_step"]==59504
    assert s["plan_sha256"]==sha(root/"locked-plan.json") and s["test"]["policy_lock_sha256"]==sha(root/"dev-choice.json")
    assert s["full_before_sha256"]==s["full_after_sha256"] and s["restored_exact"] and not s["production_changed"]
    assert s["english_source"]["file_sha256"]==sha(repo/"evidence/zeref-english-001/clarity-heldout.jsonl")
    assert all(s[k]=="off" for k in ("query_teacher","query_retrieval","query_senses","query_history","query_context_memory"))
    assert choice["query_scoring_performed"] is False
    for name,d in s["file_hashes"].items():assert sha(root/name)==d
    dev,test=p["dev"],p["test"];rows=dev["pairs"]+dev["wash"]+test["pairs"]+test["wash"]
    assert len({r["name"] for r in rows})==64 and len({r["token"] for r in rows})==64
    prior_rows=[]
    for i,z in enumerate(previous):
        q=load(z/"locked-plan.json")
        if i==0:prior_rows+=q["pairs"]+q["wash"]
        else:
            for panel in ("dev","test"):prior_rows+=q[panel]["pairs"]+q[panel]["wash"]
    assert sorted({r["token"] for r in prior_rows})==p["prior_target_ids_excluded"]
    assert not {r["token"] for r in rows}&{r["token"] for r in prior_rows}
    assert not {r["name"] for r in rows}&{r["name"] for r in prior_rows}
    prompts=[q for panel in (dev,test) for r in panel["pairs"] for q in r["support_shapes"]+r["queries"]]+[q for panel in (dev,test) for r in panel["wash"] for q in [r["support"],*r["queries"]]]
    assert len(prompts)==len(set(prompts))
    tok=RawrphosTokenizer.load(checkpoint/"tokenizer");ids={r["token"] for r in rows}
    assert all(not ids.intersection(tok.encode(q,add_bos=True)) for q in prompts)
    anchor_ids={x for r in p["anchors"] for x in r["ids"]+r["targets"] if x>=0}
    assert not ids&anchor_ids and len(anchor_ids)==p["anchor_real_token_ids"]
    from zeref_public_language_anchor_c129 import source_anchors
    anchor,audit_screen=source_anchors(tok,repo,train_gz,full_holdout)
    assert anchor==p["anchors"] and audit_screen==load(root/"anchor-screen.json") and sha(root/"anchor-screen.json")==s["anchor_screen_sha256"]
    for panel in (dev,test):
        assert len(panel["schedule"])==256 and len(panel["wash_schedule"])==len(panel["replay_schedule"])==320
        assert all(len(b)==4 and len({x["identity"] for x in b})==4 and all(0<=x["identity"]<8 and x["form"] in (0,1) for x in b) for b in panel["schedule"])
        assert all(len(b)==4 and len(set(b))==4 and all(0<=i<16 for i in b) for b in panel["wash_schedule"])
        for i in range(0,320,8):assert {x["identity"] for x in panel["replay_schedule"][i:i+8]}==set(range(8))
        control=[r for r in panel["pairs"] if r["role"]=="control"];supports=[x for r in panel["pairs"] if r["role"]=="taught" for x in r["support_shapes"]]+[r["support"] for r in panel["wash"]]
        assert all(r["name"] not in x for r in control for x in supports)
    # Recompute dev-only candidate qualification and deterministic selection.
    baseline=s["dev"]["pin_train_utility"]["anchors"]["mean_row_ce"]
    def qualifies(u):return u["old"]["full_teacherforced_hits"]>=13 and u["new"]["full_teacherforced_hits"]>=13 and u["anchors"]["mean_row_ce"]<=baseline+.1
    def key(u,beta):
        old=u["old"]["full_teacherforced_hits"]/u["old"]["samples"];new=u["new"]["full_teacherforced_hits"]/u["new"]["samples"]
        return (int(qualifies(u)),min(old,new),old+new,-u["anchors"]["mean_row_ce"],-max(u["old"]["mean_row_ce"],u["new"]["mean_row_ce"]),-beta)
    count_steps=0
    def logs(path,stats,steps,beta,stage):
        nonlocal count_steps
        raw=load(path);assert len(raw)==steps==stats["steps"]
        for i,r in enumerate(raw,1):
            assert r["step"]==i and math.isfinite(r["synthetic_ce"]) and math.isfinite(r["anchor_ce"]) and math.isfinite(r["gradient_norm"])
            assert r["anchor_weight"]==beta and r["cap"]["delta"]<=r["cap"]["cap"]+2e-5
            assert r["anchor_supervised_tokens"]>0 and r["anchor_forward_tokens"]>=r["anchor_supervised_tokens"]
            assert (r["support_replay_ce"] is None)==(stage=="acquisition")
        for k in ("wash_tokens","support_tokens","anchor_forward_tokens","anchor_supervised_tokens","padded_positions"):
            assert stats[k]==sum(r[k] for r in raw)
        assert stats["clipped_steps"]==sum(r["cap"]["clipped"] for r in raw)
        if beta==0:assert stats["zero_anchor_gradient_max_difference"]==0.
        count_steps+=steps
    choices=[]
    for beta in (.25,.75):
        d=s["dev"][str(beta)];keyname=f"dev-anchor{int(beta*100)}"
        logs(root/f"{keyname}-acquisition.json",d["acquisition"],256,beta,"acquisition")
        logs(root/f"{keyname}-interference.json",d["interference"],160,beta,"interference")
        u=d["interference"]["train_utility"];assert d["qualified"]==qualifies(u);choices.append((key(u,beta),beta))
    selected=max(choices,key=lambda x:x[0])[1]
    assert choice["selected"]==selected and choice["qualified"]==s["dev"][str(selected)]["qualified"]
    assert choice["selection_keys"]==[{"weight":b,"key":list(k)} for k,b in choices]
    assert choice["official_english_holdout_used_for_selection"] is False and s["test"]["run"]==choice["qualified"]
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
    def english_check(x):
        total=sum(r["tokens"] for r in x["by_kind"].values())
        assert total==x["predicted_tokens"] and close(x["mean_nll"],sum(r["nll"]*r["tokens"] for r in x["by_kind"].values())/total)
    if s["test"]["run"]:
        scores("pin","baseline",s["test"]["baseline"],False);english_check(s["test"]["english_baseline"])
        for arm,beta in (("null",0.),("anchor",selected)):
            d=s["test"][arm];assert d["anchor_weight"]==beta
            logs(root/f"test-{arm}-acquisition.json",d["acquisition"],256,beta,"acquisition")
            scores(arm,"immediate",d["immediate"],False);english_check(d["english_immediate"])
            if d["interference_run"]:
                logs(root/f"test-{arm}-interference.json",d["interference"],320,beta,"interference")
                scores(arm,"320",d["delayed"],True);english_check(d["english_delayed"])
        fields=("wash_tokens","support_tokens","anchor_forward_tokens","anchor_supervised_tokens","padded_positions")
        assert all(s["test"]["null"]["acquisition"][k]==s["test"]["anchor"]["acquisition"][k] for k in fields)
        if all(s["test"][a]["interference_run"] for a in ("null","anchor")):
            assert all(s["test"]["null"]["interference"][k]==s["test"]["anchor"]["interference"][k] for k in fields)
    else:assert not list(root.glob("test-*-baseline.json")) and not list(root.glob("test-*-immediate.json"))
    assert s["optimizer_steps_executed"]==count_steps
    return dict(verified_rows=raw_count,scored_rows=scored_count,summary_sha256=sha(root/"summary.json"),plan_sha256=s["plan_sha256"],dev_choice_sha256=s["test"]["policy_lock_sha256"],dev_query_scores=0,disjoint_identities=64,disjoint_target_tokens=64,target_prompt_or_anchor_token_overlap=0,actual_optimizer_steps=count_steps,restored_exact=True,selected=selected,qualified=choice["qualified"],test_run=s["test"]["run"],anchor_screen_sha256=s["anchor_screen_sha256"],anchor_rows=len(anchor))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("repo",type=Path);p.add_argument("train_gz",type=Path);p.add_argument("full_holdout",type=Path);p.add_argument("checkpoint",type=Path);p.add_argument("previous",nargs=4,type=Path)
    a=p.parse_args();print(json.dumps(audit(a.root,a.previous,a.repo,a.train_gz,a.full_holdout,a.checkpoint),sort_keys=True))
