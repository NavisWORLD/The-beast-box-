"""Fast checkpoint-independent verification of immutable diagnostic archives."""
import gzip
import json
from pathlib import Path
from scripts.zeref_loop46 import Chain, digest
from beastbox.zeref_loop46 import check
import tempfile

DIRECTORIES = (
    'zeref-loop46-compute-probe-125',
    'zeref-loop46-representation-probe-125',
    'zeref-loop46-capacity-dev-125',
    'zeref-loop46-geometry-corrective-125',
    'zeref-loop46-greedy-corrective-125',
    'zeref-loop46-decoder-aware-125',
)


def audit(root=Path('evidence')):
    reports={}
    for name in DIRECTORIES:
        directory=root/name
        summary=json.loads((directory/'summary.json').read_bytes())
        saved_audit=json.loads((directory/'audit.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'events.jsonl'
            path.write_bytes(gzip.decompress((directory/'events.jsonl.gz').read_bytes()))
            chain=Chain(path,head=summary['head'])
            check(chain.count==summary['rows']==saved_audit['rows'] and saved_audit['head']==chain.head and saved_audit['dropped']==0, 'archived journal summary')
            replies=0
            for line in path.read_bytes().splitlines():
                event=json.loads(line)['event']
                if 'reply' in event:
                    sha=event.get('reply_sha256',event.get('reply_sha'))
                    check(sha==digest(event['reply'].encode()),'verbatim reply hash')
                    replies+=1
                if 'counterfactual_committed_writes' in event:
                    check(event['counterfactual_committed_writes']==0,'counterfactual write')
            check(replies==saved_audit.get('verbatim_rows',0),'verbatim row count')
            reports[name]=dict(rows=chain.count,head=chain.head,verbatim_rows=replies,dropped=0)
    return reports


if __name__=='__main__':
    print(json.dumps(audit(),indent=2))
