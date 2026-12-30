"""Audit dev-only cap selection, native depth receipts, exact raw scores and English NLL."""
import argparse,hashlib,json,math,re
from pathlib import Path
from rawrphos.tokenizer.tokenizer import RawrphosTokenizer
def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def close(a,b,atol=1e-8,rtol=1e-6):return math.isclose(a,b,abs_tol=atol,rel_tol=rtol)

def audit(root,prior,prev_adaptive,prev_intersection,english,checkpoint):
    p=load(root/"locked-plan.json");s=load(root/"summary.json");choice=load(root/"dev-choice.json")
    assert s["checkpoint_sha256"]==sha(checkpoint/"model.safetensors") and s["pin_step"]==59504
    assert s["plan_sha256"]==sha(root/"locked-plan.json") and s["test"]["policy_lock_sha256"]==sha(root/"dev-choice.json")
    assert s["full_before_sha256"]==s["full_after_sha256"] and s["restored_exact"] and not s["production_changed"]
    assert s["general_language_source"]["sha256"]==sha(english)
    assert all(s[k]=="off" for k in ("query_teacher","query_retrieval","query_senses","query_history","query_context_memory"))
    assert choice["query_scoring_performed"] is False
    for name,d in s["file_hashes"].items():assert sha(root/name)==d
    dev,test=p["dev"],p["test"];rows=dev["pairs"]+dev["wash"]+test["pairs"]+test["wash"]
    assert len({r["name"] for r in rows})==64 and len({r["token"] for r in rows})==64
    prior_rows=load(prior/"locked-plan.json");ad=load(prev_adaptive/"locked-plan.json");inter=load(prev_intersection/"locked-plan.json");prior_rows=prior_rows["pairs"]+prior_rows["wash"]+ad["dev"]["pairs"]+ad["dev"]["wash"]+ad["test"]["pairs"]+ad["test"]["wash"]+inter["dev"]["pairs"]+inter["dev"]["wash"]+inter["test"]["pairs"]+inter["test"]["wash"]
    assert sorted({r["token"] for r in prior_rows})==p["prior_target_ids_excluded"]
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
    # Select per-depth cap solely on dev TRAIN first/full teacher-forced utility.
    def key(info,r):
        t=info["train_utility"];old=t["old"]["full_teacherforced_hits"]/t["old"]["samples"];new=t["new"]["full_teacherforced_hits"]/t["new"]["samples"]
        return (min(old,new),old+new,-max(t["old"]["ce"],t["new"]["ce"]),-t["old"]["ce"]-t["new"]["ce"],-r)
    count_steps=0
    def logs(path,stats,depth,steps,ratio):
        nonlocal count_steps
        raw=load(path);assert len(raw)==steps==stats["steps"]
        norms=s["blockinfo"][str(depth)]["block_norms"]
        for i,r in enumerate(raw,1):
            assert r["step"]==i and math.isfinite(r["ce"]) and math.isfinite(r["gradient_norm"]) and len(r["blocks"])==depth
            for b,norm in zip(r["blocks"],norms):
                assert close(b["cap"],min(20.,ratio*norm)) and b["delta"]<=b["cap"]+2e-5
        assert stats["wash_tokens"]==sum(r["wash_tokens"] for r in raw) and stats["support_tokens"]==sum(r["support_tokens"] for r in raw) and stats["padded_positions"]==sum(r["padded_positions"] for r in raw)
        assert stats["clipped_steps"]==[sum(r["blocks"][i]["clipped"] for r in raw) for i in range(depth)]
        count_steps+=steps
    for depth in (1,2):
        d=s["dev"][str(depth)]
        assert s["blockinfo"][str(depth)]["native_block_indices"]==list(range(46-depth,46))
        assert d["cached_native_max_error"]<=2e-4
        logs(root/f"dev-last{depth}-acquisition.json",d["acquisition"],depth,256,.25)
        choices=[]
        for ratio in (.25,.5):
            info=d["candidates"][str(ratio)];logs(root/f"dev-last{depth}-cap{int(ratio*100)}.json",info,depth,160,ratio)
            choices.append((key(info,ratio),ratio))
        selected=max(choices,key=lambda x:x[0])[1]
        assert selected==choice["selected"][str(depth)]==d["selected_ratio"]
        assert d["selection_keys"]==[{"ratio":r,"key":list(k)} for k,r in choices]
        qualified=all(d["candidates"][str(selected)]["train_utility"][g]["full_teacherforced_hits"]>=13 for g in ("old","new"))
        assert qualified==d["qualified"]==choice["qualified"][str(depth)]
    assert s["test"]["run"]==any(choice["qualified"].values())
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
        for depth in (1,2):
            d=s["test"][str(depth)]
            assert d["selected_ratio"]==choice["selected"][str(depth)] and d["dev_qualified"]==choice["qualified"][str(depth)]
            logs(root/f"test-last{depth}-acquisition.json",d["acquisition"],depth,256,.25)
            scores(f"last{depth}","immediate",d["immediate"],False);english_check(d["english_immediate"])
            if d["interference_run"]:
                logs(root/f"test-last{depth}-interference.json",d["interference"],depth,320,d["selected_ratio"])
                scores(f"last{depth}","320",d["delayed"],True);english_check(d["english_delayed"])
        assert s["test"]["1"]["acquisition"]["support_tokens"]==s["test"]["2"]["acquisition"]["support_tokens"]
        if all(s["test"][str(d)]["interference_run"] for d in (1,2)):
            assert tuple(s["test"]["1"]["interference"][k] for k in ("wash_tokens","support_tokens","padded_positions"))==tuple(s["test"]["2"]["interference"][k] for k in ("wash_tokens","support_tokens","padded_positions"))
    else:assert not list(root.glob("test-*-baseline.json")) and not list(root.glob("test-*-immediate.json"))
    assert s["optimizer_steps_executed"]==count_steps
    return dict(verified_rows=raw_count,scored_rows=scored_count,summary_sha256=sha(root/"summary.json"),plan_sha256=s["plan_sha256"],dev_choice_sha256=s["test"]["policy_lock_sha256"],dev_query_scores=0,disjoint_identities=64,disjoint_target_tokens=64,target_token_prompt_overlap=0,actual_optimizer_steps=count_steps,restored_exact=True,selected=choice["selected"],qualified=choice["qualified"],test_run=s["test"]["run"])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("prior",type=Path);p.add_argument("prev_adaptive",type=Path);p.add_argument("prev_intersection",type=Path);p.add_argument("english",type=Path);p.add_argument("checkpoint",type=Path);a=p.parse_args();print(json.dumps(audit(a.root,a.prior,a.prev_adaptive,a.prev_intersection,a.english,a.checkpoint),sort_keys=True))
