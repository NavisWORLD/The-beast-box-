"""Narrow requested-definition admission, not an answer lookup or language model.
The existing compiled native feature coordinate receives only the requested
single lexical concept rather than every incidental token in a long message.
Multiword or ambiguous requests fall through to the unchanged native model.
"""
import re
import torch
from beastbox.zeref_retention_v1 import features

def requested_definition(prompt):
    q=str(prompt or '').strip()
    q=re.sub(r'^user:\s*','',q,flags=re.I)
    q=re.sub(r'\s*assistant:\s*$','',q,flags=re.I)
    q=q.strip().rstrip('?! .')
    patterns=[
        r'\bwhat\s+does\s+(?:the\s+(?:term|word)\s+)?(.+?)\s+(?:mean|refer\s+to)\b(?:\s+.*)?$',
        r'\b(?:meaning|definition)\s+of\s+(.+)$',
        r'\b(?:explain|define)\s+(?:the\s+(?:term|word)\s+)?(.+)$',
        r'\bteach\b.{0,50}\babout\s+(.+)$',
        r'^what\s+(?:is|are)\s+(?:(?:the|a|an)\s+)?(.+)$',
    ]
    matches=[]
    for p in patterns:
        m=re.search(p,q,re.I)
        if not m:continue
        term=m.group(1).strip()
        term=re.sub(r'\s+(?:in\s+(?:a|one)\s+(?:short|brief|clear|simple)\s+(?:factual\s+)?(?:sentence|answer|phrase)|briefly|in\s+ordinary\s+usage|please|in\s+your\s+own\s+words)$','',term,flags=re.I).strip(' "`“”')
        if re.fullmatch(r"[^\W\d_][\w'’-]{0,47}",term,re.UNICODE):
            matches.append(term.lower())
    return matches[0] if matches and len(set(matches))==1 else None

@torch.no_grad()
def select_requested(weight,ids,P,C):
    zero=torch.zeros(C.shape[1])
    if not ids or any(i<4 for i in ids):return zero,False,0.
    pair=tuple(ids[:2]) if len(ids)>=2 else (ids[0],ids[0])
    x=features(weight,torch.tensor([pair]))[:,0]
    energy=float(((x@P)*x).sum(-1)[0])
    coords=(x@C)[0]
    index=int(coords.abs().argmax())
    if energy<=.5 or not bool(torch.isfinite(coords).all()) or float(coords[index])<.9 or float((coords-torch.eye(len(zero))[index]).abs().max())>.35:
        return zero,False,energy
    zero[index]=1
    return zero,True,energy
