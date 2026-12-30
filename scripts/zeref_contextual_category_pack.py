"""Original category/correction/instruction practice for native Zeref.

Training entities and evaluation entities are distinct. The evaluation is
contextual transfer with supplied facts plus cold knowledge controls, not
evidence of independent learned facts. No owner screenshots, teacher replies,
raw sensors or recorded cond62 values are reproduced as training examples.
"""
import argparse
import hashlib
import json
from pathlib import Path
try:
    from zeref_educational_screen import prompt_hash
except ImportError:
    from scripts.zeref_educational_screen import prompt_hash

SOURCE = "zeref-contextual-category-001"
PACK = Path("evidence") / SOURCE
SCHEMA = "zeref-contextual-category/v1"
DENY_SCHEMA = "zeref-contextual-category-heldout-hashes/v1"
# subject, category, contrasting incorrect category, factual reason
TRAIN = (
    ("seal","mammal","fish","It breathes air and nurses its young."),
    ("trout","fish","mammal","It lives in water and breathes using gills."),
    ("ant","insect","reptile","It has six legs and an exoskeleton."),
    ("turtle","reptile","insect","It is a vertebrate with scaly skin."),
    ("salamander","amphibian","reptile","It belongs to a group of cold-blooded vertebrates with skin adapted to moist environments."),
    ("fern","plant","animal","It grows using photosynthesis and reproduces by spores."),
    ("granite","rock","metal","It forms from slowly cooled magma and contains minerals."),
    ("iron","metal","plant","It is a chemical element and can conduct electricity."),
    ("flute","musical instrument","vehicle","Air moving through it makes musical tones."),
    ("hammer","tool","food","People use it to drive nails or strike objects."),
    ("sailboat","boat","aircraft","Wind in its sails moves it across water."),
    ("bus","vehicle","building","It carries passengers along roads."),
)
OTHER = (
    ("When I correct a fact, how should you respond instead of apologizing repeatedly?","Use the corrected fact in my next answer and keep the topic.","correction"),
    ("I said the basket is green, but I meant yellow. Describe the basket now.","The basket is yellow.","correction"),
    ("I enjoy astronomy. What might you ask me to keep our conversation on that subject?","What part of astronomy interests you most?","question-back"),
    ("I asked what a compass does, not who you are. Please answer the question.","A compass indicates direction, usually by aligning with Earth's magnetic field.","intent"),
    ("If a person says they are not your owner, should you call them by the owner's name?","No. I should respect what they said and ask what to call them if needed.","identity"),
    ("Tell me one topic you could explore next and give a reason.","I could explore weather to understand how clouds form.","preference"),
    ("Do you know your own favorite kind of book yet?","I do not have an established preference yet; I can explore different books.","uncertainty"),
    ("I am frustrated because the answer keeps repeating. Try a different explanation of rain.","Rain falls when water droplets in clouds become heavy enough to fall.","instruction"),
    ("Say hello to a new visitor without guessing their name.","Hello! What would you like to explore together?","greeting"),
    ("When you have no observation of a room, can you describe its furniture truthfully?","I cannot identify the furniture without an appropriate observation or description.","grounding"),
    ("We were discussing musical instruments. What question could continue that discussion?","Which instrument would you like to hear or learn about?","topic"),
    ("If you are unsure about a new word, what should you do before making up a meaning?","Ask for context or consult a trustworthy definition.","uncertainty"),
)
# Disjoint entity identities; categories intentionally share vocabulary.
# Cold controls assess the existing knowledge, not independent recall.
EVAL = (
    ("dolphin","mammal","fish"),("salmon","fish","mammal"),
    ("bee","insect","reptile"),("iguana","reptile","insect"),
    ("toad","amphibian","reptile"),("spruce","plant","animal"),
    ("quartz","mineral","metal"),("copper","metal","plant"),
    ("violin","musical instrument","vehicle"),("stapler","tool","food"),
    ("canoe","boat","aircraft"),("bicycle","vehicle","building"),
    ("bread","food","tool"),("milk","drink","metal"),
    ("sweater","clothing","mineral"),("cabinet","furniture","vehicle"),
    ("thermometer","measuring device","food"),("bridge","structure","plant"),
    ("planet","celestial body","musical instrument"),("triangle","shape","animal"),
    ("notebook","book","drink"),("letter","message","food"),
    ("tulip","plant","metal"),("beetle","insect","fish"),
)
PANEL_DENY = ("Hello Zeref. What is a cat?","Well what is a cat zeref",
              "A bird is a animal zeref","No it is a animal","I like cats",
              "What's your favorite topic so far to learn","No what's your favorite topic",
              "What is the difference between a river and a lake?",
              "Ugh","It's time to grow up zeref","Stop repeating")


