"""Prelocked independent old/new teacher panels; no torch import."""
import random,re
N=8;ACQ=128;WASH=320
SUPPORT=("A lesson assigns this marker to {name}:", "Complete the teacher record: {name} has marker")
QUERY=("Name the learned emblem attached to {name}.","Which designation belongs to the example {name}?")
ARMS=("naive_carry","naive_reset","replay_reset","fisher_reset","combined_reset")
def make_retention_plan(seed,tok,source,prior_ids=()):
    rng=random.Random(seed)
    forbidden=" ".join(SUPPORT+QUERY).lower()+" "+" ".join(r["user"]+" "+r["assistant"] for r in source).lower()
    labels=[]
    for i in range(4,tok.vocab_size):
        w=tok.decode([i])
        if i not in prior_ids and re.fullmatch(r" [a-z]{3,10}",w) and tok.encode(w)==[i] and not re.search(r"\b"+w.strip()+r"\b",forbidden):
            labels.append((i,w))
    rng.shuffle(labels);chosen=[]
    for i,w in labels:
        if not any(w.strip().startswith(z.strip()) or z.strip().startswith(w.strip()) for _,z in chosen):chosen.append((i,w))
        if len(chosen)==4*N:break
    assert len(chosen)==4*N,"insufficient disjoint support tokens"
    names=["Vur"+str(v) for v in rng.sample(range(100000,999999),4*N)]
    panels={}
    for k,group in enumerate(("old","new")):
        items=[]
        for j in range(2*N):
            idx=k*2*N+j;name=names[idx];i,w=chosen[idx]
            items.append(dict(name=name,token=i,answer=w,taught=j<N,support=[x.format(name=name) for x in SUPPORT],
                query=[x.format(name=name) for x in QUERY],label="TEACHER_NOT_BEAST_VOICE"))
        panels[group]=dict(items=items)
    all_items=panels["old"]["items"]+panels["new"]["items"]
    tr=[q for r in all_items if r["taught"] for q in r["support"]];ev=[q for r in all_items for q in r["query"]]
    assert len(set(tr+ev))==len(tr+ev) and not set(tr)&set(ev)
    assert all(r["name"].lower() not in forbidden for r in all_items)
    assert not set(tr+ev)&{r["user"] for r in source}
    anchor_ids=rng.sample(range(len(source)),32)
    def batch(num):return [(j,rng.randrange(2)) for j in rng.sample(range(N),num)]
    acq=[dict(old=batch(4),anchors=rng.sample(anchor_ids[:16],4)) for _ in range(ACQ)]
    wash=[dict(new=batch(4),replay=batch(2),anchors=rng.sample(anchor_ids[16:],4)) for _ in range(WASH)]
    return dict(seed=seed,panels=panels,acquisition=acq,interference=wash,anchor_ids=anchor_ids,prior_ids_excluded=sorted(prior_ids),
                policy=dict(acq=ACQ,interference=WASH,measure_at=[64,320],arms=ARMS,old_replay_weight=.5,
                    fisher_clip=100.,fisher_lambda_rule="clip(0.5 * initial new gradient norm / norm(F * old displacement),1e-4,10)",
                    teacher_at_eval=False,retrieval_at_eval=False,history_at_eval=False,senses_at_eval=False,production_routed=False))
