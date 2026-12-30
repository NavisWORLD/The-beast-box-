"""Rebuild matched native last-block score and exposure accounting from raw rows."""
import argparse, hashlib, json, math, re
from pathlib import Path
from rawrphos.tokenizer.tokenizer import RawrphosTokenizer

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def audit(root,checkpoint):
    plan=load(root/"locked-plan.json");s=load(root/"summary.json")
    assert s["schema"]=="zeref-c129-matched-last-block-binding/v1"
    assert s["checkpoint_sha256"]==sha(checkpoint/"model.safetensors")
    assert s["pin_step"]==59504 and not s["production_changed"] and s["restored_exact"]
    assert s["full_before_sha256"]==s["full_after_sha256"] and s["plan_sha256"]==sha(root/"locked-plan.json")
    assert s["native_cached_logit_max_error"]<2e-4
    for name,d in s["file_hashes"].items():assert sha(root/name)==d
    taught=[r for r in plan["pairs"] if r["role"]=="taught"];control=[r for r in plan["pairs"] if r["role"]=="control"]
    assert len(taught)==len(control)==8 and len(plan["wash"])==16
    all_items=taught+control+plan["wash"]
    assert len({r["name"] for r in all_items})==32 and len({r["token"] for r in all_items})==32
    supports=[p for r in taught for p in r["support_shapes"]]+[r["support"] for r in plan["wash"]]
    queries=[p for r in plan["pairs"] for p in r["queries"]]
    assert len(supports+queries)==len(set(supports+queries))
    assert all(r["name"] not in p for r in control for p in supports)
    tok=RawrphosTokenizer.load(checkpoint/"tokenizer")
    prompt_tokens=set().union(*(set(tok.encode(p,add_bos=True)) for p in supports+queries+[q for r in control for q in r["support_shapes"]]))
    assert not any(r["token"] in prompt_tokens for r in all_items)
    assert all(not re.search(r"\b"+re.escape(r["answer"].strip())+r"\b",p.lower()) for r in all_items for p in supports+queries)
    assert len(plan["schedule"])==256 and len(plan["wash_schedule"])==320
    for batch in plan["schedule"]:
        assert len(batch)==4 and len({r["identity"] for r in batch})==4
        assert all(0<=r["identity"]<8 and 0<=r["form"]<2 for r in batch)
    assert all(len(b)==4 and len(set(b))==4 and all(0<=i<16 for i in b) for b in plan["wash_schedule"])
    count=0;scored=0
    def evaluate(arm,stage,summary):
        nonlocal count,scored
        rows=load(root/f"{arm}-{stage}.json")
        expected=[(r,form,prompt) for r in plan["pairs"] for form,prompt in [("original",r["support_shapes"][0])]+[(f"heldout{i}",p) for i,p in enumerate(r["queries"])]]
        assert len(rows)==len(expected)==48
        for r,(item,form,p) in zip(rows,expected):
            assert (r["arm"],r["stage"],r["pair"],r["role"],r["name"],r["form"],r["prompt"],r["target"])==(arm,stage,item["pair"],item["role"],item["name"],form,p,item["answer"])
            if r["error"] is None:
                assert isinstance(r["reply_verbatim"],str) and type(r["hit"]) is bool and type(r["first_token_exact"]) is bool
                assert r["hit"]==(r["reply_verbatim"].strip()==r["target"].strip()) and math.isfinite(r["nll"])
                scored+=1
            else: assert r["hit"] is None and r["first_token_exact"] is None and r["reply_verbatim"] is None
        count+=len(rows)
        for role in ("taught","control"):
            for group in ("original","heldout0","heldout1","heldout"):
                subset=[r for r in rows if r["role"]==role and (r["form"]==group or group=="heldout" and r["form"].startswith("heldout"))]
                valid=[r for r in subset if r["hit"] is not None]
                expected_totals=dict(planned=len(subset),scored=len(valid),hits=sum(r["hit"] for r in valid),first=sum(r["first_token_exact"] for r in valid),mean_nll=sum(r["nll"] for r in valid)/len(valid) if valid else None)
                assert expected_totals==summary[role][group]
        if all(r["hit"] is not None for r in rows):
            outcomes=[[all(r["hit"] for r in rows if r["pair"]==i and r["role"]==g and r["form"].startswith("heldout")) for g in ("taught","control")] for i in range(8)]
            wins=sum(a and not b for a,b in outcomes);losses=sum(b and not a for a,b in outcomes)
            n=wins+losses;p=1. if n==0 else min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n)
            assert summary["paired_heldout_both_exact"]==dict(wins=wins,losses=losses,p=p)
    evaluate("pin","baseline",s["baseline"])
    for arm in ("ce_only","ce_binding"):
        arm_data=s["arms"][arm]
        assert arm_data["teaching_draws"]=={r["name"]:sum(sum(q["identity"]==i for q in b) for b in plan["schedule"]) for i,r in enumerate(taught)}
        logs=load(root/f"{arm}-acquisition-train.json")
        assert len(logs)==256
        for n,r in enumerate(logs,1):
            assert r["step"]==n and r["delta_norm"]<=s["delta_cap"]+1e-4
            assert r["alpha"]==(0. if arm=="ce_only" else .5*min(1.,max(0.,(n-16)/16.)))
            assert all(math.isfinite(r[k]) for k in ("ce","swap_margin","binding","gradient_norm"))
        evaluate(arm,"immediate",arm_data["immediate"])
        if s["wash_run"]:
            w=load(root/f"{arm}-wash-train.json");assert len(w)==320 and arm_data["optimizer_steps"]==576
            assert all(r["step"]==i+1 and r["delta_norm"]<=s["delta_cap"]+1e-4 and math.isfinite(r["ce"]) for i,r in enumerate(w))
            evaluate(arm,"320",arm_data["delayed"])
        else: assert arm_data["optimizer_steps"]==256 and "delayed" not in arm_data
    return dict(verified_rows=count,scored_rows=scored,source_summary_sha256=sha(root/"summary.json"),plan_sha256=s["plan_sha256"],disjoint_names=32,disjoint_target_tokens=32,target_token_prompt_overlap=0,matched_acquisition_updates_per_arm=256,matched_wash_updates_per_arm=320 if s["wash_run"] else 0,restored_exact=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("checkpoint",type=Path)
    a=p.parse_args();print(json.dumps(audit(a.root,a.checkpoint),sort_keys=True))
