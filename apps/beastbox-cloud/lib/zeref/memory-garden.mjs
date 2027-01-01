// CST Memory Garden (Cory Shane Davis): public diary-only derived receipt
// and Obsidian mirror. No owner conversation, raw media, teacher, weights or
// model calls. Canonical diary is the only history; output is regenerated.
import {verifyChain,entryHash} from './zeref-diary.mjs';
import {sha256Hex} from '../../public/spark/sha.mjs';
import {canonicalJson} from '../../public/spark/genome.mjs';
export const GARDEN_SCHEMA='cst-public-memory-garden/v1';
export const PRINCIPLES=Object.freeze([
 'Love first: protect warmth, Hebbian bonds, appetite, zero harm, zero rudeness and the heartbeat chain.',
 'Preserve, Learn, Measure, Reject: preserve identity and existing organs, learn from consented evidence, measure honestly, reject invalid data.',
 'Behavioral measurements trigger corrective education; they do not block growth, promotion, live upgrade or wake authorization. Technical integrity stays fail-closed.',
 'Teacher help is not Zeref speech; no consciousness claim, invented measurements or live quantum link.',
 'Private observations stay local; public contribution requires explicit consent and review.'
]);
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const n=x=>Number.isFinite(x)&&x>=0?x:0;
const actions=['reflect','ruminate','meditate','rest'];
function pinInfo(pin){const cycle=String(pin?.promotion?.release_tag||'').match(/(?:^|-)cycle-(\d+)-/);
 if(!Number.isSafeInteger(pin?.training_steps)||!cycle||!hex(pin.checkpoint_sha256))throw Error('verified canonical pin metadata required');
 return {pin:pin.training_steps,cycle:Number(cycle[1]),checkpoint:pin.checkpoint_sha256};}
