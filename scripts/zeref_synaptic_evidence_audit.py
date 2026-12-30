"""Verify synaptic c129 evidence bytes, raw scores, and complete rows."""
import argparse,base64,gzip,hashlib,json,math
from pathlib import Path

def audit(root):
    p=Path(root);a=json.loads((p/'aggregate.json').read_text());total=0
    for seed in (71,89,103):
        for kind in ('initial','corrective','retained'):
            x=json.loads((p/f'{kind}-{seed}.json').read_text());s=x['summary'];raw=gzip.decompress(base64.b64decode(x['gzip_base64'],validate=True));assert len(raw)==x['raw_predictions_bytes'];assert hashlib.sha256(raw).hexdigest()==x['raw_predictions_sha256'];assert x['raw_predictions_sha256']==s.get('predictions_sha256',s.get('predictions_sha'));rows=[json.loads(line) for line in raw.splitlines()];assert len(rows)==x['raw_predictions_lines'];total+=len(rows)
            for r in rows:
                assert math.isfinite(r['nll']) and r['nll']>=0
                assert bool(r['hit'])==(r.get('first_token',r.get('reply_first_token'))==r['target'])
            if kind=='initial':
                for r in s['records']:
                    for k,v in r['scores'].items():
                        z=[q for q in rows if q['arm']==r['arm'] and q['step']==r['step'] and q['kind']==k];assert len(z)==v['count'] and sum(q['hit'] for q in z)==v['hits'];assert abs(sum(q['nll'] for q in z)/len(z)-v['nll'])<2e-5
            elif kind=='corrective':
                for k,v in s['scores'].items():
                    z=[q for q in rows if q['arm']==k];assert len(z)==v['n'] and sum(q['hit'] for q in z)==v['hits']
            else:
                for r in s['stages']:
                    for k,v in r['scores'].items():
                        z=[q for q in rows if q['arm']==k and q['stage']==r['updates']];assert len(z)==v['n'] and sum(q['hit'] for q in z)==v['hits'];assert abs(sum(q['nll'] for q in z)/len(z)-v['nll'])<2e-5
                assert s['zero_memory_bit_identity'] and s['support_reload_exact'] and s['optimizer_updates']==5120
    for r in a['retention']:
        vals=[next(v for v in json.loads((p/f'retained-{seed}.json').read_text())['summary']['stages'] if v['updates']==r['updates']) for seed in (71,89,103)];assert sum(v['scores']['authentic']['hits'] for v in vals)==r['authentic_hits'];assert all(sum(v['scores'][k]['hits'] for v in vals)==r['controls'][k] for k in ('shuffled','zero','unrelated'))
    print('VERIFIED',total,'complete scored first-token rows; 9 journals and aggregate')
    return total
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory');audit(p.parse_args().directory)
