/**
 * Browser-local append-only store for real pocket action/outcome records.
 *
 * This is deliberately separate from the recurrent-loop moment archive:
 * only actual stepPocket outcomes become action records. Simulated loop
 * moments remain provenance-only and are never promoted to action examples.
 * Storage is per QBEAST identity. No network, Azure, chat text, audio, or
 * automatic training-corpus writes occur here.
 */
import {pocketEventRecords,recordHash,verifyStream} from './experience-record.mjs';

export const LIVE_POCKET_STORE_SCHEMA='zeref-live-pocket-store/v1';
export const LIVE_POCKET_STORE_MAX_BYTES=2_500_000;

const validIdentity=id=>/^bb-[0-9a-f]{8}$/.test(String(id||''));

export function loadLivePocketStore(storage,key,identity){
 if(!validIdentity(identity))return {ok:false,reason:'identity',identity:null,records:[],head:null};
 if(!storage||typeof storage.getItem!=='function')return {ok:false,reason:'storage_unavailable',records:[],head:null};
 let raw;
 try{raw=storage.getItem(key);}catch{return {ok:false,reason:'storage_read',records:[],head:null};}
 if(raw==null)return {ok:true,identity,records:[],head:null};
 let parsed;
 try{parsed=JSON.parse(raw);}catch{return {ok:false,reason:'invalid_json',records:[],head:null};}
 if(parsed?.schema!==LIVE_POCKET_STORE_SCHEMA||parsed.identity!==identity||!Array.isArray(parsed.records))
  return {ok:false,reason:'schema_or_identity',records:[],head:null};
 const records=parsed.records;
 if(records.some(r=>r.qbeast_id!==identity||r.origin!=='live_browser'||
   r.consent?.scope!=='public_game_event'||r.real_game_progress!==false))
  return {ok:false,reason:'record_scope',records:[],head:null};
 const verified=verifyStream(records);
 if(!verified.ok)return {ok:false,reason:'chain_'+verified.reason,records:[],head:null};
 return {ok:true,identity,records,head:verified.head};
}

/**
 * Append only verified pocket outcomes. The caller supplies the loaded chain
 * to avoid re-reading and re-hashing the entire history on every animation tick.
 */
export function appendLivePocketEvents(storage,key,chain,{identity,events,pocket,learner,energy}={}){
 if(!chain?.ok)return {ok:false,reason:chain?.reason||'chain_unavailable',chain};
 if(!validIdentity(identity))return {ok:false,reason:'identity',chain};
 if(chain.identity!==identity)return {ok:false,reason:'identity_mismatch',chain};
 const added=pocketEventRecords(events,{qbeast_id:identity,origin:'live_browser',p:pocket,learner,energy,prev:chain.head});
 if(!added.length)return {ok:true,added:0,chain};
 let previous=chain.head;
 for(const record of added){
  if(record.prev_hash!==previous||record.qbeast_id!==identity||record.origin!=='live_browser'||recordHash(record)!==record.hash)
   return {ok:false,reason:'record_validation',chain};
  previous=record.hash;
 }
 const records=[...chain.records,...added];
 const payload={schema:LIVE_POCKET_STORE_SCHEMA,identity,records};
 const serialized=JSON.stringify(payload);
 if(new TextEncoder().encode(serialized).byteLength>LIVE_POCKET_STORE_MAX_BYTES)
  return {ok:false,reason:'storage_limit',chain};
 try{storage.setItem(key,serialized);}catch{return {ok:false,reason:'storage_write',chain};}
 return {ok:true,added:added.length,chain:{ok:true,identity,records,head:previous},records:added};
}
