import {seededStream} from '../seeded-stream.mjs';
/** Picks which Ollama teacher answers a message (Cory, 2026-10-16). Pure + testable. */
export function messageKind(text){
 const t=String(text||"");
 if(/\x60\x60\x60|\b(code|function|javascript|python|bug|error|regex|sql)\b/i.test(t))return "code";
 if(/\b(teach|teacher|lesson|learn|learning|study|tutor|explain|derive|prove|worked example)\b/i.test(t))return "learning";
 if(/\b(math|calculate|equation|\d+\s*[-+*/^]\s*\d+|physics|quantum|science|why|how does)\b/i.test(t))return "reasoning";
 if(t.length>220)return "long";
 return "chat";
}
const PREFS={
 code:[/coder|code/i,/qwen/i,/gpt-oss/i],
 learning:[/^smollm2:360m$/i,/qwen/i,/gpt-oss/i],
 reasoning:[/gpt-oss:120b|deepseek|kimi|qwen3/i,/gpt-oss/i],
 long:[/gpt-oss:120b|kimi|deepseek|glm/i,/gpt-oss/i],
 chat:[/gpt-oss:20b|gemma|llama|mini|small/i,/gpt-oss/i]
};
/** Returns {kind, order, explored}: best match first, ~15% exploration, then fallbacks. */
export function pickTeachers(text,available,{preferred="",fallback="gpt-oss:20b",random=seededStream("lib/companion/teacher-router.mjs")}={}){
 const kind=messageKind(text);
 const pref=String(preferred).split(/[\s,]+/).filter(Boolean);
 let pool=[...new Set((available||[]).filter(Boolean))];
 if(pref.length){const allowed=pool.filter(m=>pref.includes(m));pool=allowed.length?allowed:pref;}
 if(!pool.length)pool=[fallback];
 const score=m=>{const i=PREFS[kind].findIndex(re=>re.test(m));return i<0?99:i;};
 const ranked=[...pool].sort((a,b)=>score(a)-score(b)||a.localeCompare(b));
 let explored=false;
 // Learning assignments use the designated small teacher first for reproducible lessons.
 // Exploration remains enabled for ordinary chat and reasoning traffic.
 if(kind!=="learning"&&ranked.length>1&&random()<0.15){const j=1+Math.floor(random()*(ranked.length-1));[ranked[0],ranked[j]]=[ranked[j],ranked[0]];explored=true;}
 if(!ranked.includes(fallback))ranked.push(fallback);
 return {kind,order:ranked,explored};
}

/**
 * Which models one lesson may attempt, in ranked order. The old idle loop
 * tried only order.slice(0, 3): when the first three ranked teachers all
 * failed (for example subscription-only cloud models), the gpt-oss fallback
 * ranked below them was never reached and every lesson silently stored
 * nothing. Walk the full ranked order instead, skipping models already
 * known dead this run, bounded per lesson so one prompt cannot burn the
 * whole catalog.
 */
// The observed cloud catalog includes System One decision models. They
// cannot answer /api/chat; avoid spending calls on the wrong API.
export function isChatTeacher(model){return !/^(?:clef(?:-2)?|nimble)(?::|$)/i.test(String(model||''));}
export function teacherAttemptOrder(order,{dead=new Set(),max=8}={}){
 const seen=new Set();const out=[];
 for(const m of order||[]){
  if(!m||!isChatTeacher(m)||seen.has(m)||dead.has(m))continue;
  seen.add(m);out.push(m);
  if(out.length>=Math.max(1,max))break;
 }
 return out;
}

/**
 * Scope of a teacher HTTP failure. 401 means the key itself is rejected, so
 * no model will answer and the run should stop and say so. Payment (402),
 * permission (403), missing model (404), rate limit (429) and server errors
 * can be specific to one model or plan tier, so the walk continues to the
 * next ranked teacher and the receipt records the status per model.
 */
export function teacherFailureScope(status,detail=''){
 // A generic 402 can be model-specific. An explicit account-credit message
 // is different: stop the cloud walk and use the already allowed free path.
 const accountCredit=Number(status)===402&&/add usage credits|subscribe and save|insufficient (?:usage )?credits|credits exhausted/i.test(String(detail));
 return Number(status)===401||accountCredit?'account':'model';
}

/**
 * Local SmolLM2 fallback (2026-12-19): cloud idle teachers stored 0 lessons
 * when Ollama returned 402 payment required, so teaching depended on billing.
 * Self-study already runs local smollm2:360m in Actions successfully. Idle
 * teachers now fall back to that same local teacher when the cloud cannot
 * answer for access reasons, so Zeref keeps learning either way. Cloud stays
 * preferred whenever it works.
 */
export const LOCAL_TEACHER_MODEL='smollm2:360m';
export const LOCAL_FALLBACK_STATUSES=[401,402,403,404,429];
export function isLocalFallbackStatus(status){
 return LOCAL_FALLBACK_STATUSES.includes(Number(status));
}
/**
 * Decide whether one lesson should use the local teacher. True when there is
 * no cloud key at all, or the cloud walk produced no reply and at least one
 * failure was an access/billing status. A cloud reply always wins; a pure
 * server-error or network failure does not silently switch providers.
 */
export function shouldUseLocalFallback({hasKey=true,cloudReply='',statuses=[]}={}){
 if(cloudReply)return false;
 if(!hasKey)return true;
 return (statuses||[]).some(isLocalFallbackStatus);
}

/**
 * Free models only in the fallback path (Cory, 2026-12-19): no paid APIs and
 * no billing-dependent teacher. The allowlist names each local model with
 * its verified license; anything not listed resolves back to SmolLM2-360M
 * (HuggingFaceTB/SmolLM2-360M, Apache-2.0, verified on the model card), so
 * an environment override can never point teaching at a paid model.
 */
export const FREE_LOCAL_TEACHERS={'smollm2:360m':'Apache-2.0'};
export function resolveLocalTeacher(requested){
 const model=String(requested||'').trim().toLowerCase();
 if(Object.hasOwn(FREE_LOCAL_TEACHERS,model))return {model,license:FREE_LOCAL_TEACHERS[model],free:true,requested:model};
 return {model:LOCAL_TEACHER_MODEL,license:FREE_LOCAL_TEACHERS[LOCAL_TEACHER_MODEL],free:true,requested:model||null};
}