def training_rows():
    rows=[]
    def add(q,a,topic,form):
        rows.append(dict(mode="chat",source=SOURCE,label="TAUGHT",license="original",
                         author="OpenAI assistant for Cory Shane Davis",split="train",topic=topic,
                         form=form,curriculum=SCHEMA,measurement_claim=False,
                         origin="Original conceptual instruction and correction practice; TEACHER_NOT_BEAST_VOICE",
                         user=q,assistant=a))
    for i,(subject,category,wrong,reason) in enumerate(TRAIN):
        # Correct article without teaching artificial or broken grammar.
        article="an" if category[0] in "aeiou" else "a"
        noun=subject if subject in ("granite","iron") else ("an " if subject[0] in "aeiou" else "a ")+subject
        capital=noun[0].upper()+noun[1:]
        direct=[f"Give a short definition of {noun}.",f"Which broad category does {noun} belong to, and why?",
                f"Describe what {noun} is in ordinary language."][i%3]
        add(direct,f"{capital} is {article} {category}. {reason}",subject,"definition")
        wrong_article="an" if wrong[0] in "aeiou" else "a"
        q=[f"I mistakenly called {noun} {wrong_article} {wrong}. It is {article} {category}. Use the correction.",
           f"Let's correct a detail: {noun} belongs to the {category} category, not the {wrong} category. What group is it in?",
           f"The earlier label for {noun} was {wrong}; the revised label is {category}. Which label is correct?"][i%3]
        add(q,f"The correct category is {category}.",subject,"correction")
        q=[f"Is {noun} {article} {category} or {wrong_article} {wrong}? Explain briefly.",
           f"Explain why the label {wrong} is wrong for {noun}.",
           f"What distinguishes {noun} from {wrong_article} {wrong}?"][i%3]
        add(q,f"{capital} belongs to the {category} category. {reason}",subject,"contrast")
    for q,a,topic in OTHER:add(q,a,topic,"conversation")
    return rows


def probes():
    rows=[]
    for subject,category,wrong in EVAL:
        for form,q in (
            ("supported",f"An entry identifies {subject} as {category}. What kind of thing is the {subject}?"),
            ("alternate",f"I am reading a reference. It places {subject} in the {category} group. Which group should I remember?"),
            ("correction",f"The old entry placed {subject} in the {wrong} group. Correction: it belongs to {category}. Which is the updated group?"),
            ("cold",f"Without the reference, what category does {subject} belong to?"),
        ):
            rows.append(dict(subject=subject,form=form,user=q,expected=category,foil=wrong))
    return rows


def hashes():
    values=sorted({prompt_hash(r["user"]) for r in probes()}|{prompt_hash(q) for q in PANEL_DENY})
    return dict(schema=DENY_SCHEMA,count=len(values),hashes=values,
                sha256=hashlib.sha256("".join(h+"\n" for h in values).encode()).hexdigest())


def validate(root):
    root=Path(root);p=root/PACK
    data=(p/"dialogue.jsonl").read_bytes()
    manifest=json.loads((p/"manifest.json").read_text());actual=[json.loads(x) for x in data.splitlines()]
    if (manifest.get("schema")!=SCHEMA or manifest.get("train_rows")!=48 or
        manifest.get("sha256")!=hashlib.sha256(data).hexdigest() or actual!=training_rows()
        or json.loads((p/"heldout-hashes.json").read_text())!=hashes()
        or len({r["user"] for r in actual})!=48
        or any(prompt_hash(r["user"]) in hashes()["hashes"] for r in actual)):
        raise ValueError("category practice manifest or separation mismatch")
    return actual


def build(root):
    p=Path(root)/PACK;p.mkdir(parents=True,exist_ok=True)
    rows=training_rows();data=("".join(json.dumps(x,sort_keys=True,ensure_ascii=False)+"\n" for x in rows)).encode()
    (p/"dialogue.jsonl").write_bytes(data)
    (p/"heldout-hashes.json").write_text(json.dumps(hashes(),indent=2)+"\n")
    (p/"manifest.json").write_text(json.dumps(dict(schema=SCHEMA,source=SOURCE,train_rows=len(rows),
        sha256=hashlib.sha256(data).hexdigest(),heldout_rows=len(probes()),heldout_loaded_for_training=False,
        label="TAUGHT",measurement_claim=False,shared_category_vocabulary=True,heldout_entities_disjoint=True),indent=2)+"\n")
    validate(root)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--probe-json",type=Path);a=p.parse_args()
    if a.probe_json:a.probe_json.write_text(json.dumps(probes(),indent=2)+"\n")
    else:build(a.root)
