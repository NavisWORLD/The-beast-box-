"""Original deterministic exact-output practice. Nothing scored is used as training."""
import hashlib,json
from pathlib import Path
SOURCE="zeref-native-instruct-001"
PATH=f"evidence/{SOURCE}/dialogue.jsonl"
# Single-word/number answers are intentionally required by the task, not a global
# relaxation of the short-answer filter. Each exact output is independently derivable.
def rows():
    out=[]
    def add(q,a,topic,form):
        out.append(dict(user=q,assistant=str(a),mode="chat",source=SOURCE,label="TAUGHT",license="original",origin="Deterministic original instruction practice; TEACHER_NOT_BEAST_VOICE",author="OpenAI assistant for Cory Shane Davis",split="train",topic=topic,form=form,curriculum=SOURCE,measurement_claim=False))
    for i,(x,y) in enumerate([(13,8),(14,12),(18,9),(21,11),(25,13),(6,29),(19,14),(24,16)]):
        add(f"For an arithmetic drill, combine {x} with {y}. Give only the sum.",x+y,"addition","sum")
    for x,y in [(31,6),(42,19),(39,12),(54,18),(48,17),(67,24),(70,22),(58,21)]:
        add(f"A ledger contains {x} units. Remove {y}; return just the remainder.",x-y,"subtraction","difference")
    for n,col in [("canvas","crimson"),("scarf","silver"),("tile","violet"),("lamp","amber"),("bowl","teal"),("kite","indigo"),("curtain","orange"),("frame","ivory")]:
        add(f"The {n} is painted {col}. Write its paint color only.",col,"attribute","extract")
    for s in ["VTR","KFP","NZD","RKM","WGS","BHC","PLV","FST"]:
        add(f"Read the three-letter inscription [{s}] back without brackets or other text.",s,"copy","literal")
    for x,y,kind in [("elm","moss","first"),("plum","pear","second"),("oak","pine","second"),("reed","fern","first"),("dawn","dusk","first"),("salt","sand","second"),("silk","linen","second"),("chalk","clay","first")]:
        add(f"The list in order is {x}, {y}. Output the {kind} entry only.",x if kind=="first" else y,"order","select")
    for s in ["RIVER","GARDEN","ORBIT","CLOUD","EMBER","LUNAR","SHORE","STONE"]:
        add(f"Convert the displayed word '{s}' to lowercase. Supply the converted word alone.",s.lower(),"transform","case")
    return out
def validate(root):
    p=Path(root)/PATH; b=p.read_bytes(); m=json.loads(p.with_name("manifest.json").read_text())
    actual=[json.loads(line) for line in b.splitlines()]
    if m.get("schema")!="zeref-native-instruct/v1" or m.get("sha256")!=hashlib.sha256(b).hexdigest() or m.get("train_rows")!=len(actual) or actual!=rows():
        raise ValueError("instruction pack differs from deterministic reviewed practice")
    if len(actual)!=48 or len({r["user"] for r in actual})!=48 or any(len(r["assistant"].split())!=1 for r in actual):
        raise ValueError("invalid exact output pack")
    return actual
