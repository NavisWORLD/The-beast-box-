"""Public train-only language anchors on exact C129 last1 synthetic diagnostic."""
import argparse, collections, gzip, hashlib, json, math, os, random, re, sys, time
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
import zeref_adaptive_consolidation_c129 as A
import zeref_capacity_c129 as C
from zeref_last_block_binding_c129 import PIN,N,STEPS,LR,MAX_TOKENS,frame,hashes,write,hashfile

DS=60071;TS=60073;DEV_W=160;TEST_W=320
CANDIDATES=(.25,.75);REPLAY=.25
A.FORMS={
 "dev":{"support":("For this glossary practice, {name} has the marker:","Add an association for lesson identifier {name}:"),
 "query":("Tell me the marker associated with {name}.","Recall the assigned lesson code for {name}."),
 "wash":"A separate exercise gives index {name} this value:"},
 "test":{"support":("In our isolated study notebook, the sign for {name} is:","Learn this label linked to item {name}:"),
 "query":("What is the unique designation linked to {name}?","Return what was assigned to the named item {name}."),
 "wash":"Unrelated learning card: the code for subject {name} is:"}}

def sha(b):return hashlib.sha256(b).hexdigest()
def normtext(s):return " ".join(re.findall(r"[^\W_]+",s.lower(),re.UNICODE))
def grams(s,n=8):
    w=normtext(s).split();return {tuple(w[i:i+n]) for i in range(max(0,len(w)-n+1))}

def rows_jsonl(path):
    return [(i+1,json.loads(l),sha(l.encode())) for i,l in enumerate(path.read_text(encoding="utf-8").splitlines()) if l.strip()]

