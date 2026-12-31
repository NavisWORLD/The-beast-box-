import {test} from 'node:test';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {handlePrivateBrain,ORIGIN,verifyBundle} from './zeref-private-brain-core.mjs';
import {privateBrainClient} from './zeref-private-brain-client.mjs';
const stable=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(stable).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}';
const zero='0'.repeat(64);
function bundle(texts){let previousHash=zero;const rows=texts.map((content,i)=>{const r={schema:'zeref-memory-event-v1',identity:'bb-deada969',sequence:i+1,previousHash,timestamp:'2026-12-31T00:00:00.000Z',type:'memory_note',content,metadata:{private:true}};const hash=createHash('sha256').update(stable(r)).digest('hex');previousHash=hash;return {...r,hash};});return [stable({schema:'zeref-git-memory-bundle-v1',identity:'bb-deada969',eventCount:rows.length,head:previousHash,exportedAt:'2026-12-31T00:00:00.000Z'}),...rows.map(stable)].join('\n')+'\n';}
function fixture(){
 const records=new Map();let rev=0;
 const io={async get(p){return records.has(p)?{...records.get(p)}:null;},async put(p,text,o){const old=records.get(p);if((o.ifNoneMatch&&old)||(o.ifMatch&&old?.etag!==o.ifMatch))throw Object.assign(Error('conflict'),{status:412});const etag='"'+(++rev)+'"';records.set(p,{text,etag});return etag;},async delete(p,o){if(records.get(p)?.etag!==o.ifMatch)throw Object.assign(Error('conflict'),{status:412});records.delete(p);return true;}};
 const config={io,scope:'private-pages-bridge/proof-fixture',secret:'fixture-secret-not-real-'.repeat(3),allowIssue:async()=>true};
 const request=(method,path,b,t,origin=ORIGIN)=>handlePrivateBrain(new Request('https://zeref-private-brain.fixture.workers.dev'+path,{method,headers:{origin,...t?{Authorization:'Bearer '+t}:{},...b===undefined?{}:{'Content-Type':'application/json'}},body:b===undefined?undefined:JSON.stringify(b)}),config);
 const fetcher=(url,opts)=>handlePrivateBrain(new Request(url,{...opts,headers:{...opts.headers,origin:ORIGIN}}),config);
 return {records,request,fetcher,io};
}
test('consent, generated capability, distinct owner scope, append, hash, stale, revoke',async()=>{
 const {records,request}=fixture(),issue=()=>request('POST','/v1/session',{consent:true,schema:'zeref-pages-private-consent/v1'});
 assert.equal((await request('POST','/v1/session',{consent:false,schema:'zeref-pages-private-consent/v1'})).status,403);
 assert.equal(records.size,0);
 assert.equal((await request('POST','/v1/session',{consent:true,schema:'zeref-pages-private-consent/v1',owner:'u_'+'0'.repeat(32)})).status,403);
 const a=await(await issue()).json(),b=await(await issue()).json();assert.notEqual(a.token,b.token);
 assert.equal((await request('GET','/v1/ledger',undefined,null)).status,401);
 assert.equal((await request('GET','/v1/ledger',undefined,a.token,'https://evil.example')).status,403);
 const one=bundle(['synthetic note']),two=bundle(['synthetic note','second synthetic']);
 assert.equal((await request('PUT','/v1/ledger',{revision:1,bundle:one.replace('synthetic note','tampered note')},a.token)).status,422);
 const saved=await(await request('PUT','/v1/ledger',{revision:1,bundle:one},a.token)).json();assert.equal(saved.head,verifyBundle(one).header.head);assert.equal(saved.revision,2);
 assert.equal((await(await request('GET','/v1/ledger',undefined,b.token)).json()).eventCount,0);
 assert.equal((await request('PUT','/v1/ledger',{revision:1,bundle:two},a.token)).status,409);
 assert.equal((await request('PUT','/v1/ledger',{revision:2,bundle:bundle(['different'])},a.token)).status,409);
 assert.equal((await request('PUT','/v1/ledger',{revision:2,bundle:two},a.token)).status,200);
 assert.equal((await request('DELETE','/v1/session',{confirm:false},a.token)).status,403);
 const removed=await(await request('DELETE','/v1/session',{confirm:true},a.token)).json();assert.equal(removed.activeRecordAbsent,true);
 assert.equal((await request('GET','/v1/ledger',undefined,a.token)).status,401);
 assert.equal((await request('PUT','/v1/ledger',{revision:3,bundle:two},a.token)).status,401);
 assert.equal((await request('GET','/v1/ledger',undefined,b.token)).status,200);
 assert.equal([...records.values()].some(x=>x.text.includes('synthetic note')),false);
});
test('browser client does not transmit before explicit consent, no user key, pause and erase',async()=>{
 const {records,fetcher}=fixture(),map=new Map(),storage={getItem:k=>map.get(k)||null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};
 const client=privateBrainClient({endpoint:'https://zeref-private-brain.fixture.workers.dev/',storage,fetcher});
 await assert.rejects(client.sync(bundle(['private'])),/CONSENT/);assert.equal(records.size,0);
 await assert.rejects(client.enable(false),/CONSENT/);
 const status=await client.enable(true);assert.equal(status.active,true);assert.equal(status.token,undefined);
 const data=bundle(['private']);await client.sync(data);assert.equal(await client.restore(),data);
 client.pause();await assert.rejects(client.restore(),/CONSENT/);
 await client.enable(true);assert.equal(await client.restore(),data);
 await client.revoke(true);assert.equal(client.hasPrivateIdentity(),false);
 assert.equal([...records.values()].some(x=>x.text.includes('private"')),false);
});

