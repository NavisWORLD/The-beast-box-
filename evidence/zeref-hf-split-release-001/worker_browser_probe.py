import argparse,json,threading,http.server
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('root');a=p.parse_args();root=Path(a.root).resolve()
class Handler(http.server.SimpleHTTPRequestHandler):
 def __init__(self,*args,**kw):super().__init__(*args,directory=str(root),**kw)
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
 page=b.new_page(viewport={'width':390,'height':844},is_mobile=True,device_scale_factor=2)
 page.on('console',lambda m:print('console',m.type,m.text[:500],flush=True) if m.type=='error' else None)
 page.on('pageerror',lambda e:print('pageerror',e,flush=True))
 page.goto(f'http://127.0.0.1:{server.server_port}/web/')
 page.wait_for_function('window.proof !== undefined',timeout=360000)
 r=page.evaluate('window.proof')
 (root/'worker-proof.json').write_text(json.dumps(r,indent=2)+'\n')
 print(r,flush=True)
 assert not r.get('error') and len(r['results'])==2 and sum(x['selectedTokensEvaluated'] for x in r['results'])==8
 assert r['guestIsolation'] and r['realmTeardown'] and r['stagedTransfer'] and r['core']['scratchEqual'] and r['core']['initialUnchanged']
 b.close()
server.shutdown()