def source_anchors(tok,repo,train_gz,full_holdout):
    sys.path.insert(0,str(repo/"scripts"))
    from zeref_educational_screen import load_oracle,_gate_hashes,prompt_hash
    from zeref_chat_corpus import held,world_gate_prompts,world_overlaps
    from zeref_dictionary_shelf import validate_entry
    manifest=json.loads((repo/"evidence/zeref-english-001/manifest.json").read_text())
    raw=train_gz.read_bytes();plain=gzip.decompress(raw);heldraw=full_holdout.read_bytes()
    assert sha(raw)==manifest["files"]["train.jsonl.gz"]["sha256"] and sha(plain)==manifest["files"]["train.jsonl.gz"]["jsonl_sha256"] and sha(heldraw)==manifest["files"]["heldout.jsonl"]["sha256"]
    assert manifest["data_branch"]["commit"]=="f44363353df11b39d9fa283271da50be17adeb0f" and manifest["owner_approval"]
    oracle=load_oracle();deny=set(oracle["hashes"])|set(_gate_hashes(held))
    old=os.getcwd()
    try:os.chdir(repo);near_gate=world_gate_prompts()
    finally:os.chdir(old)
    heldrows=[json.loads(l) for l in heldraw.decode().splitlines() if l.strip()]
    assert len(heldrows)==manifest["files"]["heldout.jsonl"]["rows"]==807
    heldnorm={normtext(r["text"]) for r in heldrows}
    heldsets=[set(normtext(r["text"]).split()) for r in heldrows]
    heldgrams=set().union(*(grams(r["text"]) for r in heldrows))
    # Also use all existing public visible evaluation-prompt hashes in the gate.
    def english_near(text):
        n=normtext(text);w=set(n.split())
        return n in heldnorm or bool(grams(text)&heldgrams) or any(w and t and len(w&t)/len(w|t)>=.5 for t in heldsets)
    def prompt_ok(q):
        try:h=prompt_hash(q)
        except ValueError:return False
        return h not in deny and not world_overlaps(q,near_gate)
    def secrets(s):
        return bool(re.search(r"(?:[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:\d[\s.()-]*){9,}|(?:api[_-]?key|password|token|bearer)\s*[:=]\s*\S+)",s,re.I))
    sources={s["source"]:s for s in manifest["sources"]}
    train=[json.loads(l) for l in plain.decode().splitlines() if l.strip()]
    assert len(train)==manifest["files"]["train.jsonl.gz"]["rows"]
    counts=collections.Counter();selected=[]
    # Deterministic hash-first source admission; eight book and eight public-human dialogue rows.
    for kind in ("book","dialogue"):
        n=0
        for r in sorted((t for t in train if t.get("kind")==kind),key=lambda row:row["row_sha256"]):
            counts[kind+"_examined"]+=1
            source=sources.get(r.get("source"))
            assert source and source["kind"]==kind and source["licence"]==r["licence"] and source["model_generated"] is False
            assert sha(r["text"].encode())==r["row_sha256"] and r["label"]=="RECORDED_CORPUS"
            ids=tok.encode(r["text"],add_bos=True,add_eos=False)[:65]
            if len(ids)!=65 or secrets(r["text"]) or english_near(r["text"]) or english_near(tok.decode(ids[1:])) or not prompt_ok(r["text"]):
                counts[kind+"_screened_out"]+=1;continue
            selected.append(dict(kind=kind,source=r["source"],source_url=source.get("url"),license=r["licence"],label=r["label"],source_text=r["text"],source_row_sha256=r["row_sha256"],trained_text=tok.decode(ids[1:]),ids=ids[:-1],targets=ids[1:]))
            n+=1
            if n==8:break
        assert n==8,(kind,n)
    def chat_row(kind,q,a,source,license,origin,rowhash,line):
        prefix=tok.encode(frame(q),add_bos=True);answer=tok.encode(" "+a,add_eos=True)
        seq=prefix+answer
        if len(seq)>65 or len(answer)<2 or not prompt_ok(q) or english_near(q+" "+a) or secrets(q+a) or re.search(r"\b(cory|emeth|dad)\b",q+" "+a,re.I):return None
        targets=[-100]*(len(prefix)-1)+answer
        assert len(seq)-1==len(targets)
        return dict(kind=kind,source=source,license=license,origin=origin,source_row_sha256=rowhash,source_line=line,prompt=q,answer=a,ids=seq[:-1],targets=targets,label="TAUGHT_ANCHOR")
    shelf=repo/"evidence/zeref-dictionary-shelf/entries.jsonl";n=0
    for i,r,h in sorted(rows_jsonl(shelf),key=lambda t:t[2]):
        counts["dictionary_examined"]+=1
        if not validate_entry(r):counts["dictionary_screened_out"]+=1;continue
        q=f"What does {r['word']} mean?"
        pos=r.get("part_of_speech") or "";a=f"{r['word']} ({pos}): {r['definition']}" if pos else f"{r['word']}: {r['definition']}"
        # Screen all fixed definition/use/copy/door/long prompt forms against hashes.
        from zeref_study_recollection import prompts
        if any(prompt_hash(x) in deny for x in prompts(r["word"]).values()):counts["dictionary_screened_out"]+=1;continue
        x=chat_row("dictionary",q,a,"evidence/zeref-dictionary-shelf/entries.jsonl",r["license"],r["source_url"],h,i)
        if not x:counts["dictionary_screened_out"]+=1;continue
        selected.append(x);n+=1
        if n==8:break
    assert n==8,n
    intent=repo/"evidence/zeref-talk-repair-129/dialogue.jsonl";n=0
    for i,r,h in sorted(rows_jsonl(intent),key=lambda t:t[2]):
        counts["intent_examined"]+=1
        assert r["label"]=="TAUGHT" and r["split"]=="train" and r["license"]=="original" and r["source"]=="zeref-talk-repair-129"
        x=chat_row("intent",r["user"],r["assistant"],"evidence/zeref-talk-repair-129/dialogue.jsonl",r["license"],r["origin"],h,i)
        if not x:counts["intent_screened_out"]+=1;continue
        selected.append(x);n+=1
        if n==8:break
    assert n==8,n
    assert len(selected)==32 and len({r["source_row_sha256"] for r in selected})==32
    audit=dict(schema="zeref-public-anchor-screen/v1",manifest_sha256=hashfile(repo/"evidence/zeref-english-001/manifest.json"),english_train_gzip_sha256=sha(raw),english_train_jsonl_sha256=sha(plain),english_full_holdout_sha256=sha(heldraw),english_data_commit=manifest["data_branch"]["commit"],english_owner_approval=manifest["owner_approval"],full_english_holdout_rows=len(heldrows),dictionary_file_sha256=hashfile(shelf),intent_file_sha256=hashfile(intent),oracle_hash_count=oracle["oracle_hash_count"],combined_exact_hash_count=len(deny),oracle_file_sha256=oracle["oracle_file_sha256"],visible_gate_near_sets=len(near_gate),counts=dict(counts),selected_by_kind=dict(collections.Counter(r["kind"] for r in selected)),
               near_rule="no normalized exact equality, any shared contiguous 8-word phrase, or word-set Jaccard >=.5 against all 807 public English heldout rows; visible gate/heldout prompt content-word Jaccard >=.5; private oracle exact normalized hashes only (near-private cannot be claimed); known dictionary forms exact-screened; secret/PII shape screen; no owner private rows")
    return selected,audit

