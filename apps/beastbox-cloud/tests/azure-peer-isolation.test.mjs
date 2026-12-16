import test from 'node:test';
import assert from 'node:assert/strict';
import {storageConfig,storageConfigs,primaryStorageConfig,storagePeerConfig,classifyConnectionString,putBlob,getBlob} from '../lib/cosmos/azure-blob.mjs';

let runBlobVerification;
try { ({runBlobVerification} = await import('../../../scripts/zeref_cloud_blob_probe.mjs')); } catch {}

const key=Buffer.alloc(32,23).toString('base64');
const accountSas='sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted';
const peerBSasUrl='https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted';
const peerBSasAccountRoot='https://beastcosmos.blob.core.windows.net/?sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&se=2099-01-01T00%3A00%3A00Z&sig=redacted';
const peerASasUrl='https://azurequantumb0ab.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted';
const base={AZURE_STORAGE_ACCOUNT_NAME:'azurequantumb0ab',AZURE_STORAGE_CONTAINER:'beastbox'};
const authFail=(status,code)=>new Response(`<?xml version="1.0"?><Error><Code>${code}</Code><Message>test only</Message></Error>`,{status,headers:{'x-ms-error-code':code}});
const endpointMismatch='STORAGE_ENDPOINT_ACCOUNT_MISMATCH';

// Mocked fetch only. No real Azure calls, no secrets, no credential values.
function mockFetch(handler){
 const calls=[];
 const warnings=[];
 const previousFetch=globalThis.fetch;
 const previousWarn=console.warn;
 console.warn=(...args)=>{warnings.push(args.join(' '));};
 globalThis.fetch=async (url,options)=>{
  const headers=Object.fromEntries(Object.entries(options.headers||{}).map(([k,v])=>[k.toLowerCase(),String(v)]));
  calls.push({url:String(url),method:options.method,headers});
  return handler(String(url),options,headers,calls.length);
 };
 return {calls,warnings,restore(){globalThis.fetch=previousFetch;console.warn=previousWarn;}};
}

function captureWarn(){
 const warnings=[];
 const previous=console.warn;
 console.warn=(...args)=>{warnings.push(args.join(' '));};
 return {warnings,restore(){console.warn=previous;}};
}

function thrownCode(fn){
 try{fn();}
 catch(error){return error.code||null;}
 return null;
}

test('azurequantumb0ab credentials reject a beastcosmos BlobEndpoint without leaking values',()=>{
 const warn=captureWarn();
 try{
  const env={...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_BLOB_ENDPOINT:'https://beastcosmos.blob.core.windows.net'};
  assert.equal(thrownCode(()=>primaryStorageConfig(env)),endpointMismatch);
  assert.equal(storageConfigs(env).length,0);
  assert.equal(warn.warnings.length,2);
  assert.ok(warn.warnings.every(message=>message.includes(endpointMismatch)));
  assert.ok(warn.warnings.every(message=>!message.includes('beastcosmos')&&!message.includes(key)));
 }finally{warn.restore();}
});

test('beastcosmos credentials reject an azurequantumb0ab BlobEndpoint',()=>{
 const warn=captureWarn();
 try{
  assert.equal(thrownCode(()=>storagePeerConfig('beastcosmos',{
   BEASTCOSMOS_STORAGE_ACCOUNT_KEY:key,
   BEASTCOSMOS_STORAGE_BLOB_ENDPOINT:'https://azurequantumb0ab.blob.core.windows.net'
  })),endpointMismatch);
 }finally{warn.restore();}
});

test('a connection string rejects a BlobEndpoint that disagrees with AccountName',()=>{
 const connectionString=`DefaultEndpointsProtocol=https;AccountName=azurequantumb0ab;AccountKey=${key};BlobEndpoint=https://beastcosmos.blob.core.windows.net`;
 assert.equal(thrownCode(()=>primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:connectionString})),endpointMismatch);
});

