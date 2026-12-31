"""Train-only source-labelled support panel; no torch import for plan audit."""
import random,re

SUPPORT=("A lesson assigns this marker to {name}:", "Complete the teacher record: {name} has marker")
QUERY=("Which marker did the teacher assign to {name}?", "Read back the designation for {name}.")
N=8
STEPS=128
WASH=64
LR=.002
ANCHOR_KL=.5
BIND=.10
CAP_RATIO=.25

def make_plan(seed,tok,source):
    rng=random.Random(seed)
    forbidden=" ".join(SUPPORT+QUERY).lower()+" "+" ".join(r["user"]+" "+r["assistant"] for r in source).lower()
    labels=[]
    for i in range(4,tok.vocab_size):
        word=tok.decode([i])
        if re.fullmatch(r" [a-z]{3,10}",word) and tok.encode(word)==[i] and not re.search(r"\b"+word.strip()+r"\b",forbidden):
            labels.append((i,word))
    rng.shuffle(labels)
    keep=[]
    for i,w in labels:
        if not any(w.strip().startswith(z.strip()) or z.strip().startswith(w.strip()) for _,z in keep):keep.append((i,w))
        if len(keep)==2*N:break
    assert len(keep)==2*N,"insufficient non-overlapping support tokens"
    names=["Qer"+str(v) for v in rng.sample(range(100000,999999),2*N)]
    rows=[]
    for j,(name,(i,w)) in enumerate(zip(names,keep)):
        rows.append(dict(name=name,token=i,answer=w,taught=j<N,support=[x.format(name=name) for x in SUPPORT],query=[x.format(name=name) for x in QUERY],label="TEACHER_NOT_BEAST_VOICE"))
    tr=[q for r in rows[:N] for q in r['support']]
    ev=[q for r in rows for q in r['query']]
    assert len(set(tr+ev))==len(tr+ev) and not set(tr)&set(ev)
    assert all(r['name'].lower() not in forbidden for r in rows)
    assert not set(tr+ev)&{r['user'] for r in source}
    anchor_ids=rng.sample(range(len(source)),32)
    schedule=[dict(items=[(j,rng.randrange(2)) for j in rng.sample(range(N),4)],
                   anchors=rng.sample(anchor_ids[:16],4)) for _ in range(STEPS)]
    wash=[rng.sample(anchor_ids[16:],4) for _ in range(WASH)]
    return dict(seed=seed,items=rows,schedule=schedule,wash=wash,anchor_ids=anchor_ids,
                policy=dict(lr=LR,anchor_kl=ANCHOR_KL,binding=BIND,cap_ratio=CAP_RATIO,steps=STEPS,wash_steps=WASH,
                            teacher_at_eval=False,retrieval_at_eval=False,history_at_eval=False,senses_at_eval=False,
                            train_only_source="zeref-world-onboarding-001",production_routed=False))
