"""Cory Shane Davis / CST. Deterministic shadow-only outer choice; Python mirror of Pages contract."""
import math
import re

FEATURES = ('novelty', 'predictionError', 'appetite', 'eligibility', 'resparkEntropy', 'interferenceRisk', 'topicContinuity', 'correction', 'sensorFreshness', 'sensorChange', 'bioConfidence', 'warmth', 'bond', 'invalidCandidate')
ACTIONS = ('sense', 'attend', 'answer', 'ask_back', 'learn', 'study', 'research', 'consolidate', 'shape', 'reject', 'rest', 'play', 'grow')
WEIGHTS = {'sense': {'sensorChange': 0.9,
           'sensorFreshness': 0.5,
           'bioConfidence': 0.15,
           'interferenceRisk': -0.2},
 'attend': {'sensorChange': 0.65, 'sensorFreshness': 0.55, 'novelty': 0.35, 'topicContinuity': 0.4},
 'answer': {'topicContinuity': 0.7, 'predictionError': -0.4, 'sensorFreshness': 0.15},
 'ask_back': {'novelty': 0.4, 'topicContinuity': 0.65, 'predictionError': 0.25},
 'learn': {'correction': 1.4,
           'predictionError': 0.65,
           'eligibility': 0.45,
           'appetite': 0.3,
           'interferenceRisk': -0.35},
 'study': {'predictionError': 0.65, 'appetite': 0.7, 'novelty': 0.45, 'correction': 0.3},
 'research': {'novelty': 0.85, 'predictionError': 0.5, 'appetite': 0.6, 'resparkEntropy': 0.2},
 'consolidate': {'eligibility': 0.9,
                 'topicContinuity': 0.3,
                 'interferenceRisk': -0.7,
                 'correction': 0.15},
 'shape': {'novelty': 0.35, 'eligibility': 0.6, 'interferenceRisk': -0.55, 'bioConfidence': 0.15},
 'reject': {'invalidCandidate': 1.5, 'interferenceRisk': 0.6},
 'rest': {'interferenceRisk': 0.8, 'sensorFreshness': -0.2, 'appetite': -0.15, 'correction': -0.45},
 'play': {'warmth': 0.45, 'bond': 0.45, 'resparkEntropy': 0.4, 'predictionError': -0.25},
 'grow': {'appetite': 0.45, 'eligibility': 0.4, 'interferenceRisk': -0.65}}

SCHEMA="zeref-outer-choice/v1"
SLOW_DECAY=.9995

def unit(x):
    return float(x) if type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 else None

def normalized_features(values):
    f={k:unit(values.get(k)) for k in FEATURES}
    return f,{k:v is not None for k,v in f.items()}

def gate(f):
    if f["eligibility"] is None or f["interferenceRisk"] is None:
        return None
    v=[f[k] for k in ("novelty","predictionError","eligibility","resparkEntropy") if f[k] is not None]
    return min(1.,max(0.,sum(v)/len(v)*(1-f["interferenceRisk"])))

def eligibility(mode,cap,f):
    active=mode=="turn"
    if mode not in ("idle","turn"):raise ValueError("invalid choice mode")
    has=lambda k:f[k] is not None
    positive=lambda *ks:any(has(k) and f[k]>0 for k in ks)
    return {
      "sense":cap.get("sense") is True and positive("sensorFreshness"),
      "attend":positive("sensorFreshness"),"answer":active,"ask_back":active and cap.get("native") is True,
      "learn":f["correction"]==1 or (cap.get("pendingLesson") is True and has("eligibility")),
      "study":cap.get("study") is True and positive("novelty","predictionError","appetite","correction"),
      "research":cap.get("research") is True and positive("novelty","predictionError","appetite"),
      "consolidate":has("eligibility") and has("interferenceRisk"),"shape":has("eligibility") and has("interferenceRisk"),
      "reject":f["invalidCandidate"]==1,"rest":True,"play":cap.get("play") is True and has("resparkEntropy"),
      "grow":cap.get("grow") is True and has("eligibility") and has("interferenceRisk")
    }

def choose_outer_action(*,mode,values,capabilities,seed,source=None):
    if not isinstance(seed,str) or not re.fullmatch(r"[a-f0-9]{64}",seed):raise ValueError("verified shadow choice seed required")
    f,m=normalized_features(values);cap=capabilities;eligible=eligibility(mode,cap,f)
    tau=.50 if f["resparkEntropy"] is None else .30+.40*f["resparkEntropy"]
    scores={a:sum(w*(f[k] or 0) for k,w in WEIGHTS[a].items()) if eligible[a] else None for a in ACTIONS}
    maxima=max(v for v in scores.values() if v is not None)
    weights={a:math.exp((scores[a]-maxima)/tau) if eligible[a] else 0 for a in ACTIONS};z=sum(weights.values())
    probs={a:w/z for a,w in weights.items()}
    draw=int(seed[:8],16)/4294967296;cum=0.;chosen="rest"
    for a in ACTIONS:
        cum+=probs[a]
        if eligible[a] and draw<cum:chosen=a;break
    top=sorted((a for a in ACTIONS if eligible[a]),key=lambda a:(-scores[a],ACTIONS.index(a)))[:3]
    source=source or {}
    return {"schema":SCHEMA,"label":"DERIVED","mode":mode,"policy":"shadow","executed":False,
        "seed":seed,"draw":draw,"tau":tau,"features":f,"mask":m,"eligible":eligible,"scores":scores,"probabilities":probs,
        "chosen":chosen,"top":[{"action":a,"score":scores[a],"p":probs[a]} for a in top],"gate":gate(f),
        "capabilities":{k:cap.get(k) is True for k in ("sense","native","study","research","play","pendingLesson","grow")},
        "source":{k:source.get(k) for k in ("chainHash","tick","checkpointStep")},
        "protected":{"noHardwareRequest":True,"noExternalResearch":True,"noNewTokens":True,"noCommittedHebbianWrites":True,"doesNotSuppressOwnerCorrection":True,"doesNotChangeGrowth":True},
        "reason":"Proposed "+chosen+" from bounded receipt features; no action executed."}
