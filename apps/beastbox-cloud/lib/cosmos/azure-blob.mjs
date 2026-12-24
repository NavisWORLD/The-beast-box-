/**
 * Minimal Azure Blob Storage client (REST, SharedKey or container SAS) for the
 * per-beast cosmos folders. Server/CI only: never import from client code.
 *
 * Configuration (env, never logged), in priority order:
 *   AZURE_STORAGE_ACCOUNT_NAME + AZURE_STORAGE_ACCOUNT_KEY
 *   AZURE_STORAGE_CONNECTION_STRING
 *   AZURE_STORAGE_ACCOUNT_NAME + AZURE_STORAGE_SAS_TOKEN
 *   AZURE_STORAGE_CONTAINER_SAS_URL
 *   AZURE_STORAGE_CONTAINER selects the container (default beastbox).
 *   AZURE_STORAGE_CONNECTION_STRING  "DefaultEndpointsProtocol=https;AccountName=..;AccountKey=..;EndpointSuffix=core.windows.net"
 *     or a SharedAccessSignature form:
 *   AZURE_STORAGE_CONNECTION_STRING  "DefaultEndpointsProtocol=https;AccountName=..;SharedAccessSignature=sv=..&sig=.."
 *     or
 *   AZURE_STORAGE_CONTAINER_SAS_URL  "https://<account>.blob.core.windows.net/<container>?sv=..&sig=.." (read/write/list/create)
 *   AZURE_STORAGE_CONTAINER          container name for the connection-string form (default "beastbox")
 *
 * Auth fallback (primary path only, see primaryStorageConfig): when a call
 * returns 401/403 for the selected credential, the next pinned credential
 * is tried once per level, in the same priority order. Non-auth failures
 * never trigger fallback. When every candidate fails auth, the last auth
 * error is thrown. A fallback never moves to a different account: the
 * primary path only tries candidates for azurequantumb0ab/beastbox.
 *
 * Peer architecture (2026-12-10): beastcosmos and azurequantumb0ab are
 * INDEPENDENT PRIMARY PEERS, and cosmosq95dn3zbxi is the secondary peer.
 * No credential from one peer may ever serve another peer's traffic.
 *   peer A azurequantumb0ab / beastbox: AZURE_STORAGE_* family, resolved
 *     by primaryStorageConfig; or the AZUREQUANTUMB0AB_STORAGE_* family,
 *     resolved by storagePeerConfig('azurequantumb0ab').
 *   peer B beastcosmos / beastbox: BEASTCOSMOS_STORAGE_* family, plus the
 *     legacy AZURE_STORAGE_CONTAINER_SAS_URL only when its hostname is
 *     exactly beastcosmos, resolved by storagePeerConfig('beastcosmos').
 *   peer C cosmosq95dn3zbxi / beastbox-eternity: COSMOSQ95DN3ZBXI_STORAGE_*
 *     family, resolved by storagePeerConfig('cosmosq95dn3zbxi').
 * The unpinned storageConfig() keeps legacy first-candidate behavior for
 * server runtime callers; CI callers must use a peer resolver instead.
 * Every candidate carries its credential slot (slot field, name only) so a
 * caller can restore a documented slot priority without seeing values.
 *
 * Invalid credentials: a present but invalid credential no longer stops
 * the walk. Lower valid credentials for the same peer are still tried, and
 * the invalid credential is recorded loudly (console.warn with slot, kind
 * and error code only, never any value) and attached to the resolved
 * config as invalidCredentials. When invalid credentials are present but
 * no valid candidate resolves for the peer, the resolver throws a named
 * error (error.code, e.g. CONNECTION_STRING_WRONG_SLOT_BARE_KEY) instead
 * of silently reporting "not configured".
 */
import {createHmac} from 'node:crypto';

const VERSION='2021-08-06';
const PRIMARY_ACCOUNT='azurequantumb0ab';
const PRIMARY_CONTAINER='beastbox';
const AUTH_STATUSES=new Set([401,403]);

// Which candidate authenticated last, per config object. Lets later calls in
// the same flow try the working credential first instead of replaying the
// failed one on every call. Keyed by the config object, so nothing about a
// credential is ever copied into a shared structure.
const preferredCandidate=new WeakMap();