test('account and container SAS tokens reject mismatched configured endpoints',()=>{
 for(const env of [
  {...base,AZURE_STORAGE_SAS_TOKEN:accountSas},
  {...base,AZURE_STORAGE_CONTAINER_SAS_TOKEN:accountSas}
 ]){
  assert.equal(thrownCode(()=>primaryStorageConfig({...env,AZURE_STORAGE_BLOB_ENDPOINT:'https://beastcosmos.blob.core.windows.net'})),endpointMismatch);
 }
});

test('peer-specific custom endpoint mismatch cannot become a cross-account fallback',()=>{
 const warn=captureWarn();
 try{
  const cfgEnv={
   AZUREQUANTUMB0AB_STORAGE_ACCOUNT_KEY:key,
   AZUREQUANTUMB0AB_STORAGE_BLOB_ENDPOINT:'https://beastcosmos.blob.core.windows.net',
   AZUREQUANTUMB0AB_STORAGE_SAS_TOKEN:accountSas
  };
  assert.equal(thrownCode(()=>storagePeerConfig('azurequantumb0ab',cfgEnv)),endpointMismatch);
  assert.equal(thrownCode(()=>storagePeerConfig('cosmosq95dn3zbxi',{
   COSMOSQ95DN3ZBXI_STORAGE_ACCOUNT_KEY:key,
   COSMOSQ95DN3ZBXI_STORAGE_BLOB_ENDPOINT:'https://azurequantumb0ab.blob.core.windows.net'
  })),endpointMismatch);
  assert.equal(thrownCode(()=>primaryStorageConfig({
   ...base,
   AZURE_STORAGE_ACCOUNT_KEY:key,
   AZURE_STORAGE_BLOB_ENDPOINT:'https://beastcosmos.blob.core.windows.net',
   AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl
  })),'STORAGE_PIN_MISMATCH');
 }finally{warn.restore();}
});

test('a correctly matched explicit endpoint and account-bound private endpoint remain valid',()=>{
 for(const endpoint of [
  'https://azurequantumb0ab.blob.core.windows.net',
  'https://azurequantumb0ab.privatelink.blob.core.windows.net'
 ]){
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_BLOB_ENDPOINT:endpoint});
  assert.equal(cfg.account,'azurequantumb0ab');
  assert.equal(cfg.containerUrl,`${endpoint}/beastbox`);
 }
});

// Peer A fallback never tries a peer B credential.
test('peer-A fallback never tries a peer-B credential',async()=>{
 const mock=mockFetch((url,options,headers)=>{
  if(headers.authorization)return authFail(403,'AuthenticationFailed');
  return new Response('{"ok":true}',{status:200});
 });
 try{
  const warn=captureWarn();
  let cfg;
  try{cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl});}
  finally{warn.restore();}
  assert.equal(cfg.account,'azurequantumb0ab');
  assert.equal(cfg.fallbacks.length,0);
  let error=null;
  try{await putBlob(cfg,'cosmos/cursor.json','{}');}catch(e){error=e;}
  assert.ok(error);
  assert.equal(error.status,403);
  assert.equal(error.code,'AuthenticationFailed');
  assert.equal(mock.calls.length,1);
  assert.ok(mock.calls.every(c=>!c.url.includes('beastcosmos')));
  assert.ok(mock.calls.every(c=>c.url.includes('azurequantumb0ab')));
  assert.equal(mock.warnings.length,0);
 }finally{mock.restore();}
});

// A bad peer-A key with a good peer-B credential present fails loudly
// with the peer-A auth error, never by succeeding via peer B.
test('a bad peer-A key with a good peer-B credential present fails loudly with the peer-A auth error',async()=>{
 const mock=mockFetch((url,options,headers)=>{
  if(headers.authorization)return authFail(403,'AuthenticationFailed');
  return authFail(401,'NoAuthenticationInformation');
 });
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas,AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl});
  assert.equal(cfg.fallbacks.length,1);
  assert.equal(cfg.fallbacks[0].account,'azurequantumb0ab');
  let error=null;
  try{await putBlob(cfg,'cosmos/cursor.json','{}');}catch(e){error=e;}
  assert.ok(error);
  assert.equal(error.status,401);
  assert.equal(error.code,'NoAuthenticationInformation');
  assert.equal(mock.calls.length,2);
  assert.ok(mock.calls.every(c=>!c.url.includes('beastcosmos')));
  assert.equal(mock.warnings.length,1);
  assert.ok(!mock.warnings[0].includes('beastcosmos'));
  assert.match(mock.warnings[0],/account=azurequantumb0ab/);
 }finally{mock.restore();}
});

