// Idle teacher lessons (Cory, 2026-10-16): while nobody is chatting, Cory's Ollama
// teachers answer varied prompts; screened pairs feed teacher-distill + Zeref's
// Azure lessons. Teachers are NOT Zeref's voice; training gates still decide promotion.
// Key: ZEREFS_TEACHERS (never printed). Cap: IDLE_TEACHER_CAP per run (default 24).
//
// Receipt truth (2026-12-19): runs stored 0 of 24 with 29 models listed and no
// reason, because every failure stage was swallowed (chat HTTP status, screen
// reason, storage PUT error) and only the first 3 ranked models were tried, so
// a working fallback ranked below failing models was never reached. The loop
// now walks the full ranked order past models dead this run, and the receipt
// carries counts per rejection stage plus the exact HTTP status per failure.
// Screen, labels, caps and the storage target are unchanged.
//
// Local fallback (2026-12-19): cloud teachers then stored 0 with model_ok 0
// and HTTP 402 payment required, so teaching depended on Ollama billing.
// When the secret is missing or every cloud attempt fails for access reasons
// (401/402/403/404/429), the same local SmolLM2-360M self-study already runs
// in Actions teaches instead, through the same screen, caps and labels.
// Cloud stays preferred whenever it answers.
import {randomUUID} from 'node:crypto';
import {writeFileSync,mkdirSync} from 'node:fs';
import {dirname} from 'node:path';
import {storageConfig,storageConfigs,putBlob} from '../lib/cosmos/azure-blob.mjs';
import {storeLesson} from '../lib/cosmos/zeref-cloud.mjs';
import {screenText,clean,MAX_PROMPT,MAX_REPLY} from '../lib/companion/teacher-distill.mjs';
import {pickTeachers,teacherAttemptOrder,teacherFailureScope,LOCAL_TEACHER_MODEL,shouldUseLocalFallback,resolveLocalTeacher} from '../lib/companion/teacher-router.mjs';
import {seededStream} from '../lib/seeded-stream.mjs';const __rs=seededStream('scripts/idle-teacher-lessons.mjs');
const receiptPath=process.env.IDLE_TEACHER_RECEIPT||'build/idle-teacher-receipt.json';
const writeReceipt=(status,extra={})=>{const receipt={schema:'zeref-idle-teacher-receipt/v1',status,ts:new Date().toISOString(),...extra};try{mkdirSync(dirname(receiptPath),{recursive:true});writeFileSync(receiptPath,JSON.stringify(receipt,null,1)+'\n');}catch{}console.log(JSON.stringify(receipt));return receipt;};
const key=process.env.ZEREFS_TEACHERS;
const localEnabled=process.env.IDLE_TEACHER_LOCAL!=='0';
const localUrl=(process.env.IDLE_TEACHER_LOCAL_URL||'http://127.0.0.1:11434').replace(/\/$/,'');
const localTeacher=resolveLocalTeacher(process.env.IDLE_TEACHER_LOCAL_MODEL||LOCAL_TEACHER_MODEL);
const localModel=localTeacher.model;const localLicense=localTeacher.license;
if(!key&&!localEnabled){writeReceipt('skipped:no_teacher_key');process.exit(0);}
const cfg0=storageConfig();
if(!cfg0){writeReceipt('skipped:no_azure_storage');process.exit(0);}
// Same storage target as before (first configured candidate decides account
// and container). Other configured credentials for that exact account and
// container ride along as auth fallbacks, so one stale credential cannot
// silently zero the run while a working one sits unused. No routing change:
// a fallback for a different account or container is never attached.
const cfg={...cfg0,fallbacks:storageConfigs().filter(c=>c.account===cfg0.account&&c.container===cfg0.container&&JSON.stringify(c)!==JSON.stringify(cfg0))};
const cap=Math.max(1,Math.min(60,Number(process.env.IDLE_TEACHER_CAP)||24));
const TOPICS=['the moon','water','stars','friendship','being kind','rain','music','cats','dragons','sleep','colors','the ocean','wind','light and shadow','gravity','trees','being brave','saying sorry','sharing','quantum entanglement','numbers','dreams','home','learning','patience'];
const FORMS=['What is {t}?','Explain {t} to a curious little creature in two sentences.','Why does {t} matter?','Say something kind about {t}.','How does {t} work?','Tell me one fun fact about {t}.'];
// 2026-10-22 dedupe fix: 24 topics x 6 forms = 144 prompts, so 633 stored lessons collapsed to ~172
// unique prompts in teacher-distill (461 dropped as duplicates). More topics/forms, and prompts now walk
// a shuffled grid by time slot so a prompt does not repeat until the whole grid has been used.
TOPICS.push('sunflowers','butterflies','volcanoes','snow','the desert','bees','honey','owls','fireflies','comets','the sun','planets','black holes','rainbows','thunder','seeds','mushrooms','frogs','whales','penguins','mountains','rivers','clouds','fog','echoes','magnets','electricity','batteries','computers','robots','maps','compasses','telescopes','time','clocks','calendars','birthdays','patience','gratitude','honesty','forgiveness','teamwork','listening','curiosity','mistakes','practice','laughing','hugs','pets','grandparents','cooking','bread','gardens','bridges','boats','trains','kites','drums','guitars','singing','dancing','painting','poems','stories','libraries','the alphabet','counting','shapes','circles','triangles','fractions','the heart','breathing','bones','teeth','the brain','eyes','ears');
FORMS.push('What would a kitten notice first about {t}?','Give one gentle tip about {t}.','What is a surprising thing about {t}?','How would you explain {t} using a toy?','What question should a curious creature ask about {t}?','Describe {t} in one cozy sentence.','What is one safe way to learn about {t}?','Why might {t} make someone smile?','What is the simplest true thing about {t}?','Compare {t} to something in nature.');
const GRID=[];for(const t of TOPICS)for(const f of FORMS)GRID.push(f.replace('{t}',t));
{let h=2166136261;for(let k=GRID.length-1;k>0;k--){h=Math.imul(h^k,16777619)>>>0;const j=h%(k+1);[GRID[k],GRID[j]]=[GRID[j],GRID[k]];}}
const slot=Math.floor(Date.now()/(30*60e3));
const SYSTEM="You are a kind, patient TEACHER helping a young cosmic creature named Zeref learn. You are not Zeref. Answer in 1-3 short, factual, friendly sentences.";
const pick=a=>a[Math.floor(__rs()*a.length)];
const counts={attempted:0,model_calls:0,model_ok:0,local_calls:0,local_ok:0,empty_reply:0,screen_rejected:0,put_attempted:0,put_failed:0,lesson_store_failed:0,stored:0};
const errors={};const modelErrors={};const screenReasons={};const modelsTried={};const dead=new Set();
let lastError=null;let accountBlock=null;
let cloudUsable=Boolean(key);let localFallbackReason=key?null:'no_teacher_key';
const providersUsed={};
const bump=(bag,k)=>{bag[k]=(bag[k]||0)+1;};
// Provider error text is recorded only after the same secret/PII screen the
// lessons pass, truncated, so a receipt can never carry a credential.
const safeDetail=value=>{const t=clean(typeof value==='string'?value:'',160);return t&&screenText(t).ok?t:'';};
const noteError=(stage,model,status,detail)=>{bump(errors,stage+':'+status);if(model)modelErrors[model]=status;lastError={stage,model:model||null,http_status:typeof status==='number'?status:null,detail:safeDetail(detail)||null};console.log('idle teacher failure',JSON.stringify(lastError));};
let names=[];let tagsStatus=null;
if(key)try{const r=await fetch('https://ollama.com/api/tags',{headers:{Authorization:'Bearer '+key},signal:AbortSignal.timeout(10000)});tagsStatus=r.status;const j=await r.json().catch(()=>null);names=(j?.models||[]).map(m=>clean(m?.name||m?.model,80)).filter(Boolean);if(!r.ok)noteError('tags',null,r.status,typeof j?.error==='string'?j.error:'');}catch(e){noteError('tags',null,'network',e?.name||'fetch failed');}
if(tagsStatus===401){accountBlock={model:null,http_status:401};cloudUsable=false;localFallbackReason='cloud_account_blocked_401';}
console.log('teacher models available:',names.length||'(fallback only)');
const day=new Date().toISOString().slice(0,10);const used={};
for(let i=0;i<cap;i++){
 counts.attempted++;
 const prompt=clean('Teach Zeref: '+GRID[(slot*cap+i)%GRID.length],MAX_PROMPT);
 const plan=pickTeachers(prompt,names,{preferred:process.env.BEASTBOX_SHARED_OLLAMA_MODELS||'',fallback:'gpt-oss:20b'});
 let reply='',taught='',provider='shared-ollama';const tried=[];const cloudStatuses=[];
 for(const m of cloudUsable?teacherAttemptOrder(plan.order,{dead,max:8}):[]){tried.push(m);bump(modelsTried,m);counts.model_calls++;
  try{const r=await fetch('https://ollama.com/api/chat',{method:'POST',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body:JSON.stringify({model:m,stream:false,messages:[{role:'system',content:SYSTEM},{role:'user',content:prompt}],options:{num_predict:200,temperature:0.6}}),signal:AbortSignal.timeout(45000)});
   const j=await r.json().catch(()=>null);
   if(!r.ok){noteError('model',m,r.status,typeof j?.error==='string'?j.error:'');cloudStatuses.push(r.status);dead.add(m);if(teacherFailureScope(r.status,typeof j?.error==='string'?j.error:'')==='account'){accountBlock={model:m,http_status:r.status};cloudUsable=false;localFallbackReason='cloud_account_blocked_'+r.status;break;}continue;}
   const t=clean(j?.message?.content,MAX_REPLY);
   if(t){reply=t;taught=m;counts.model_ok++;break;}
   counts.empty_reply++;noteError('model',m,'empty_reply','');dead.add(m);
  }catch(e){noteError('model',m,'network',e?.name||'fetch failed');dead.add(m);}
 }
 if(!reply&&localEnabled&&(!cloudUsable||shouldUseLocalFallback({hasKey:Boolean(key),cloudReply:reply,statuses:cloudStatuses}))){
  // Cloud could not answer for access reasons (or no secret): local SmolLM2
  // teaches this lesson through the same screen and caps below. Once local
  // proves it can teach, stop burning cloud calls for the rest of the run.
  counts.local_calls++;bump(modelsTried,localModel);
  try{const r=await fetch(localUrl+'/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model:localModel,stream:false,messages:[{role:'system',content:SYSTEM},{role:'user',content:prompt}],options:{num_predict:200,temperature:0.6}}),signal:AbortSignal.timeout(180000)});
   const j=await r.json().catch(()=>null);
   if(!r.ok){noteError('local_model',localModel,r.status,typeof j?.error==='string'?j.error:'');}
   else{const lt=clean(j?.message?.content,MAX_REPLY);
    if(lt){reply=lt;taught=localModel;provider='local-smollm2';counts.local_ok++;counts.model_ok++;
     if(cloudUsable){cloudUsable=false;localFallbackReason=accountBlock?'cloud_account_blocked_'+accountBlock.http_status:'cloud_access_failure_'+[...new Set(cloudStatuses)].join('_');}}
    else{counts.empty_reply++;noteError('local_model',localModel,'empty_reply','');}}
  }catch(e){noteError('local_model',localModel,'network',e?.name||'fetch failed');}
 }
 if(!reply)continue;
 const screen=screenText(reply);
 if(!screen.ok){counts.screen_rejected++;bump(screenReasons,screen.reason||'rejected');continue;}
 const id=randomUUID();
 const record={schema:'beastbox-teacher-pair-contribution-v1',id,prompt,teacher_reply:reply,provider,model:taught,
  teacher_route:{kind:plan.kind,explored:plan.explored,tried,provider},teacher_license:provider==='local-smollm2'?localLicense:null,role:'TEACHER_NOT_BEAST_VOICE',review_status:'SHARED_TEACHER_AUTO',
  source:'idle-teacher-actions',consent:'generated-no-visitor-data',privacy_filter:'secrets+pii-regex-v1',received_at:new Date().toISOString()};
 counts.put_attempted++;
 const ok=await putBlob(cfg,`teacher-distill/approved/${day}/${id}.json`,JSON.stringify(record),{ifNoneMatch:'*'}).then(()=>true).catch(e=>{counts.put_failed++;noteError('storage_put',taught,typeof e?.status==='number'?e.status:'error',e?.code||e?.message||'');return false;});
 if(ok){counts.stored++;used[taught]=(used[taught]||0)+1;providersUsed[provider]=(providersUsed[provider]||0)+1;const lessonOk=await storeLesson(cfg,record).then(()=>true).catch(e=>{noteError('lesson_store',taught,typeof e?.status==='number'?e.status:'error',e?.code||e?.message||'');return false;});if(!lessonOk)counts.lesson_store_failed++;}
}
const hint=counts.stored>0?null:counts.put_attempted&&counts.put_failed===counts.put_attempted?'Teachers answered but every Azure storage PUT failed. Check the storage credential write permission for the receipt storage_target; see errors for the HTTP status.':accountBlock?(accountBlock.http_status===401?'Ollama rejected the existing key (HTTP 401). Check the configured secret securely.':'Ollama reported account credits unavailable (HTTP 402). No purchase made; free local teacher fallback was attempted.')
 :errors['model:402']?'Ollama returned 402 payment required for tried models and the local SmolLM2 fallback did not store a lesson. See local_model errors in the receipt; cloud teaching resumes when credits or plan models are available.'
 :errors['model:429']&&!counts.model_ok?'Ollama rate or usage limit (HTTP 429) on every tried model. Wait for the limit window or add usage credits.'
 :counts.put_attempted&&counts.put_failed===counts.put_attempted?'Teachers answered but every Azure storage PUT failed. Check the storage credential write permission for the receipt storage_target; see errors for the HTTP status.'
 :counts.screen_rejected&&counts.screen_rejected===counts.model_ok?'Every teacher reply was rejected by the secret/PII screen. See screen_reasons; the screen is not weakened automatically.'
 :null;
const providerSummary=providersUsed['local-smollm2']&&providersUsed['shared-ollama']?'mixed':providersUsed['local-smollm2']?'local-smollm2':'shared-ollama';
writeReceipt(counts.stored>0?'taught':'no_lessons_stored',{stored:counts.stored,cap,provider:providerSummary,providers_used:providersUsed,local_fallback:{enabled:localEnabled,model:localModel,license:localLicense,free:true,reason:localFallbackReason,calls:counts.local_calls,ok:counts.local_ok},models_available:names.length,models_available_names:names,models_used:used,models_tried:modelsTried,model_errors:modelErrors,dead_models:[...dead],counts,errors,screen_reasons:screenReasons,tags_http_status:tagsStatus,account_block:accountBlock,last_error:lastError,hint,storage_target:{account:cfg.account,container:cfg.container,credential_candidates:1+cfg.fallbacks.length}});