const ACCOUNT_NAME_RE=/^[a-z0-9]{3,24}$/;
const BASE64_RE=/^[A-Za-z0-9+/]+={0,2}$/;
const CONTAINER_RE=/^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$/;
const AZURE_BLOB_HOST_RE=/^([a-z0-9]{3,24})\.(?:privatelink\.)?blob\.(?:core\.windows\.net|core\.usgovcloudapi\.net|core\.chinacloudapi\.cn|core\.cloudapi\.de)$/i;

function storageAccountFromHostname(hostname){
 return AZURE_BLOB_HOST_RE.exec(String(hostname).replace(/\.$/,''))?.[1].toLowerCase()??null;
}

function endpointMatchesAccount(url,account){
 return !url.port&&storageAccountFromHostname(url.hostname)===String(account).toLowerCase();
}

/**
 * Structural shape of a connection-string value. Returns ONLY booleans,
 * buckets, a kind label and an error code. Never any part of the value:
 * no substrings, no exact length, no error text that echoes the value.
 * Length bucket: <20, 20-99, 100-199, 200+. Semicolon bucket: 0, 1-2, 3+.
 */
export function classifyConnectionString(value){
 const raw=String(value||'');
 const trimmed=raw.trim();
 const semicolons=(raw.match(/;/g)||[]).length;
 const shape={
  lengthBucket:raw.length<20?'<20':raw.length<100?'20-99':raw.length<200?'100-199':'200+',
  startsWithDefaultEndpointsProtocol:trimmed.startsWith('DefaultEndpointsProtocol='),
  containsAccountName:trimmed.includes('AccountName='),
  containsAccountKey:trimmed.includes('AccountKey='),
  containsSharedAccessSignature:trimmed.includes('SharedAccessSignature='),
  containsSig:trimmed.includes('sig='),
  startsWithHttps:trimmed.startsWith('https://'),
  startsWithJson:trimmed.startsWith('{'),
  containsWhitespaceOrNewline:/\s/.test(raw),
  base64AlphabetOnly:trimmed.length>0&&BASE64_RE.test(trimmed),
  semicolonCountBucket:semicolons===0?'0':semicolons<=2?'1-2':'3+',
 };
 let kind;let errorCode;
 if(!trimmed){kind='empty';errorCode='CONNECTION_STRING_EMPTY';}
 else{
  const parsed=parseConnectionString(raw);
  if(parsed.ok){kind=parsed.kind==='sas'?'shared-access-signature-connection-string':'connection-string';errorCode=null;}
  else if(shape.startsWithHttps){kind='sas-url';errorCode='CONNECTION_STRING_WRONG_SLOT_SAS_URL';}
  else if(shape.startsWithJson){kind='json';errorCode='CONNECTION_STRING_WRONG_SLOT_JSON';}
  else if(shape.base64AlphabetOnly&&Buffer.from(trimmed,'base64').length>=32){kind='bare-base64-key';errorCode='CONNECTION_STRING_WRONG_SLOT_BARE_KEY';}
  else if(shape.containsSig&&!shape.containsAccountName&&!shape.containsAccountKey){kind='sas-token';errorCode='CONNECTION_STRING_WRONG_SLOT_SAS_TOKEN';}
  else{kind='connection-string-invalid';errorCode=parsed.errorCode;}
 }
 return {...shape,kind,errorCode};
}

