"""Recompute the disposable sensory probe and normal admission receipts."""
from __future__ import annotations
import argparse
import json
import random
from pathlib import Path
from rawrphos.tokenizer.tokenizer import RawrphosTokenizer
from scripts.zeref_loop46 import Chain, canonical, digest
from scripts.zeref_sensory_education import ROOT, PACK, validate_pack, probes
from scripts.zeref_sensory_education_probe import PIN, PIN_STEP, norm, source_labels, archive_vectors
from scripts.zeref_chat_corpus import extra_slice, held
from scripts.zeref_educational_screen import verify_mix_rows, prompt_hash
from scripts.zeref_mouth12_train import encode_row, pool_entry
from scripts.zeref_lesson_dose import link
from scripts.zeref_training_recipe import row_fresh_weight


def check(value, why):
    if not value:raise ValueError(why)


def audit(checkpoint,directory):
    p=Path(directory);s=json.loads((p/'summary.json').read_bytes());panel=json.loads((p/'plan.json').read_bytes());j=Chain(p/'events.jsonl',head=s['head']);rows=[json.loads(l)['event'] for l in (p/'events.jsonl').read_bytes().splitlines()];lock=rows[0]
    check(j.count==s['rows'] and panel==probes() and lock['plan_sha']==digest(canonical(panel)) and lock['checkpoint_sha']==s['checkpoint_sha']==PIN and s['pin']==PIN_STEP,'source chain')
    check(not s['production_changed'] and not s['normal_training_draws_claimed'],'scope')
    tok=RawrphosTokenizer.load(Path(checkpoint)/'tokenizer');mix=extra_slice(str(PACK/'dialogue.jsonl'),.02,1,2788,held);check(len(validate_pack(ROOT))==len(mix)==48,'normal admission');check(verify_mix_rows(mix,gate_prompts=held)==lock['training_screen'],'heldout screen')
    ex=[];lengths=[]
    for r in mix:
        e=encode_row(tok.encode,r);check(e is not None,'native token admission');entry=pool_entry(e);link(r,entry);check(row_fresh_weight(entry,20)==3.0 and entry['lesson_id']==r['admission_sha256'],'encoded dose')
        check(not any(k.startswith('recorded_cond') for k in entry),'fabricated conditioning');ex.append(entry);lengths.append(len(e['input']))
    ph={prompt_hash(r['user']) for r in mix};check(not ph&{prompt_hash(r['prompt']) for r in panel},'heldout leakage')
    train=[r for r in rows if r['stage']=='train'];check(len(train)==s['training_updates']==48*lock['epochs'],'training count');rng=random.Random(67129);expected=[]
    for _ in range(lock['epochs']):
        order=list(range(48));rng.shuffle(order);expected+=order
    canonical_positions=0
    for i,r in enumerate(train):
        check(r['step']==i and r['row']==expected[i] and r['lesson_id']==ex[r['row']]['lesson_id'] and r['accepted'],'matched train lesson');check(r['logical_canonical_positions']==lengths[r['row']] and r['persistent_hebbian_writes']==r['counterfactual_committed_writes']==0,'write counts');canonical_positions+=r['logical_canonical_positions']
    scope=next(r for r in rows if r['stage']=='scope');check(scope['all_other_native_hashes_unchanged'] and scope['changed_last_tensors']==s['changed_last_tensors'] and all(n.startswith('blocks.45.') for n in scope['changed_last_tensors']),'disposable scope')
    _,source=archive_vectors();check(source==s['source']==lock['source'] and not source['fresh_device_measurement'] and not source['correct_semantic_pairing'],'archived provenance')
    # Canonical answer paths are checked without changing any scored row.
    infeasible=[]
    for r in panel:
        ids=tok.encode(' '+r['answer'],add_eos=True);grams=list(zip(ids,ids[1:],ids[2:]));
        if len(set(grams))<len(grams):infeasible.append(r['id'])
    byid={r['id']:r for r in panel};results={}
    for arm in ('baseline','educated_copy'):
        gen=[r for r in rows if r['stage']=='generation' and r['arm']==arm];check(len(gen)==len(panel)==28 and len({r['id'] for r in gen})==28,'generation count');vector=[r for r in rows if r['stage']=='archived_vector_ablation' and r['arm']==arm];check(len(vector)==16,'vector count')
        for r in gen:
            q=byid[r['id']];check(r['prompt']==q['prompt'] and r['answer']==q['answer'] and r['reply_sha']==digest(r['reply'].encode()),'verbatim prompt/reply');check(r['strict_exact']==(r['reply'].strip()==q['answer']) and r['normalized_exact']==(norm(r['reply'])==norm(q['answer'])),'exact score');check(r['expected_labels']==source_labels(q['answer']) and r['reply_labels']==source_labels(r['reply']),'label proxy');check(r['label_proxy']==(r['expected_labels']==r['reply_labels'] if r['source_arm']!='heldout' else None),'source proxy');check(r['own_tokens']==len(tok.encode(' '+q['answer'],add_eos=True)) and r['wrong_tokens']==len(tok.encode(' '+q['wrong_answer'],add_eos=True)) and r['counterfactual_committed_writes']==0,'answer token count')
        text={}
        for name in ('heldout','correct','shuffled','zero'):
            g=[r for r in gen if r['source_arm']==name];text[name]=dict(rows=len(g),strict_exact=sum(r['strict_exact'] for r in g),normalized_exact=sum(r['normalized_exact'] for r in g),label_proxy_hits=sum(r['label_proxy'] is True for r in g),mean_own_nll=sum(r['own_nll_sum'] for r in g)/sum(r['own_tokens'] for r in g))
        margins={}
        for r in gen:
            if r['source_arm']=='correct':
                other=next(x for x in gen if x['topic']==r['topic'] and x['source_arm']=='shuffled');margins[r['topic']]=(r['wrong_nll_sum']+other['wrong_nll_sum']-r['own_nll_sum']-other['own_nll_sum'])/2
        for r in vector:check(not r['semantic_pairing'] and r['counterfactual_committed_writes']==0,'archive read only')
        archive={name:sum(r['arms'][name]['nll_sum'] for r in vector)/sum(r['arms'][name]['tokens'] for r in vector) for name in ('authentic','within_block_shuffled','zero')}
        results[arm]=dict(text=text,source_pair_margins=margins,archive_nll=archive,mean_authentic_zero_tv=sum(r['authentic_zero_tv'] for r in vector)/16,mean_authentic_shuffled_tv=sum(r['authentic_shuffled_tv'] for r in vector)/16)
        check(results[arm]==s['results'][arm],'summary recomputation')
    return dict(schema='zeref-sensory-education-audit/v1',pin=PIN_STEP,checkpoint_sha=PIN,head=j.head,rows=j.count,verbatim_rows=56,dropped=0,normal_admitted_rows=48,normal_encoded_rows=48,normal_sampling_weight=3.0,normal_draws_claimed=False,max_encoded_input_tokens=max(lengths),training_updates=len(train),logical_canonical_positions=canonical_positions,counterfactual_committed_writes=0,persistent_hebbian_writes=0,canonical_decoder_path_blocked_probe_ids=infeasible,results=results,source=source,production_changed=False)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('directory');a=p.parse_args();print(json.dumps(audit(a.checkpoint,a.directory),indent=2))
