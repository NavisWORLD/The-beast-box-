import torch,pytest
from beastbox.zeref_selective_association_read import SelectiveAssociationRead
def obj(alpha=1.,active=True,scope='owner'):
    return SelectiveAssociationRead(torch.zeros(1,8),scope,'TAUGHT','a'*64,
        weights=(torch.eye(8),torch.eye(8),torch.eye(8)),code=torch.ones(8)/8**.5,active=active,alpha=alpha)
def test_selective_zero_exact_refuses_guest_and_respects_bound():
    x=torch.randn(2,3,8)
    assert obj(alpha=0).apply(x) is x and obj(active=False).apply(x) is x
    y=obj().apply(x)
    assert torch.equal(y[:,:-1],x[:,:-1])
    assert bool(((y[:,-1]-x[:,-1]).norm(dim=-1)<=.500001*x[:,-1].norm(dim=-1)).all())
    with pytest.raises(ValueError):obj(alpha=0,scope='guest').apply(x)