// Parse a storage connection string without ever echoing the value.
// Accepts AccountKey form and SharedAccessSignature form (with or without
// an AccountKey alongside it). Returns {ok:true,kind,account,key?,sas?,
// containerUrl} or {ok:false,errorCode}.
function parseConnectionString(value){
 const raw=String(value||'').trim();
 const kv=Object.fromEntries(raw.split(';').filter(Boolean).map(p=>{const i=p.indexOf('=');return [p.slice(0,i).trim(),p.slice(i+1).trim()];}));
 if(!kv.AccountName){
  return {ok:false,errorCode:(kv.AccountKey||kv.SharedAccessSignature)?'CONNECTION_STRING_MISSING_ACCOUNT_NAME':'CONNECTION_STRING_UNRECOGNIZED_SHAPE'};
 }
 if(!ACCOUNT_NAME_RE.test(kv.AccountName))return {ok:false,errorCode:'CONNECTION_STRING_INVALID_ACCOUNT_NAME'};
 if(!kv.AccountKey&&!kv.SharedAccessSignature)return {ok:false,errorCode:'CONNECTION_STRING_MISSING_ACCOUNT_KEY'};
 const endpoint=(kv.BlobEndpoint||(String(kv.DefaultEndpointsProtocol||'https')+'://'+kv.AccountName+'.blob.'+(kv.EndpointSuffix||'core.windows.net'))).replace(/\/$/,'');
 let parsed;try{parsed=new URL(endpoint);}catch{return {ok:false,errorCode:'CONNECTION_STRING_INVALID_ENDPOINT'};}
 if(parsed.protocol!=='https:'||parsed.search||parsed.hash||parsed.username||parsed.password)return {ok:false,errorCode:'CONNECTION_STRING_INVALID_ENDPOINT'};
 if(!endpointMatchesAccount(parsed,kv.AccountName))return {ok:false,errorCode:'STORAGE_ENDPOINT_ACCOUNT_MISMATCH'};
 if(kv.AccountKey){
  if(!BASE64_RE.test(kv.AccountKey)||Buffer.from(kv.AccountKey,'base64').length<32)return {ok:false,errorCode:'CONNECTION_STRING_INVALID_ACCOUNT_KEY'};
  const out={ok:true,kind:'key',account:kv.AccountName,key:kv.AccountKey,containerUrl:parsed.origin};
  if(kv.SharedAccessSignature)out.sas=String(kv.SharedAccessSignature).replace(/^\?/,'');
  return out;
 }
 return {ok:true,kind:'sas',account:kv.AccountName,sas:String(kv.SharedAccessSignature).replace(/^\?/,''),containerUrl:parsed.origin};
}

function invalidRecord(slot,kind,errorCode,shape){
 const record={slot,kind,errorCode};
 if(shape)record.shape=shape;
 // Loud and credential-free: slot, kind and error code only, never a value.
 console.warn(`AZURE_STORAGE_INVALID_CREDENTIAL slot=${slot} kind=${kind} error=${errorCode}`);
 return record;
}

/**
 * All valid-shaped configs in priority order, plus every present-but-invalid
 * credential recorded loudly. A present but invalid credential no longer
 * stops the walk: lower valid credentials for the same peer are still
 * tried, and the invalid one is reported in `invalid` instead of silently
 * skipping everything below it. Returns {candidates, invalid}.
 */
