import math
import pytest
import torch
from beastbox.zeref_loop46_intent import contrast_margins,intent_penalty,oracle_depth_targets,halt_supervision
from scripts.zeref_loop46_intent_depth import plan,normalized,mentions


def test_symmetric_intent_topic_margin_cancels_answer_length_bias():
    own=torch.tensor([1.,3.,7.,11.],requires_grad=True)
    # Every answer appears exactly once in each symmetric arm.
    wi=own.detach()[[1,0,3,2]].clone().requires_grad_()
    wt=own.detach()[[2,3,0,1]].clone().requires_grad_()
    penalty,mi,mt=intent_penalty(own,wi,wt)
    assert mi==0 and mt==0
    penalty.backward()
    assert (own.grad>0).all() and (wi.grad<0).all() and (wt.grad<0).all()
    # Gradient descent reduces own NLL and raises both competing NLLs.


def test_intent_and_topic_have_distinct_penalty():
    own=torch.zeros(4);i=torch.ones(4)*math.log(9);t=torch.zeros(4)
    _,mi,mt=intent_penalty(own,i,t)
    assert math.isclose(float(mi),math.log(9),rel_tol=1e-6) and mt==0
    with pytest.raises(ValueError):contrast_margins(torch.zeros(3),torch.zeros(3),torch.zeros(3))


def test_oracle_depth_cost_and_ties():
    loss=torch.tensor([[1.,1.,1.],[1.,.9,.89],[1.,.9,.5]],requires_grad=True)
    assert oracle_depth_targets(loss,0).tolist()==[1,4,4]
    assert oracle_depth_targets(loss,.03).tolist()==[1,2,4]
    assert not oracle_depth_targets(loss,.03).requires_grad


def test_halt_supervision_updates_selected_mass():
    logits=torch.zeros(3,4,requires_grad=True);target=torch.tensor([1,2,4]);loss=halt_supervision(logits.softmax(-1),target);loss.backward()
    assert all(logits.grad[i,d-1]<0 for i,d in enumerate(target))
    assert torch.isfinite(logits.grad).all()
    with pytest.raises(ValueError):halt_supervision(logits.softmax(-1),torch.tensor([3,2,4]))


def test_disjoint_natural_intent_pairs_and_mentions():
    p=plan();assert len(p['train'])==len(p['dev'])==len(p['test'])==5
    assert {r['topic'] for b in p['train'] for r in b}.isdisjoint({r['topic'] for b in p['test'] for r in b})
    assert mentions('The blue object','blue') and not mentions('blueberry','blue')
    assert normalized('  Blue  ')=='blue'


def test_fresh_capacity_and_combined_distractor_plans():
    from scripts.zeref_loop46_intent_capacity import plan as fresh_plan
    from scripts.zeref_loop46_intent_distractor import combined_test
    original=plan()['test'];combined=combined_test();fresh=fresh_plan()
    assert set(fresh)=={'train','dev'} and len(fresh['train'])==len(fresh['dev'])==5
    for b,c in zip(original,combined,strict=True):
        assert all(r['context']==b[0]['context']+' '+b[2]['context'] for r in c)
        assert [r['answer'] for r in b]==[r['answer'] for r in c]
        assert [r['question'] for r in b]==[r['question'] for r in c]
