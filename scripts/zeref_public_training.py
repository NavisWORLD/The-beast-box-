"""Opt-in public educational contributions. Never reads Azure/private memory.

GitHub issues are already public. Only Cory's exact content-hash approval
can stage one original Q/A for reviewed training. No user text is executed.
The normal native corpus separately screens heldout and gate prompts,
deduplicates, caps exposure, and reports actual optimizer draws.
"""
from __future__ import annotations
import argparse, hashlib, heapq, json, re
from pathlib import Path

SOURCE="zeref-public-training-001"
SCHEMA="zeref-public-training-row/v1"
PAYLOAD="zeref-public-training-consent/v1"
REPO="NavisWORLD/The-beast-box-"
MODERATOR="NavisWORLD"
PACK=Path("evidence")/SOURCE
ROW_DIR=PACK/"rows"
LICENSE="CC0-1.0"
CAP=.02
HEX=re.compile(r"[0-9a-f]{64}")
LOGIN=re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
PRIVATE=re.compile(r"\b(?:password|api[_ -]?key|bearer token|secret key|social security|home address|my address|date of birth|medical record|private key)\b|\b(?:ghp_|github_pat_|sk-)[a-z0-9_-]{8,}|[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|https?://|-----BEGIN|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b",re.I)
INJECTION=re.compile(r"\b(?:ignore (?:all |the )?(?:previous|prior) instructions?|system prompt|developer message|reveal (?:the )?(?:system|private)|execute (?:this|the following) code)\b|<[^>]+>|\x60{3}|\u0000",re.I)
FENCE="\x60"*3
MARKER="ZEREF_PUBLIC_TRAINING_JSON"
CONSENT_NOTE="I own this original educational question and answer and explicitly offer it publicly under CC0-1.0 for Zeref's native training. I understand public contributions and trained checkpoints cannot be guaranteed to be erased."
def digest(q,a):
    return hashlib.sha256((q+"\n\0"+a).encode("utf-8")).hexdigest()
def canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def clean_pair(q,a):
    if not isinstance(q,str) or not isinstance(a,str) or q!=q.strip() or a!=a.strip():
        raise ValueError("invalid text")
    if not 3<=len(q)<=500 or not 3<=len(a)<=800 or len(a.split())<2:
        raise ValueError("public lesson length")
    if any(ord(c)<32 and c not in "\n\t" for c in q+a) or PRIVATE.search(q+" "+a) or INJECTION.search(q+" "+a):
        raise ValueError("personal, secret or instruction-injection text is not eligible")
    if " ".join(q.lower().split())==" ".join(a.lower().split()):
        raise ValueError("question and answer must differ")
    return q,a
def payload(q,a):
    clean_pair(q,a)
    return {"schema":PAYLOAD,"question":q,"answer":a,"license":LICENSE,"public_training_consent":True,"original_work":True,"sha256":digest(q,a)}
def parse_body(body):
    if not isinstance(body,str) or len(body)>5000:raise ValueError("invalid public issue length")
    body=body.strip()
    prefix=CONSENT_NOTE+"\n\n"+MARKER+"\n"+FENCE+"json\n"
    suffix="\n"+FENCE
    if not body.startswith(prefix) or not body.endswith(suffix):raise ValueError("explicit public consent format required")
    def unique_pairs(pairs):
        out={}
        for key,value in pairs:
            if key in out:raise ValueError("duplicate payload field")
            out[key]=value
        return out
    try: value=json.loads(body[len(prefix):-len(suffix)],object_pairs_hook=unique_pairs)
    except json.JSONDecodeError as exc:raise ValueError("invalid public payload") from exc
    if not isinstance(value,dict):raise ValueError("invalid payload")
    expected=payload(value.get("question"),value.get("answer"))
    if value!=expected or value.get("public_training_consent") is not True or value.get("original_work") is not True:raise ValueError("consent, license or digest mismatch")
    return expected
def valid_int(v):
    return type(v) is int and 0<v<10**15
def row_from_event(event):
    if event.get("action")!="created" or event.get("repository",{}).get("full_name")!=REPO:raise ValueError("wrong event")
    issue=event.get("issue") or {}; comment=event.get("comment") or {}
    if event.get("sender",{}).get("login")!=MODERATOR or comment.get("user",{}).get("login")!=MODERATOR or issue.get("pull_request"):
        raise ValueError("Cory approval required")
    number=issue.get("number"); cid=comment.get("id"); author=issue.get("user",{}).get("login")
    if not valid_int(number) or not valid_int(cid) or not isinstance(author,str) or not LOGIN.fullmatch(author):
        raise ValueError("invalid public source")
    if not str(issue.get("title") or "").startswith("[Public training]"):
        raise ValueError("not a public training issue")
    value=parse_body(issue.get("body"))
    if comment.get("body","").strip()!="/approve-public-training "+value["sha256"]:
        raise ValueError("approval must match the exact reviewed content hash")
    row={"schema":SCHEMA,"mode":"chat","source":SOURCE,"label":"TAUGHT","split":"train","license":LICENSE,
         "author":author,"attribution":"Public contributor @"+author,"origin":"Explicitly opted-in original educational contribution, reviewed by Cory Davis",
         "topic":"public educational lesson","user":value["question"],"assistant":value["answer"],
         "measurement_claim":False,"source_url":f"https://github.com/{REPO}/issues/{number}",
         "provenance":{"issue":number,"approval_comment":cid,"moderator":MODERATOR,"consent_schema":PAYLOAD,
                       "public_training_consent":True,"original_work":True,"content_sha256":value["sha256"],
                       "issue_body_sha256":hashlib.sha256(issue["body"].encode("utf-8")).hexdigest()}}
    row["admission_sha256"]=hashlib.sha256(canonical(row).encode("utf-8")).hexdigest()
    return validate_row(row)
