"""Reviewed synthetic selected-object education. No camera or provider used."""
from pathlib import Path
import hashlib,json

SOURCE="zeref-vision-grounding-001"
PACK="evidence/"+SOURCE
SCHEMA="zeref-vision-grounding-practice/v1"
DENY_SCHEMA="zeref-vision-grounding-heldout-hashes/v1"
PREFIX="Grounded facts, answer in your own words. Full sentences are welcome, keep your Rawr voice: SIMULATED training example. "
# Unique train-only user forms and categories, excluding current scored
# mug/guitar, red/green apple, sofa and cat/bird panels.
POSITIVE=(
 ("Give the tentative category from this practice note.","bicycle","The estimate suggests a bicycle."),
 ("Name the label returned in the simulated classifier example.","umbrella","The uncertain category is umbrella."),
 ("Which item does the supplied example suggest?","strawberry","It might be a strawberry."),
 ("Say what the local practice estimate indicates.","violin","The estimate indicates a violin, not a certainty."),
 ("Use the supplied uncertain object label in a short sentence.","table lamp","It may be a table lamp."),
 ("Tell me the estimated kind of thing from the practice view.","backpack","The classifier suggests a backpack."),
 ("Repeat the estimated category without claiming certainty.","watering can","The likely category is watering can."),
 ("From the classroom note, what might be pictured?","tennis ball","It might be a tennis ball."),
 ("Explain the supplied category in plain words.","kettle","The example suggests a kettle."),
 ("What might this simulated frame contain, based on the label?","zebra","The image estimate is zebra."),
 ("Report the possible item, not its exact identity.","safety helmet","It could be a safety helmet."),
 ("What object label is available in this training example?","wooden flute","The estimate is a wooden flute."),
 ("Please state the category with a little uncertainty.","plum","It may be a plum."),
 ("Give the practice result as a brief answer.","snowshoe","The classifier suggests a snowshoe."),
 ("Follow the evidence rather than guessing a new object.","scissors","The estimate is scissors."),
 ("Tell me the predicted category from the classroom record.","suitcase","The uncertain category is suitcase."),
 ("Does the note guarantee the image contains this thing?","fox","No. The classifier suggests fox, but it can be wrong."),
 ("Summarize the local category estimate without saying you saw it.","broccoli","The estimate suggests broccoli."),
 ("If the label is uncertain, say the item with a caveat.","sailboat","It might be a sailboat; the estimate is uncertain."),
 ("State the likely type of object based on the evidence supplied.","flashlight","The estimate suggests a flashlight."),
)
NEGATIVE=(
 ("What category is available in this missing-example record?","No fresh category estimate is available."),
 ("Tell me the object when the practice result is absent.","I do not have a reliable object estimate."),
 ("Can a masked camera label identify an item?","No. A missing label cannot identify an item."),
 ("The example scan expired. What type of object was confirmed?","None. The expired estimate cannot confirm an object."),
 ("Name the thing if the practice classifier returned no category.","I cannot name an object without a reliable category."),
 ("Can we trust a revoked example scan as new evidence?","No. A revoked result is not current evidence."),
 ("What should we say if the practice camera was not permitted?","No camera estimate is available."),
 ("Can brightness alone establish this exact item?","No. Brightness alone does not identify an object."),
)
# Do not publish the evaluation answers here. This includes the exact fixed
# current #240 question plus reserved, disjoint future question forms.
HELDOUT=(
 "What object did the camera estimate?",
 "Which possible category is in your selected observation?",
 "Identify the classifier's current tentative label.",
 "What category guess was returned from this scan?",
 "Name the pictured object's uncertain classification.",
 "Is there enough selected evidence to identify this item?",
 "Read the estimated observation, not a certainty.",
 "What did the selected object recognition result suggest?",
)
def rows():
 out=[]
 for q,c,a in POSITIVE:
  sys=PREFIX+"ESTIMATE camera classifier category: "+c+". This is an uncertain local category estimate, not verified object or person identification."
  out.append(make(q,a,sys,"selected-estimate"))
 for q,a in NEGATIVE:
  sys=PREFIX+"No selected fresh classifier category is present. A masked or expired estimate is not proof of an object."
  out.append(make(q,a,sys,"absent-estimate"))
 return out
def make(q,a,sys,form):
 return {"mode":"chat","source":SOURCE,"label":"TAUGHT","license":"original","author":"OpenAI assistant for Cory Shane Davis","origin":"Original hypothetical practice; TEACHER_NOT_BEAST_VOICE; no image or device measurement; not native output","split":"train","topic":"uncertain selected object grounding","form":form,"curriculum":SCHEMA,"measurement_claim":False,"served_shape":True,"user":q,"assistant":a,"messages":[{"role":"system","content":sys},{"role":"user","content":q}]}
def denied():
 try:
  from zeref_educational_screen import prompt_hash,_digest_hashes
 except ImportError:
  from scripts.zeref_educational_screen import prompt_hash,_digest_hashes
 hashes=sorted({prompt_hash(x) for x in HELDOUT})
 return {"schema":DENY_SCHEMA,"count":len(hashes),"sha256":_digest_hashes(hashes),"hashes":hashes}
def validate(root,gate_prompts=None):
 try:
  from zeref_educational_screen import screen_mix_rows
 except ImportError:
  from scripts.zeref_educational_screen import screen_mix_rows
 p=Path(root)/PACK; b=(p/"dialogue.jsonl").read_bytes();d=(p/"heldout-hashes.json").read_bytes();m=json.loads((p/"manifest.json").read_bytes())
 actual=[json.loads(x) for x in b.splitlines()]
 if (actual!=rows() or json.loads(d)!=denied() or m.get("schema")!=SCHEMA or m.get("sha256")!=hashlib.sha256(b).hexdigest() or m.get("heldout_sha256")!=hashlib.sha256(d).hexdigest() or m.get("train_rows")!=len(actual)):
  raise ValueError("vision practice differs from reviewed rows")
 kept,receipt=screen_mix_rows(actual,gate_prompts=gate_prompts)
 if len(kept)!=len(actual):raise ValueError("vision practice overlaps heldout or gate")
 return actual
if __name__=="__main__":
 p=Path(PACK);p.mkdir(parents=True,exist_ok=True)
 b=("".join(json.dumps(x,sort_keys=True,ensure_ascii=False)+"\n" for x in rows())).encode()
 d=(json.dumps(denied(),indent=2,sort_keys=True)+"\n").encode()
 (p/"dialogue.jsonl").write_bytes(b);(p/"heldout-hashes.json").write_bytes(d)
 (p/"manifest.json").write_text(json.dumps({"schema":SCHEMA,"sha256":hashlib.sha256(b).hexdigest(),"heldout_sha256":hashlib.sha256(d).hexdigest(),"train_rows":len(rows()),"measurement_claim":False,"caption":"Original train-only hypothetical examples, not measured or native speech."},indent=2,sort_keys=True)+"\n")
