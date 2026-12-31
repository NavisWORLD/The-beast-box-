"""Independent journal verification and raw exact-text recomputation."""
import hashlib,json,sys
from pathlib import Path
p=Path(sys.argv[1]);plan=json.loads((p/"plan.json").read_text());rows=[json.loads(x) for x in (p/"journal.jsonl").read_text().splitlines()]
sha=lambda b:hashlib.sha256(b).hexdigest()
prev="0"*64
for row in rows:
    assert row["previous_sha256"]==prev
    body=dict(row);digest=body.pop("entry_sha256")
    assert sha(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode())==digest
    prev=digest
assert rows[0]["plan_sha256"]==sha((p/"plan.json").read_bytes())
assert rows[0]["pin"]==60144 and rows[0]["parameter_count"]==49994832
assert rows[-1]["kind"]=="summary" and rows[-1]["restored_exact"] and not rows[-1]["production_routed"] and rows[-1]["durable_writes"]==0
q=[x for x in rows if x["kind"]=="query"];assert len(q)==224
look={(r["name"],i):v for r in plan["items"] for i,v in enumerate(r["query"])}
assert len(look)==32
assert not set(look.values())&{t for r in plan["items"][:8] for t in r["support"]}
for row in q:
    assert row["query"]==look[row["name"],row["form"]]
    assert row["exact"]==(row["reply_verbatim"].strip()==row["target"].strip())
    assert row["durable_writes"]==0
for arm in ("authentic","shuffled","zero"):
    u=[x for x in rows if x["kind"]=="update" and x["arm"]==arm]
    assert len(u)==192 and all(x["applied_delta"]<=x["cap"]+2e-5 and x["durable_writes"]==0 for x in u)
    for r,s in zip(u[:128],plan["schedule"]):
        assert r["phase"]=="acquisition" and r["teacher_rows"]==s["items"] and r["anchor_rows"]==s["anchors"]
        assert r["teacher_gradient_weight"]==(0. if arm=="zero" else 1.)
    for r,s in zip(u[128:],plan["wash"]):
        assert r["phase"]=="wash" and r["teacher_rows"]==[] and r["anchor_rows"]==s and r["teacher_gradient_weight"]==0.
    for stage,key in (("immediate","immediate"),("after_64","delayed")):
        scored=[x for x in q if x["arm"]==arm and x["stage"]==stage]
        assert len(scored)==len({(x["name"],x["form"]) for x in scored})==32
        for group,flag in (("taught",True),("cold",False)):
            counts=[sum(x["exact"] for x in scored if x["taught"]==flag and x["form"]==j) for j in range(2)]
            assert counts==rows[-1]["scores"][arm][key][group]
print(json.dumps({"audit":"matched native teacher gradient journal verified","seed":plan["seed"],"native_queries":len(q),"updates":576,"journal_head":prev,"summary":rows[-1]["comparisons"]},sort_keys=True))
