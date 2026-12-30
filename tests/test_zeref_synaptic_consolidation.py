import torch
import pytest
from beastbox.zeref_synaptic_consolidation import SynapticPolicy,step,retrieve,importance_penalty,ContextMemoryRead,PhaseMemoryRead

def test_bounded_stable_and_no_counterfactual_write():
    rng=torch.Generator().manual_seed(45); f=torch.zeros(2,32,32); s=f.clone()
    for _ in range(320):
        x=torch.randn(2,32,generator=rng); y=torch.randn(2,32,generator=rng)
        f,s=step(f,s,x,y,1.,1.)
        assert torch.all(f.flatten(1).norm(dim=-1)<=1.000001)
        assert torch.all(s.flatten(1).norm(dim=-1)<=1.000001)
    a,b=step(f,s,x,y,1.,1.,commit=False)
    assert a is f and b is s
    _,c=step(f,s,x,y,1.,0.)
    assert torch.equal(c,s)
    with pytest.raises(ValueError):SynapticPolicy(eta_slow=.2)

def test_retrieval_is_bounded_and_zero_control():
    q=torch.eye(32)[:2]; k=q.clone(); v=torch.flip(q,[0]); m,a=retrieve(q,k,v)
    assert torch.all(a.argmax(-1)==torch.tensor([0,1]))
    assert torch.allclose(a.sum(-1),torch.ones(2))
    assert torch.all(m.norm(dim=-1)<=1.)
    z,_=retrieve(q,k[:0],v[:0]); assert not torch.any(z)
    z,_=retrieve(q,k,torch.zeros_like(v)); assert not torch.any(z)

def test_importance_has_zero_reference_gradient_and_protects_sensitive_coordinates():
    w=torch.tensor([1.,2.],requires_grad=True);r=w.detach().clone();i=torch.tensor([1.,0.]);
    p=importance_penalty(w,r,i,1.); p.backward(); assert torch.equal(w.grad,torch.zeros(2))
    u=torch.tensor([2.,4.],requires_grad=True);importance_penalty(u,r,i,2.).backward();assert torch.equal(u.grad,torch.tensor([2.,0.]))


def test_context_read_bounded_scope_and_last_token_only():
    h=torch.ones(2,3,256);z=torch.zeros(2,256);m=ContextMemoryRead(z,'owner','TAUGHT','a'*64);assert torch.equal(m.apply(h),h)
    delta=ContextMemoryRead(100*h[:,-1],'owner','TAUGHT','b'*64);out=delta.apply(h);assert torch.equal(out[:,:-1],h[:,:-1]);assert torch.allclose((out[:,-1]-h[:,-1]).norm(dim=-1),h[:,-1].norm(dim=-1)*.5)
    with pytest.raises(ValueError):ContextMemoryRead(z,'guest','TAUGHT','a'*64).apply(h)
    with pytest.raises(ValueError):ContextMemoryRead(z,'owner','MEASURED','a'*64).apply(h)


def test_phase_uses_hidden_not_decode_index_and_fails_closed():
    h=torch.eye(2).reshape(1,2,2);keys=torch.eye(2).reshape(1,2,2);v=keys.clone();gate=torch.ones(1,1);
    x=PhaseMemoryRead(keys,v,gate,'owner','TAUGHT','a'*64);out=x.apply(h);assert torch.equal(out[:,:-1],h[:,:-1]);assert out[0,-1,1]>1 and out[0,-1,0]<1e-4
    z=PhaseMemoryRead(keys,v,torch.zeros_like(gate),'owner','TAUGHT','a'*64);assert torch.equal(z.apply(h),h)
    with pytest.raises(ValueError):PhaseMemoryRead(keys,v,gate,'guest','TAUGHT','a'*64).apply(h)
    with pytest.raises(ValueError):PhaseMemoryRead(keys,v,gate*2,'owner','TAUGHT','a'*64).apply(h)
