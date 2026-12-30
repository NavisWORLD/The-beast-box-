"""Recompute stage shadow exactness from raw tensor and WASM digests."""
import argparse
import json
from pathlib import Path
import numpy as np

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--root',type=Path,required=True)
a=p.parse_args();root=a.root
first=np.load(root/'segment-baseline.npz');second=np.load(root/'segment-paged.npz')
assert set(first.files)==set(second.files) and len(first.files)==40
rows=[]
for k in first.files:
    x,y=first[k],second[k]
    assert x.shape==y.shape
    rows.append(dict(name=k,shape=x.shape,exact=bool(np.array_equal(x,y)),
                     max_abs=float(np.max(np.abs(x-y),initial=0))))
base=json.loads((root/'segment-baseline.json').read_text());page=json.loads((root/'segment-paged.json').read_text())
cpu={'schema':'cst-stage-cpu-shadow/v1','source_sha256':'b5895dfe48b1eb54951bab883771b6d01482adf2ced5db73a68794426ec80d57',
     'exact_tensors':sum(r['exact'] for r in rows),'total':len(rows),'max_abs':max(r['max_abs'] for r in rows),
     'baseline_peak_rss_kib':base['peak_rss_kib'],'paged_peak_rss_kib':page['peak_rss_kib'],
     'baseline_seconds':sum(r['seconds'] for r in base['rows']),'paged_seconds':sum(r['seconds'] for r in page['rows']),
     'baseline_base_load_s':base['base_load_s'],'rows':rows,'baseline':base,'paged':page,
     'stages':json.loads((root/'segments/receipt.json').read_text())}
(root/'segment-comparison.json').write_text(json.dumps(cpu,indent=2)+'\n')
assert cpu['exact_tensors']==40
a=json.loads((root/'segment-wasm-baseline.json').read_text());b=json.loads((root/'segment-wasm-paged.json').read_text())
assert len(a['rows'])==len(b['rows'])==8
exact=sum(x['tensors'][k]==y['tensors'][k] for x,y in zip(a['rows'],b['rows']) for k in x['tensors'])
tokens=sum(x['token']==y['token'] for x,y in zip(a['rows'],b['rows']))
wasm={'schema':'cst-stage-wasm-comparison/v1','exact_tensors':exact,'total_tensors':40,'exact_tokens':tokens,'total_tokens':8,'baseline':a,'paged':b}
(root/'segment-wasm-comparison.json').write_text(json.dumps(wasm,indent=2)+'\n')
assert exact==40 and tokens==8
print(json.dumps({k:v for k,v in cpu.items() if k not in ('rows','baseline','paged','stages')}))
print(json.dumps({'wasm_exact_tensors':exact,'wasm_exact_tokens':tokens,'wasm_baseline_peakRSSKiB':a['peakRSSKiB'],'wasm_paged_peakRSSKiB':b['peakRSSKiB'],'wasm_baseline_ms':sum(x['ms'] for x in a['rows']),'wasm_paged_ms':sum(x['ms'] for x in b['rows'])}))