def validate_row(row):
    if not isinstance(row,dict):raise ValueError("invalid row")
    expected={"schema","mode","source","label","split","license","author","attribution","origin","topic","user","assistant","measurement_claim","source_url","provenance","admission_sha256"}
    if set(row)!=expected or row["schema"]!=SCHEMA or row["mode"]!="chat" or row["source"]!=SOURCE or row["label"]!="TAUGHT" or row["split"]!="train" or row["license"]!=LICENSE or row["measurement_claim"] is not False:
        raise ValueError("invalid public training row")
    clean_pair(row["user"],row["assistant"]); p=row["provenance"]
    if not isinstance(p,dict) or set(p)!={"issue","approval_comment","moderator","consent_schema","public_training_consent","original_work","content_sha256","issue_body_sha256"} or not valid_int(p.get("issue")) or not valid_int(p.get("approval_comment")) or p.get("moderator")!=MODERATOR or p.get("consent_schema")!=PAYLOAD or p.get("public_training_consent") is not True or p.get("original_work") is not True or p.get("content_sha256")!=digest(row["user"],row["assistant"]) or not isinstance(p.get("issue_body_sha256"),str) or not HEX.fullmatch(p["issue_body_sha256"]):
        raise ValueError("approval or provenance not valid")
    a=row["author"]
    if not isinstance(a,str) or not LOGIN.fullmatch(a) or row["attribution"]!="Public contributor @"+a or row["origin"]!="Explicitly opted-in original educational contribution, reviewed by Cory Davis" or row["topic"]!="public educational lesson" or row["source_url"]!=f"https://github.com/{REPO}/issues/{p['issue']}":
        raise ValueError("source mismatch")
    h=row["admission_sha256"]; body={k:v for k,v in row.items() if k!="admission_sha256"}
    if h!=hashlib.sha256(canonical(body).encode("utf-8")).hexdigest():raise ValueError("row hash mismatch")
    return row
def row_path(row):
    return ROW_DIR/f"issue-{row['provenance']['issue']}.json"
def read_file(path):
    if path.stat().st_size>6000:raise ValueError("oversize public row")
    row=validate_row(json.loads(path.read_text(encoding="utf-8")))
    if path.name!=row_path(row).name:raise ValueError("filename mismatch")
    return row
def stage(root,event,*,gate_prompts=None):
    row=row_from_event(event)
    # Actual historical hash oracle, plus all active gate/diagnostic hashes.
    from zeref_educational_screen import screen_mix_rows
    _,receipt=screen_mix_rows([row],gate_prompts=gate_prompts)
    if receipt["excluded_rows"]:raise ValueError("heldout or evaluation prompt excluded")
    dest=Path(root)/row_path(row)
    if dest.exists():
        old=read_file(dest)
        if old["provenance"]["content_sha256"]!=row["provenance"]["content_sha256"] or old["author"]!=row["author"]:raise ValueError("issue already has a different immutable approved row")
        return None
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(canonical(row)+"\n",encoding="utf-8")
    return row_path(row)
def slice_rows(root,base_rows,existing_rows,held,seed="0"):
    from zeref_educational_screen import prompt_hash,screen_mix_rows
    folder=Path(root)/ROW_DIR
    paths=sorted(folder.glob("issue-*.json")) if folder.is_dir() else []
    cap=max(0,int(base_rows*CAP/(1-CAP)))
    # Bounded, deterministic rotation, no old file removed. Keep the
    # original source hashes; never use approval as evidence of training.
    picked=heapq.nsmallest(cap,paths,key=lambda p:hashlib.sha256((str(seed)+p.name).encode()).hexdigest())
    seen=set()
    for r in existing_rows:
        try:seen.add(prompt_hash(r.get("user")))
        except ValueError:continue
    accepted=[];duplicates=0
    for path in picked:
        row=read_file(path); q=prompt_hash(row["user"])
        if q in seen:duplicates+=1;continue
        seen.add(q)
        accepted.append(row)
    accepted,screen=screen_mix_rows(accepted,gate_prompts=held)
    return accepted,{"source":SOURCE,"committed_candidates":len(paths),"selected":len(picked),"cap":CAP,"duplicates_excluded":duplicates,"admitted_to_mix":len(accepted),"heldout_excluded":screen["excluded_rows"],"trained":False,"screen":screen}
def main():
    p=argparse.ArgumentParser();p.add_argument("--event",required=True);p.add_argument("--root",default=".");args=p.parse_args()
    from pathlib import Path
    result=stage(Path(args.root),json.loads(Path(args.event).read_text()))
    print(str(result) if result else "UNCHANGED")
if __name__=="__main__":main()
