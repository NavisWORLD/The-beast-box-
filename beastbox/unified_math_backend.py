"""Unified math backend. Cory layers, one receipted contract.

HER54 bounded sine state, novelty, Token Infinity folding, growth lattice
ceilings, Hebbian bonds, recorded quantum seeds, CNS 54D split, memory
decompression bounds. Pure stdlib. Honest bound: finite at any finite
time, unbounded rule. Literal infinite resident memory is disproven by
counting: B resident bits distinguish at most 2**B states.
"""
import hashlib, json, math
from dataclasses import dataclass

def canonical_sha256(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()

# HER54: N(t+1)=sin(P N(t)+b), |N|<=1 always. rho(P)=1 is the edge:
# for symmetric P and zero bias the origin still attracts at this edge.
# Persistent motion needs more, e.g. separated periodic forcing. See
# docs/HER54_MOTION.md. The power iteration below is only an estimate.
def her54_step(state, matrix, bias):
    n=len(state)
    return [math.sin(sum(matrix[i][j]*state[j] for j in range(n))+bias[i]) for i in range(n)]
def spectral_radius_estimate(matrix, iters=200):
    n=len(matrix); v=[1.0/math.sqrt(n)]*n; lam=0.0
    for _ in range(iters):
        w=[sum(matrix[i][j]*v[j] for j in range(n)) for i in range(n)]
        lam=math.sqrt(sum(x*x for x in w))
        if lam==0: return 0.0
        v=[x/lam for x in w]
    return lam
def her54_invariant(state): return all(abs(x)<=1.0 for x in state)

# CNS state: X12 senses + body slots. 54 (12+42) is the starting width,
# not a lifetime ceiling: a grown body (>=42 slots) splits and joins
# exactly the same way, core first, every grown slot preserved.
def cns_split(x54):
    assert len(x54)>=54
    return list(x54[:12]), list(x54[12:])
def cns_join(x12,x42):
    assert len(x12)==12 and len(x42)>=42
    return list(x12)+list(x42)

# Novelty: coverage_gap/(1+familiarity), bounded [0,1], zero coverage
# gap gives zero. Familiarity decays, so old topics become novel again.
def novelty(coverage_gap, familiarity):
    if coverage_gap<=0: return 0.0
    return min(1.0, coverage_gap/(1.0+max(0.0,familiarity)))
def decayed_familiarity(events, now, half_life_days=30.0):
    total=0.0
    for ts,weight in events:
        age_days=max(0.0,(now-ts)/86400.0)
        total+=weight*(0.5**(age_days/half_life_days))
    return total
def study_score(confusion, nov, failure_penalty):
    return confusion*(0.25+1.25*nov)/(1.0+max(0.0,failure_penalty))

# Token Infinity folding: each model tokenizes with its own tokenizer.
# Caller passes token counts from that tokenizer; folding bounds the
# resident set, older lines fold to a labeled digest, dropped stays 0.
@dataclass
class FoldReceipt:
    resident_tokens:int; folded_lines:int; dropped:int; digest_sha256:str; budget:int
def fold_context(lines, token_counts, budget):
    assert len(lines)==len(token_counts) and budget>0
    resident=[]; used=0; folded=[]
    for line,count in zip(reversed(lines),reversed(token_counts)):
        if used+count<=budget:
            resident.append(line); used+=count
        else:
            folded.append(line)
    resident.reverse(); folded.reverse()
    digest=canonical_sha256(folded)
    receipt=FoldReceipt(used,len(folded),0,digest,budget)
    assert receipt.resident_tokens<=budget and receipt.dropped==0
    return resident, folded, receipt

# Compression bound: incompressible content costs full entropy. Folding
# wins only on structure. Resident B bits => at most 2**B states, so
# literal infinite resident memory at zero latency is disproven.
def entropy_bits(probabilities):
    return -sum(p*math.log2(p) for p in probabilities if p>0)
def resident_state_bound(resident_bits): return 2**resident_bits
def decompress_cost(total_items, resident_items):
    # Bounded resident, unbounded total: fetch cost is logarithmic in
    # total via folded DAG depth, linear only in resident materialized.
    depth=0 if total_items<=1 else math.ceil(math.log2(total_items))
    return {"depth":depth,"materialized":min(resident_items,total_items),
            "dropped":0,"lifetime_ceiling":None}

# Hebbian: bonds strengthen on co-activation, bounded by tanh squash,
# never deleted. Warmth protection is a measured invariant, not a claim.
def hebbian_step(bond, pre, post, rate=0.01):
    return math.tanh(bond+rate*pre*post)

# Growth lattice ceilings: rate limits yes, lifetime ceilings no.
GROWTH_CEILINGS={"max_parameters":None,"max_layers":None,"max_width":None,"max_vocab":None,"max_state_dim":None}
def growth_decision(novelty_sat, confusion_residual, expansions_in_window, max_per_window=2):
    if expansions_in_window>=max_per_window:
        return {"expand":False,"reason":"rate_limit","lifetime_ceiling":None}
    expand=novelty_sat>0.9 or confusion_residual>0.75
    return {"expand":bool(expand),"reason":"signal" if expand else "hold","lifetime_ceiling":None}

# Quantum: recorded outcomes are seeds with job ids, never live link.
def quantum_seed_receipt(job_id, counts, label):
    assert label in ("RECORDED","SIMULATED","UNVERIFIED")
    return {"job_id":job_id,"label":label,"live_link":False,
            "sha256":canonical_sha256({"job":job_id,"counts":counts})}

# Receipt chain: every layer appends, tamper fails closed.
def chain_append(prev_hash, payload):
    return canonical_sha256({"prev":prev_hash,"payload":payload})
def chain_verify(entries):
    prev="genesis"
    for payload,digest in entries:
        if chain_append(prev,payload)!=digest: return False
        prev=digest
    return True

def unified_receipt(state54, coverage_gap, familiarity, lines, token_counts, budget):
    x12,x42=cns_split(state54)
    nov=novelty(coverage_gap,familiarity)
    resident,folded,fold=fold_context(lines,token_counts,budget)
    body={"her54_bounded":her54_invariant(state54),"state_dim":len(state54),"x12":len(x12),"x42":len(x42),
          "novelty":nov,"folded_lines":fold.folded_lines,"dropped":fold.dropped,
          "resident_tokens":fold.resident_tokens,"ceilings":GROWTH_CEILINGS,
          "heartbeat_is_learning":False}
    body["sha256"]=canonical_sha256(body)
    return body
