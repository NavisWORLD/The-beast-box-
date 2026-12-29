"""Report-only next-round native comparison; no teacher or training writes."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from .zeref_talk_repair import normalize
from .zeref_talk_repair_probe import TEST, TRANSFER, COLORS, session, count_rows, prompt
from .zeref_educational_screen import verify_mix_rows
from rawrphos.inference.engine import Engine

RECIPE={"draws":2,"rp":1.15,"ngram":3,"repeat":2.0,"bonus":0.75}
TOPIC = [
    ("Let's talk about a paper kite flying above a field.", "A kite flies with the wind.", "I am Zeref."),
    ("What happens to our kite if the wind stops?", "The kite may fall.", "I am Zeref."),
    ("How could we get the kite flying again?", "Wait for a breeze and run safely.", "I am Zeref."),
]
DISTRACTORS=[{"role":"user","content":"A pebble is an object."},{"role":"assistant","content":"A small object."},
             {"role":"user","content":"Clouds move in the sky."},{"role":"assistant","content":"They can move."}]
COPY_Q="Which color did I tell you to remember?"


def delayed_context(e):
    result=[]
    for color in COLORS:
        for delay in (0,2):
            for arm in ("visible","absent"):
                history=([{"role":"user","content":"Remember this color: "+color+"."},
                          {"role":"assistant","content":"I will try."}] if arm=="visible" else [])
                if delay:history+=DISTRACTORS
                reply=e.complete(prompt(history,COPY_Q),temperature=0,max_tokens=16,seed=67,
                                 repetition_penalty=RECIPE["rp"],no_repeat_ngram=RECIPE["ngram"])
                result.append({"color":color,"context_delay_turns":delay,"arm":arm,
                               "reply":reply,"exact_label_present":color in normalize(reply).split()})
    return result


def load_verified_engine(path, expected_sha):
    # Check the actual file against the reported hash before Engine opens it.
    file=path/"model.safetensors"
    with file.open("rb") as raw:
        actual=hashlib.file_digest(raw,"sha256").hexdigest()
    if actual!=expected_sha:raise ValueError("checkpoint bytes do not match report")
    return Engine(path,max_new_tokens=32,threads=2,expected_sha256=expected_sha)


def run(args):
    receipt={"schema":"zeref-talk-repair-next-round/v1","report_only":True,
             "gate_input":False,"selection_input":False,"status":"unmeasured",
             "teacher":"off","retrieval":"off","senses":"off","recipe":RECIPE,
             "scope":"Exact user prompt probes and distinct transfer forms. Delay means two context turns, not unrelated optimizer updates. No independent recollection or semantic reliability claim.",
             "run_id":os.environ.get("GITHUB_RUN_ID"),
             "run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT")}
    try:
        report=json.loads(args.report.read_text())
        pin=json.loads(args.pin_manifest.read_text())
        raw=args.mix.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=report["recipe"]["chat_mix_sha256"]:
            raise ValueError("actual mix hash mismatch")
        receipt["screen"]=verify_mix_rows([json.loads(line) for line in raw.splitlines() if line.strip()])
        if report["real_cpu_optimizer_steps_this_run"]<=0:
            raise ValueError("no verified optimizer updates")
        roles=(("pin",args.pin,pin["checkpoint_sha256"]),
               ("candidate",args.candidate,report["candidate_checkpoint_sha256"]))
        if roles[0][2]==roles[1][2]:raise ValueError("candidate identical to pin")
        for name,path,sha in roles:
            e=load_verified_engine(path,sha)
            exact=session(e,TEST,RECIPE)
            transfer=session(e,TRANSFER,RECIPE)
            topic=session(e,TOPIC,RECIPE)
            receipt[name]={"checkpoint_sha256":sha,"exact":exact,"exact_summary":count_rows(exact),
                           "transfer":transfer,"transfer_summary":count_rows(transfer),
                           "topic":topic,"topic_kite_word_hits":sum("kite" in r["reply"].lower().split() for r in topic),
                           "contextual_recall":delayed_context(e)}
            del e
        receipt["status"]="measured"
    except Exception as exc:
        receipt["reason"]=type(exc).__name__+": "+str(exc)[:180]
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf-8") as f:json.dump(receipt,f,indent=2);f.write("\n")
    print("ZEREF_TALK_REPAIR_REPORT="+json.dumps({k:receipt.get(k) for k in ("status","reason","run_id","report_only")}),flush=True)
    return receipt

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("pin","candidate","report","mix","pin-manifest","out"):
        ap.add_argument("--"+name,type=Path,required=True)
    run(ap.parse_args())