test('peer-A resolution throws when only a peer-B credential is present',()=>{
 const warn=captureWarn();
 try{
  assert.throws(()=>primaryStorageConfig({AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl}),/pinned azurequantumb0ab\/beastbox/);
  assert.equal(thrownCode(()=>primaryStorageConfig({AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl})),'STORAGE_PIN_MISMATCH');
 }finally{warn.restore();}
});

test('an invalid connection string no longer silently skips a valid same-peer SAS token',async()=>{
 const mock=mockFetch((url,options,headers)=>{
  if(headers.authorization)return authFail(403,'AuthenticationFailed');
  return new Response('{"ok":true}',{status:200,headers:{etag:'"etag1"'}});
 });
 try{
  const warn=captureWarn();
  let cfg;
  try{cfg=primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:'not a connection string',AZURE_STORAGE_SAS_TOKEN:accountSas});}
  finally{warn.restore();}
  assert.equal(cfg.mode,'sas');
  assert.equal(cfg.account,'azurequantumb0ab');
  assert.equal(cfg.invalidCredentials.length,1);
  assert.equal(cfg.invalidCredentials[0].slot,'connectionString');
  const got=await getBlob(cfg,'cosmos/cursor.json');
  assert.equal(got.text,'{"ok":true}');
  assert.equal(mock.calls.length,1);
  assert.ok(mock.calls[0].url.includes('azurequantumb0ab'));
 }finally{mock.restore();}
});

test('an invalid connection string with no valid credential fails loudly with a named error',()=>{
 const warn=captureWarn();
 try{
  assert.equal(thrownCode(()=>primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:'not a connection string'})),'CONNECTION_STRING_UNRECOGNIZED_SHAPE');
 }finally{warn.restore();}
});

test('a bare base64 key in the connection-string slot is recognized as a wrong-slot credential',()=>{
 const bareKey=Buffer.alloc(64,7).toString('base64');
 const classification=classifyConnectionString(bareKey);
 assert.equal(classification.kind,'bare-base64-key');
 assert.equal(classification.errorCode,'CONNECTION_STRING_WRONG_SLOT_BARE_KEY');
 assert.equal(classification.base64AlphabetOnly,true);
 const warn=captureWarn();
 try{
  assert.equal(thrownCode(()=>primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:bareKey})),'CONNECTION_STRING_WRONG_SLOT_BARE_KEY');
 }finally{warn.restore();}
});

test('a SAS URL in the connection-string slot is recognized as a wrong-slot credential',()=>{
 const classification=classifyConnectionString(peerASasUrl);
 assert.equal(classification.kind,'sas-url');
 assert.equal(classification.errorCode,'CONNECTION_STRING_WRONG_SLOT_SAS_URL');
 assert.equal(classification.startsWithHttps,true);
 const warn=captureWarn();
 try{
  assert.equal(thrownCode(()=>primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:peerASasUrl})),'CONNECTION_STRING_WRONG_SLOT_SAS_URL');
 }finally{warn.restore();}
});

test('a SharedAccessSignature connection string is accepted for its own peer',()=>{
 const warn=captureWarn();
 try{
  const cfg=storageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:`DefaultEndpointsProtocol=https;AccountName=azurequantumb0ab;SharedAccessSignature=${accountSas};EndpointSuffix=core.windows.net`});
  assert.equal(cfg.mode,'sas');
  assert.equal(cfg.account,'azurequantumb0ab');
  assert.equal(cfg.accountSas,true);
  assert.equal(cfg.sas,accountSas);
  assert.equal(cfg.containerUrl,'https://azurequantumb0ab.blob.core.windows.net/beastbox');
  const classification=classifyConnectionString(`DefaultEndpointsProtocol=https;AccountName=azurequantumb0ab;SharedAccessSignature=${accountSas};EndpointSuffix=core.windows.net`);
  assert.equal(classification.kind,'shared-access-signature-connection-string');
  assert.equal(classification.errorCode,null);
 }finally{warn.restore();}
});

