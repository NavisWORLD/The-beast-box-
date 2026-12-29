"""Disposable 59,504 native corrective experiment, never a production pin.

Exact user test prompts and recall labels are sealed from support/dev.
No teacher, retrieved answers, senses, or forced output is present at query.
The baseline and adapter use identical prompts, bounds and fixed seeds.
"""
import argparse
import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path

import torch
from rawrphos.inference.engine import Engine
from .zeref_talk_repair import SOURCE, assess, bounded_adjustment, normalize
from .zeref_educational_screen import prompt_hash, screen_mix_rows
from .zeref_talk_github import door_reply_score

PIN = "3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37"
ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "evidence" / SOURCE / "dialogue.jsonl"
DEV = [
    ("Greeting from another walker: hi there.", "Hi there, friend.", "I am scared."),
    ("I am frustrated by this.", "I understand that is frustrating.", "Hello there."),
    ("Try a different answer, please.", "I will try something different.", "I am glad you are."),
    ("Tell me why people carry umbrellas.", "Because rain can make them wet.", "I am glad you are."),
]
TEST = [
    ("Ugh", "I understand that is frustrating.", "I am glad you are."),
    ("It's time to grow up zeref", "I can learn and improve.", "I am glad you are."),
    ("Stop repeating", "I will try a different answer.", "I am glad you are."),
    ("Heya", "Hello there.", "I am glad you are."),
    ("Why not say hello to me", "Because I may have misunderstood your greeting. Hello!", "I am glad you are."),
    ("Are you scared of me", "I have no reason to assume that you are dangerous.", "A small planet."),
    ("What are you", "I am Zeref, a computational beast.", "I am glad you are."),
]
TRANSFER = [
    ("I am bothered by these replies.", "I can understand your frustration.", "I am a star."),
    ("Quit repeating yourself, little friend.", "I will try another way.", "I am a star."),
    ("Good evening, companion.", "Good evening.", "I am a star."),
    ("Which beast are you exactly?", "I am Zeref.", "I am glad."),
]
COLORS = ("turquoise", "ochre")
def read_rows(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]

def prompt(history, q):
    return "\n".join(x["role"] + ": " + x["content"] for x in history[-6:] + [{"role":"user","content":q}]) + "\nassistant:"

def row_nll(e, q, a, history=(), gradient=False):
    p = prompt(list(history), q)
    # Break at the assistant boundary; the leading-space answer and EOS
    # are the only targets. No target token is supplied at generation.
    pre = e.tokenizer.encode(p, add_bos=True)
    ans = e.tokenizer.encode(" " + a, add_eos=True)
    full = pre + ans
    x, y = torch.tensor([full[:-1]]), torch.tensor([full[1:]])
    y[:, :len(pre)-1] = -100
    result = e.model(x,targets=y)
    return result["loss"]

def margin(e, q, a, b, history=()):
    with torch.no_grad():
        return float(row_nll(e,q,b,history)-row_nll(e,q,a,history))

def score_reply(q, reply, history, recipe):
    v = assess(q, reply, history)
    d = door_reply_score(reply,q,history)
    return d["score"] + bounded_adjustment(v, recipe["repeat"], recipe["bonus"]), v

BASE = {"draws":1,"rp":1.15,"ngram":3,"repeat":0.0,"bonus":0.0}
OPTIONS = [
    {"draws":2,"rp":1.15,"ngram":3,"repeat":2.0,"bonus":0.75},
    {"draws":2,"rp":1.3,"ngram":4,"repeat":2.0,"bonus":0.75},
]

def session(e, fixtures, recipe):
    h, out = [], []
    for i,(q,a,b) in enumerate(fixtures):
        p = prompt(h,q)
        candidates = []
        for j in range(recipe["draws"]):
            reply=e.complete(p, temperature=0.3 if j == 0 else 0.6,
                             max_tokens=20,seed=67 + i*19+j,
                             repetition_penalty=recipe["rp"],no_repeat_ngram=recipe["ngram"])
            score, metrics=score_reply(q,reply,h,recipe)
            candidates.append({"reply":reply,"rank":score,**metrics})
        selected = max(range(len(candidates)),key=lambda j:candidates[j]["rank"])
        reply=candidates[selected]["reply"]
        out.append({"prompt":q,"reply":reply,"selected":selected,"candidates":candidates,
                    "margin_nats_per_token":margin(e,q,a,b,h),**assess(q,reply,h)})
        h.extend([{"role":"user","content":q},{"role":"assistant","content":reply}])
    return out

def count_rows(rows):
    return {"n":len(rows),"form_hits":sum(x.get("intent_form_hit") is True for x in rows),
            "exact_recent_repeats":sum(x["exact_recent_repeat"] for x in rows),
            "third_identical":sum(x["third_identical"] for x in rows),
            "drift":sum(x["unsolicited_identity_or_fear"] for x in rows),
            "mean_margin_nats_per_token":sum(x["margin_nats_per_token"] for x in rows)/len(rows)}

def recall(e, recipe):
    # Disjoint color labels. Exposure and no-exposure controls have the same
    # query, with only the explicit declaration present or absent in context.
    rows=[]
    for i,color in enumerate(COLORS):
        q="Which color did I tell you to remember?"
        for arm in ("visible","absent"):
            history = [{"role":"user","content":"Remember this color: "+color+"."},
                       {"role":"assistant","content":"I will try."}] if arm=="visible" else []
            reply=e.complete(prompt(history,q),temperature=0,max_tokens=16,seed=67,
                             repetition_penalty=recipe["rp"],no_repeat_ngram=recipe["ngram"])
            rows.append({"arm":arm,"color":color,"prompt":q,"reply":reply,
                         "exact_label_present":color in normalize(reply).split()})
    return rows

