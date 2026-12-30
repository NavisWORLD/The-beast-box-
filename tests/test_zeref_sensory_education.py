import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.zeref_sensory_education import PACK, SOURCE, build, validate_pack, probes
from scripts.zeref_chat_corpus import EXTRA, extra_slice, held
from scripts.zeref_educational_screen import prompt_hash, screen_mix_rows, verify_mix_rows
from scripts.zeref_ledger_guard import count_sensory_education_lessons, PromotePinError
from scripts.zeref_lesson_dose import link
from scripts.zeref_training_recipe import row_fresh_weight
from beastbox.cond62 import build_cond62, her54_body_summary

ROOT=Path(__file__).resolve().parents[1]
PATH=str(PACK/"dialogue.jsonl")


def test_bounded_original_curriculum_enters_real_extra_and_lesson_dose(monkeypatch):
    monkeypatch.chdir(ROOT)
    rows=validate_pack(ROOT)
    assert len(rows)==count_sensory_education_lessons(ROOT)==48
    assert (PATH,.02,1) in EXTRA
    assert Counter(r['form'] for r in rows)==dict.fromkeys(['definition','illustration','contrast'],16)
    assert all(r['label']=='TAUGHT' and r['measurement_claim'] is False and r['license']=='original' and r['split']=='train' for r in rows)
    assert all('recorded_cond62' not in r and 'TEACHER_NOT_BEAST_VOICE' in r['origin'] for r in rows)
    assert verify_mix_rows(rows,gate_prompts=held)['excluded_rows']==0
    mix=extra_slice(PATH,.02,1,2788,held)
    assert len(mix)==48 and [r['assistant'] for r in mix]==[r['assistant'] for r in rows]
    for row,original in zip(mix,rows,strict=True):
        entry={'source':row['source']};link(row,entry)
        assert entry['lesson_id']==hashlib.sha256(json.dumps(original,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        assert row_fresh_weight(entry,20)==3.0 and row['measurement_claim'] is False
        assert entry['lesson_origin']==original['origin']


def test_every_heldout_variant_and_history_blocked():
    q=[r['prompt'] for r in probes()]
    assert len(q)==28 and len({prompt_hash(p) for p in q})==28
    rows=[{'user':p,'assistant':'fixture only','source':'fixture'} for p in q]
    rows.append({'user':'A separate message','assistant':'fixture','source':'fixture','messages':[{'role':'user','content':q[0]}]})
    kept,receipt=screen_mix_rows(rows,gate_prompts=['Unrelated fixture'])
    assert kept==[] and receipt['gate_collision_rows']==29


def test_partial_or_mutated_pack_refuses_admission(tmp_path):
    assert count_sensory_education_lessons(tmp_path)==0
    build(tmp_path)
    assert count_sensory_education_lessons(tmp_path)==48
    (tmp_path/PACK/'heldout-hashes.json').unlink()
    with pytest.raises(PromotePinError): count_sensory_education_lessons(tmp_path)
    build(tmp_path)
    path=tmp_path/PACK/'dialogue.jsonl'
    path.write_text(path.read_text().replace('Average frame light','An invented camera object'))
    with pytest.raises(PromotePinError):count_sensory_education_lessons(tmp_path)


def test_present_zero_and_stale_body_are_distinct_without_source_fabrication():
    source='training:recorded_her54_body_12_17'
    # Synthetic contract fixtures, not measurements or admitted recordings.
    fresh=build_cond62(scope='training',now=1000,her54_body=her54_body_summary([0.0]*54,age_s=0,source=source))
    stale=build_cond62(scope='training',now=1000,her54_body=her54_body_summary([0.0]*54,age_s=901,source=source))
    assert fresh['vector62'][12:18]==stale['vector62'][12:18]==[0.0]*6
    assert fresh['present_mask'][12:18]==[True]*6 and stale['present_mask'][12:18]==[False]*6
    assert stale['slot_presence'][12:18]==['STALE']*6
    assert fresh['receipt']['slots_12_17_semantics']=='her54_body_derived'


def test_hypothetical_lessons_never_receive_virtual_or_recorded_state():
    import torch
    from scripts.zeref_sensory_education import mask_concept_conditions
    from scripts.zeref_served_shape import apply_served_shape
    rows=validate_pack(ROOT)
    # Even fraction=1 never attaches unrelated served-shape priors/state.
    receipt=apply_served_shape(rows,set(),{},lambda *_a,**_k: [],fraction=1)
    assert receipt['rows']==0 and not any('messages' in r or 'state12' in r for r in rows)
    batch=[{'source':'other'}, {'source':SOURCE}, {'source':'other'}]
    cond=torch.arange(186,dtype=torch.float32).reshape(3,62);before=cond.clone()
    actual,dropped,n=mask_concept_conditions(batch,cond,[False,False,True])
    assert n==1 and dropped==[False,True,True] and torch.equal(cond,before)
    assert not actual[1].any() and torch.equal(actual[0],before[0]) and torch.equal(actual[2],before[2])
    actual,dropped,n=mask_concept_conditions(batch,None,[False,False,False])
    assert actual is None and dropped==[False,True,False] and n==1
    with pytest.raises(ValueError):mask_concept_conditions([{'source':SOURCE,'state12':[0]*12}],torch.zeros(1,62),[False])
    text=(ROOT/'scripts/zeref_continuation_006.py').read_text()
    assert text.index('mask_concept_conditions(batch,cond,dropped)')>text.index('override_recorded(row,rowsc[j]')
    assert text.index('mask_concept_conditions(batch,cond,dropped)')<text.index('out=model(x,targets=y,attention_mask=m')


def test_disposable_probe_archive_preserves_every_verbatim_row(tmp_path):
    import gzip
    from scripts.zeref_loop46 import Chain, digest
    p=ROOT/PACK/'probe';summary=json.loads((p/'summary.json').read_bytes());audit=json.loads((p/'audit.json').read_bytes());journal=tmp_path/'events.jsonl';journal.write_bytes(gzip.decompress((p/'events.jsonl.gz').read_bytes()));chain=Chain(journal,head=summary['head'])
    assert chain.count==summary['rows']==audit['rows']==186 and audit['dropped']==0
    records=[json.loads(line)['event'] for line in journal.read_bytes().splitlines()]
    generated=[r for r in records if r['stage']=='generation']
    assert len(generated)==audit['verbatim_rows']==56
    assert all(r['reply_sha']==digest(r['reply'].encode()) for r in generated)
    assert not summary['production_changed'] and not summary['normal_training_draws_claimed']