export function resolveStorage(env=process.env){
 const container=String(env.AZURE_STORAGE_CONTAINER||'beastbox').trim();
 const candidates=[];
 const invalid=[];
 if(!CONTAINER_RE.test(container)){
  invalid.push(invalidRecord('container','invalid-container','CONTAINER_NAME_INVALID'));
  return {candidates,invalid};
 }
 const explicitAccount=String(env.AZURE_STORAGE_ACCOUNT_NAME||'azurequantumb0ab').trim();
 const explicitKey=String(env.AZURE_STORAGE_ACCOUNT_KEY||'').trim();
 const endpointOverride=String(env.AZURE_STORAGE_BLOB_ENDPOINT||'').trim().replace(/\/$/,'');
 if(explicitKey){
  if(!ACCOUNT_NAME_RE.test(explicitAccount)||!BASE64_RE.test(explicitKey)||Buffer.from(explicitKey,'base64').length<32){
   invalid.push(invalidRecord('accountKey','invalid-account-key','ACCOUNT_KEY_INVALID_SHAPE'));
  }else{
   const endpoint=endpointOverride||`https://${explicitAccount}.blob.core.windows.net`;
   let parsed;try{parsed=new URL(endpoint);}catch{parsed=null;}
   if(!parsed||parsed.protocol!=='https:'||parsed.search||parsed.hash||parsed.username||parsed.password){
    invalid.push(invalidRecord('accountKey','invalid-account-key','ACCOUNT_KEY_INVALID_SHAPE'));
   }else if(!endpointMatchesAccount(parsed,explicitAccount)){
    invalid.push(invalidRecord('accountKey','invalid-endpoint','STORAGE_ENDPOINT_ACCOUNT_MISMATCH'));
   }else{
    candidates.push({mode:'key',slot:'accountKey',account:explicitAccount,key:explicitKey,containerUrl:parsed.origin+'/'+container,container});
   }
  }
 }
 const cs=String(env.AZURE_STORAGE_CONNECTION_STRING||'').trim();
 if(cs){
  const parsed=parseConnectionString(cs);
  if(!parsed.ok){
   const classification=classifyConnectionString(cs);
   if(classification.kind==='sas-token'){
    // Backward compatibility: some deployments store a raw SAS token in
    // the historical CONNECTION_STRING secret slot. Interpret its scope,
    // but still pin it to the configured account and container.
    const sas=cs.replace(/^\?/,'');
    const scope=new URLSearchParams(sas);
    if(!scope.has('sig')){
     invalid.push(invalidRecord('connectionString','sas-token','CONNECTION_STRING_SAS_SIGNATURE_MISSING'));
    }else if(!ACCOUNT_NAME_RE.test(explicitAccount)){
     invalid.push(invalidRecord('connectionString','sas-token','CONNECTION_STRING_SAS_ACCOUNT_INVALID'));
    }else{
     const endpoint=endpointOverride||`https://${explicitAccount}.blob.core.windows.net`;
     let endpointUrl;try{endpointUrl=new URL(endpoint);}catch{endpointUrl=null;}
     if(!endpointUrl||endpointUrl.protocol!=='https:'||endpointUrl.search||endpointUrl.hash||endpointUrl.username||endpointUrl.password){
      invalid.push(invalidRecord('connectionString','sas-token','CONNECTION_STRING_SAS_ENDPOINT_INVALID'));
     }else if(!endpointMatchesAccount(endpointUrl,explicitAccount)){
      invalid.push(invalidRecord('connectionString','sas-token','STORAGE_ENDPOINT_ACCOUNT_MISMATCH'));
     }else{
      const accountSas=scope.has('ss')||scope.has('srt');
      candidates.push({mode:'sas',slot:'connectionString',account:explicitAccount,containerUrl:endpointUrl.origin+'/'+container,sas,container,accountSas});
     }
    }
   }else{
    const {kind,errorCode,...shape}=classification;
    invalid.push(invalidRecord('connectionString',kind,errorCode,shape));
   }
  }else if(parsed.kind==='key'){
   candidates.push({mode:'key',slot:'connectionString',account:parsed.account,key:parsed.key,containerUrl:parsed.containerUrl+'/'+container,container});
   if(parsed.sas)candidates.push({mode:'sas',slot:'connectionStringSas',account:parsed.account,containerUrl:parsed.containerUrl+'/'+container,sas:parsed.sas,container,accountSas:true});
  }else{
   candidates.push({mode:'sas',slot:'connectionString',account:parsed.account,containerUrl:parsed.containerUrl+'/'+container,sas:parsed.sas,container,accountSas:true});
  }
 }
 const containerSas=String(env.AZURE_STORAGE_CONTAINER_SAS_TOKEN||'').trim().replace(/^\?/,'');
 if(containerSas){
  if(!ACCOUNT_NAME_RE.test(explicitAccount))invalid.push(invalidRecord('containerSasToken','invalid-container-sas','CONTAINER_SAS_TOKEN_INVALID_SHAPE'));
  else{
   const endpoint=endpointOverride||`https://${explicitAccount}.blob.core.windows.net`;
   let parsed;try{parsed=new URL(endpoint);}catch{parsed=null;}
   if(!parsed||parsed.protocol!=='https:'||parsed.search||parsed.hash||parsed.username||parsed.password)invalid.push(invalidRecord('containerSasToken','invalid-container-sas','CONTAINER_SAS_TOKEN_INVALID_SHAPE'));
   else if(!endpointMatchesAccount(parsed,explicitAccount))invalid.push(invalidRecord('containerSasToken','invalid-endpoint','STORAGE_ENDPOINT_ACCOUNT_MISMATCH'));
   else {
    // This dedicated peer slot may hold either a container SAS (sr=c) or an
    // account SAS (ss/srt). Preserve the actual scope so the probe can apply
    // the matching safety checks instead of misclassifying account SAS as a
    // malformed container token. The peer and container remain hard-pinned.
    const scope=new URLSearchParams(containerSas);
    const isAccountSas=scope.has('ss')||scope.has('srt');
    candidates.push({mode:'sas',slot:'containerSasToken',account:explicitAccount,containerUrl:parsed.origin+'/'+container,sas:containerSas,container,accountSas:isAccountSas});
   }
  }
 }
 const accountSas=String(env.AZURE_STORAGE_SAS_TOKEN||'').trim().replace(/^\?/,'');
 if(accountSas){
  if(!ACCOUNT_NAME_RE.test(explicitAccount)){
   invalid.push(invalidRecord('accountSas','invalid-account-sas','ACCOUNT_SAS_INVALID_SHAPE'));
  }else{
   const endpoint=endpointOverride||`https://${explicitAccount}.blob.core.windows.net`;
   let parsed;try{parsed=new URL(endpoint);}catch{parsed=null;}
   if(!parsed||parsed.protocol!=='https:'||parsed.search||parsed.hash||parsed.username||parsed.password){
    invalid.push(invalidRecord('accountSas','invalid-account-sas','ACCOUNT_SAS_INVALID_SHAPE'));
   }else if(!endpointMatchesAccount(parsed,explicitAccount)){
    invalid.push(invalidRecord('accountSas','invalid-endpoint','STORAGE_ENDPOINT_ACCOUNT_MISMATCH'));
   }else{
    candidates.push({mode:'sas',slot:'accountSas',account:explicitAccount,containerUrl:parsed.origin+'/'+container,sas:accountSas,container,accountSas:true});
   }
  }
 }
 const sasUrl=String(env.AZURE_STORAGE_CONTAINER_SAS_URL||'').trim();
 if(sasUrl){
  try{
   const u=new URL(sasUrl);
   if(u.protocol!=='https:'||!u.search||u.username||u.password||u.hash){
    invalid.push(invalidRecord('containerSasUrl','invalid-sas-url','CONTAINER_SAS_URL_INVALID_SHAPE'));
   }else{
    const sasAccount=storageAccountFromHostname(u.hostname);
    if(!sasAccount||u.port){
     invalid.push(invalidRecord('containerSasUrl','invalid-sas-url','CONTAINER_SAS_URL_INVALID_SHAPE'));
    }else{
     const segments=u.pathname.split('/').filter(Boolean);
     const sasParams=new URLSearchParams(u.search.slice(1));
     const accountSas=sasParams.has('ss')||sasParams.has('srt');
     if(segments.length===0&&!accountSas){
      // A root URL is valid only for an account SAS, whose scope is explicit
      // in ss/srt. A container SAS at the account root has no signed target.
      invalid.push(invalidRecord('containerSasUrl','missing-container-path','AZURE_CONTAINER_PATH_MISSING'));
     }else if(segments.length>1){
      invalid.push(invalidRecord('containerSasUrl','invalid-sas-url','CONTAINER_SAS_URL_INVALID_SHAPE'));
     }else{
      const sasContainer=segments[0]||container;
      if(!CONTAINER_RE.test(sasContainer)){
       invalid.push(invalidRecord('containerSasUrl','invalid-sas-url','CONTAINER_SAS_URL_INVALID_SHAPE'));
      }else if(segments.length===1&&sasContainer!==container){
       // A container SAS is signed for the container in its URL. Never
       // silently route it to the configured container or let it write to a
       // stale container.
       invalid.push(invalidRecord('containerSasUrl','container-target-mismatch','CONTAINER_SAS_TARGET_MISMATCH'));
      }else{
       candidates.push({mode:'sas',slot:'containerSasUrl',account:sasAccount,containerUrl:u.origin+'/'+sasContainer,sas:u.search.slice(1),container:sasContainer,accountSas});
      }
     }
    }
   }
  }catch{
   invalid.push(invalidRecord('containerSasUrl','invalid-sas-url','CONTAINER_SAS_URL_INVALID_SHAPE'));
  }
 }
 return {candidates,invalid};
}

