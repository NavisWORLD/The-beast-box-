// Real local workerd smoke, no network Azure or Cloudflare credentials.
import {Miniflare,convertV4MiniflareOptions} from 'miniflare';
import {build} from 'esbuild';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const root=process.cwd(), source=resolve(root,'scripts/cloudflare'), dir=await mkdtemp(join(tmpdir(),'zeref-private-workerd-'));
const origin='https://navisworld.github.io';
const common={bundle:true,platform:'neutral',format:'esm',target:'es2022',external:['node:*'],logLevel:'warning'};
let real,synthetic;
try{
 const realPath=join(dir,'worker.mjs');
 await build({...common,entryPoints:[join(source,'zeref-private-brain-worker.mjs')],outfile:realPath});
 // Miniflare v5 requires explicit manifest-shaped workers. Its published converter
 // maps the single compiled ESM file into a manifest; no implicit module discovery.
 const opts={modules:true,modulesRoot:dir,compatibilityDate:'2026-12-17',compatibilityFlags:['nodejs_compat']};
 const launch=scriptPath=>new Miniflare(convertV4MiniflareOptions({cf:false,workers:[{...opts,scriptPath,rootPath:dir}]}));
 real=launch(realPath);
 // No Worker env secrets or bindings configured: real production entry must fail closed.
 assert.equal((await real.dispatchFetch('https://zeref-private-brain.fixture.workers.dev/v1/session',{headers:{Origin:origin}})).status,503);
 assert.equal((await real.dispatchFetch('https://zeref-private-brain.fixture.workers.dev/v1/session',{headers:{Origin:'https://untrusted.example'}})).status,403);
 const syntheticPath=join(dir,'synthetic.mjs');
 // A test-only durable map emulates CAS for the production core in a workerd isolate.
 // Not shipped runtime state; no Azure IO or network binding.
 await build({...common,stdin:{resolveDir:source,sourcefile:'private-brain-runtime-fixture.mjs',contents:`
 import {handlePrivateBrain} from './zeref-private-brain-core.mjs';
 const records=new Map();let revision=0;
 const io={async get(p){return records.has(p)?{...records.get(p)}:null;},
 async put(p,text,o){const old=records.get(p);if((o.ifNoneMatch&&old)||(o.ifMatch&&old?.etag!==o.ifMatch))throw Object.assign(Error('conflict'),{status:412});const etag='"'+(++revision)+'"';records.set(p,{text,etag});return etag;},
 async delete(p,o){if(records.get(p)?.etag!==o.ifMatch)throw Object.assign(Error('conflict'),{status:412});records.delete(p);return true;}};
 export default{fetch:req=>handlePrivateBrain(req,{io,scope:'private-pages-bridge/proof-workerd',secret:'synthetic fixture only never a real credential',allowIssue:async()=>true})};
 `},outfile:syntheticPath});
 synthetic=launch(syntheticPath);
 const call=(method,path,body,token)=>synthetic.dispatchFetch('https://zeref-private-brain.fixture.workers.dev'+path,{method,headers:{Origin:origin,...token?{Authorization:'Bearer '+token}:{},...body===undefined?{}:{'Content-Type':'application/json'}},body:body===undefined?undefined:JSON.stringify(body)});
 const issue=()=>call('POST','/v1/session',{consent:true,schema:'zeref-pages-private-consent/v1'});
 const a=await issue(),b=await issue();assert.equal(a.status,201);assert.equal(b.status,201);
 const owner=(await a.json()).token,other=(await b.json()).token;assert.notEqual(owner,other);
 const stable=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(stable).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}';
 const time='2026-12-17T00:00:00.000Z',zero='0'.repeat(64);
 const row={schema:'zeref-memory-event-v1',identity:'bb-deada969',sequence:1,previousHash:zero,timestamp:time,type:'memory_note',content:'synthetic workerd note',metadata:{synthetic:true}};
 row.hash=createHash('sha256').update(stable(row)).digest('hex');
 const ledger=[stable({schema:'zeref-git-memory-bundle-v1',identity:'bb-deada969',eventCount:1,head:row.hash,exportedAt:time}),stable(row)].join('\n')+'\n';
 const write=await call('PUT','/v1/ledger',{revision:1,bundle:ledger},owner);assert.equal(write.status,200);assert.equal((await write.json()).head,row.hash);
 assert.equal((await(await call('GET','/v1/ledger',undefined,other)).json()).eventCount,0);
 assert.equal((await(await call('GET','/v1/ledger',undefined,owner)).json()).bundle,ledger);
 assert.equal((await(await call('DELETE','/v1/session',{confirm:true},owner)).json()).activeRecordAbsent,true);
 assert.equal((await call('GET','/v1/ledger',undefined,owner)).status,401);
 assert.equal((await call('DELETE','/v1/session',{confirm:true},other)).status,200);
 console.log(JSON.stringify({schema:'zeref-private-brain-workerd-smoke/v1',status:'PASS',compatibilityDate:opts.compatibilityDate,realWorkerBundled:true,unconfiguredFailsClosed:true,syntheticOwnerIsolation:true,syntheticHashReadback:true,syntheticErase:true,liveCredentials:false,azureCalls:0}));
}finally{await Promise.allSettled([real?.dispose(),synthetic?.dispose()].filter(Boolean));await rm(dir,{recursive:true,force:true});}
