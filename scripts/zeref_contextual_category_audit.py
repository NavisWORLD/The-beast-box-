"""Score raw heldout native replies, exact string and category proxy distinct."""
import argparse
import json
import math
from pathlib import Path
import random
import re
from statistics import mean

def norm(text):
    return " ".join(re.sub(r"[^a-z0-9 ]"," ",text.lower()).split())

def score(rows):
    if len(rows)!=96 or len({(r["subject"],r["form"]) for r in rows})!=96:
        raise ValueError("expected distinct 24x4 probe rows")
    for r in rows:
        n=norm(r["reply"]);expected=norm(r["expected"]);foil=norm(r["foil"])
        r["exact"]=n in (expected,"a "+expected,"an "+expected,"the "+expected)
        r["category_proxy"]=bool(re.search(r"(?<!\w)"+re.escape(expected)+r"(?!\w)",n)) and not bool(re.search(r"(?<!\w)"+re.escape(foil)+r"(?!\w)",n))
    forms=sorted({r["form"] for r in rows})
    subjects=sorted({r["subject"] for r in rows})
    per={s:{r["form"]:r for r in rows if r["subject"]==s} for s in subjects}
    rng=random.Random(131)
    by_form={}
    for f in forms:
        selected=[per[s][f] for s in subjects]
        boot=sorted(mean(per[rng.choice(subjects)][f]["margin"] for _ in subjects) for _ in range(2000))
        by_form[f]=dict(n=len(selected),exact=sum(r["exact"] for r in selected),category_proxy=sum(r["category_proxy"] for r in selected),margin_mean=mean(r["margin"] for r in selected),margin_cluster95=[boot[49],boot[1949]])
    # Paired lexical-proxy support vs cold, not independent recall.
    a=sum(per[s]["supported"]["category_proxy"] and not per[s]["cold"]["category_proxy"] for s in subjects)
    b=sum(not per[s]["supported"]["category_proxy"] and per[s]["cold"]["category_proxy"] for s in subjects)
    n=a+b;p=min(1.0,2*sum(math.comb(n,k) for k in range(min(a,b)+1))/2**n) if n else 1.0
    return dict(schema="zeref-contextual-category-baseline/v1",checkpoint="78b074e5281512264f0e82ae85925f7dd7ee0b17a8e8d265b46126d190fee554",
                pin=60144,mode="native ONNX greedy 16 new tokens; zero cond62; no teacher/retrieval/history/durable writes",
                rows=len(rows),by_form=by_form,paired_support_vs_cold=dict(support_only=a,cold_only=b,p_exact=p),
                note="Category mention without foil is a lexical proxy, not semantic mastery. Cold is existing knowledge control, not independent learned retention.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--raw",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    rows=json.loads(a.raw.read_text());result=score(rows)
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