export function storageConfigs(env=process.env){
 return resolveStorage(env).candidates;
}

export function storageConfigDiagnostics(env=process.env){
 return resolveStorage(env);
}

export function storageConfig(env=process.env){
 return resolveStorage(env).candidates[0]??null;
}

function invalidCredentialError(invalid){
 const first=invalid[0];
 const error=new Error(`Storage credential present but invalid: slot=${first.slot} kind=${first.kind} error=${first.errorCode}.`);
 error.code=first.errorCode;
 return error;
}

/**
 * Primary-path resolver (peer A, AZURE_STORAGE_* family). Returns null when
 * no credential is configured. Throws when credentials exist but none
 * resolves to the pinned azurequantumb0ab/beastbox peer, and throws a named
 * error when invalid credentials are present but nothing valid resolves,
 * so the primary path can never silently switch accounts or silently skip
 * a configured credential. The returned config carries the remaining pinned
 * candidates as fallbacks for per-call auth retry (see call) and any
 * invalid credentials as invalidCredentials.
 */
export function primaryStorageConfig(env=process.env){
 const {candidates,invalid}=resolveStorage(env);
 if(!candidates.length){
  if(invalid.length)throw invalidCredentialError(invalid);
  return null;
 }
 const pinned=candidates.filter(cfg=>cfg.account===PRIMARY_ACCOUNT&&cfg.container===PRIMARY_CONTAINER);
 if(!pinned.length){
  const error=new Error('Storage target is not the pinned azurequantumb0ab/beastbox peer.');
  error.code='STORAGE_PIN_MISMATCH';
  throw error;
 }
 const [first,...rest]=pinned;
 return {...first,fallbacks:rest,invalidCredentials:invalid};
}


