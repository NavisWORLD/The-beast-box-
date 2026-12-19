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
export function teacherAttemptOrder(order,{dead=new Set(),max=8}={}){
 const seen=new Set();const out=[];
 for(const m of order||[]){
  if(!m||seen.has(m)||dead.has(m))continue;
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
export function teacherFailureScope(status){
 return Number(status)===401?'account':'model';
}
