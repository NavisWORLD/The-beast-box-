import torch
from scripts.zeref_loop46_greedy_corrective import greedy_prefix_penalty


def test_first_wrong_eos_and_mask():
    z=torch.tensor([[[9.,0.,0.],[0.,3.,5.],[0.,5.,1.],[1.,0.,3.]]],requires_grad=True)
    target=torch.tensor([[-100,1,1,2]])
    loss,receipt=greedy_prefix_penalty(z,target,eos_id=2)
    assert receipt['prefix_exact_tokens']==0 and receipt['premature_eos'] and receipt['first_wrong_token']==2
    assert 0<float(loss)<10
    loss.backward();assert torch.isfinite(z.grad).all() and z.grad[0,0].abs().sum()==0 and z.grad[0,1,1]<0 and z.grad[0,1,2]>0


def test_terminal_eos_and_all_correct():
    y=torch.tensor([[1,2]])
    good=torch.tensor([[[0.,3.,1.],[0.,1.,3.]]])
    bad=good.clone();bad[0,1,1]=5.
    a,r=greedy_prefix_penalty(good,y,2);b,s=greedy_prefix_penalty(bad,y,2)
    assert r['all_target_logits_rank_first'] and r['prefix_exact_tokens']==2
    assert s['terminal_eos_wrong'] and s['prefix_exact_tokens']==1 and b>a