/**
 * Resolve one explicitly named peer without borrowing credentials from the other.
 * The peer configs are independent. A missing or mismatched credential fails closed.
 * beastcosmos may use the existing AZURE_STORAGE_CONTAINER_SAS_URL only when its
 * hostname explicitly identifies beastcosmos. azurequantumb0ab uses only its
 * dedicated AZUREQUANTUMB0AB_STORAGE_* variables. cosmosq95dn3zbxi uses only
 * its dedicated COSMOSQ95DN3ZBXI_STORAGE_* variables. An invalid credential
 * for the peer throws a named error when nothing valid resolves for it.
 */
export function storagePeerConfig(peer,env=process.env){
 const specs={
  beastcosmos:{
   account:'beastcosmos',
   prefix:'BEASTCOSMOS_STORAGE_',
   container:'beastbox',
   legacyUrl:'AZURE_STORAGE_CONTAINER_SAS_URL'
  },
  azurequantumb0ab:{
   account:'azurequantumb0ab',
   prefix:'AZUREQUANTUMB0AB_STORAGE_',
   container:'beastbox'
  },
  cosmosq95dn3zbxi:{
   account:'cosmosq95dn3zbxi',
   prefix:'COSMOSQ95DN3ZBXI_STORAGE_',
   container:'beastbox-eternity'
  }
 };
 const spec=specs[String(peer||'').trim()];
 if(!spec)return null;
 const p=spec.prefix;
 const isolated={
  AZURE_STORAGE_ACCOUNT_NAME:spec.account,
  AZURE_STORAGE_ACCOUNT_KEY:env[p+'ACCOUNT_KEY'],
  AZURE_STORAGE_CONNECTION_STRING:env[p+'CONNECTION_STRING'],
  AZURE_STORAGE_SAS_TOKEN:env[p+'SAS_TOKEN'],
  AZURE_STORAGE_CONTAINER_SAS_TOKEN:env[p+'CONTAINER_SAS_TOKEN'],
  AZURE_STORAGE_CONTAINER_SAS_URL:env[p+'CONTAINER_SAS_URL'],
  AZURE_STORAGE_BLOB_ENDPOINT:env[p+'BLOB_ENDPOINT'],
  AZURE_STORAGE_CONTAINER:env[p+'CONTAINER']||spec.container
 };
 if(spec.legacyUrl&&!isolated.AZURE_STORAGE_CONTAINER_SAS_URL){
  const legacy=String(env[spec.legacyUrl]||'').trim();
  try{
   const u=new URL(legacy);
   if(u.hostname==='beastcosmos.blob.core.windows.net')isolated.AZURE_STORAGE_CONTAINER_SAS_URL=legacy;
  }catch{}
 }
 const {candidates,invalid}=resolveStorage(isolated);
 if(!candidates.length){
  if(invalid.length)throw invalidCredentialError(invalid);
  return null;
 }
 const [first,...rest]=candidates;
 if(!first||first.account!==spec.account||first.container!==spec.container)return null;
 const fallbacks=rest.filter(cfg=>cfg.account===spec.account&&cfg.container===spec.container);
 return {...first,peer,fallbacks,invalidCredentials:invalid};
}

