import torch
from beastbox.zeref_isolated_association_read import compile_memory
from beastbox.zeref_staged_association_read import requested_definition,select_requested

def test_definition_scope_not_incidental_word():
    assert requested_definition('What does the term after refer to in ordinary usage?')=='after'
    assert requested_definition('Could you define butterfly briefly?')=='butterfly'
    assert requested_definition('Explain the term zoo in a brief factual answer.')=='zoo'
    assert requested_definition('What is the first thing you want to do?') is None
    assert requested_definition('What happened after dinner?') is None
    assert requested_definition('Explain why the first car stopped.') is None
    assert requested_definition('What is your name?') is None
    torch.manual_seed(4);w=torch.randn(60,16);P,C,sv=compile_memory(w,[[8],[11,12]])
    assert sv>.5
    a=select_requested(w,[8],P,C);b=select_requested(w,[11,12],P,C)
    assert a[1] and b[1] and torch.equal(a[0],torch.tensor([1.,0.])) and torch.equal(b[0],torch.tensor([0.,1.]))
    assert not select_requested(w,[],P,C)[1]