export function diaryGardenEntry({entry,state,entries,pin}){
 const prior=verifyChain(entries,state.identity);
 if(!prior.ok||entry.prev_hash!==prior.head||entry.tick!==prior.tick+1||entryHash(entry)!==entry.hash||state.last_entry_hash!==entry.hash)throw Error('garden diary source mismatch');
 const provenance=pinInfo(pin),recent=entries.slice(-336),last=recent.findLast(e=>e.memory_garden?.skill==='ruminate');
 const weekly=!last||Date.parse(entry.at)-Date.parse(last.at)>=7*86400000;
 const learning=entry.learning||{},features={newCells:n(learning.new_cells),movesSucceeded:n(learning.moves_succeeded),movesBlocked:n(learning.moves_blocked),weeklyDue:weekly,priorEntries:recent.length};
 const scores={reflect:Math.min(1,(features.newCells+features.movesSucceeded)/20),ruminate:weekly&&recent.length>0?.7:null,meditate:Math.min(1,features.movesBlocked/(1+features.movesSucceeded+features.movesBlocked)),rest:.25};
 const weights=actions.map(k=>scores[k]===null?0:Math.exp(scores[k]/.5)),total=weights.reduce((a,b)=>a+b,0),probabilities=Object.fromEntries(actions.map((k,i)=>[k,weights[i]/total]));
 let draw=parseInt(entry.hash.slice(0,8),16)/4294967296,skill='rest';for(const a of actions){draw-=probabilities[a];if(draw<0){skill=a;break;}}
 const note=skill==='reflect'?{source:'public diary simulation',newCells:features.newCells,movesSucceeded:features.movesSucceeded,movesBlocked:features.movesBlocked}:skill==='ruminate'?{source:'public diary window',checked:recent.length,sourceHashes:recent.slice(-12).map(e=>e.hash)}:skill==='meditate'?{source:'public diary audit',priorChainVerified:true,reviewNeeded:features.movesBlocked>0}:null;
 const first=!entries.some(e=>e.memory_garden?.schema===GARDEN_SCHEMA);
 const garden={schema:GARDEN_SCHEMA,label:'DERIVED',scope:'public diary only',skill,features,scores,probabilities,note,...provenance,
  principlesVersion:1,...(first?{starterPrinciples:{version:1,dated:entry.at,principles:PRINCIPLES}}:{}),
  noPrivateSources:true,modelInvoked:false,weightsChanged:false,trainingAdmission:false,executed:true};
 const e={...entry,memory_garden:garden};e.hash=entryHash(e);return {entry:e,state:{...state,last_entry_hash:e.hash}};
}
const q=(s)=>String(s).replace(/[\u0000-\u001f\u007f\[\]<>!#|]/g,' ').slice(0,160);
export function publicGardenVault({state,entries,pin,reading=[]}){
 const proof=verifyChain(entries,state.identity);
 if(!proof.ok||proof.tick!==state.tick||(proof.head??null)!==state.last_entry_hash)throw Error('public diary chain does not verify');
 const p=pinInfo(pin),head=proof.head||'0'.repeat(64),recent=entries.slice(-28);
 const front=t=>'---\ntitle: '+t+'\nchain_head: '+head+'\npin: '+p.pin+'\ncycle: '+p.cycle+'\ncheckpoint: '+p.checkpoint+'\nprovenance: DERIVED\nscope: public-diary-only\n---\n\n# '+t+'\n\n';
 const f=(t,lines)=>front(t)+lines.join('\n')+'\n';
 const counts=pin.promotion?.ledger_accounting||{};
 const lessons=Object.entries(counts).filter(([k,v])=>/^S_(?:taught|self_study)/i.test(k)&&Number.isFinite(v)).map(([k,v])=>'- '+q(k)+': '+v+' (pin accounting, not proof of recall).');
 // Reader choice sources are already public; never copy reason, topic, text,
 // user messages, diary thoughts, owner name or bio. Only typed kind/hash.
 const read=reading.filter(r=>r?.chosen_by==='zeref-chooses'&&hex(r.sha256)&&['wikipedia','simplewiki','wikinews','gutenberg','wikisource','wikibooks','bible','shelf'].includes(r.kind)).slice(-24).map(r=>'- '+r.kind+' · '+r.sha256);
 const birth=entries.find(e=>e.memory_garden?.starterPrinciples)?.memory_garden?.starterPrinciples;
 const files={
 'Index.md':f('CST Memory Garden',['[[Diary]] · [[Lessons]] · [[Principles]] · [[Plans]] · [[Reading]] · [[Messages]]','Verified public diary through tick '+proof.tick+'. Read-only mirror, not the source of truth.']),
 'Diary.md':f('Diary',recent.map(e=>'- Tick '+e.tick+' · '+q(e.at)+' · XP '+n(e.xp)+' · public skill '+q(e.memory_garden?.skill||'ABSENT')+' · '+e.hash)),
 'Lessons.md':f('Lessons',lessons.length?lessons:['TAUGHT accounting ABSENT for this pin; no private lesson text included.']),
 'Principles.md':f('Principles',['Version 1 · '+(birth?q(birth.dated):'starter; not yet written to a diary tick'),...PRINCIPLES.map(s=>'- '+s),'Local correction revisions remain in their private device ledger; this public mirror cannot read them.']),
 'Plans.md':f('Plans',['- Preserve the issued pin and append-only history.','- Review public diary skill receipts; correct behavior by educational evidence.','- Severity: technical integrity fails closed; behavior is measured. Tradeoff: retain dated proposals, never rewrite history.']),
 'Reading.md':f('Reading',read.length?read:['No verified public reader choice source in this snapshot (ABSENT).']),
 'Messages.md':f('Messages',['Private Talk, Call, owner history and raw sensor records are excluded. Public diary summaries only; no conversation transcript is published here.'])
 };
 return {files,manifest:{schema:GARDEN_SCHEMA,head,tick:proof.tick,...p,scope:'public-diary-only',label:'DERIVED',
  files:Object.fromEntries(Object.entries(files).map(([name,content])=>[name,sha256Hex(content)]))}};
}