function sign(cfg,method,url,headers){
 const u=new URL(url);
 const h=Object.fromEntries(Object.entries(headers).map(([k,v])=>[k.toLowerCase(),String(v)]));
 const canonHeaders=Object.keys(h).filter(k=>k.startsWith('x-ms-')).sort().map(k=>`${k}:${h[k].trim()}\n`).join('');
 // CanonicalizedResource = /<account><encoded URI path> (path-style emulator URLs keep their account segment).
 const canonResource=`/${cfg.account}${u.pathname}`+
  [...u.searchParams.keys()].map(k=>k.toLowerCase()).sort().filter((k,i,a)=>a.indexOf(k)===i)
   .map(k=>`\n${k}:${u.searchParams.getAll(k).sort().join(',')}`).join('');
 const len=h['content-length']&&h['content-length']!=='0'?h['content-length']:'';
 const sts=[method,h['content-encoding']||'',h['content-language']||'',len,h['content-md5']||'',h['content-type']||'','',
  h['if-modified-since']||'',h['if-match']||'',h['if-none-match']||'',h['if-unmodified-since']||'',h['range']||'',canonHeaders+canonResource].join('\n');
 return `SharedKey ${cfg.account}:${createHmac('sha256',Buffer.from(cfg.key,'base64')).update(sts,'utf8').digest('base64')}`;
}

/** Blob names are fixed to beasts/<id>/... and cosmos/... by callers; still encode each segment. */
function blobUrl(cfg,name,query=''){
 const path=name.split('/').map(encodeURIComponent).join('/');
 const q=[query,cfg.mode==='sas'?cfg.sas:''].filter(Boolean).join('&');
 return `${cfg.containerUrl}${path?'/'+path:''}${q?'?'+q:''}`;
}

// Candidates for one request, in precedence order, with the last working
// candidate first when one is known. A config without fallbacks tries once.
function requestCandidates(cfg){
 const all=[cfg,...(cfg.fallbacks||[])];
 const preferred=preferredCandidate.get(cfg);
 if(preferred==null||preferred===0||preferred>=all.length)return all;
 return [all[preferred],...all.filter((_,i)=>i!==preferred)];
}

// One fallback transition, logged with mode/account/container only.
// Never a URL, path, or credential value.
function logAuthFallback(from,to,status){
 console.warn(`AZURE_STORAGE_AUTH_FALLBACK from mode=${from.mode} account=${from.account} container=${from.container} status=${status} to mode=${to.mode} account=${to.account} container=${to.container}`);
}

async function call(cfg,method,name,{query='',body=null,headers={},timeoutMs=15000}={}){
 const tries=requestCandidates(cfg);
 const all=[cfg,...(cfg.fallbacks||[])];
 for(let i=0;i<tries.length;i++){
  const candidate=tries[i];
  const url=blobUrl(candidate,name,query);
  const h={'x-ms-version':VERSION,'x-ms-date':new Date().toUTCString(),...headers};
  if(body!=null)h['Content-Length']=String(Buffer.byteLength(body));
  else if(method==='PUT')h['Content-Length']='0';
  if(candidate.mode==='key')h.Authorization=sign(candidate,method,url,h);
  const res=await fetch(url,{method,headers:h,body:body??undefined,signal:AbortSignal.timeout(timeoutMs),cache:'no-store',redirect:'error'});
  // Auth failure only: Azure rejects unauthenticated requests before any
  // mutation, so retrying the same request with the next credential cannot
  // double-apply. Any other status returns at once, no fallback.
  if(AUTH_STATUSES.has(res.status)&&i<tries.length-1){
   logAuthFallback(candidate,tries[i+1],res.status);
   continue;
  }
  if(!AUTH_STATUSES.has(res.status))preferredCandidate.set(cfg,all.indexOf(candidate));
  return res;
 }
 // Unreachable: tries always holds at least cfg, and the loop returns.
 throw new Error('storage call failed: no candidate attempted');
}

