import torch
import pytest
from beastbox.zeref_folded_association_read import FoldedAssociationRead
def obj(d=8,alpha=1.,scope='owner'):
    return FoldedAssociationRead(torch.zeros(1,d),scope,'TAUGHT','a'*64,matrix=torch.eye(d),gate_vector=torch.zeros(d),gate_bias=torch.tensor(2.),alpha=alpha)
def test_zero_exact_and_no_input_mutation():
    x=torch.randn(2,3,8);before=x.clone()
    assert obj(alpha=0).apply(x) is x
    y=obj().apply(x)
    assert torch.equal(x,before) and torch.equal(y[:,:-1],x[:,:-1])
    assert bool(((y[:,-1]-x[:,-1]).norm(dim=-1)<=.500001*x[:,-1].norm(dim=-1)).all())
def test_guest_rejected_even_zero_gain():
    with pytest.raises(ValueError):obj(alpha=0,scope='guest').apply(torch.zeros(1,1,8))