def build_plan(tok,priors,anchors):
    dev=A.panel(DS,"Fex","dev");test=A.panel(TS,"Ruz","test")
    rows=dev["pairs"]+dev["wash"]+test["pairs"]+test["wash"]
    prompts=[p for panel in (dev,test) for r in panel["pairs"] for p in r["support_shapes"]+r["queries"]]+[p for panel in (dev,test) for r in panel["wash"] for p in [r["support"],*r["queries"]]]
    assert len({r["name"] for r in rows})==64 and len(set(prompts))==len(prompts) and not {r["name"] for r in priors}.intersection(r["name"] for r in rows)
    prior_ids={r["token"] for r in priors};anchor_ids={i for r in anchors for i in r["ids"]+r["targets"] if i>=0};prompt_ids=set().union(*(set(tok.encode(q,add_bos=True)) for q in prompts))
    candidates=[]
    for i in range(4,tok.vocab_size):
        x=tok.decode([i])
        if i not in prior_ids|anchor_ids|prompt_ids and re.fullmatch(r" [a-z]{4,10}",x) and tok.encode(x)==[i] and not any(re.search(r"\b"+re.escape(x.strip())+r"\b",q.lower()) for q in prompts):candidates.append((i,x))
    rng=random.Random("anchor-target-lock-60071-60073");rng.shuffle(candidates);used=[]
    for i,x in candidates:
        if any(x.strip().startswith(v.strip()) or v.strip().startswith(x.strip()) for _,v in used):continue
        used.append((i,x))
        if len(used)==64:break
    assert len(used)==64
    for r,(i,x) in zip(rows,used):r.update(token=i,answer=x)
    for panel in (dev,test):
        m=random.Random(panel["seed"]+999)
        def schedule(steps):
            q=[]
            for _ in range(steps//32):
                b=list(range(32));m.shuffle(b);q.extend(b)
            assert len(q)==steps;return q
        panel["acquisition_anchors"]=schedule(256);panel["wash_anchors"]=schedule(320)
    return dict(schema="zeref-c129-language-anchor-plan/v1",dev=dev,test=test,anchors=anchors,anchor_real_token_ids=len(anchor_ids),
                prior_target_ids_excluded=sorted(prior_ids),target_prompt_or_anchor_token_overlap=0,candidates=list(CANDIDATES),
                policy=dict(acquisition_steps=256,dev_interference_steps=160,test_interference_steps=320,acquisition_cap_ratio=.25,interference_cap_ratio=.50,
                            support_replay_weight=.25,anchor_ce_weights=list(CANDIDATES),null_anchor_weight=0.,
                            dev_selection="qualify if old/new TRAIN full exact each>=13/16 and train anchor mean CE<=pin train-anchor CE+.1; select max min(old,new),sum, then lower anchor CE, then lower max old/new CE, then lower beta; no test or official English NLL in selection",
                            query_teacher=False,query_retrieval=False,query_history=False,query_senses=False,query_context_memory=False,abstention_exact_strings=sorted(A.ABSTAIN)))

def synth(tok,prompt,target):
    prefix=tok.encode(prompt,add_bos=True)
    return dict(ids=prefix+[target],targets=[-100]*(len(prefix)-1)+[target,tok.eos_id])

@torch.no_grad()
def caprow(e,item):
    m=e.model;ids=torch.tensor([item["ids"]]);y=torch.tensor(item["targets"]);seen=[]
    hook=m.blocks[-1].register_forward_pre_hook(lambda mod,args:seen.append(tuple(v.detach().clone() for v in args[:3])))
    try:actual=m(ids)["logits"][0,y!=-100].detach()
    finally:hook.remove()
    assert len(seen)==1;h,st,mask=seen[0]
    return dict(h=h[0],s=st[0],length=ids.shape[1],y=y,actual=actual)

def batch(rows):
    maxlen=max(r["length"] for r in rows)
    h=torch.stack([F.pad(r["h"],(0,0,0,maxlen-r["length"])) for r in rows])
    s=torch.stack([F.pad(r["s"],(0,0,0,maxlen-r["length"])) for r in rows])
    y=torch.stack([F.pad(r["y"],(0,maxlen-r["length"]),value=-100) for r in rows])
    mask=torch.arange(maxlen)[None,:]<torch.tensor([r["length"] for r in rows])[:,None]
    return h,s,y,mask

def losses(m,b,return_logits=False):
    h,s,y,mask=b
    x,*_=m.blocks[-1](h,s,mask);x,*_=m.hebbian(x);valid=y!=-100
    z=m.norm(x[valid])@m.token.weight.T;targets=y[valid]
    ce=F.cross_entropy(z,targets,reduction="none")
    ns=valid.sum(-1).tolist();parts=ce.split(ns);ls=torch.stack([x.mean() for x in parts])
    return (ls,z.split(ns),targets.split(ns)) if return_logits else ls

@torch.no_grad()
def prepare(e,panel,anchors):
    t=e.tokenizer;taught=[r for r in panel["pairs"] if r["role"]=="taught"]
    old=[[caprow(e,synth(t,q,r["token"])) for q in r["support_shapes"]] for r in taught]
    wash=[caprow(e,synth(t,r["support"],r["token"])) for r in panel["wash"]]
    language=[caprow(e,r) for r in anchors]
    all_rows=[x for rr in old for x in rr]+wash+language;maxerr=0.
    for i in range(0,len(all_rows),4):
        b=all_rows[i:i+4];_,z,_=losses(e.model,batch(b),True)
        for r,a in zip(b,z):
            err=float((r["actual"]-a).abs().max());maxerr=max(maxerr,err)
            assert torch.allclose(r["actual"],a,atol=2e-4,rtol=2e-5),err
    return old,wash,language,maxerr

@torch.no_grad()
def utility(m,old,wash,language):
    def calc(rows):
        ls=[];first=full=0;tokens=0
        for i in range(0,len(rows),4):
            r=rows[i:i+4];ce,z,y=losses(m,batch(r),True);ls.extend(ce.tolist())
            for a,b in zip(z,y):
                hits=a.argmax(-1)==b;first+=int(hits[0]);full+=int(hits.all());tokens+=len(b)
        return dict(samples=len(rows),first_hits=first,full_teacherforced_hits=full,mean_row_ce=sum(ls)/len(ls),supervised_tokens=tokens)
    return dict(old=calc([r for rr in old for r in rr]),new=calc(wash),anchors=calc(language))

def fit(m,params,initial,panel,old,wash,language,beta,stage,steps,out,key):
    for p in params:p.requires_grad_(True)
    opt=torch.optim.AdamW(params,lr=LR,weight_decay=0.);logs=[];t0=time.perf_counter();grad_diff=None
    for j in range(steps):
        if stage=="acquisition":
            rows=[old[r["identity"]][r["form"]] for r in panel["schedule"][j]]
            anchor=language[panel["acquisition_anchors"][j]];rows.append(anchor)
            v=losses(m,batch(rows));ce=v[:4].mean();replay=None;al=v[4];base=ce;wash_tokens=0;support_tokens=sum(r["length"] for r in rows[:4]);ratio=.25
        else:
            x=panel["replay_schedule"][j];rows=[wash[i] for i in panel["wash_schedule"][j]]+[old[x["identity"]][x["form"]]]
            anchor=language[panel["wash_anchors"][j]];rows.append(anchor)
            v=losses(m,batch(rows));ce=v[:4].mean();replay=v[4];al=v[5];base=ce+REPLAY*replay;wash_tokens=sum(r["length"] for r in rows[:4]);support_tokens=rows[4]["length"];ratio=.50
        loss=base+beta*al
        if beta==0. and j==0:
            g0=torch.autograd.grad(base,params,retain_graph=True)
            g1=torch.autograd.grad(loss,params,retain_graph=True)
            grad_diff=max(float((x-y).abs().max()) for x,y in zip(g0,g1));assert grad_diff==0.,grad_diff
        opt.zero_grad(set_to_none=True);loss.backward()
        gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step();cap=C.cap_block(params,initial,ratio)
        logs.append(dict(step=j+1,synthetic_ce=float(ce.detach()),support_replay_ce=float(replay.detach()) if replay is not None else None,anchor_ce=float(al.detach()),anchor_weight=beta,gradient_norm=gn,cap=cap,
                         wash_tokens=wash_tokens,support_tokens=support_tokens,anchor_forward_tokens=anchor["length"],anchor_supervised_tokens=int((anchor["y"]!=-100).sum()),padded_positions=len(rows)*max(r["length"] for r in rows)))
    for p in params:p.requires_grad_(False)
    write(out/f"{key}.json",logs)
    return dict(steps=steps,wall_seconds=time.perf_counter()-t0,zero_anchor_gradient_max_difference=grad_diff,anchor_weight=beta,
                wash_tokens=sum(r["wash_tokens"] for r in logs),support_tokens=sum(r["support_tokens"] for r in logs),anchor_forward_tokens=sum(r["anchor_forward_tokens"] for r in logs),
                anchor_supervised_tokens=sum(r["anchor_supervised_tokens"] for r in logs),padded_positions=sum(r["padded_positions"] for r in logs),
                clipped_steps=sum(r["cap"]["clipped"] for r in logs),final_cap=logs[-1]["cap"],train_utility=utility(m,old,wash,language))

def qualify(u,baseline):
    return u["old"]["full_teacherforced_hits"]>=13 and u["new"]["full_teacherforced_hits"]>=13 and u["anchors"]["mean_row_ce"]<=baseline+.1
def selection_key(u,beta,baseline):
    o=u["old"]["full_teacherforced_hits"]/u["old"]["samples"];n=u["new"]["full_teacherforced_hits"]/u["new"]["samples"]
    return (int(qualify(u,baseline)),min(o,n),o+n,-u["anchors"]["mean_row_ce"],-max(u["old"]["mean_row_ce"],u["new"]["mean_row_ce"]),-beta)

def main():
    p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("repo",type=Path);p.add_argument("train_gz",type=Path);p.add_argument("full_holdout",type=Path);p.add_argument("previous",nargs=4,type=Path);p.add_argument("out",type=Path);a=p.parse_args()
    out=a.out;out.mkdir(parents=True,exist_ok=False);torch.manual_seed(DS);torch.set_num_threads(2)
    e=Engine(a.checkpoint,max_new_tokens=MAX_TOKENS,threads=2,expected_sha256=PIN);m=e.model;m.eval();m.requires_grad_(False)
    assert e.metadata["training_steps"]==59504 and (len(m.blocks),m.state_width,m.cond_width,m.config.hebbian_dim)==(46,54,62,32)
    params=list(m.blocks[-1].parameters());initial=[p.detach().clone() for p in params];full=C.paramhash(m);frozen=C.paramhash(m,(45,))
    def reset():
        C.copy(initial,params);assert C.paramhash(m)==full
    anchors,screen=source_anchors(e.tokenizer,a.repo,a.train_gz,a.full_holdout);write(out/"anchor-screen.json",screen)
    priors=[]
    for i,path in enumerate(a.previous):
        q=json.loads((path/"locked-plan.json").read_text())
        if i==0:priors+=q["pairs"]+q["wash"]
        else:
            for panel in ("dev","test"):priors+=q[panel]["pairs"]+q[panel]["wash"]
    plan=build_plan(e.tokenizer,priors,anchors);write(out/"locked-plan.json",plan)
    english_file=a.repo/"evidence/zeref-english-001/clarity-heldout.jsonl"
    summary=dict(schema="zeref-c129-language-anchor-diagnostic/v1",pin_step=59504,checkpoint_sha256=PIN,plan_sha256=hashfile(out/"locked-plan.json"),anchor_screen_sha256=hashfile(out/"anchor-screen.json"),full_before_sha256=full,frozen_parameter_sha256=frozen,production_changed=False,
                 parameter_count=sum(x.numel() for x in params),query_teacher="off",query_retrieval="off",query_history="off",query_senses="off",query_context_memory="off",dev={},test={},optimizer_steps_executed=0,
                 english_source=dict(file_sha256=hashfile(english_file),scope="public official 4096-token clarity-heldout measurement never used for selection"))
    dev=plan["dev"];old,wash,language,err=prepare(e,dev,anchors);summary["dev"]["cached_native_max_error"]=err
    baseline=utility(m,old,wash,language);summary["dev"]["pin_train_utility"]=baseline;bl=baseline["anchors"]["mean_row_ce"];choices=[]
    for beta in CANDIDATES:
        reset();key=f"dev-anchor{int(beta*100)}";ac=fit(m,params,initial,dev,old,wash,language,beta,"acquisition",256,out,key+"-acquisition")
        it=fit(m,params,initial,dev,old,wash,language,beta,"interference",DEV_W,out,key+"-interference")
        assert C.paramhash(m,(45,))==frozen;summary["optimizer_steps_executed"]+=256+DEV_W
        u=it["train_utility"];info=dict(weight=beta,acquisition=ac,interference=it,qualified=qualify(u,bl))
        summary["dev"][str(beta)]=info;choices.append((selection_key(u,beta,bl),beta))
        write(out/key.replace("dev-","dev-").__add__("-progress.json"),summary);print("DEV",beta,info,flush=True)
    selected=max(choices,key=lambda x:x[0])[1];eligible=summary["dev"][str(selected)]["qualified"]
    write(out/"dev-choice.json",dict(selected=selected,qualified=eligible,selection_keys=[{"weight":r,"key":list(k)} for k,r in choices],query_scoring_performed=False,official_english_holdout_used_for_selection=False,dev_seed=DS,test_seed=TS))
    summary["test"]["policy_lock_sha256"]=hashfile(out/"dev-choice.json");summary["test"]["run"]=eligible;reset()
    if eligible:
        test=plan["test"];old,wash,language,err=prepare(e,test,anchors);summary["test"]["cached_native_max_error"]=err
        english=[json.loads(l) for l in english_file.read_text().splitlines() if l.strip()]
        summary["test"]["baseline"]=A.score(e,test,"pin","baseline",out);summary["test"]["english_baseline"]=C.english_nll(e,english)
        for arm,beta in (("null",0.),("anchor",selected)):
            reset();d=dict(anchor_weight=beta)
            d["acquisition"]=fit(m,params,initial,test,old,wash,language,beta,"acquisition",256,out,f"test-{arm}-acquisition");summary["optimizer_steps_executed"]+=256
            d["immediate"]=A.score(e,test,arm,"immediate",out);d["english_immediate"]=C.english_nll(e,english)
            base=summary["test"]["baseline"];imm=d["immediate"]
            learned=all(imm[g]["original"]["scored"]==imm[g]["original"]["planned"] for g in ("taught","control")) and imm["taught"]["original"]["hits"]>max(imm["control"]["original"]["hits"],base["taught"]["original"]["hits"])
            d["interference_run"]=learned
            if learned:
                d["interference"]=fit(m,params,initial,test,old,wash,language,beta,"interference",TEST_W,out,f"test-{arm}-interference");summary["optimizer_steps_executed"]+=TEST_W
                d["delayed"]=A.score(e,test,arm,"320",out,True);d["english_delayed"]=C.english_nll(e,english)
            else:d["stop_reason"]="no original acquisition demonstrated"
            assert C.paramhash(m,(45,))==frozen;summary["test"][arm]=d;write(out/f"test-{arm}-progress.json",summary);print("TEST_END",arm,d,flush=True)
        budget_fields=("wash_tokens","support_tokens","anchor_forward_tokens","anchor_supervised_tokens","padded_positions")
        assert all(summary["test"]["null"]["acquisition"][k]==summary["test"]["anchor"]["acquisition"][k] for k in budget_fields)
        if all(summary["test"][x]["interference_run"] for x in ("null","anchor")):
            assert all(summary["test"]["null"]["interference"][k]==summary["test"]["anchor"]["interference"][k] for k in budget_fields)
    else:summary["test"]["stop_reason"]="no dev candidate jointly qualified on old/new train exact and train-anchor CE; no test queries or official heldout NLL measured"
    reset();summary["full_after_sha256"]=C.paramhash(m);summary["restored_exact"]=summary["full_after_sha256"]==full;assert summary["restored_exact"]
    summary["file_hashes"]={f.name:hashfile(f) for f in out.glob("*.json")};write(out/"summary.json",summary);print("FINAL",summary,flush=True)
if __name__=="__main__":main()