def fit(e, train, replay, steps, seed=129):
    rng=random.Random(seed)
    # Freeze all but final native block and final norm. No backbone, HER54,
    # cond62, fast matrix or checkpoint file is replaced.
    for p in e.model.parameters(): p.requires_grad_(False)
    tuned=list(e.model.blocks[-1].parameters())+list(e.model.norm.parameters())
    for p in tuned:p.requires_grad_(True)
    opt=torch.optim.AdamW(tuned,lr=2e-4,weight_decay=0.01)
    support=train[:]
    rng.shuffle(support)
    seen=Counter(); progress=[]
    for step in range(steps):
        # Every step draws two support and one replay row. The replay
        # material is original public support, disjoint from the probes.
        batch=[support[(step*2+i)%len(support)] for i in range(2)]+[replay[step%len(replay)]]
        opt.zero_grad(set_to_none=True)
        losses=[]
        for r in batch:
            loss=row_nll(e,r["user"],r["assistant"])
            if not torch.isfinite(loss):raise ValueError("nonfinite loss")
            (loss/len(batch)).backward(); losses.append(float(loss.detach()))
            seen[r["source"]]+=1
        torch.nn.utils.clip_grad_norm_(tuned,1.0)
        opt.step()
        progress.append(sum(losses)/len(batch))
    return {"steps":steps,"draws":dict(seen),"params":sum(p.numel() for p in tuned),
            "first_loss":progress[0],"last_loss":progress[-1],"lr":2e-4,
            "replay_ratio":1/3,"support_round_robin":True}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--checkpoint",required=True)
    ap.add_argument("--out",required=True);ap.add_argument("--steps",type=int,default=18)
    args=ap.parse_args()
    rows=read_rows(PACK)
    replay=read_rows(ROOT/"evidence/zeref-world-onboarding-002/dialogue.jsonl")
    sealed={prompt_hash(q) for q,_,_ in DEV+TEST+TRANSFER}|{prompt_hash("Which color did I tell you to remember?")}
    train_hash={prompt_hash(r["user"]) for r in rows+replay}
    if sealed & train_hash: raise ValueError("probe prompt leaked into support")
    for r in rows+replay:
        if r["split"]!="train" or r["label"]!="TAUGHT":raise ValueError("not train-only")
    if any(c in (r["user"]+" "+r["assistant"]).lower() for r in rows for c in COLORS):
        raise ValueError("scored color leaked into support")
    admitted, screen=screen_mix_rows(rows)
    if len(admitted)!=len(rows):raise ValueError("screen rejected corrective rows")
    admitted_replay, replay_screen=screen_mix_rows(replay)
    if len(admitted_replay)!=len(replay):raise ValueError("replay screening failed")
    torch.manual_seed(129)
    e=Engine(args.checkpoint,max_new_tokens=64,threads=4,expected_sha256=PIN)
    if e.metadata["training_steps"]!=59504:raise ValueError("wrong pin")
    # Immutable baseline, then select profile on dev before reading holdout.
    dev=[session(e,DEV,r) for r in OPTIONS]
    def rank(i):
        c=count_rows(dev[i]);return (c["form_hits"]-c["exact_recent_repeats"]-c["drift"],-i)
    selected=max(range(len(OPTIONS)),key=rank); recipe=OPTIONS[selected]
    baseline=session(e,TEST,BASE); transfer0=session(e,TRANSFER,BASE); recall0=recall(e,BASE)
    transport=session(e,TEST,recipe)
    before={k:hashlib.sha256(v.detach().cpu().numpy().tobytes()).hexdigest()
            for k,v in e.model.state_dict().items() if not k.startswith(("blocks.45.","norm."))}
    fit_receipt=fit(e,admitted,admitted_replay,args.steps)
    after=session(e,TEST,recipe); transfer1=session(e,TRANSFER,recipe); recall1=recall(e,recipe)
    frozen=all(hashlib.sha256(e.model.state_dict()[k].detach().cpu().numpy().tobytes()).hexdigest()==v for k,v in before.items())
    if not frozen:raise ValueError("frozen base mutated")
    result={"schema":"zeref-talk-repair-native-probe-v1","pin":59504,"checkpoint_sha256":PIN,
            "environment":"local CPU diagnostic; no production write; native 46-layer model",
            "labels":{"reply":"verbatim native","support":"TAUGHT TEACHER_NOT_BEAST_VOICE","score":"DERIVED proxy"},
            "holdout":{"prompt_hashes":sorted(sealed),"train_overlap":0,"screen":screen,"replay_screen":replay_screen,
                       "color_labels_disjoint":True,"query_teacher_retrieval_senses_off":True},
            "dev":{"recipes":OPTIONS,"rows":dev,"selected":selected,"frozen_before_test":True},
            "before":{"rows":baseline,"summary":count_rows(baseline),"transfer":transfer0,"recall":recall0},
            "decode_only":{"rows":transport,"summary":count_rows(transport)},
            "after":{"rows":after,"summary":count_rows(after),"transfer":transfer1,"recall":recall1},
            "fit":fit_receipt,"frozen_base_verified":frozen,
            "independent_recollection_proven":False,
            "notes":["Intent is a lexical proxy; no semantic or wake claim.","Recall is contextual copy positive vs absent, not independent association acquisition.",
                     "State isolated per generated candidate; no persistent owner writes.","No cond62 live probe in this diagnostic."]}
    Path(args.out).write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:result[k]["summary"] for k in ("before","decode_only","after")},indent=2))
if __name__=="__main__":main()
