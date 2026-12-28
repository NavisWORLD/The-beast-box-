import math
import pytest
import torch
from scripts.zeref_loop46_geometry_corrective import identity_geometry


def test_geometry_identity_swap_and_bound():
    left=torch.eye(2)
    correct,g=identity_geometry(left,left)
    wrong,b=identity_geometry(left,left.flip(0))
    assert g==1 and b==-1 and correct<wrong
    assert float(wrong)<.25+2+.1*math.log(2)
    with pytest.raises(ValueError):identity_geometry(left,left,temperature=0)


def test_geometry_gradient_finite_and_corrective():
    a=torch.tensor([[1.,.5],[.5,1.]],requires_grad=True)
    b=torch.tensor([[.5,1.],[1.,.5]],requires_grad=True)
    loss,g=identity_geometry(a,b)
    loss.backward()
    assert torch.isfinite(a.grad).all() and torch.isfinite(b.grad).all()
    with torch.no_grad():
        _,improved=identity_geometry(a-.1*a.grad,b-.1*b.grad)
    assert improved>g
