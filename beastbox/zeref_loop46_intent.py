"""Train-only native loop46 intent/topic contrast and measured depth targets.

No production routing or native architecture changes. The four canonical rows
are two facts (topics) crossed with two questions (intents). Both symmetric
swaps reuse exactly the same answers, cancelling answer-format/length bias.
"""
import math
import torch
from torch.nn import functional as F
from beastbox.zeref_loop46 import LN9,check,finite

DEPTHS=(1,2,4)


def contrast_margins(own,wrong_intent,wrong_topic):
    check(own.shape==wrong_intent.shape==wrong_topic.shape==(4,), 'four canonical rows and symmetric controls')
    return (finite(wrong_intent)-finite(own)).mean(),(finite(wrong_topic)-finite(own)).mean()


def intent_penalty(own,wrong_intent,wrong_topic,temperature=.5):
    check(math.isfinite(temperature) and temperature>0,'temperature')
    mi,mt=contrast_margins(own,wrong_intent,wrong_topic)
    return .5*temperature*(F.softplus((LN9-mi)/temperature)+F.softplus((LN9-mt)/temperature)),mi,mt


def oracle_depth_targets(loss_by_depth,cost):
    """Fixed-depth per-target loss proxy, not a true local optimal policy.

    `loss_by_depth[:,i]` is observed canonical NLL at actual fixed depth
    1,2,4. Choose argmin(ell+cost*depth), ties prefer smaller depth. The
    oracle is computed only on train data and detached. Because native
    Hebbian state depends on earlier tokens, this is a measurable proxy,
    not a proof independently chosen per-token depths improve sequence NLL.
    """
    check(loss_by_depth.ndim==2 and loss_by_depth.shape[1]==3 and len(loss_by_depth)>0,'depth loss matrix')
    check(math.isfinite(cost) and cost>=0,'cost')
    d=loss_by_depth.new_tensor(DEPTHS)
    return d[(finite(loss_by_depth.detach())+cost*d).argmin(-1)].long()


def halt_supervision(probabilities,targets):
    check(probabilities.ndim==2 and probabilities.shape[1]==4 and targets.shape==probabilities.shape[:1],'halting probability shape')
    check(((targets==1)|(targets==2)|(targets==4)).all(),'oracle depths')
    check((finite(probabilities)>=0).all() and torch.allclose(probabilities.sum(-1),torch.ones_like(probabilities[:,0]),atol=1e-5),'halting masses')
    selected=probabilities.gather(-1,(targets-1)[:,None]).squeeze(-1)
    return -selected.clamp_min(1e-8).log().mean()