test('the classifier prints only structural shape, never value fragments',()=>{
 const fakeSig='private-test-signature-abc123';
 const urlValue=`https://azurequantumb0ab.blob.core.windows.net/beastbox?sv=2021-08-06&sr=c&sp=rcwdl&se=2099-01-01T00%3A00%3A00Z&sig=${fakeSig}`;
 const classification=classifyConnectionString(urlValue);
 assert.equal(classification.kind,'sas-url');
 assert.ok(!JSON.stringify(classification).includes(fakeSig));
 assert.ok(!JSON.stringify(classification).includes(String(urlValue.length)));
 const short=classifyConnectionString('not a connection string');
 assert.equal(short.lengthBucket,'20-99');
 assert.equal(short.semicolonCountBucket,'0');
 assert.equal(short.containsWhitespaceOrNewline,true);
 assert.equal(short.base64AlphabetOnly,false);
 assert.equal(short.startsWithHttps,false);
 assert.equal(short.startsWithJson,false);
 assert.equal(short.containsSig,false);
 assert.equal(short.kind,'connection-string-invalid');
 assert.equal(short.errorCode,'CONNECTION_STRING_UNRECOGNIZED_SHAPE');
 const bareKey=Buffer.alloc(64,7).toString('base64');
 const bare=classifyConnectionString(bareKey);
 assert.equal(bare.lengthBucket,'20-99');
 assert.equal(bare.base64AlphabetOnly,true);
 assert.ok(!JSON.stringify(bare).includes(bareKey.slice(0,16)));
 const json=classifyConnectionString('{"AccountName":"azurequantumb0ab"}');
 assert.equal(json.kind,'json');
 assert.equal(json.errorCode,'CONNECTION_STRING_WRONG_SLOT_JSON');
 assert.equal(json.startsWithJson,true);
});

test('the peer-C resolver reads only the secondary family',()=>{
 const env={
  COSMOSQ95DN3ZBXI_STORAGE_ACCOUNT_KEY:key,
  COSMOSQ95DN3ZBXI_STORAGE_CONTAINER:'beastbox-eternity',
  AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl,
  AZURE_STORAGE_ACCOUNT_KEY:key,
 };
 const cfg=storagePeerConfig('cosmosq95dn3zbxi',env);
 assert.equal(cfg.account,'cosmosq95dn3zbxi');
 assert.equal(cfg.container,'beastbox-eternity');
 assert.equal(cfg.peer,'cosmosq95dn3zbxi');
 assert.equal(cfg.mode,'key');
 assert.equal(storagePeerConfig('cosmosq95dn3zbxi',{COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_URL:'https://azurequantumb0ab.blob.core.windows.net/beastbox-eternity?sv=1&sig=wrong'}),null);
 assert.equal(storagePeerConfig('unknown',env),null);
});

test('the peer-B resolver accepts the legacy SAS URL only for beastcosmos',()=>{
 const warn=captureWarn();
 try{
  const left=storagePeerConfig('beastcosmos',{AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasAccountRoot});
  assert.equal(left.account,'beastcosmos');
  assert.equal(left.container,'beastbox');
  assert.equal(left.accountSas,true);
  assert.equal(left.peer,'beastcosmos');
  assert.equal(storagePeerConfig('beastcosmos',{AZURE_STORAGE_CONTAINER_SAS_URL:peerASasUrl}),null);
  assert.equal(storagePeerConfig('azurequantumb0ab',{AZUREQUANTUMB0AB_STORAGE_CONTAINER_SAS_URL:peerBSasUrl}),null);
 }finally{warn.restore();}
});

test('storageConfigs keeps the full peer picture for diagnostics',()=>{
 const warn=captureWarn();
 try{
  const list=storageConfigs({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas,AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl});
  assert.equal(list.length,3);
  assert.deepEqual(list.map(c=>c.account),['azurequantumb0ab','azurequantumb0ab','beastcosmos']);
 }finally{warn.restore();}
});

