"""Recompute locked independent-exposure plan, all output rows and result totals."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(root):
    plan=json.loads((root/"locked-plan.json").read_text())
    result=json.loads((root/"summary.json").read_text())
    assert result["plan_sha256"]==sha(root/"locked-plan.json")
    assert result["checkpoint_sha256"]=="3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37"
    assert result["pin_step"]==59504 and result["production_changed"] is False
    assert result["live_candidate_created"] is False
    assert result["frozen_parameter_hash_before"]==result["frozen_parameter_hash_after"]
    assert result["restored_projection_exact"] is True
    assert all(result[k]=="off" for k in ("query_teacher","query_retrieval","query_senses","query_history","query_context_memory"))
    taught=[r for r in plan["pairs"] if r["role"]=="taught"]
    control=[r for r in plan["pairs"] if r["role"]=="control"]
    wash=plan["wash"]
    assert len(taught)==len(control)==8 and len(wash)==16
    assert len({r["name"] for r in taught+control+wash})==32
    assert len({r["token"] for r in taught+control+wash})==32
    assert all("support" not in r for r in control)
    supports=[r["support"] for r in taught+wash]
    queries=[q for r in plan["pairs"] for q in r["queries"]]
    assert len(set(queries+supports))==len(queries+supports)
    for r in control:
        assert all(r["name"] not in s for s in supports)
    # Stronger lexical answer audit: no answer appears in any prompt. Only
    # explicit taught/wash response targets are ever optimizer-supervised.
    for r in taught+control+wash:
        assert all(not re.search(r"\b"+re.escape(r["answer"].strip())+r"\b",s.lower())
                   for s in queries+supports)
    schedule=plan["acquisition_batches"]
    assert len(schedule)==128 and len(plan["interference_batches"])==1280
    assert all(len(b)==4 and all(0<=n<8 for n in b) for b in schedule)
    assert all(len(b)==4 and all(0<=n<16 for n in b) for b in plan["interference_batches"])
    assert result["teaching_draws"]=={r["name"]:sum(b.count(i) for b in schedule) for i,r in enumerate(taught)}
    assert result["actual_optimizer_steps"]==128+1280
    n_rows=0
    for stage in ("baseline","0","64","320","640","1280"):
        file=root/f"query-{stage}.json"
        assert result["all_receipts"][file.name]==sha(file)
        rows=json.loads(file.read_text())
        pairs=[(r,i,q) for r in plan["pairs"] for i,q in enumerate(r["queries"])]
        assert len(rows)==len(pairs)==32
        for row,(item,form,prompt) in zip(rows,pairs):
            assert (row["stage"],row["name"],row["role"],row["pair"],row["form"],row["prompt"],row["target"])==(stage,item["name"],item["role"],item["pair"],form,prompt,item["answer"])
            if row["error"] is not None:
                assert row["hit"] is None and row["reply_verbatim"] is None
            else:
                assert type(row["hit"]) is bool and isinstance(row["reply_verbatim"],str)
                assert row["hit"]==(row["reply_verbatim"].strip()==row["target"].strip())
        totals=result["measurements"][stage]
        for group in ("taught","control"):
            subset=[r for r in rows if r["role"]==group]
            assert totals[group]=={"planned":len(subset),"scored":sum(r["hit"] is not None for r in subset),
                                   "hits":sum(r["hit"] is True for r in subset),
                                   "by_form":[sum(r["hit"] is True for r in subset if r["form"]==i) for i in range(2)]}
        if all(totals[g]["planned"]==totals[g]["scored"] for g in ("taught","control")):
            outcomes=[[all(r["hit"] for r in rows if r["pair"]==i and r["role"]==g)
                       for g in ("taught","control")] for i in range(8)]
            wins=sum(a and not b for a,b in outcomes); losses=sum(b and not a for a,b in outcomes)
            n=wins+losses; p=1. if not n else min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n)
            assert totals["paired_both_form_exact"]=={"wins":wins,"losses":losses,"p":p}
        n_rows+=len(rows)
    return {"verified_rows":n_rows,"scored_rows":sum(sum(r[g]["scored"] for g in ("taught","control")) for r in result["measurements"].values()),
            "disjoint_names":32,"disjoint_target_tokens":32,"prompt_overlap":0,
            "plan_sha256":result["plan_sha256"],"summary_sha256":sha(root/"summary.json"),
            "frozen_parameter_hash_equal":True,"projection_restored_exact":True}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    print(json.dumps(audit(p.parse_args().root),sort_keys=True))