/** Sanitised error text: status + Azure error code only (no URLs, no SAS). */
async function fail(res,what){
 const text=await res.text().catch(()=>'');
 const code=/<Code>([^<]{1,80})<\/Code>/.exec(text)?.[1]||res.headers.get('x-ms-error-code')||'';
 const e=new Error(`storage ${what} failed: HTTP ${res.status}${code?' '+code:''}`);e.status=res.status;e.code=code;return e;
}

export async function ensureContainer(cfg){
 const candidates=[cfg,...(cfg.fallbacks||[])];
 // Container-scoped SAS cannot create a container. When an account-level
 // credential exists for this same pinned peer, use it for idempotent create.
 const creator=candidates.find(candidate=>candidate.mode==='key'||(candidate.mode==='sas'&&candidate.accountSas));
 if(creator){
  const createCfg={...creator,fallbacks:candidates.filter(candidate=>candidate!==creator)};
  const res=await call(createCfg,'PUT','',{query:'restype=container'});
  if(res.ok)return true;
  if(res.status===409){
   const error=await fail(res,'create container');
   // Azure returns 409 for several conflict conditions. Only the explicit
   // ContainerAlreadyExists race proves the requested container is present.
   if(error.code==='ContainerAlreadyExists')return true;
   throw error;
  }
  throw await fail(res,'create container');
 }
 // Do not treat a container SAS as proof that its target exists. Verify the
 // exact configured container before any blob operation, so ContainerNotFound
 // is caught here rather than surfacing later as an opaque diary write failure.
 const res=await call(cfg,'HEAD','',{query:'restype=container'});
 if(res.ok)return true;
 if(res.status===404){
  const code=res.headers.get('x-ms-error-code')||'ContainerNotFound';
  const error=new Error('storage container preflight failed: HTTP 404 '+code+'; no same-peer account-level create credential is configured');
  error.status=404;
  error.code='CONTAINER_NOT_FOUND_NO_CREATE_CREDENTIAL';
  throw error;
 }
 throw await fail(res,'container preflight');
}

/** -> {text,etag} | null when missing. */
export async function getBlob(cfg,name){
 const res=await call(cfg,'GET',name);
 if(res.status===404)return null;
 if(!res.ok)throw await fail(res,'read');
 return {text:await res.text(),etag:res.headers.get('etag')};
}

/** Write a block blob. ifNoneMatch:'*' = create only; ifMatch:etag = optimistic update. Returns etag; throws on conflict (status 409/412). */
export async function putBlob(cfg,name,text,{contentType='application/json; charset=utf-8',ifNoneMatch,ifMatch}={}){
 const headers={'x-ms-blob-type':'BlockBlob','Content-Type':contentType};
 if(ifNoneMatch)headers['If-None-Match']=ifNoneMatch;
 if(ifMatch)headers['If-Match']=ifMatch;
 const res=await call(cfg,'PUT',name,{body:text,headers});
 if(!res.ok)throw await fail(res,'write');
 return res.headers.get('etag');
}

/** Conditional cleanup only. An etag is required so a changed object is never deleted. */
export async function deleteBlob(cfg,name,{ifMatch}={}){
 if(typeof ifMatch!=='string'||!ifMatch)throw Error('Storage delete requires an etag.');
 const res=await call(cfg,'DELETE',name,{headers:{'If-Match':ifMatch}});
 if(res.status===404)return false;
 if(!res.ok)throw await fail(res,'delete');
 return true;
}

/** All blob names under a prefix (follows continuation markers, bounded). */
export async function listBlobs(cfg,prefix,{max=5000}={}){
 const names=[];let marker='';
 for(let page=0;page<20&&names.length<max;page++){
  const q=`restype=container&comp=list&prefix=${encodeURIComponent(prefix)}&maxresults=1000${marker?'&marker='+encodeURIComponent(marker):''}`;
  const res=await call(cfg,'GET','',{query:q});
  if(!res.ok)throw await fail(res,'list');
  const xml=await res.text();
  for(const m of xml.matchAll(/<Name>([^<]+)<\/Name>/g))names.push(m[1].replace(/&amp;/g,'&'));
  marker=/<NextMarker>([^<]*)<\/NextMarker>/.exec(xml)?.[1]||'';
  if(!marker)break;
 }
 return names.slice(0,max);
}
