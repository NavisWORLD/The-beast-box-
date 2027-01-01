// Server-only deployment. Run only after reviewed main; never print credentials/provider errors.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash,randomBytes} from 'node:crypto';
import {primaryStorageConfig,listBlobs} from '../../apps/beastbox-cloud/lib/cosmos/azure-blob.mjs';
import {makeAzureIO} from './zeref-private-brain-worker.mjs';
const ACCOUNT='d0c8eb357d314089477aa141219a77f1';
const NAME='zeref-private-brain', HOST='https://zeref-private-brain.pheras-king.workers.dev';
const ORIGIN='https://navisworld.github.io';
const run=process.env.GITHUB_RUN_ID, rawToken=String(process.env.CLOUDFLARE_API_TOKEN||'');
// Normalize accidental copy/paste of whitespace or the Authorization prefix.
// Never output token length, value, or header; provider codes only.
const trimmedToken=rawToken.trim(),hadBearerPrefix=/^Bearer\s+/i.test(trimmedToken);
const token=trimmedToken.replace(/^Bearer\s+/i,'').trim();
const providedSigner=process.env.BEASTBOX_CLOUD_AUTH_SECRET;
const signerRequested=process.env.PRIVATE_BRAIN_USE_CONFIGURED_SIGNER==='true';
const configuredSigner=signerRequested&&typeof providedSigner==='string'&&providedSigner.length>=32;
if(signerRequested&&!configuredSigner)throw Error('CONFIGURED_SIGNER_MISSING_OR_TOO_SHORT');
// New install only: create a stable, cryptographically random Worker secret
// by default. An admin can explicitly select a separately generated private signer. Never print it. The inventory gate below
// refuses all existing Workers; future reviewed updates must inherit this binding,
// not rotate it or generate another signer for existing identities.
const signer=configuredSigner?providedSigner:randomBytes(32).toString('hex');
const receipt=(stage,details={})=>console.log(JSON.stringify({schema:'zeref-private-brain-deployment/v1',stage,...details}));
if(process.env.GITHUB_REF!=='refs/heads/main'||!/^\d{5,20}$/.test(run||'')||process.env.PRIVATE_BRAIN_DEPLOY!=='true')throw Error('DEPLOY_NOT_AUTHORIZED');
let cfg;
try{cfg=primaryStorageConfig(process.env);}catch{}
const presence={cloudflare:!!token,stableSigner:typeof signer==='string'&&signer.length>=32,azure:!!cfg,accountMatches:!process.env.CLOUDFLARE_ACCOUNT_ID||process.env.CLOUDFLARE_ACCOUNT_ID===ACCOUNT};
receipt('credential-presence',{...presence,signerSource:configuredSigner?'configured':'generated-first-install',tokenNormalized:rawToken!==token});
if(!Object.values(presence).every(Boolean)){process.exitCode=1;throw Error('DEPLOY_CREDENTIALS_MISSING_OR_MISMATCHED');}
const secretNames=['AZURE_STORAGE_ACCOUNT_KEY','AZURE_STORAGE_CONNECTION_STRING','AZURE_STORAGE_SAS_TOKEN','AZURE_STORAGE_CONTAINER_SAS_TOKEN','AZURE_STORAGE_CONTAINER_SAS_URL'];
const source=await readFile(process.argv[2],'utf8');
const scope='private-pages-bridge/proof-'+run+'-'+randomBytes(6).toString('hex');
const proofToken=randomBytes(32).toString('hex');
const apiBase='https://api.cloudflare.com/client/v4/accounts/'+ACCOUNT+'/workers/scripts';
async function api(method,path,body){
 const r=await fetch(apiBase+path,{method,headers:{authorization:'Bearer '+token,...body instanceof FormData?{}:body?{'content-type':'application/json'}:{}},body:body instanceof FormData?body:body?JSON.stringify(body):undefined,redirect:'error',signal:AbortSignal.timeout(30000)});
 let j;try{j=await r.json();}catch{}
 if(!r.ok||j?.success!==true)throw Object.assign(Error('CLOUDFLARE_'+method+'_'+r.status),{httpStatus:r.status,providerCodes:Array.isArray(j?.errors)?j.errors.map(e=>e?.code).filter(Number.isSafeInteger).slice(0,5):[]});
 return j.result;
}
// A denied inventory read can mean the token is invalid/expired or valid
// but lacks Worker permissions. Verify read-only in both token namespaces;
// never fetch token details or report the response body, ID, or credential.
async function verifyCloudflareToken(path){
 try{
  const response=await fetch('https://api.cloudflare.com/client/v4'+path,{method:'GET',headers:{authorization:'Bearer '+token},redirect:'error',signal:AbortSignal.timeout(12000)});
  let j;try{j=await response.json();}catch{}
  return {status:response.status,active:response.ok&&j?.success===true&&j?.result?.status==='active',codes:Array.isArray(j?.errors)?j.errors.map(e=>e?.code).filter(Number.isSafeInteger).slice(0,5):[]};
 }catch{return {status:null,active:false,codes:[]};}
}
const binding=(name,text,type='plain_text')=>({type,name,text});
const limits=[
 {type:'ratelimit',name:'PRIVATE_BRAIN_ISSUANCE_LIMITER',namespace_id:'60784101',simple:{limit:2,period:60}},
 {type:'ratelimit',name:'PRIVATE_BRAIN_REQUEST_LIMITER',namespace_id:'60784102',simple:{limit:20,period:60}}
];
async function upload(mode){
 const bindings=[binding('PRIVATE_BRAIN_ENABLED',mode==='disabled'?'false':'true'),binding('AZURE_STORAGE_ACCOUNT_NAME','azurequantumb0ab'),binding('AZURE_STORAGE_CONTAINER','beastbox'),binding('BEASTBOX_CLOUD_AUTH_SECRET',signer,'secret_text'),...secretNames.filter(n=>process.env[n]).map(n=>binding(n,process.env[n],'secret_text')),...limits];
 if(mode==='proof')bindings.push(binding('PRIVATE_BRAIN_PROOF_SCOPE',scope),binding('PRIVATE_BRAIN_PROOF_TOKEN',proofToken,'secret_text'));
 const metadata={main_module:'worker.mjs',compatibility_date:'2026-12-31',compatibility_flags:['nodejs_compat'],bindings,logpush:false,observability:{enabled:false}};
 const form=new FormData();form.append('metadata',new Blob([JSON.stringify(metadata)],{type:'application/json'}));form.append('worker.mjs',new Blob([source],{type:'application/javascript+module'}),'worker.mjs');
 await api('PUT','/'+NAME,form);
}
async function request(method,path,body,credential=null,{proof=true,origin=ORIGIN}={}){
 const response=await fetch(HOST+path,{method,headers:{origin,'User-Agent':'Mozilla/5.0 (compatible; ZerefPrivateBrainDeployment/1.0)',...proof?{'x-zeref-proof':proofToken}:{},...credential?{authorization:'Bearer '+credential}:{},...body!==undefined?{'content-type':'application/json'}:{}},body:body===undefined?undefined:JSON.stringify(body),redirect:'error',cache:'no-store',signal:AbortSignal.timeout(30000)});
 let data;try{data=await response.json();}catch{}
 return {status:response.status,data,cors:response.headers.get('access-control-allow-origin')};
}
const stable=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(stable).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}';
const time='2026-12-31T00:00:00.000Z';
const row={schema:'zeref-memory-event-v1',identity:'bb-deada969',sequence:1,previousHash:'0'.repeat(64),timestamp:time,type:'memory_note',content:'disposable deployed Azure proof only',metadata:{synthetic:true}};
row.hash=createHash('sha256').update(stable(row)).digest('hex');
const bundle=[stable({schema:'zeref-git-memory-bundle-v1',identity:'bb-deada969',eventCount:1,head:row.hash,exportedAt:time}),stable(row)].join('\n')+'\n';
let staged=false,activated=false,stage='inventory',first,second,passed=false,clean=false;
try{
 const scripts=await api('GET','');
 if(!Array.isArray(scripts))throw Error('WORKER_INVENTORY_UNAVAILABLE');
 if(scripts.some(x=>x.id===NAME))throw Error('EXISTING_WORKER_REQUIRES_REVIEW');
 stage='stage-private-probe';await upload('proof');staged=true;
 await api('POST','/'+NAME+'/subdomain',{enabled:true,previews_enabled:false});
 stage='proof-origin';let check;
 for(let i=0;i<6;i++){check=await request('GET','/v1/session',undefined,null,{proof:false}).catch(()=>null);if(check?.status===403)break;await new Promise(r=>setTimeout(r,2500));}
 assert.equal(check?.status,403);
 assert.equal((await request('GET','/v1/session',undefined,null,{origin:'https://example.com'})).status,403);
 stage='proof-issue';
 const consent={consent:true,schema:'zeref-pages-private-consent/v1'};
 const a=await request('POST','/v1/session',consent);assert.equal(a.status,201);first=a.data.token;assert.match(first,/^zpb1\.[0-9a-f]{64}$/);
 const b=await request('POST','/v1/session',consent);assert.equal(b.status,201);second=b.data.token;assert.match(second,/^zpb1\.[0-9a-f]{64}$/);assert.notEqual(first,second);
 stage='proof-write-read-isolation';
 const write=await request('PUT','/v1/ledger',{revision:1,bundle},first);assert.equal(write.status,200);assert.equal(write.data.head,row.hash);
 const read=await request('GET','/v1/ledger',undefined,first);assert.equal(read.status,200);assert.equal(read.data.bundle,bundle);
 const other=await request('GET','/v1/ledger',undefined,second);assert.equal(other.status,200);assert.equal(other.data.eventCount,0);
 stage='proof-erase';
 for(const c of [first,second]){const del=await request('DELETE','/v1/session',{confirm:true},c);assert.equal(del.status,200);assert.equal(del.data.activeRecordAbsent,true);assert.equal((await request('GET','/v1/ledger',undefined,c)).status,401);}
 passed=true;
}catch(err){
 receipt('failed',{at:stage,code:/^[A-Z_0-9]+$/.test(err?.message||'')?err.message:'ASSERTION_OR_NETWORK_FAILURE',providerCodes:err?.providerCodes||[]});
 if(stage==='inventory'&&[401,403].includes(err?.httpStatus)){
  const [user,account]=await Promise.all([verifyCloudflareToken('/user/tokens/verify'),verifyCloudflareToken('/accounts/'+ACCOUNT+'/tokens/verify')]);
  receipt('token-diagnostic',{user,account,inventoryAuthorized:false});
 }
}
finally{
 if(staged){try{const io=makeAzureIO(process.env);for(const name of await listBlobs(cfg,scope+'/',{max:10})){if(!name.startsWith(scope+'/'))throw Error();const record=await io.get(name);if(record)await io.delete(name,{ifMatch:record.etag});}clean=(await listBlobs(cfg,scope+'/',{max:10})).length===0;}catch{}}
}
receipt('isolated-deployed-proof',{passed,clean,privateUserRecordsAccessed:0});
if(passed&&clean){
 try{
  // Same proven code, fixed production namespace; no proof capability survives the upload.
  await upload('production');
  // Verify its public transport only; no production identity or user record is read or created.
  let check;for(let i=0;i<6;i++){check=await request('GET','/v1/session',undefined,null,{proof:false}).catch(()=>null);if(check?.status===401&&check.cors===ORIGIN)break;await new Promise(r=>setTimeout(r,2500));}
  assert.equal(check?.status,401);assert.equal(check?.cors,ORIGIN);
  assert.equal((await request('GET','/v1/session',undefined,null,{proof:false,origin:'https://example.com'})).status,403);
  activated=true;
 }catch{receipt('production-transport-failed');}
}
if(!activated&&staged){try{await upload('disabled');receipt('disabled');}catch{receipt('disable-failed-check-worker');}}
receipt('complete',{activated,isolatedProofPassed:passed,cleanup:clean,endpoint:activated?HOST:null,privateUserRecordsAccessed:0});
if(!activated)process.exitCode=1;
