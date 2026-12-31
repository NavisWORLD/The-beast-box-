// Private Pages continuation bridge. Server only; exact local ledger v1, no training or inference.
import {createHash,createHmac,randomBytes} from 'node:crypto';
import {validSubject} from '../../apps/beastbox-cloud/lib/cosmos/private-owner.mjs';
export const ORIGIN='https://navisworld.github.io';
export const LIMIT=262144, MAX_EVENTS=1024, MAX_OWNERS=100;
const ZERO='0'.repeat(64), ID='bb-deada969';
const HEX=/^[0-9a-f]{64}$/;
const err=(code,status=400)=>Object.assign(Error(code),{code,status});
const own=(x,k)=>Object.hasOwn(x,k);
const stable=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(stable).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}';
const hash=x=>createHash('sha256').update(stable(x)).digest('hex');
const bytes=x=>Buffer.byteLength(x,'utf8');
const json=x=>stable(x)+'\n';
const keys=(x,ks)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===ks.length&&ks.every(k=>own(x,k));
const empty=()=>({schema:'zeref-git-memory-bundle-v1',identity:ID,eventCount:0,head:ZERO,exportedAt:new Date().toISOString()});
function validDate(s){return typeof s==='string'&&s.length<=32&&Number.isFinite(Date.parse(s));}
export function verifyBundle(bundle){
 if(typeof bundle!=='string'||bytes(bundle)>LIMIT)throw err('LEDGER_CAP',413);
 let header,rows;try{const lines=bundle.trim().split(/\r?\n/);if(lines.length>MAX_EVENTS+1)throw err('LEDGER_CAP',413);header=JSON.parse(lines.shift());rows=lines.map(x=>JSON.parse(x));}catch(e){if(e.code)throw e;throw err('INVALID_LEDGER');}
 if(!keys(header,['schema','identity','eventCount','head','exportedAt'])||header.schema!=='zeref-git-memory-bundle-v1'||header.identity!==ID||header.eventCount!==rows.length||!HEX.test(header.head)||!validDate(header.exportedAt))throw err('INVALID_LEDGER');
 let prev=ZERO;
 for(let i=0;i<rows.length;i++){
  const row=rows[i];
  if(!keys(row,['schema','identity','sequence','previousHash','timestamp','type','content','metadata','hash'])||row.schema!=='zeref-memory-event-v1'||row.identity!==ID||row.sequence!==i+1||row.previousHash!==prev||!HEX.test(row.hash)||!validDate(row.timestamp)||typeof row.type!=='string'||!/^[a-z][a-z0-9_]{1,47}$/.test(row.type)||typeof row.content!=='string'||!row.content||bytes(row.content)>65536||!row.metadata||Array.isArray(row.metadata)||typeof row.metadata!=='object'||!Object.values(row.metadata).every(v=>v===null||['string','boolean'].includes(typeof v)||typeof v==='number'&&Number.isFinite(v)))throw err('INVALID_LEDGER');
  // Existing ledger stores text and small receipts, never accept inline media.
  if(/data:(?:image|audio|video)\//i.test(row.content)||Object.values(row.metadata).some(v=>typeof v==='string'&&/data:(?:image|audio|video)\//i.test(v)))throw err('MEDIA_NOT_ACCEPTED');
  const {hash:h,...unsigned}=row;if(hash(unsigned)!==h)throw err('LEDGER_HASH_MISMATCH',422);prev=h;
 }
 if(prev!==header.head)throw err('LEDGER_HASH_MISMATCH',422);
 return {header,rows,bundle:[stable(header),...rows.map(stable)].join('\n')+'\n'};
}
const tokenRE=/^zpb1\.[0-9a-f]{64}$/;
function subject(secret,token){
 if(typeof secret!=='string'||secret.length<32)throw err('UNCONFIGURED',503);
 if(!tokenRE.test(token||''))throw err('PRIVATE_SESSION_REQUIRED',401);
 const id='u_'+createHmac('sha256',secret).update('zeref-pages-private/v1\0'+token).digest('hex').slice(0,32);
 if(!validSubject(id))throw err('PRIVATE_SESSION_REQUIRED',401);
 return id;
}
const permitted=(scope)=>/^private-pages-bridge\/(?:v1|proof-[0-9a-z-]{1,64})$/.test(scope);
function path(scope,id){if(!permitted(scope)||!validSubject(id))throw err('INVALID_NAMESPACE',403);return scope+'/users/'+id+'/ledger.json';}
function parse(blob,id){let row;try{if(!blob||!blob.etag||bytes(blob.text)>LIMIT+16384)throw Error();row=JSON.parse(blob.text);}catch{throw err('CORRUPT_PRIVATE_RECORD',422);}
 if(!keys(row,['schema','owner','active','revision','bundle'])||row.schema!=='zeref-pages-private/v1'||row.owner!==id||typeof row.active!=='boolean'||!Number.isSafeInteger(row.revision)||row.revision<1)throw err('CORRUPT_PRIVATE_RECORD',422);
 if(row.active)verifyBundle(row.bundle); else if(row.bundle!==null)throw err('CORRUPT_PRIVATE_RECORD',422);
 return row;}
async function body(req){
 if(req.headers.get('content-type')!=='application/json')throw err('CONTENT_TYPE_REQUIRED',415);
 if(Number(req.headers.get('content-length')||0)>LIMIT*2)throw err('REQUEST_CAP',413);
 if(!req.body)throw err('INVALID_JSON');
 const reader=req.body.getReader(),dec=new TextDecoder('utf-8',{fatal:true});let raw='',len=0;
 try{while(true){let {value,done}=await reader.read();if(done)break;len+=value.byteLength;if(len>LIMIT*2){await reader.cancel();throw err('REQUEST_CAP',413);}raw+=dec.decode(value,{stream:true});}raw+=dec.decode();return JSON.parse(raw);}catch(e){if(e.code)throw e;throw err('INVALID_JSON');}finally{reader.releaseLock();}
}
const cors={'Access-Control-Allow-Origin':ORIGIN,'Access-Control-Allow-Headers':'authorization, content-type','Access-Control-Allow-Methods':'GET, POST, PUT, DELETE, OPTIONS','Cache-Control':'private, no-store','Vary':'Origin','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'};
const respond=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{...cors,'Content-Type':'application/json'}});
function requireActive(blob,id){if(!blob)throw err('PRIVATE_SESSION_REQUIRED',401);const row=parse(blob,id);if(!row.active)throw err('PRIVATE_OWNER_REVOKED',410);return row;}
// Bounded issuance CAS. No public endpoint is deployed by this module.
async function reserve(io,scope){
 const name=scope+'/admission.json';
 for(let n=0;n<4;n++){
  const b=await io.get(name);let count=0;
  if(b){try{const j=JSON.parse(b.text);if(!keys(j,['count'])||!Number.isSafeInteger(j.count)||j.count<0)throw Error();count=j.count;}catch{throw err('CORRUPT_ADMISSION',422);}}
  if(count>=MAX_OWNERS)throw err('PRIVATE_OWNER_CAP',429);
  try{await io.put(name,json({count:count+1}),b?{ifMatch:b.etag}:{ifNoneMatch:'*'});return;}catch(e){if(e.status!==412&&e.status!==409)throw e;}
 }
 throw err('ADMISSION_BUSY',409);
}
export async function handlePrivateBrain(req,{io,secret,scope,allowIssue}){
 if(req.headers.get('origin')!==ORIGIN)return new Response(null,{status:403,headers:{'Cache-Control':'no-store'}});
 const url=new URL(req.url);
 if(url.search||!['/v1/session','/v1/ledger'].includes(url.pathname))return respond({ok:false,status:'NOT_FOUND'},404);
 if(req.method==='OPTIONS')return new Response(null,{status:204,headers:cors});
 try{
  if(!permitted(scope)||!io?.get||!io?.put||!io?.delete||typeof secret!=='string'||secret.length<32)throw err('UNCONFIGURED',503);
  const auth=req.headers.get('authorization');
  if(req.method==='POST'&&url.pathname==='/v1/session'){
   if(auth)throw err('ALREADY_CONFIGURED',409);
   const b=await body(req);
   if(!keys(b,['consent','schema'])||b.consent!==true||b.schema!=='zeref-pages-private-consent/v1')throw err('EXPLICIT_CLOUD_CONSENT_REQUIRED',403);
   if(typeof allowIssue!=='function'||await allowIssue(req)!==true)throw err('ADMISSION_RATE_LIMITED',429);
   await reserve(io,scope);
   const token='zpb1.'+randomBytes(32).toString('hex'),id=subject(secret,token),name=path(scope,id);
   await io.put(name,json({schema:'zeref-pages-private/v1',owner:id,active:true,revision:1,bundle:json(empty())}),{ifNoneMatch:'*'});
   return respond({ok:true,token,active:true,revision:1,head:ZERO,eventCount:0},201);
  }
  const match=/^Bearer (zpb1\.[0-9a-f]{64})$/.exec(auth||'');
  const id=subject(secret,match?.[1]),name=path(scope,id),blob=await io.get(name);
  if(req.method==='DELETE'&&url.pathname==='/v1/session'){
   const b=await body(req);if(!keys(b,['confirm'])||b.confirm!==true)throw err('EXPLICIT_ERASURE_REQUIRED',403);
   if(!blob)return respond({ok:true,revoked:true,activeRecordAbsent:true});
   const row=parse(blob,id);
   let fence=blob.etag;
   if(row.active)fence=await io.put(name,json({...row,active:false,revision:row.revision+1,bundle:null}),{ifMatch:blob.etag});
   if(!fence)throw err('ERASURE_PENDING',502);
   await io.delete(name,{ifMatch:fence});
   if(await io.get(name))throw err('ERASURE_PENDING',502);
   return respond({ok:true,revoked:true,activeRecordAbsent:true});
  }
  const row=requireActive(blob,id),old=verifyBundle(row.bundle);
  if(req.method==='GET'){
   const status={ok:true,active:true,revision:row.revision,head:old.header.head,eventCount:old.rows.length};
   return respond(url.pathname==='/v1/ledger'?{...status,bundle:old.bundle}:status);
  }
  if(req.method==='PUT'&&url.pathname==='/v1/ledger'){
   const b=await body(req);
   if(!keys(b,['revision','bundle'])||!Number.isSafeInteger(b.revision))throw err('INVALID_LEDGER_REQUEST');
   const next=verifyBundle(b.bundle);
   if(next.rows.length<old.rows.length||!old.rows.every((x,i)=>x.hash===next.rows[i].hash))throw err('LEDGER_PREFIX_CONFLICT',409);
   if(old.header.head===next.header.head)return respond({ok:true,active:true,revision:row.revision,head:old.header.head,eventCount:old.rows.length});
   if(b.revision!==row.revision)throw err('STALE_REVISION',409);
   const updated={...row,revision:row.revision+1,bundle:next.bundle};
   // CAS of the only active object: a concurrent revocation fences every writer.
   if(bytes(json(updated))>LIMIT+16384)throw err('LEDGER_CAP',413);
   const etag=await io.put(name,json(updated),{ifMatch:blob.etag});
   const readback=await io.get(name);
   if(!readback||readback.etag!==etag||parse(readback,id).bundle!==next.bundle)throw err('WRITE_READBACK_CONFLICT',409);
   return respond({ok:true,active:true,revision:updated.revision,head:next.header.head,eventCount:next.rows.length});
  }
  throw err('METHOD_NOT_ALLOWED',405);
 }catch(e){
  const allowed=typeof e.code==='string'&&/^[A-Z_]{3,64}$/.test(e.code)&&e.status>=400&&e.status<=599;
  // Never return provider error bodies, signed URLs, request content or credentials.
  return respond({ok:false,status:allowed?e.code:([409,412].includes(e.status)?'STALE_OR_REVOKED':'PRIVATE_BRIDGE_UNAVAILABLE')},allowed?e.status:([409,412].includes(e.status)?409:502));
 }
}
