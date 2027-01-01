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
import {appendFileSync,existsSync,mkdirSync,readFileSync,unlinkSync,writeFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {join,dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {genesisState,planGrowthCircuit,stepDiary,summarize,verifyChain} from '../lib/zeref/zeref-diary.mjs';
import {diaryGardenEntry} from '../lib/zeref/memory-garden.mjs';
import {refreshPublicGarden} from './zeref-memory-garden.mjs';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'../../..');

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

// Local pinned-checkpoint inference is preferred in scheduled runs. It uses the
// same verified Engine path as Talk to Zeref and avoids a paid or rate-limited
// hosted endpoint. The checkpoint asset is verified again by the talk runner.
function localRawrphosThought(entry,asset){
 const output=join(process.cwd(),'build','zeref-diary-local-thought.json');
 const markdown=join(process.cwd(),'build','zeref-diary-local-thought.md');
 const extractTo=join(process.cwd(),'build','zeref-diary-rawrphos','extracted');
 const prompt='Write one short first-person diary sentence for Zeref, a game companion. Use only these recorded facts: mood='+entry.mood+'; place='+String(entry.place||'home')+'; new combinations='+entry.new_combo_count+'; stage='+entry.stage_name+'; XP='+entry.xp+'. Keep it under 25 words. Do not claim consciousness, physical quantum hardware, or events not in these facts.';
 const run=spawnSync('python',['scripts/zeref_talk_github.py','--asset',asset,'--extract-to',extractTo,'--message',prompt,'--identity','zeref-diary-'+entry.tick,'--threads','2','--out-json',output,'--out-md',markdown],{encoding:'utf8',timeout:120000,maxBuffer:1024*1024});
 try{
  if(run.error||run.status!==0||!existsSync(output))return null;
  const result=JSON.parse(readFileSync(output,'utf8'));
  const text=String(result.zeref||'').replace(/\s+/g,' ').trim().slice(0,160);
  if(!text||!Number.isFinite(result.step)||!result.checkpoint_sha256)return null;
  return {thought:{text,by:'rawrphos-native:step-'+result.step+' (local pinned checkpoint, raw model output)'},note:'rawrphos-local'};
 }catch{return null;}
 finally{
  for(const file of [output,markdown])try{if(existsSync(file))unlinkSync(file);}catch{}
 }
}

// Free fallback: Zeref's own public RAWRPHOS brain (the promoted chat checkpoint on the live site). $0, no paid inference.
// The line is raw and unedited model output, labeled with the exact step; it is not a claim of consciousness.
async function rawrphosThought(entry){
 if(process.env.ZEREF_DIARY_RAWRPHOS==='off')return {thought:null,note:'model-not-configured'};
 const site=process.env.ZEREF_DIARY_SITE||'https://www.beastboxcosmos.xyz';
 try{
  const res=await fetch(site+'/api/guest',{method:'POST',signal:AbortSignal.timeout(20000),
   headers:{'Content-Type':'application/json',Origin:site},
   body:JSON.stringify({provider:'rawrphos-local',text:`Diary: I am ${entry.mood} at ${entry.place||'home'}. Today I`})});
  if(!res.ok)return {thought:null,note:'rawrphos-http-'+res.status};
  const d=await res.json();const text=String(d?.reply||'').replace(/\s+/g,' ').trim().slice(0,160);
  if(!text||!Number.isFinite(d?.step))return {thought:null,note:'rawrphos-empty'};
  return {thought:{text,by:`rawrphos-native:step-${d.step} (raw model output, unedited)`},note:'rawrphos-ok'};
 }catch{return {thought:null,note:'rawrphos-error'};}
}

async function modelThought(entry){
 const localAsset=String(process.env.ZEREF_DIARY_LOCAL_ASSET||'').trim();
 if(localAsset){
  const local=localRawrphosThought(entry,localAsset);
  return local||{thought:null,note:'rawrphos-local-error'};
 }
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
// Add one derived skill receipt to this new entry only; all prior hashes and
// the existing recurrence, learner, growth, and native thought are untouched.
try{const pin=JSON.parse(readFileSync(join(root,'apps/beastbox-cloud/lib/rawrphos-public-pin.json'),'utf8'));
 ({state:next,entry}=diaryGardenEntry({entry,state:next,entries,pin}));
}catch{console.warn('CST_MEMORY_GARDEN_SKILL_DEFERRED: source unavailable or integrity check failed; original diary tick preserved');}
appendFileSync(logPath,JSON.stringify(entry)+'\n');
writeFileSync(statePath,JSON.stringify(next,null,1)+'\n');
const prevEntry=entries.length?entries[entries.length-1]:null;
const intervalS=prevEntry?Math.round((Date.parse(entry.at)-Date.parse(prevEntry.at))/1000):null;
const cadence={expected_interval_s:1800,stale_after_s:3600,previous_tick_at:prevEntry?prevEntry.at:null,interval_s:intervalS,late:intervalS!==null&&intervalS>3600,label:'DERIVED',note:'Cron declares 30 min; the keep-alive dispatches after 40 min without a run. A latest.json older than stale_after_s must be labeled STALE with its age.'};
writeFileSync(latestPath,JSON.stringify({...summarize(next,[...entries,entry]),generated_at:now,thought_source_note:note,cadence},null,1)+'\n');
try{const garden=refreshPublicGarden(dir,{root});console.log('CST_MEMORY_GARDEN '+JSON.stringify(garden));}
catch{console.warn('CST_MEMORY_GARDEN_MIRROR_DEFERRED: diary appended; mirror not confirmed');}
console.log('ZEREF_DIARY_TICK '+JSON.stringify({tick:entry.tick,at:entry.at,mood:entry.mood,place:entry.place,new_combos:entry.new_combo_count,xp:entry.xp,stage:entry.stage_name,thought_by:entry.thought.by,note,growth:entry.growth_source.kind,job:entry.growth_source.job_id,hash:entry.hash.slice(0,16)}));