// Probe peer-mode tests: mocked fetch only, no real Azure calls.
const probeEnv=extra=>({
 BEASTBOX_BLOB_PROBE_APPROVAL:'YES_ISOLATED_CREATE_READ_DELETE',
 GITHUB_RUN_ID:'38123456789',GITHUB_RUN_ATTEMPT:'1',
 ...extra,
});
function blobService(){
 const blobs=new Map(),requests=[];
 return {blobs,requests,fetch:async(url,options)=>{
  const u=new URL(url);
  requests.push({url:u,...options});
  const name=decodeURIComponent(u.pathname.slice('/beastbox/'.length));
  const h=Object.fromEntries(Object.entries(options.headers).map(([k,v])=>[k.toLowerCase(),v]));
  if(options.method==='GET'){
   const item=blobs.get(name);
   return item?new Response(item.text,{status:200,headers:{etag:item.etag}}):new Response('',{status:404});
  }
  if(options.method==='PUT'){blobs.set(name,{text:options.body,etag:'"owned"'});return new Response('',{status:201,headers:{etag:'"owned"'}});}
  if(options.method==='DELETE'){
   const current=blobs.get(name);
   if(current?.etag!==h['if-match'])return new Response('<Code>ConditionNotMet</Code>',{status:412});
   blobs.delete(name);return new Response(null,{status:202});
  }
  throw Error('Unexpected storage operation');
 }};
}
async function withBlob(service,options){
 const previous=globalThis.fetch;globalThis.fetch=service.fetch;
 try{return await runBlobVerification(options);}finally{globalThis.fetch=previous;}
}

test('probe peer-A mode refuses a peer-B-only env with no network traffic',async()=>{
 assert.equal(typeof runBlobVerification,'function','isolated Blob verifier must exist');
 const storage=blobService();
 const warn=captureWarn();
 let receipt;
 try{receipt=await withBlob(storage,{env:probeEnv({BEASTBOX_BLOB_PROBE_PEER:'azurequantumb0ab',AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl})});}
 finally{warn.restore();}
 assert.equal(receipt.status,'BLOCKED');
 assert.equal(receipt.reason,'STORAGE_PIN_MISMATCH');
 assert.equal(receipt.peer,'azurequantumb0ab');
 assert.deepEqual(receipt.invalid_credentials,[]);
 assert.equal(storage.requests.length,0);
 assert.ok(!JSON.stringify(receipt).includes('private-test-signature'));
});

test('probe peer-A mode surfaces an invalid connection string loudly',async()=>{
 const storage=blobService();
 const warn=captureWarn();
 let receipt;
 try{receipt=await withBlob(storage,{env:probeEnv({BEASTBOX_BLOB_PROBE_PEER:'azurequantumb0ab',AZURE_STORAGE_CONNECTION_STRING:'not a connection string',AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl})});}
 finally{warn.restore();}
 assert.equal(receipt.status,'BLOCKED');
 assert.equal(receipt.reason,'STORAGE_PIN_MISMATCH');
 assert.equal(receipt.invalid_credentials.length,1);
 assert.equal(receipt.invalid_credentials[0].slot,'connectionString');
 assert.equal(receipt.invalid_credentials[0].errorCode,'CONNECTION_STRING_UNRECOGNIZED_SHAPE');
 assert.equal(storage.requests.length,0);
});

test('probe peer-B mode runs the lifecycle against beastcosmos only',async()=>{
 const storage=blobService();
 const receipt=await withBlob(storage,{env:probeEnv({BEASTBOX_BLOB_PROBE_PEER:'beastcosmos',AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasAccountRoot})});
 assert.equal(receipt.status,'PASSED');
 assert.equal(receipt.peer,'beastcosmos');
 assert.equal(receipt.readback.sha256_matches,true);
 assert.equal(receipt.cleanup.confirmed_absent,true);
 assert.equal(storage.blobs.size,0);
 assert.ok(storage.requests.length>0);
 assert.ok(storage.requests.every(r=>r.url.hostname==='beastcosmos.blob.core.windows.net'));
});
