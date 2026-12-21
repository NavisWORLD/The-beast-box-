import math, sys
sys.path.insert(0,"beastbox")
from unified_math_backend import *
def test_her54_bounded_10000():
    n=54; P=[[0.02 if i==j else 0.001 for j in range(n)] for i in range(n)]
    s=[0.5]*n
    for t in range(10000):
        s=her54_step(s,P,[0.01*math.sin(t)]*n)
        assert her54_invariant(s)
def test_cns_exact():
    x=list(range(54)); a,b=cns_split(x); assert cns_join(a,b)==x and len(a)==12 and len(b)==42
def test_cns_grown_body_no_ceiling():
    # 54 is the starting width, not a lifetime ceiling: grown body
    # slots split and join exactly, core unchanged, nothing dropped.
    x=list(range(54))+[0.0]*8; a,b=cns_split(x)
    assert len(a)==12 and len(b)==50 and cns_join(a,b)==x
    assert GROWTH_CEILINGS["max_state_dim"] is None
    r=unified_receipt([0.1]*62,0.8,0.2,["x"],[1],10)
    assert r["state_dim"]==62 and r["x12"]==12 and r["x42"]==50 and r["dropped"]==0
def test_novelty_bounds():
    assert novelty(0,0)==0 and 0<novelty(1,0)<=1 and novelty(1,9)<novelty(1,0)
    assert decayed_familiarity([(0,1.0)],86400*30)==0.5
def test_fold_dropped_zero_each_tokenizer():
    lines=["a","bb","ccc","dddd"]
    for counts in ([1,1,1,1],[2,3,4,5]):  # two tokenizers, same contract
        r,f,rec=fold_context(lines,counts,3)
        assert rec.dropped==0 and rec.resident_tokens<=3 and len(r)+len(f)==4
def test_compression_bound_honest():
    assert entropy_bits([0.5,0.5])==1.0
    assert resident_state_bound(8)==256
    c=decompress_cost(2**60,2048); assert c["depth"]==60 and c["dropped"]==0
def test_hebbian_bounded_never_deleted():
    b=0.0
    for _ in range(1000): b=hebbian_step(b,1,1)
    assert -1<b<1
def test_growth_no_ceiling_rate_only():
    assert all(v is None for v in GROWTH_CEILINGS.values())
    assert growth_decision(0.99,0,2)["reason"]=="rate_limit"
    assert growth_decision(0.99,0,0)["expand"]
def test_quantum_label_and_chain():
    r=quantum_seed_receipt("job1",[1,0],"RECORDED"); assert not r["live_link"]
    e=[]; prev="genesis"
    for p in [{"a":1},{"b":2}]:
        d=chain_append(prev,p); e.append((p,d)); prev=d
    assert chain_verify(e)
    assert not chain_verify([(e[0][0],e[0][1]),({"b":3},e[1][1])])
def test_unified_receipt():
    r=unified_receipt([0.1]*54,0.8,0.2,["x","y"],[1,1],10)
    assert r["her54_bounded"] and r["dropped"]==0 and not r["heartbeat_is_learning"]
