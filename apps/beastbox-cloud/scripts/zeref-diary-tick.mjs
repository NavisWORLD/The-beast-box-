#!/usr/bin/env node
/**
 * One tick of Zeref's forever loop. Usage:
 *   node scripts/zeref-diary-tick.mjs <diary-dir> --plan <out.json>           (write next growth circuit)
 *   node scripts/zeref-diary-tick.mjs <diary-dir> [--now ISO] [--care N] [--qvm result.json]
 * Reads <dir>/state.json + <dir>/diary.jsonl (creating genesis if absent),
 * verifies the hash chain, appends exactly one entry and rewrites state.json
 * and latest.json. Existing diary lines are never rewritten (append-only).
 *
 * Optional model phrasing (off by default): only when the repository owner
 * sets ZEREF_DIARY_MODEL (a Hugging Face router chat model id) AND
 * ZEREF_DIARY_MODEL_BILLING_APPROVED=yes AND provides HF_TOKEN. The model only
 * rephrases the already-computed facts; on any failure the deterministic
 * template line is kept and the entry says so. Never a faked model response.
 */
import {createHash} from 'node:crypto';
import {appendFileSync,existsSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {genesisState,planGrowthCircuit,stepDiary,summarize,verifyChain} from '../lib/zeref/zeref-diary.mjs';

const args=process.argv.slice(2);
const dir=args[0];
if(!dir){console.error('usage: zeref-diary-tick.mjs <dir> [--now ISO] [--care N]');process.exit(2);}
const opt=k=>{const i=args.indexOf(k);return i>0?args[i+1]:undefined;};
const now=opt('--now')||new Date().toISOString();
const care=Number(opt('--care')||0);
mkdirSync(dir,{recursive:true});
const statePath=join(dir,'state.json'),logPath=join(dir,'diary.jsonl'),latestPath=join(dir,'latest.json');

const entries=existsSync(logPath)?readFileSync(logPath,'utf8').split('\n').filter(Boolean).map(l=>JSON.parse(l)):[];
const state=existsSync(statePath)?JSON.parse(readFileSync(statePath,'utf8')):genesisState();
const genesis=genesisState();
if(JSON.stringify(state.identity)!==JSON.stringify(genesis.identity))throw Error('Identity block changed: refusing to tick.');
const chain=verifyChain(entries,state.identity);
if(!chain.ok)throw Error('Diary chain invalid at tick '+chain.tick+': '+chain.reason);
if(chain.tick!==state.tick||(chain.head??null)!==state.last_entry_hash)throw Error('state.json does not match the diary head.');

// Free fallback: Zeref's own public RAWRPHOS brain (the promoted chat checkpoint on the live site). $0, no paid inference.
// The line is raw and unedited model output, labeled with the exact step; it is not a claim of consciousness.
async function rawrphosThought(entry){
 if(process.env.ZEREF_DIARY_RAWRPHOS==='off')return {thought:null,note:'model-not-configured'};
 const site=process.env.ZEREF_DIARY_SITE||'https://www.beastboxcosmos.xyz';
 const bridge=String(process.env.BEASTBOX_CLOUD_BRIDGE_URL||'').trim();
 const bridgeToken=String(process.env.BEASTBOX_CLOUD_BRIDGE_TOKEN||'').trim();
 const direct=!!(bridge&&bridgeToken);
 try{
  const endpoint=direct?new URL('/api/guest-local',bridge).toString():site+'/api/guest';
  const prompt=`Diary: I am ${entry.mood} at ${entry.place||'home'}. Today I`;
  const headers={'Content-Type':'application/json'};
  if(direct)headers.Authorization='Bearer '+bridgeToken;
  else headers.Origin=site;
  const body=direct
   ?{text:prompt,guest_identity:createHash('sha256').update('zeref-diary-loop-v1').digest('hex')}
   :{provider:'rawrphos-local',text:prompt};
  const res=await fetch(endpoint,{method:'POST',signal:AbortSignal.timeout(20000),headers,body:JSON.stringify(body)});
  if(!res.ok)return {thought:null,note:(direct?'rawrphos-bridge-http-':'rawrphos-http-')+res.status};
  const d=await res.json();
  const pin=direct?JSON.parse(readFileSync(new URL('../lib/rawrphos-public-pin.json',import.meta.url),'utf8')):null;
  const valid=direct
   ?d?.schema==='beastbox-guest-local-v1'&&d?.model==='rawrphos-native'&&d?.step===pin.training_steps&&d?.checkpoint_sha256===pin.checkpoint_sha256&&d?.memory_used===false&&d?.owner_tools_used===false&&d?.provider_key_shared===false
   :d?.provider==='rawrphos-local';
  const reply=String(d?.reply||'').replace(/\s+/g,' ').trim().slice(0,160);
  if(!valid||!reply||!Number.isFinite(d?.step))return {thought:null,note:'rawrphos-unverified'};
  return {thought:{text:reply,by:`rawrphos-native:step-${d.step} (raw model output, unedited)`},note:direct?'rawrphos-bridge-ok':'rawrphos-ok'};
 }catch{return {thought:null,note:direct?'rawrphos-bridge-error':'rawrphos-error'};}
}

async function modelThought(entry){
 const model=process.env.ZEREF_DIARY_MODEL,approved=process.env.ZEREF_DIARY_MODEL_BILLING_APPROVED==='yes',token=process.env.HF_TOKEN;
 if(!model||!approved||!token)return rawrphosThought(entry);
 const facts={mood:entry.mood,place:entry.place,new_combos:entry.new_combo_count,stage_name:entry.stage_name,grew:entry.grew,signals:entry.signals,local_hour:entry.hour_local};
 try{
  const res=await fetch('https://router.huggingface.co/v1/chat/completions',{method:'POST',signal:AbortSignal.timeout(20000),
   headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
   body:JSON.stringify({model,max_tokens:70,temperature:.7,messages:[
    {role:'system',content:'You write one short, cute first-person diary line (max 30 words) for Zeref, a black moon-cat dragon game companion exploring a pocket dimension. Use only the given facts. No claims of consciousness or real quantum links.'},
    {role:'user',content:JSON.stringify(facts)}]})});
  if(!res.ok)return {thought:null,note:'model-http-'+res.status};
  const data=await res.json();const text=String(data?.choices?.[0]?.message?.content||'').replace(/\s+/g,' ').trim();
  if(!text)return {thought:null,note:'model-empty'};
  return {thought:{text,by:'huggingface-router:'+model},note:'model-ok'};
 }catch(e){return {thought:null,note:'model-error'};}
}

const planOut=opt('--plan');
if(planOut){writeFileSync(planOut,JSON.stringify(planGrowthCircuit(state),null,1)+'\n');console.log('ZEREF_GROWTH_PLAN '+JSON.stringify({tick:state.tick+1}));process.exit(0);}
// Growth source: the simulator receipt written by scripts/zeref_diary_qvm.py (success or real failure).
let growth=null;const qvmPath=opt('--qvm');
if(qvmPath){
 if(existsSync(qvmPath)){
  try{growth=JSON.parse(readFileSync(qvmPath,'utf8'));}catch{growth={ok:false,error:'simulator receipt unreadable'};}
  const plan=planGrowthCircuit(state);
  if(growth?.ok&&growth.job_name!==plan.job_name)growth={ok:false,job_id:growth.job_id,error:'simulator receipt is for a different tick; counts ignored'};
 }else growth={ok:false,error:'simulator step produced no receipt'};
}
let {state:next,entry}=stepDiary(state,{now,care,growth});
const {thought,note}=await modelThought(entry);
if(thought)({state:next,entry}=stepDiary(state,{now,care,thought,growth}));
appendFileSync(logPath,JSON.stringify(entry)+'\n');
writeFileSync(statePath,JSON.stringify(next,null,1)+'\n');
writeFileSync(latestPath,JSON.stringify({...summarize(next,[...entries,entry]),generated_at:now,thought_source_note:note},null,1)+'\n');
console.log('ZEREF_DIARY_TICK '+JSON.stringify({tick:entry.tick,at:entry.at,mood:entry.mood,place:entry.place,new_combos:entry.new_combo_count,xp:entry.xp,stage:entry.stage_name,thought_by:entry.thought.by,note,growth:entry.growth_source.kind,job:entry.growth_source.job_id,hash:entry.hash.slice(0,16)}));
