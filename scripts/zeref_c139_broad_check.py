"""Score a saved shadow without selecting on the held-out set."""
from pathlib import Path
import argparse
import json

import torch
from scripts import zeref_continuation_006 as tr
from scripts.rawrphos_chat_eval import PAIRS
from scripts.zeref_heldout_b import PAIRS_B
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import hash_file, parameter_hash
import zeref_c139_public_full_trainer_assay as public


@torch.no_grad()
def evaluate(checkpoint, expected):
    e = Engine(checkpoint, threads=1, expected_sha256=expected, max_new_tokens=24)
    m, tok = e.model.eval(), e.tokenizer
    before = parameter_hash(m)
    _, sha, frames = tr.inspect_source()
    assert sha == public.GAME_SHA and hash_file(tr.IN/'native-evidence-manifest.json') == public.GAME_MAN_SHA
    game = [tr.tokens(tok, tr.prompt(r), 'ACTION: '+r['action']) for r in frames if r['episode']==3]
    assert len(game) == 14

    def pairs(rows):
        return [tr.tokens(tok, f'user: {q}\nassistant:', ' '+a) for q,a in rows]

    scores = dict(checkpoint=expected, chat_a=tr.pair_nll(m,pairs(PAIRS)),
                  chat_b=tr.pair_nll(m,pairs(PAIRS_B)), game_heldout_nll=tr.nll(m,game))
    assert parameter_hash(m) == before
    return scores


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('expected')
    args = parser.parse_args()
    print(json.dumps(evaluate(args.checkpoint, args.expected)))
