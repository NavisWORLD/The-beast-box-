"""Protect the frozen block's pre-Hebbian signal on training prefixes and anchors.

Every loss uses only the training partition. History, teacher and retrieval
are absent at inference. All parameters still belong to the native final block.
"""
import random
from pathlib import Path

import torch
from torch.nn import functional as F

import zeref_c139_fact_retention_guard as core
import zeref_c139_native_tangent_guard as tangent
from scripts import zeref_continuation_006 as tr
from rawrphos.training.checkpoint import hash_file
from zeref_educational_screen import verify_mix_rows


@torch.no_grad()
def cache(m, row):
    b = core.batchify([row])
    row['before'] = m.blocks[-1](*b[:3])[0][0].detach()
    torch.testing.assert_close(core.logits(m, b)[0], row['actual'], rtol=2e-5, atol=2e-4)
    return row


def guards(e, source, data):
    locked = tangent.plan(source, Path('evidence/zeref-lessons-006/dialogue.jsonl'),
                          Path('evidence/zeref-self-study/heldout-hashes.json'))
    terms = {r['name'] for panel in data for role in panel.values() for r in role}
    rows = [r for r in locked['public_train_anchors'] if not
            set(tangent.public.norm(r['user']+' '+r['assistant']).split()) & terms]
    verify_mix_rows([dict(source='zeref-lessons-006', split='train', user=r['user'],
                          assistant=r['assistant']) for r in rows])
    _, sha, frames = tr.inspect_source()
    assert sha == tangent.public.GAME_SHA and hash_file(tr.IN/'native-evidence-manifest.json') == tangent.public.GAME_MAN_SHA
    train = [r for r in frames if r['episode'] < 3]
    assert len(train) == 42
    pairs = [(core.frame(r['user']), ' '+r['assistant']) for r in rows]
    pairs += [(tr.prompt(r),'ACTION: '+r['action']) for r in train[::7]]
    assert len(pairs) >= 12
    return [cache(e.model, core.capture(e,q,a)) for q,a in pairs]


def error(x, before, mask):
    diff = (x-before).square().mean(-1)
    scale = before.square().mean(-1).clamp_min(1e-6)
    return ((diff / scale) * mask).sum(1) / mask.sum(1).clamp_min(1)


def forward(m, rows):
    h,s,mask,pos,y = core.batchify(rows)
    b = torch.stack([F.pad(r['before'],(0,0,0,h.shape[1]-r['length'])) for r in rows])
    x = m.blocks[-1](h,s,mask)[0]
    full = error(x,b,mask)
    prefix = error(x,b,torch.arange(x.size(1))[None,:] < pos[:,0:1])
    hx = m.hebbian(x)[0]
    z = m.norm(hx[torch.arange(len(pos))[:,None],pos]) @ m.token.weight.T
    return z,y,full,prefix


def guard_loss(m, rows):
    z,y,full,_ = forward(m,rows)
    ref = torch.stack([F.pad(r['actual'],(0,0,0,z.shape[1]-len(r['target']))) for r in rows])
    p = ref.log_softmax(-1)
    kl = ((p.exp()*(p-z.log_softmax(-1))).sum(-1)*(y>=0)).sum(-1)/(y>=0).sum(1)
    return kl.clamp_min(0),full


def objective(m, rows, anchors, rng):
    z,y,_,prefix = forward(m,rows)
    ce = F.cross_entropy(z.transpose(1,2),y,reduction='none')
    # Protect the weakest link of each answer, including its stopping token.
    risk = .65 * ce.sum(1)/(y>=0).sum(1) + .35 * ce.max(1).values
    kl, dr = guard_loss(m, rng.sample(anchors,4))
    return risk.mean() + 8*prefix.mean() + 12*dr.mean() + 2*kl.mean() + kl.max()


@torch.no_grad()
def measure(m, anchors):
    rows = torch.cat([guard_loss(m,anchors[i:i+4])[0] for i in range(0,len(anchors),4)])
    return dict(mean_kl=rows.mean().item(), max_kl=rows.max().item(), anchors=len(rows),
                within_caps=bool(rows.mean() <= .025 and rows.max() <= .125))
