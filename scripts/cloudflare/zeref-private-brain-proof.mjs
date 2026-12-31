// Isolated synthetic Azure proof after reviewed main installation; never uses live owner records.
import {handlePrivateBrain,ORIGIN,verifyBundle} from './zeref-private-brain-core.mjs';
import {makeAzureIO} from './zeref-private-brain-worker.mjs';
import {primaryStorageConfig,listBlobs} from '../../apps/beastbox-cloud/lib/cosmos/azure-blob.mjs';
import {createHash,randomBytes} from 'node:crypto';
import assert from 'node:assert/strict';
const run=process.env.GITHUB_RUN_ID;
if(process.env.PRIVATE_BRAIN_DISPOSABLE_PROOF!=='true'||!/^\d{5,20}$/.test(run||''))throw Error('DISPOSABLE_PROOF_NOT_AUTHORIZED');
const scope='private-pages-bridge/proof-'+run+'-'+randomBytes(6).toString('hex');
const ephemeral=process.env.PRIVATE_BRAIN_EPHEMERAL_SIGNER_PROOF==='true';
if(ephemeral&&(process.env.GITHUB_REF!=='refs/heads/main'||process.env.GITHUB_EVENT_NAME!=='push'||process.env.GITHUB_RUN_ATTEMPT!=='1'))throw Error('EPHEMERAL_PROOF_NOT_AUTHORIZED');
const cfg=primaryStorageConfig(process.env),io=makeAzureIO(process.env);
if(!cfg||!io)throw Error('PROOF_NOT_CONFIGURED');
// Never supply this to the Worker or persist/print it. The random synthetic scope
// is fully erased in finally; production still requires a long-lived configured secret.
const secret=ephemeral?randomBytes(32).toString('hex'):process.env.BEASTBOX_CLOUD_AUTH_SECRET;
if(typeof secret!=='string'||secret.length<32)throw Error('PROOF_NOT_CONFIGURED');
const request=(method,path,body,token)=>handlePrivateBrain(new Request('https://zeref-private-brain.fixture.workers.dev'+path,{method,headers:{origin:ORIGIN,...token?{Authorization:'Bearer '+token}:{},...body===undefined?{}:{'Content-Type':'application/json'}},body:body===undefined?undefined:JSON.stringify(body)}),{io,secret,scope,allowIssue:async()=>true});
const stable=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(stable).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}';
const ZERO='0'.repeat(64),time='2026-12-31T00:00:00.000Z';
const row={schema:'zeref-memory-event-v1',identity:'bb-deada969',sequence:1,previousHash:ZERO,timestamp:time,type:'memory_note',content:'disposable synthetic Azure proof',metadata:{synthetic:true}};
row.hash=createHash('sha256').update(stable(row)).digest('hex');
const bundle=[stable({schema:'zeref-git-memory-bundle-v1',identity:'bb-deada969',eventCount:1,head:row.hash,exportedAt:time}),stable(row)].join('\n')+'\n';
let status='FAILED',cleanup=false,stage='issue-first';
try{
 const a=await request('POST','/v1/session',{consent:true,schema:'zeref-pages-private-consent/v1'});assert.equal(a.status,201);const {token}=await a.json();
 stage='issue-second';const b=await request('POST','/v1/session',{consent:true,schema:'zeref-pages-private-consent/v1'});assert.equal(b.status,201);const other=(await b.json()).token;
 stage='save';const save=await request('PUT','/v1/ledger',{revision:1,bundle},token);assert.equal(save.status,200);assert.equal((await save.json()).head,verifyBundle(bundle).header.head);
 stage='readback';const read=await request('GET','/v1/ledger',undefined,token);assert.equal((await read.json()).bundle,bundle);
 stage='isolation';const cross=await request('GET','/v1/ledger',undefined,other);assert.equal((await cross.json()).eventCount,0);
 stage='erase-first';const del=await request('DELETE','/v1/session',{confirm:true},token);assert.equal((await del.json()).activeRecordAbsent,true);
 stage='revoked-read';assert.equal((await request('GET','/v1/ledger',undefined,token)).status,401);
 stage='erase-second';assert.equal((await request('DELETE','/v1/session',{confirm:true},other)).status,200);
 status='PASS';stage='complete';
}catch{status='FAILED';}finally{
 try{for(const name of await listBlobs(cfg,scope+'/',{max:10})){if(!name.startsWith(scope+'/'))throw Error();const record=await io.get(name);if(record)await io.delete(name,{ifMatch:record.etag});}
 cleanup=(await listBlobs(cfg,scope+'/',{max:10})).length===0;}catch{cleanup=false;}
}
console.log(JSON.stringify({schema:'zeref-private-brain-disposable-proof/v1',status,stage,cleanup,scope,signingMode:ephemeral?'ephemeral_synthetic_proof_only':'configured_private_auth',configuredSignerUsed:!ephemeral,productionSignerVerified:false,peer:'azurequantumb0ab',userRecordsAccessed:0,productionRouted:false}));
if(status!=='PASS'||!cleanup)process.exitCode=1;
