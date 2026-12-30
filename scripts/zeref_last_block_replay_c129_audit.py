"""Verify matched replay scheduling, all exact raw recollection and new-label rows."""
import argparse,hashlib,json,math
from pathlib import Path
from rawrphos.tokenizer.tokenizer import RawrphosTokenizer

def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def audit(root,prior,checkpoint):
    p=load(root/"locked-replay-plan.json");s=load(root/"summary.json")
    plan=p["original_plan"]
    assert p["prior_plan_sha256"]==sha(prior/"locked-plan.json") and p["prior_summary_sha256"]==sha(prior/"summary.json")
    assert plan==load(prior/"locked-plan.json")
    assert s["checkpoint_sha256"]==sha(checkpoint/"model.safetensors")
    assert s["plan_sha256"]==sha(root/"locked-replay-plan.json") and s["restored_exact"]
    assert s["full_before_sha256"]==s["full_after_sha256"] and not s["production_changed"]
    assert s["zero_weight_support_gradient_max_abs_difference"]<=2e-5
    for name,d in s["file_hashes"].items():assert sha(root/name)==d
    assert all(s[k]=="off" for k in ("query_teacher","query_retrieval","query_history","query_senses"))
    taught=[r for r in plan["pairs"] if r["role"]=="taught"]
    control=[r for r in plan["pairs"] if r["role"]=="control"]
    wash=plan["wash"]
    assert len(taught)==len(control)==8 and len(wash)==16
    assert len({r["name"] for r in plan["pairs"]+wash})==32 and len({r["token"] for r in plan["pairs"]+wash})==32
    schedule=p["replay_schedule"]
    assert len(schedule)==320
    for i in range(0,len(schedule),8):
        assert set(x["identity"] for x in schedule[i:i+8])==set(range(8))
        assert all(x["form"] in (0,1) for x in schedule[i:i+8])
    assert p["support_loss_weight"]=={"wash_only":0.,"replay":.25}
    assert len(load(root/"shared-acquisition-train.json"))==256 and s["shared_acquisition_steps"]==256
    tok=RawrphosTokenizer.load(checkpoint/"tokenizer")
    labels={r["answer"].strip() for r in taught}
    target_ids={r["token"] for r in plan["pairs"]+wash}
    prompts=[q for r in plan["pairs"] for q in r["queries"]+r["support_shapes"]]+[r["support"] for r in wash]
    new_prompts=["user: "+t.format(name=r["name"])+"\nassistant:" for r in wash for t in p["wash_new_query_forms"]]
    assert len(set(prompts+new_prompts))==len(prompts+new_prompts)
    assert all(not target_ids.intersection(tok.encode(q,add_bos=True)) for q in prompts+new_prompts)
    assert all(r["name"] not in q for r in control for q in [p for item in taught for p in item["support_shapes"]]+[i["support"] for i in wash])
    raw_count=0;scored_count=0
    def older(arm,stage,summary,intrusion):
        nonlocal raw_count,scored_count
        rows=load(root/f"{arm}-{stage}.json")
        pairs=[(r,f,q) for r in plan["pairs"] for f,q in [("original",r["support_shapes"][0])]+[(f"heldout{i}",q) for i,q in enumerate(r["queries"])]]
        assert len(rows)==len(pairs)==48
        for row,(item,form,prompt) in zip(rows,pairs):
            assert (row["arm"],row["stage"],row["pair"],row["role"],row["name"],row["form"],row["prompt"],row["target"])==(arm,stage,item["pair"],item["role"],item["name"],form,prompt,item["answer"])
            if row["error"] is None:
                assert isinstance(row["reply_verbatim"],str) and row["hit"]==(row["reply_verbatim"].strip()==row["target"].strip())
                assert type(row["first_token_exact"]) is bool and math.isfinite(row["nll"])
                scored_count+=1
            else:assert row["reply_verbatim"] is None and row["hit"] is None
        raw_count+=len(rows)
        for role in ("taught","control"):
            for group in ("original","heldout0","heldout1","heldout"):
                subset=[r for r in rows if r["role"]==role and (r["form"]==group or group=="heldout" and r["form"].startswith("heldout"))]
                valid=[r for r in subset if r["error"] is None]
                totals=dict(planned=len(subset),scored=len(valid),hits=sum(r["hit"] for r in valid),first=sum(r["first_token_exact"] for r in valid),mean_nll=sum(r["nll"] for r in valid)/len(valid) if valid else None)
                assert totals==summary[role][group]
                if role=="control" and group in ("original","heldout"):
                    assert intrusion[group]==dict(planned=len(subset),scored=len(valid),taught_label_exact=sum(r["reply_verbatim"].strip() in labels for r in valid))
        if all(r["hit"] is not None for r in rows):
            outcomes=[[all(r["hit"] for r in rows if r["pair"]==i and r["role"]==g and r["form"].startswith("heldout")) for g in ("taught","control")] for i in range(8)]
            wins=sum(a and not b for a,b in outcomes);losses=sum(b and not a for a,b in outcomes)
            n=wins+losses;pv=1. if n==0 else min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n)
            assert summary["paired_heldout_both_exact"]==dict(wins=wins,losses=losses,p=pv)
    older("shared","immediate",s["immediate"],s["immediate_control_intrusions"])
    earlier=load(prior/"ce_only-immediate.json");current=load(root/"shared-immediate.json")
    reproducible=sum(a["reply_verbatim"]==b["reply_verbatim"] and a["prompt"]==b["prompt"] for a,b in zip(earlier,current))
    for arm in ("wash_only","replay"):
        d=s["arms"][arm];journal=load(root/f"{arm}-train.json")
        assert len(journal)==d["optimizer_steps"]==320 and d["total_optimizer_steps_including_shared_acquisition"]==576
        assert d["unrelated_rows"]==1280 and d["extra_support_forward_rows"]==320
        assert d["support_rows_with_loss"]==(320 if arm=="replay" else 0)
        assert d["replay_draws"]=={r["name"]:40 if arm=="replay" else 0 for r in taught}
        assert all(r["step"]==i+1 and r["delta_norm"]<=s["cap"]+1e-4 for i,r in enumerate(journal))
        assert d["extra_forward_tokens"]==sum(r["extra_forward_tokens"] for r in journal)
        assert d["wash_tokens"]==sum(r["wash_tokens"] for r in journal)
        for stage in ("64","320"):
            data=d["measurements"][stage];older(arm,stage,data["scores"],data["control_intrusions"])
        rows=load(root/f"{arm}-wash-new-heldout.json")
        expected=[(r,i,"user: "+q.format(name=r["name"])+"\nassistant:") for r in wash for i,q in enumerate(p["wash_new_query_forms"])]
        assert len(rows)==len(expected)==32
        for row,(item,form,prompt) in zip(rows,expected):
            assert (row["arm"],row["stage"],row["name"],row["form"],row["prompt"],row["target"])==(arm,"320",item["name"],form,prompt,item["answer"])
            if row["error"] is None:
                assert row["hit"]==(row["reply_verbatim"].strip()==row["target"].strip())
                scored_count+=1
            else:assert row["hit"] is None and row["reply_verbatim"] is None
        raw_count+=len(rows)
        valid=[r for r in rows if r["error"] is None]
        assert d["new_unrelated_heldout"]==dict(planned=len(rows),scored=len(valid),hits=sum(r["hit"] for r in valid),first_hits=sum(r["first_token_exact"] for r in valid),by_form=[sum(r["hit"] for r in valid if r["form"]==i) for i in range(2)],mean_nll=sum(r["nll"] for r in valid)/len(valid) if valid else None)
    a,b=s["arms"]["wash_only"],s["arms"]["replay"]
    assert a["wash_tokens"]==b["wash_tokens"] and a["extra_forward_tokens"]==b["extra_forward_tokens"]
    return dict(verified_rows=raw_count,scored_rows=scored_count,source_summary_sha256=sha(root/"summary.json"),locked_plan_sha256=s["plan_sha256"],
                original_immediate_verbatim_reproduced=reproducible,matched_unrelated_updates=320,matched_wash_rows=1280,
                matched_extra_support_forward_rows=320,actual_total_optimizer_steps=896,matched_wash_tokens=a["wash_tokens"],
                matched_extra_support_forward_tokens=a["extra_forward_tokens"],target_token_prompt_overlap=0,frozen_restore_exact=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("prior",type=Path);p.add_argument("checkpoint",type=Path)
    a=p.parse_args();print(json.dumps(audit(a.root,a.prior,a.checkpoint),sort_keys=True))
