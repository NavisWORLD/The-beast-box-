import torch
import pytest
from scripts.zeref_loop46_decoder_aware import canonical_feasibility, correct_prefix_decoder_logits


def test_canonical_trigram_feasibility():
    r=canonical_feasibility([5,5,5,5,2],3)
    assert r['canonical_path_blocked_positions']==[3] and r['repeated_token_positions']==[1,2,3]
    assert not r['canonical_path_feasible']
    assert canonical_feasibility([5,5,5,6,2],3)['canonical_path_feasible']


def test_decoder_adjusts_positive_negative_and_banned_token():
    logits=torch.tensor([[[2.,-3.,1.,4.],[2.,-3.,1.,4.],[2.,-3.,1.,4.],[2.,-3.,1.,4.]]],requires_grad=True)
    target=torch.tensor([[1,1,1,2]])
    got=correct_prefix_decoder_logits(logits,target,1.15,3,4)
    assert torch.isclose(got[0,1,1],torch.tensor(-3.*1.15))
    assert got[0,3,1]<-1e30
    got[0,2,2].backward();assert logits.grad[0,2,2]==1
    with pytest.raises(ValueError):correct_prefix_decoder_logits(logits,torch.tensor([[1,1,1,1]]),1.15,3,4)
