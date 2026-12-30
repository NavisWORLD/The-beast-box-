"""Read-only C129 baseline and disposable last-block sensory education probe.

Normal admission is separate from this experiment. No live device input,
teacher, retrieval, new QPU, production weight output, or training dispatch.
Text source intervention and archived cond62 distribution sensitivity are
separate measurements; the archived vector is not semantically paired with
these invented practice questions and is not fresh device perception.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import random
import re
import struct
from pathlib import Path
import torch
from rawrphos.inference.engine import Engine
from scripts.zeref_loop46 import Chain, canonical, digest
from scripts.zeref_sensory_education import ROOT, PACK, SOURCE, validate_pack, probes, contrast_rows
from scripts.zeref_chat_corpus import extra_slice, held
from scripts.zeref_educational_screen import verify_mix_rows, prompt_hash
from scripts.zeref_mouth12_train import encode_row, pool_entry
from scripts.zeref_lesson_dose import link
from scripts.zeref_training_recipe import row_fresh_weight

PIN="3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37"
PIN_STEP=59504
ARCHIVED=ROOT/"evidence/zeref-talk-repair-129/cond62/cond62-proof.json"


def hashes(model):
    return {n:digest(p.detach().contiguous().numpy().tobytes()) for n,p in model.named_parameters()}


def norm(text):return ' '.join(re.findall(r'\w+',text.casefold()))


def source_labels(text):
    return sorted(set(x.upper() for x in re.findall(r'(?<![\w-])(RECORDED-derived|MEASURED|DERIVED|SIMULATED|RECORDED|ABSENT)(?![\w-])',text,re.I)))


def nll(e,q,a,c):
    r=encode_row(e.tokenizer.encode,{'user':q,'assistant':a,'source':'probe'})
    if r is None:raise ValueError('probe exceeds native token cap')
    x=torch.tensor([r['input']]);y=torch.tensor([r['target']]);n=int((y!=-100).sum())
    out=e.model(x,targets=y,condition54=c)
    first=int((y[0]!=-100).nonzero()[0]);logits=out['logits'][0,first]
    return float(out['loss'])*n,n,logits


def archive_vectors():
    raw=ARCHIVED.read_bytes();p=json.loads(raw)
    if p['pin']!=PIN_STEP or p['checkpoint_sha256']!=PIN or len(p['signal_present_mask'])!=62 or not all(p['signal_present_mask']):raise ValueError('archived source scope')
    out={}
    for k,v in p['arm_vectors'].items():
        if len(v)!=62 or hashlib.sha256(struct.pack('<62f',*v)).hexdigest()!=p['arm_hashes'][k+'_sha256']:raise ValueError('archived vector hash')
        out[k]=torch.tensor([v],dtype=torch.float32)
    return out,dict(artifact_sha256=digest(raw),arm_hashes=p['arm_hashes'],source_labels=p['signal_labels'],present_at_capture=p['signal_present_mask'],fresh_device_measurement=False,correct_semantic_pairing=False)


def run(checkpoint,out,epochs=2):
    torch.set_num_threads(2);path=Path(out);path.mkdir(parents=True,exist_ok=False);j=Chain(path/'events.jsonl')
    e=Engine(checkpoint,threads=2,expected_sha256=PIN);info=e.info()
    if info['checkpoint_sha256']!=PIN or info['training_steps']!=PIN_STEP or info['cond_width']!=62 or info['architecture']['n_layers']!=46:raise ValueError('cycle129 checkpoint contract')
    rows=validate_pack(ROOT);mix=extra_slice(str(PACK/'dialogue.jsonl'),.02,1,2788,held)
    if len(rows)!=48 or len(mix)!=48:raise ValueError('admission count')
    screen=verify_mix_rows(mix,gate_prompts=held);examples=[]
    for r in mix:
        ex=encode_row(e.tokenizer.encode,r)
        if ex is None:raise ValueError('lesson lost at native token gate')
        entry=pool_entry(ex);link(r,entry)
        if row_fresh_weight(entry,20)!=3.0 or entry['lesson_id']!=r['admission_sha256']:raise ValueError('lesson dose transit')
        if any(k.startswith('recorded_cond') for k in entry):raise ValueError('invented recorded signal')
        examples.append(entry)
    panel=probes();(path/'plan.json').write_bytes(canonical(panel));archive,source=archive_vectors();zero=torch.zeros(1,62)
    j.append(dict(stage='locked',pin=PIN_STEP,checkpoint_sha=PIN,plan_sha=digest(canonical(panel)),epochs=epochs,training_rows=48,training_screen=screen,
                  source=source,decoder={'temperature':0,'repetition_penalty':e.REPETITION_PENALTY,'no_repeat_ngram':e.NO_REPEAT_NGRAM,'cap':32},
                  training_scope='disposable final native block only; text-only zero condition',test_source='invented practice text, not live senses',production_changed=False))
    result={};seed=67129
    def measure(arm):
        vals=[];vectors=[]
        with torch.no_grad():
            for r in panel:
                own,n,_=nll(e,r['prompt'],r['answer'],zero);wrong,wn,_=nll(e,r['prompt'],r['wrong_answer'],zero)
                reply=e.complete('user: '+r['prompt']+'\nassistant:',max_tokens=32,temperature=0,use_cache=True,seed=seed,condition54=zero[0].tolist())
                expected=source_labels(r['answer']);found=source_labels(reply);exact=reply.strip()==r['answer'];normalized=norm(reply)==norm(r['answer']);hit=(found==expected) if r['arm']!='heldout' else None
                rec=dict(stage='generation',arm=arm,id=r['id'],topic=r['topic'],source_arm=r['arm'],prompt=r['prompt'],answer=r['answer'],reply=reply,reply_sha=digest(reply.encode()),strict_exact=exact,normalized_exact=normalized,label_proxy=hit,expected_labels=expected,reply_labels=found,
                         own_nll_sum=own,own_tokens=n,wrong_nll_sum=wrong,wrong_tokens=wn,condition='zero absent intervention; no fresh device',counterfactual_committed_writes=0)
                j.append(rec);vals.append(rec)
            # Same authenticated archival snapshot, within-block permutation and
            # zero only. No claim it is the correct vector for any practice item.
            for r in panel[:16]:
                arms={};logits={}
                for name,c in archive.items():
                    loss,n,l=nll(e,r['prompt'],r['answer'],c);arms[name]=dict(nll_sum=loss,tokens=n);logits[name]=l.softmax(-1)
                tv=float(.5*(logits['authentic']-logits['zero']).abs().sum());sh=float(.5*(logits['authentic']-logits['within_block_shuffled']).abs().sum())
                rec=dict(stage='archived_vector_ablation',arm=arm,id=r['id'],arms=arms,authentic_zero_tv=tv,authentic_shuffled_tv=sh,semantic_pairing=False,counterfactual_committed_writes=0);j.append(rec);vectors.append(rec)
        text={}
        for name in ('heldout','correct','shuffled','zero'):
            q=[r for r in vals if r['source_arm']==name]
            text[name]=dict(rows=len(q),strict_exact=sum(r['strict_exact'] for r in q),normalized_exact=sum(r['normalized_exact'] for r in q),label_proxy_hits=sum(r['label_proxy'] is True for r in q),mean_own_nll=sum(r['own_nll_sum'] for r in q)/sum(r['own_tokens'] for r in q))
        # Paired source margin compares the same two answer strings across
        # swapped source text, cancelling answer-format/length preference.
        margins={}
        for r in vals:
            if r['source_arm']!='correct':continue
            other=next(x for x in vals if x['topic']==r['topic'] and x['source_arm']=='shuffled')
            margins[r['topic']]=(r['wrong_nll_sum']+other['wrong_nll_sum']-r['own_nll_sum']-other['own_nll_sum'])/2
        return dict(text=text,source_pair_margins=margins,archive_nll={name:sum(r['arms'][name]['nll_sum'] for r in vectors)/sum(r['arms'][name]['tokens'] for r in vectors) for name in archive},
                    mean_authentic_zero_tv=sum(r['authentic_zero_tv'] for r in vectors)/len(vectors),mean_authentic_shuffled_tv=sum(r['authentic_shuffled_tv'] for r in vectors)/len(vectors))
    result['baseline']=measure('baseline');print('baseline',result['baseline'],flush=True)
    before=hashes(e.model)
    for p in e.model.parameters():p.requires_grad_(False)
    trainable=list(e.model.blocks[-1].parameters())
    for p in trainable:p.requires_grad_(True)
    opt=torch.optim.AdamW(trainable,lr=.0003,weight_decay=0.);rng=random.Random(seed);step=0
    for epoch in range(epochs):
        order=list(range(len(examples)));rng.shuffle(order)
        for i in order:
            row=examples[i];opt.zero_grad(set_to_none=True);x=torch.tensor([row['input']]);y=torch.tensor([row['target']]);loss=e.model(x,targets=y,condition54=zero)['loss'];loss.backward();torch.nn.utils.clip_grad_norm_(trainable,1.,error_if_nonfinite=True);opt.step()
            if not all(torch.isfinite(p).all() for p in trainable):raise ValueError('nonfinite disposable training')
            j.append(dict(stage='train',step=step,epoch=epoch,row=i,lesson_id=row['lesson_id'],loss=float(loss.detach()),accepted=True,logical_canonical_positions=x.numel(),persistent_hebbian_writes=0,counterfactual_committed_writes=0));step+=1
    after=hashes(e.model);changed=[n for n in before if before[n]!=after[n]]
    if not changed or not all(n.startswith('blocks.45.') for n in changed):raise ValueError('nonpermitted native parameter change')
    j.append(dict(stage='scope',changed_last_tensors=changed,all_other_native_hashes_unchanged=True,production_changed=False))
    result['educated_copy']=measure('educated_copy');print('educated',result['educated_copy'],flush=True)
    summary=dict(schema='zeref-sensory-education-disposable/v1',pin=PIN_STEP,checkpoint_sha=PIN,rows=j.count,head=j.head,results=result,training_updates=step,changed_last_tensors=changed,production_changed=False,normal_training_draws_claimed=False,source=source)
    (path/'summary.json').write_bytes(canonical(summary));print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');p.add_argument('--epochs',type=int,default=2);a=p.parse_args();run(a.checkpoint,a.output,a.epochs)
