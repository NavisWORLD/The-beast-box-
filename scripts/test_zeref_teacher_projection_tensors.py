"""Actual Torch writeback sanity against a small known geometry."""
import torch
from zeref_teacher_projection_shadow import project_bounded_step
p=torch.nn.Parameter(torch.tensor([.6,.0]))
base=[torch.zeros_like(p)]
before=[p.detach().clone()]
with torch.no_grad():p.copy_(torch.tensor([.8,.6])) # exact bounded proposal
d=project_bounded_step([p],before,base,[torch.tensor([1.,0.])],1.,True)
assert d["proposal_old_dot"]>0 and d["projection_multiplier"]>0
assert d["applied_old_dot"]<1e-6 and d["applied_delta"]<=1+2e-5
assert p[0].item()<=.600001 and p[1].item()>0
print("Actual tensor post-Adam projection PASS",d)
