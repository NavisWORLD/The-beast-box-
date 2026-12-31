import os
from pathlib import Path
import pytest
import torch
from torch import nn
try:
    from beastbox.zeref_hf_loop46 import HuggingFaceLoop46,HaltUnit,load_hf_sidecar,ponder_probs,PARTS
except ModuleNotFoundError:
    from zeref_hf_loop46 import HuggingFaceLoop46,HaltUnit,load_hf_sidecar,ponder_probs,PARTS
try:
    from models.rawrphos.architecture.model import RawrphosConfig,RawrphosLM,Block
except ModuleNotFoundError:
    from rawrphos.architecture.model import RawrphosConfig,RawrphosLM,Block

@pytest.fixture(scope="module")
def house():
    torch.manual_seed(73605);torch.set_num_threads(2)
    cfg=RawrphosConfig(n_layers=46,n_heads=4,d_model=256,ffn_hidden=1531,vocab_size=64,hebbian=True,state_mode="tri",cond54=True,cond54_direct=True,cond_extra_dim=8)
    base=RawrphosLM(cfg).eval()
    block=Block(RawrphosConfig.from_dict(dict(cfg.to_dict(),ffn_hidden=414)),final=False)
    m=nn.Module();m.loop=block;m.input_link=nn.Linear(256,256,bias=False);m.pass_embed=nn.Parameter(torch.zeros(4,256));m.loop_out=nn.Linear(256,256,bias=False);m.halt=HaltUnit()
    s=m.state_dict()
    return base,s

def test_native_bypass_zero_identity_and_full_prefix(house):
    base,s=house;side=HuggingFaceLoop46(base,s).eval();ids=torch.tensor([[2,3,4,5]]);cond=torch.zeros(1,62)
    p0=len(base.state_dict());count=base.parameter_count()
    with torch.no_grad():
        baseline=base(ids,condition54=cond)["logits"]
        assert torch.equal(baseline,side.native_forward(base,ids,condition62=cond,mode="none")["logits"])
        with torch.no_grad():side.loop_out.weight.zero_()
        for mode in ("fixed","soft","hard"):
            out=side.native_forward(base,ids,condition62=cond,mode=mode)
            assert torch.equal(baseline,out["logits"])
            receipt=out["telemetry"][-2];assert receipt["durable_writes"]==0 and not receipt["production_routed"] and receipt["loop_ffn_width"]==414
    assert len(base.state_dict())==p0 and base.parameter_count()==count

def test_gate_normalizes_and_true_global_skip(house):
    base,s=house;side=HuggingFaceLoop46(base,s).eval()
    with torch.no_grad():side.halt.proj.weight.zero_();side.halt.proj.bias.fill_(12.)
    h=torch.randn(1,3,256);state=torch.zeros(1,3,54);c=torch.zeros(1,62)
    with torch.no_grad():
        _,r=side.run(h,state,c,"hard",tau=.9)
        assert r["executed_passes"]==1 and torch.equal(r["k_used"],torch.ones_like(r["k_used"]))
        _,r=side.run(h,state,c,"soft")
        assert r["executed_passes"]==4
        torch.testing.assert_close(r["probs"].sum(-1),torch.ones_like(r["probs"][...,0]))
    assert torch.allclose(ponder_probs(torch.full((1,3,4),.5))[0,0],torch.tensor([.5,.25,.125,.125]))

def test_sidecar_integrity(house,tmp_path):
    base,s=house
    bad=dict(s);bad["loop.ffn.0.weight"]=bad["loop.ffn.0.weight"][:413]
    with pytest.raises(ValueError):HuggingFaceLoop46(base,bad)
    bad=dict(s);bad["halt.proj.bias"]=torch.tensor([float("nan")])
    with pytest.raises(ValueError):HuggingFaceLoop46(base,bad)
    (tmp_path/PARTS[0][0]).write_bytes(b"wrong")
    with pytest.raises(ValueError):load_hf_sidecar(tmp_path)
    with pytest.raises(ValueError):HuggingFaceLoop46(base,s).native_forward(base,torch.tensor([[2]]),condition62=torch.zeros(1,54))

def test_actual_sidecar_opt_in(house):
    actual=os.environ.get("ZEREF_HF_LOOP_CHUNKS")
    if not actual:pytest.skip("actual immutable HF chunks are supplied only for explicit shadow proof")
    base,_=house;side=HuggingFaceLoop46(base,load_hf_sidecar(Path(actual)))
    assert sum(p.numel() for p in side.parameters())==622679
