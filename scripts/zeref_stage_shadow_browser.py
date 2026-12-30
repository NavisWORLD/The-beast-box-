"""Phone-size desktop Chromium actual staged WASM comparison, not Safari RAM."""
import argparse
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import shutil
import time
from playwright.sync_api import sync_playwright

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--root',type=Path,required=True)
a=p.parse_args()
root=a.root
shutil.copyfile(Path(__file__).with_name('zeref_stage_shadow_browser.mjs'),root/'probe.mjs')
(root/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>CST staged computation shadow</title><script type="module" src="probe.mjs"></script>')
server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=root))
Thread(target=server.serve_forever,daemon=True).start()
try:
    results=[]
    with sync_playwright() as pw:
        for mode in ('baseline','paged'):
            browser=pw.chromium.launch()
            page=browser.new_page(viewport={'width':390,'height':844})
            page.goto(f'http://127.0.0.1:{server.server_port}/index.html?mode={mode}')
            nav=[];crashes=[]
            page.on('framenavigated',lambda frame:nav.append(frame.url) if frame==page.main_frame else None)
            page.on('crash',lambda _:crashes.append(True))
            deadline=time.monotonic()+240
            result=None
            while time.monotonic()<deadline:
                state=page.evaluate('({result:window.__shadowResult??null,error:window.__shadowError??null})')
                if state['error']:raise RuntimeError(state['error'])
                if state['result']:result=state['result'];break
                page.wait_for_timeout(250)
            assert result is not None
            result.update(navigationCount=len(nav),crashCount=len(crashes))
            assert not nav and not crashes
            results.append(result)
            browser.close()
    matches=sum(x['tensors'][k]==y['tensors'][k] for x,y in zip(*[r['rows'] for r in results]) for k in x['tensors'])
    tokens=sum(x['token']==y['token'] for x,y in zip(*[r['rows'] for r in results]))
    report={'schema':'cst-stage-browser-comparison/v1','exact_tensors':matches,'total_tensors':40,'exact_tokens':tokens,'total_tokens':8,'baseline':results[0],'paged':results[1]}
    (root/'segment-browser-comparison.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('baseline','paged')}))
    assert matches==40 and tokens==8
finally:server.shutdown()