test('live worker requires rate limit bindings and fail closed before Azure',async()=>{
 const {default:worker}=await import('./zeref-private-brain-worker.mjs');
 const req=()=>new Request('https://zeref-private-brain.fixture.workers.dev/v1/ledger',{headers:{Origin:ORIGIN,'CF-Connecting-IP':'192.0.2.1'}});
 assert.equal((await worker.fetch(req(),{})).status,503);
 const env={PRIVATE_BRAIN_ENABLED:'true',PRIVATE_BRAIN_ISSUANCE_LIMITER:{limit:async()=>({success:true})},PRIVATE_BRAIN_REQUEST_LIMITER:{limit:async()=>({success:false})}};
 assert.equal((await worker.fetch(req(),env)).status,429);
});
test('revoke fences a delayed conditional writer; ledger size cap fails closed',async()=>{
 const {records,request,io}=fixture();
 const a=await(await request('POST','/v1/session',{consent:true,schema:'zeref-pages-private-consent/v1'})).json();
 const over=bundle(Array(5).fill('a'.repeat(60000)));
 assert.equal((await request('PUT','/v1/ledger',{revision:1,bundle:over},a.token)).status,413);
 let enter,release;const entered=new Promise(r=>enter=r),gate=new Promise(r=>release=r);const original=io.put.bind(io);
 io.put=async(p,text,o)=>{if(text.includes('late fixture event')){enter();await gate;}return original(p,text,o);};
 const pending=request('PUT','/v1/ledger',{revision:1,bundle:bundle(['late fixture event'])},a.token);
 await entered;
 assert.equal((await request('DELETE','/v1/session',{confirm:true},a.token)).status,200);
 release();assert.equal((await pending).status,409);
 assert.equal([...records.values()].some(r=>r.text.includes('late fixture event')),false);
});

test('ephemeral signer is restricted to authorized first main push and fails closed without Azure',async()=>{
 const {spawnSync}=await import('node:child_process'),{fileURLToPath}=await import('node:url');
 const script=fileURLToPath(new URL('./zeref-private-brain-proof.mjs',import.meta.url));
 const base={PRIVATE_BRAIN_DISPOSABLE_PROOF:'true',PRIVATE_BRAIN_EPHEMERAL_SIGNER_PROOF:'true',GITHUB_RUN_ID:'123456',GITHUB_EVENT_NAME:'push',GITHUB_REF:'refs/heads/main',GITHUB_RUN_ATTEMPT:'1'};
 for(const override of [{GITHUB_REF:'refs/heads/branch'},{GITHUB_EVENT_NAME:'pull_request'},{GITHUB_RUN_ATTEMPT:'2'}]){
  const rejected=spawnSync(process.execPath,[script],{env:{...base,...override},encoding:'utf8'});
  assert.notEqual(rejected.status,0);assert.match(rejected.stderr,/EPHEMERAL_PROOF_NOT_AUTHORIZED/);assert.equal(rejected.stdout,'');
 }
 const unconfigured=spawnSync(process.execPath,[script],{env:base,encoding:'utf8'});
 assert.notEqual(unconfigured.status,0);assert.match(unconfigured.stderr,/PROOF_NOT_CONFIGURED/);assert.equal(unconfigured.stdout,'');
});

test('deployed disposable proof gate denies absent/incorrect proof capability before Azure or limiter',async()=>{
 const {default:worker}=await import('./zeref-private-brain-worker.mjs');
 let calls=0;
 const env={PRIVATE_BRAIN_ENABLED:'true',PRIVATE_BRAIN_PROOF_SCOPE:'private-pages-bridge/proof-ci-fixture',PRIVATE_BRAIN_PROOF_TOKEN:'a'.repeat(64),PRIVATE_BRAIN_ISSUANCE_LIMITER:{limit:async()=>{calls++;return {success:true}}},PRIVATE_BRAIN_REQUEST_LIMITER:{limit:async()=>{calls++;return {success:false}}}};
 const req=cap=>new Request('https://zeref-private-brain.fixture.workers.dev/v1/session',{headers:{Origin:ORIGIN,'CF-Connecting-IP':'192.0.2.1',...cap?{'x-zeref-proof':cap}:{}}});
 assert.equal((await worker.fetch(req(),env)).status,403);
 assert.equal((await worker.fetch(req('b'.repeat(64)),env)).status,403);
 assert.equal(calls,0);
 assert.equal((await worker.fetch(req('a'.repeat(64)),env)).status,429);
 assert.equal(calls,1);
 assert.equal((await worker.fetch(req('a'.repeat(64)),{...env,PRIVATE_BRAIN_PROOF_SCOPE:'private-pages-bridge/v1'})).status,403);
});
