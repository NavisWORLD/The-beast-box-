import gzip
import hashlib
import json
from pathlib import Path
from scripts.zeref_loop46 import Chain, digest


def test_intent_diagnostic_archives_preserve_every_reply_and_sidecar(tmp_path):
    root=Path(__file__).resolve().parents[1]/'evidence'
    names=('zeref-loop46-context-intent-depth-125','zeref-loop46-combined-topic-distractor-125','zeref-loop46-fresh-intent-capacity-125')
    for name in names:
        p=root/name;summary=json.loads((p/'summary.json').read_bytes());audit=json.loads((p/'audit.json').read_bytes());journal=tmp_path/(name+'.jsonl');journal.write_bytes(gzip.decompress((p/'events.jsonl.gz').read_bytes()));chain=Chain(journal,head=summary['head'])
        assert chain.count==summary['rows']==audit['rows'] and audit['dropped']==0 and audit['head']==chain.head
        replies=0
        for line in journal.read_bytes().splitlines():
            r=json.loads(line)['event']
            if 'reply' in r:
                assert r['reply_sha']==digest(r['reply'].encode());replies+=1
            if 'counterfactual_committed_writes' in r:assert r['counterfactual_committed_writes']==0
        assert replies==audit['verbatim_rows']
    main=root/names[0];summary=json.loads((main/'summary.json').read_bytes());h=hashlib.sha256()
    for part in sorted(main.glob('halt_sidecar.bin.part*')):h.update(part.read_bytes())
    assert h.hexdigest()==summary['sidecar_sha'] and not summary['live_routing_earned']
