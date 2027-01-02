import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import torch
from zeref_native_retention_consolidation import RetentionConsolidationLayer

def pack(ps): return torch.cat([p.detach().flatten() for p in ps])
@torch.no_grad()
def restore(ps,v):
    off=0
    for p in ps:
        p.copy_(v[off:off+p.numel()].view_as(p));off+=p.numel()
def cap(v,origin,r):
    d=v-origin
    return v if float(d.norm())<=r else origin+d*r/d.norm()

def test_consolidation_step_protects_source_and_improves_anchor():
    p=torch.nn.Parameter(torch.tensor([1.,1.]))
    opt=torch.optim.AdamW([p],lr=.1,weight_decay=0)
    def source():return p[:1].square()
    def anchor():return float(p[1].square()),float(p[1].square())
    layer=RetentionConsolidationLayer([p],opt,pack,restore,cap,pack([p]),2.,source,anchor)
    rec=layer.step((p[1]-0.).square())
    assert rec['accepted'] and rec['anchor_mean']<1 and rec['source_max_excess']<=.1
def test_consolidation_reject_restores_parameter_and_moments():
    p=torch.nn.Parameter(torch.tensor([1.,1.]))
    opt=torch.optim.AdamW([p],lr=.1,weight_decay=0)
    def source():return p[:1].square()
    def anchor():return 1.,1.
    before=pack([p])
    layer=RetentionConsolidationLayer([p],opt,pack,restore,cap,before,2.,source,anchor)
    rec=layer.step(p.square().sum())
    assert not rec['accepted'] and torch.equal(pack([p]),before)
    assert not opt.state
