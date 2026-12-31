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
assert rows[0]["plan_sha256"]==sha((p/"plan.json").read_bytes()) and rows[0]["pin"]==60464 and rows[0]["params"]==49994832
s=rows[-1];assert s["kind"]=="summary" and s["restored_exact"] and not s["production_routed"] and s["durable_writes"]==0
q=[r for r in rows if r["kind"]=="query"];assert len(q)==576
look={(g,r["name"],i):v for g,panel in plan["panels"].items() for r in panel["items"] for i,v in enumerate(r["query"])}
assert len(look)==64
assert not set(look.values())&{v for panel in plan["panels"].values() for r in panel["items"] if r["taught"] for v in r["support"]}
for r in q:
    assert r["query"]==look[r["panel"],r["name"],r["form"]] and r["exact"]==(r["reply_verbatim"].strip()==r["target"].strip()) and r["durable_writes"]==0
updates=[r for r in rows if r["kind"]=="update"];assert len(updates)==1344
assert all(r["applied_delta"]<=r["cap"]+2e-5 and r["durable_writes"]==0 for r in updates)
for arm in ("authentic","shuffled","zero"):
    u=[r for r in updates if r["arm"]==arm];assert len(u)==128
    for r,x in zip(u,plan["acquisition"]):
        assert r["phase"]=="acquisition" and r["teacher_rows"]==x["old"] and r["anchor_rows"]==x["anchors"] and r["teacher_weight"]==(0. if arm=="zero" else 1.)
acq=[x for x in rows if x["kind"]=="acquired"];assert len(acq)==1
branch=[x for x in rows if x["kind"]=="branch"];assert len(branch)==3 and all(x["initial_parameter_sha256"]==acq[0]["parameter_sha256"] for x in branch)
assert all(x["initial_moments"]["step_max"]==0 for x in branch )
for arm in plan["policy"]["arms"]:
    u=[r for r in updates if r["arm"]==arm];assert len(u)==320
    for r,x in zip(u,plan["interference"]):
        assert r["phase"]=="interference" and r["new_rows"]==x["new"] and r["replay_rows"]==x["replay"] and r["anchors"]==x["anchors"]
        assert r["replay_weight"]==(.5 if arm in ("combined_reset","projected_combined") else 0.)
        assert r["fisher_lambda"]==(s["fisher"]["lambda_"] if arm in ("combined_reset","projected_combined") else 0.)
        assert r["projection_enabled"]==(arm=="projected_combined")
        assert 0<=r["segment_scale"]<=1 and r["projection_multiplier"]>=0
        assert r["applied_step_norm"]>=0 and r["proposed_step_norm"]>=0 and r["old_gradient_norm"]>=0
        if arm!="projected_combined":
            assert r["projection_multiplier"]==0 and r["segment_scale"]==1
        if r["projection_multiplier"]>0:
            assert r["proposal_old_dot"]>0
            # Float32 writeback roundoff; the projected aggregate gradient
            # does not prove preservation of every old example.
            assert r["applied_old_dot"]<=max(1e-5,1e-4*r["old_gradient_norm"]*r["applied_step_norm"]),r
    for k in ("64","320"):
        for g in ("old","new"):
            scored=[r for r in q if r["arm"]==arm and r["stage"]=="after_"+k and r["panel"]==g]
            assert len(scored)==len({(r["name"],r["form"]) for r in scored})==32
            for group,t in (("taught",True),("cold",False)):
                counts=[sum(r["exact"] for r in scored if r["taught"]==t and r["form"]==j) for j in range(2)]
                assert counts==s["results"]["retention"][arm][k][g][group]
projection={}
for arm in plan["policy"]["arms"]:
    u=[r for r in updates if r["arm"]==arm and r["phase"]=="interference"]
    projection[arm]=dict(conflicting=sum(r["proposal_old_dot"]>0 for r in u),projected=sum(r["projection_multiplier"]>0 for r in u),segment_limited=sum(r["segment_scale"]<1 for r in u),near_zero_steps=sum(r["applied_step_norm"]<1e-7 for r in u),mean_step=sum(r["applied_step_norm"] for r in u)/len(u))
print(json.dumps(dict(audit="projection retention journal verified",seed=plan["seed"],queries=len(q),updates=len(updates),journal_head=prev,comparisons=s["comparisons"],projection=projection),sort_keys=True))
