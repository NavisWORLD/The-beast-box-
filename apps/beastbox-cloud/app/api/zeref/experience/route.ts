import {isOwner,safeJson} from '@/lib/security';
import {storageConfig,getBlob,putBlob} from '@/lib/cosmos/azure-blob.mjs';
import {recordHash} from '@/lib/zeref/experience-record.mjs';

export const runtime='nodejs';
export const dynamic='force-dynamic';

const ID='bb-deada969';
const ROOT='beasts/bb-deada969/live-experiences';
const HEAD=ROOT+'/head.json';
const recordPath=(hash:string)=>ROOT+'/records/'+hash+'.json';
const forbidden=/^(text|transcript|audio|microphone|chat|email|phone|password|token|secret|credential)$/i;
function hasForbiddenKey(value:any):boolean{
 if(!value||typeof value!=='object')return false;
 for(const [key,child] of Object.entries(value)){
  if(forbidden.test(key)||hasForbiddenKey(child))return true;
 }
 return false;
}
function validRecord(r:any):boolean{
 if(!r||r.schema!=='zeref-experience/v1'||r.qbeast_id!==ID||r.origin!=='live_browser')return false;
 if(r.simulated!==false||r.real_game_progress!==false)return false;
 if(r.consent?.scope!=='public_game_event'||r.consent?.owner_approved!==false)return false;
 if(r.decision?.policy!=='living-world-events/v1'||r.action?.key!=='WAIT')return false;
 if(!Number.isSafeInteger(r.step)||r.step<1||r.episode!=='living-world')return false;
 if(r.reward?.kind!=='computed_reward'||!Number.isFinite(r.reward.value)||r.reward.value<0||r.reward.value>1)return false;
 if(!r.outcome||r.outcome.observed!==true||typeof r.outcome.kind!=='string'||r.outcome.kind.length>48)return false;
 if(!Array.isArray(r.labels)||!r.labels.length||r.labels.some((x:any)=>x?.kind!=='observed_outcome'))return false;
 if(r.source?.ref!=='living-world/v1'||r.observation?.world_growth!=='SIMULATED (Rigetti-style Bell simulator, seeded from recorded IBM counts)')return false;
 if(hasForbiddenKey(r))return false;
 const bytes=Buffer.byteLength(JSON.stringify(r),'utf8');
 return bytes<=4096&&recordHash(r)===r.hash;
}

async function ownerAndConfig(){
 if(!await isOwner())return {error:safeJson(401,{ok:false,error:'owner'})};
 const cfg=storageConfig();
 if(!cfg)return {error:safeJson(503,{ok:false,error:'storage'})};
 return {cfg};
}
export async function GET(){
 const checked=await ownerAndConfig();if(checked.error)return checked.error;
 try{
  const b=await getBlob(checked.cfg!,HEAD);
  const head=b?JSON.parse(b.text):null;
  return safeJson(200,{ok:true,head:head?{hash:head.hash,step:head.step}:null});
 }catch{return safeJson(502,{ok:false,error:'storage_read'});}
}
export async function POST(request:Request){
 if(!await isOwner())return safeJson(401,{ok:false,error:'owner'});
 const origin=request.headers.get('origin');
 if(!origin||origin!==new URL(request.url).origin)return safeJson(403,{ok:false,error:'origin'});
 if(!request.headers.get('content-type')?.toLowerCase().startsWith('application/json'))return safeJson(415,{ok:false,error:'content_type'});
 const raw=await request.text();if(raw.length>64_000)return safeJson(413,{ok:false,error:'size'});
 let body:any;try{body=JSON.parse(raw);}catch{return safeJson(400,{ok:false,error:'json'});}
 if(!Array.isArray(body?.records)||body.records.length<1||body.records.length>32)return safeJson(400,{ok:false,error:'records'});
 const checked=await ownerAndConfig();if(checked.error)return checked.error;
 const cfg=checked.cfg!;
 try{
  let hb=await getBlob(cfg,HEAD);
  let head=hb?JSON.parse(hb.text):{hash:null,step:0};
  let accepted=0,duplicates=0;
  for(const rec of body.records){
   if(!validRecord(rec))return safeJson(400,{ok:false,error:'record_invalid',accepted});
   if(rec.prev_hash!==head.hash||rec.step!==head.step+1){
    if(rec.hash===head.hash){duplicates++;continue;}
    return safeJson(409,{ok:false,error:'chain_head_mismatch',head:{hash:head.hash,step:head.step},accepted});
   }
   const path=recordPath(rec.hash);
   const existing=await getBlob(cfg,path);
   if(existing&&existing.text!==JSON.stringify(rec))return safeJson(409,{ok:false,error:'hash_collision',accepted});
   if(!existing)await putBlob(cfg,path,JSON.stringify(rec),{ifNoneMatch:'*',contentType:'application/json; charset=utf-8'});
   const next={hash:rec.hash,step:rec.step,updated_at:new Date().toISOString()};
   try{
    if(hb?.etag)hb={text:JSON.stringify(next),etag:await putBlob(cfg,HEAD,JSON.stringify(next),{ifMatch:hb.etag})||''};
    else {const etag=await putBlob(cfg,HEAD,JSON.stringify(next),{ifNoneMatch:'*'});hb={text:JSON.stringify(next),etag:etag||''};}
   }catch(e:any){
    const fresh=await getBlob(cfg,HEAD);const current=fresh?JSON.parse(fresh.text):{hash:null,step:0};
    if(current.hash!==rec.hash)return safeJson(409,{ok:false,error:'head_conflict',head:{hash:current.hash,step:current.step},accepted});
    hb=fresh;head=current;duplicates++;continue;
   }
   head=next;accepted++;
  }
  return safeJson(200,{ok:true,accepted,duplicates,head:{hash:head.hash,step:head.step}});
 }catch{return safeJson(502,{ok:false,error:'storage_write',accepted:0});}
}
