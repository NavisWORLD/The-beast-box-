"""Paired CPU measurement after the gate, with a real public input replay.

No reply is edited. No training, selection or promotion depends on a hit.
The historical input stays fixed across arms, questions and checkpoints.
"""
import json
import math
from pathlib import Path

from beastbox.cond62 import parse_epoch
from scripts.zeref_browser_folded_copy import browser_probe
from scripts.zeref_served_shape import (render_prompt, talk_copy_probe_cases,
                                        talk_copy_probe_receipt)
from scripts.zeref_talk_github import condition62_from_dyn12, cond54_send_decision

REPLAY = Path(__file__).resolve().parents[1] / 'evidence/zeref-cond62-replay-001/onyxx-1274.json'


def replay_condition(path=REPLAY):
    raw = json.loads(path.read_text(encoding='utf8'))
    vec = raw['vector62']
    stamp = raw['generated_at_utc']
    record = {'generated_at_utc': stamp, 'spark_signal': raw['spark_signal'],
              'step_signal': raw['step_signal'],
              'her54': {'output_condition54': vec[:18] + [0.] * 36}}
    values, info = condition62_from_dyn12(vec[:12], record, None, now=parse_epoch(stamp))
    receipt = info['cond62']
    if (values != vec or len(values) != 62 or receipt['present_mask'] != raw['mask']
            or not all(raw['mask'])):
        raise ValueError('cond62 replay does not reproduce the published vector and mask')
    return values, {'source': raw['source'], 'replay_at': stamp, 'tick': raw['spark_signal']['tick'],
                    'width': len(values), 'mask_count': sum(raw['mask']),
                    'vector_sha256': receipt['vector_sha256'],
                    'label': 'public Onyxx replay, SIMULATED Rigetti and RECORDED-derived IBM'}


def pools(engine, cases, temperatures, vector=None):
    kwargs = {}
    if vector is not None:
        decision = cond54_send_decision(engine, vector)
        if not decision['present'] or decision['width_sent'] != 62:
            raise ValueError('conditioned comparison requires a declared 62-wide model')
        kwargs['condition54'] = decision['vector']
    replies = []
    for index, case in enumerate(cases):
        prompt = render_prompt(case['messages'])
        replies.append([engine.complete(prompt, max_tokens=32, temperature=temp,
                                        seed=9100 + index * 16 + j, **kwargs)
                        for j, temp in enumerate(temperatures)])
    return talk_copy_probe_receipt(cases, replies)


def paired_copy_probe(engine, temperatures):
    cases = talk_copy_probe_cases()
    baseline = pools(engine, cases, temperatures)
    baseline['candidate_pool'] = {'draws_per_case': len(temperatures),
                                  'temperatures': list(temperatures), 'max_tokens': 32,
                                  'decoding': 'door candidate ladder shape, report only'}
    try:
        vector, receipt = replay_condition()
        baseline['replay'] = receipt
        baseline['conditioned'] = pools(engine, cases, temperatures, vector)
    except (ValueError, KeyError, OSError) as exc:
        baseline['conditioned'] = {'available': False, 'error': type(exc).__name__}
    try:
        # Browser prompts are a distinct paired receipt, not mixed into the
        # existing Talk counts. Same authentic cond62 vector for both arms.
        vector, _receipt = replay_condition()
        decision = cond54_send_decision(engine, vector)
        if not decision['present'] or decision['width_sent'] != 62:
            raise ValueError('browser probe requires a declared 62-wide model')
        baseline['browser_folded'] = browser_probe(engine, temperatures, decision['vector'])
    except (ValueError, KeyError, OSError) as exc:
        baseline['browser_folded'] = {'available': False, 'error': type(exc).__name__,
                                      'report_only': True}
    return baseline


def served_nll(model, rows):
    """Score the same answer tokens with the replay on. Preserve model mode."""
    if not rows or getattr(model, 'cond_width', None) != 62:
        return None
    import torch
    vector, _ = replay_condition()
    total = 0.0
    was_training = model.training
    model.eval()
    try:
        with torch.inference_mode():
            cond = torch.tensor([vector], dtype=torch.float32)
            for row in rows:
                value = float(model(torch.tensor([row['input']]),
                                    targets=torch.tensor([row['target']]),
                                    condition54=cond)['loss'])
                if not math.isfinite(value):
                    raise FloatingPointError('nonfinite served-shape answer NLL')
                total += value
    finally:
        model.train(was_training)
    return total / len(rows)
