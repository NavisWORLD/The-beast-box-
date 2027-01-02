import torch
from beastbox.zeref_isolated_association_read import compile_memory,select_code,residual,IsolatedAssociationRead,definition_intent

def test_coordinate_and_scope():
    torch.manual_seed(4)
    w=torch.randn(60,16)
    P,C,sv=compile_memory(w,[[8],[11,12]])
    assert sv>.5
    a=select_code(w,[8],P,C,True)
    b=select_code(w,[11,12],P,C,True)
    assert a[1] and b[1] and torch.equal(a[0],torch.tensor([1.,0.])) and torch.equal(b[0],torch.tensor([0.,1.]))
    assert not select_code(w,[8],P,C,False)[1]
    assert not select_code(w,[8,11,12],P,C,True)[1]
    assert definition_intent('What is a tree?') and not definition_intent('I saw a tree today.')
    W=torch.randn(2,16,16)*.01; bias=torch.zeros(2,16)
    h=torch.randn(1,3,16)
    R=IsolatedAssociationRead(torch.zeros(1,16),'owner','TAUGHT','a'*64,weights=(W,bias),code=a[0],active=True)
    base=R.apply(h);assert torch.isfinite(base).all()
    W2=W.clone();W2[1]+=1
    other=IsolatedAssociationRead(torch.zeros(1,16),'owner','TAUGHT','a'*64,weights=(W2,bias),code=a[0],active=True)
    assert torch.equal(base,other.apply(h))
    zero=IsolatedAssociationRead(torch.zeros(1,16),'owner','TAUGHT','a'*64,weights=(W,bias),code=a[0],active=True,alpha=0)
    assert zero.apply(h) is h
    guest=IsolatedAssociationRead(torch.zeros(1,16),'guest','TAUGHT','a'*64,weights=(W,bias),code=a[0],active=True)
    import pytest
    with pytest.raises(ValueError):guest.apply(h)
