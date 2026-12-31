"""Independent matched schedule, hash-chain and native answer audit."""
import hashlib,json,sys
from pathlib import Path
p=Path(sys.argv[1]);plan=json.loads((p/"plan.json").read_text());rows=[json.loads(x) for x in (p/"journal.jsonl").read_text().splitlines()]
sha=lambda b:hashlib.sha256(b).hexdigest()
prev="0"*64
for r in rows:
    assert r["previous_sha256"]==prev
    b=dict(r);d=b.pop("entry_sha256")
    assert sha(json.dumps(b,sort_keys=True,separators=(",",":"),allow_nan=False).encode())==d
    prev=d
assert rows[0]["plan_sha256"]==sha((p/"plan.json").read_bytes()) and rows[0]["pin"]==60144 and rows[0]["params"]==49994832
s=rows[-1];assert s["kind"]=="summary" and s["restored_exact"] and not s["production_routed"] and s["durable_writes"]==0
q=[r for r in rows if r["kind"]=="query"];assert len(q)==832
look={(g,r["name"],i):v for g,panel in plan["panels"].items() for r in panel["items"] for i,v in enumerate(r["query"])}
assert len(look)==64
assert not set(look.values())&{v for panel in plan["panels"].values() for r in panel["items"] if r["taught"] for v in r["support"]}
for r in q:
    assert r["query"]==look[r["panel"],r["name"],r["form"]] and r["exact"]==(r["reply_verbatim"].strip()==r["target"].strip()) and r["durable_writes"]==0
updates=[r for r in rows if r["kind"]=="update"];assert len(updates)==1984
assert all(r["applied_delta"]<=r["cap"]+2e-5 and r["durable_writes"]==0 for r in updates)
for arm in ("authentic","shuffled","zero"):
    u=[r for r in updates if r["arm"]==arm];assert len(u)==128
    for r,x in zip(u,plan["acquisition"]):
        assert r["phase"]=="acquisition" and r["teacher_rows"]==x["old"] and r["anchor_rows"]==x["anchors"] and r["teacher_weight"]==(0. if arm=="zero" else 1.)
acq=[x for x in rows if x["kind"]=="acquired"];assert len(acq)==1
branch=[x for x in rows if x["kind"]=="branch"];assert len(branch)==5 and all(x["initial_parameter_sha256"]==acq[0]["parameter_sha256"] for x in branch)
assert next(x for x in branch if x["arm"]=="naive_carry")["initial_moments"]==acq[0]["moments"]
assert all(x["initial_moments"]["step_max"]==0 for x in branch if x["arm"]!="naive_carry")
for arm in plan["policy"]["arms"]:
    u=[r for r in updates if r["arm"]==arm];assert len(u)==320
    for r,x in zip(u,plan["interference"]):
        assert r["phase"]=="interference" and r["new_rows"]==x["new"] and r["replay_rows"]==x["replay"] and r["anchors"]==x["anchors"]
        assert r["replay_weight"]==(.5 if arm in ("replay_reset","combined_reset") else 0.)
        assert r["fisher_lambda"]==(s["fisher"]["lambda_"] if arm in ("fisher_reset","combined_reset") else 0.)
    for k in ("64","320"):
        for g in ("old","new"):
            scored=[r for r in q if r["arm"]==arm and r["stage"]=="after_"+k and r["panel"]==g]
            assert len(scored)==len({(r["name"],r["form"]) for r in scored})==32
            for group,t in (("taught",True),("cold",False)):
                counts=[sum(r["exact"] for r in scored if r["taught"]==t and r["form"]==j) for j in range(2)]
                assert counts==s["results"]["retention"][arm][k][g][group]
print(json.dumps(dict(audit="teacher retention journal verified",seed=plan["seed"],queries=len(q),updates=len(updates),journal_head=prev,comparisons=s["comparisons"]),sort_keys=True))
