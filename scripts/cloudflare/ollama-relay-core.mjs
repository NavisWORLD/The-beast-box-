// BYOK public lesson relay. No shared key, no private context, no logging.
const ORIGIN = "https://navisworld.github.io";
const UPSTREAM = "https://ollama.com";
const MODELS = new Set(["gemma4:31b"]);
const PRIVATE = /password|api[_ -]?key|bearer token|secret key|\b(?:ghp_|github_pat_|sk-)[a-z0-9_-]{8,}|[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|https?:\/\/|-----BEGIN/i;
export const LIMITS = Object.freeze({tags:60,chat:20});
export function reserveSlot(sql,kind,now=Date.now()) {
  if (!Object.hasOwn(LIMITS,kind)) return false;
  // Single synchronous SQLite transaction in the DO caller. Only times/kinds are stored.
  sql.exec("DELETE FROM calls WHERE ts <= ?",now-3600000);
  const n=sql.exec("SELECT COUNT(*) AS n FROM calls WHERE kind = ?",kind).one().n;
  if(n>=LIMITS[kind])return false;
  sql.exec("INSERT INTO calls(kind,ts) VALUES (?,?)",kind,now);
  return true;
}
function reply(request,status,data=null,preflight=false){
  const headers={"Cache-Control":"no-store","Content-Type":"application/json","X-Content-Type-Options":"nosniff","Vary":"Origin"};
  if(request.headers.get("Origin")===ORIGIN) {
    headers["Access-Control-Allow-Origin"]=ORIGIN;
    if(preflight){headers["Access-Control-Allow-Methods"]="GET, POST, OPTIONS";headers["Access-Control-Allow-Headers"]="Authorization, Content-Type";}
  }
  return new Response(data===null?null:JSON.stringify(data),{status,headers});
}
async function boundedJSON(message,limit){
  const declared=message.headers.get("Content-Length");
  if(declared!==null && (!/^\d+$/.test(declared)||Number(declared)>limit)){await message.body?.cancel();throw RangeError("body limit");}
  if(!message.body)throw SyntaxError("empty");
  const reader=message.body.getReader();let n=0;const decoder=new TextDecoder("utf-8",{fatal:true});let data="";
  try{for(;;){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;if(n>limit){await reader.cancel();throw RangeError("body limit");}data+=decoder.decode(value,{stream:true});}return JSON.parse(data+decoder.decode());}
  finally{reader.releaseLock();}
}
export async function handle(request,reserve,call=fetch){
  const send=(status,data=null,preflight=false)=>reply(request,status,data,preflight);
  try{
    const url=new URL(request.url);
    if(request.headers.get("Origin")!==ORIGIN)return send(403,{error:"Origin denied"});
    const kind=url.pathname==="/api/tags"?"tags":url.pathname==="/api/chat"?"chat":null;
    if(!kind||url.search||url.hash)return send(404);
    const method=kind==="tags"?"GET":"POST";
    if(request.method==="OPTIONS"){
      const heads=(request.headers.get("Access-Control-Request-Headers")||"").split(",").map(x=>x.trim().toLowerCase()).filter(Boolean);
      if(request.headers.get("Access-Control-Request-Method")!==method||heads.some(x=>!["authorization","content-type"].includes(x)))return send(403);
      return send(204,null,true);
    }
    if(request.method!==method)return send(405);
    const auth=/^Bearer ([\x21-\x7e]{16,512})$/.exec(request.headers.get("Authorization")||"");
    if(!auth)return send(401,{error:"A valid BYOK bearer is required"});
    const key=auth[1];let payload;
    if(kind==="chat"){
      if(!/^application\/json(?:\s*;|$)/i.test(request.headers.get("Content-Type")||""))return send(415);
      let data;
      try{data=await boundedJSON(request,4096);}catch(e){return send(e instanceof RangeError?413:400);}
      if(!data||!MODELS.has(data.model))return send(403,{error:"Model not allowed"});
      if(!Array.isArray(data.messages)||data.messages.length!==1||data.messages[0]?.role!=="user")return send(400,{error:"One public educational question only"});
      const prompt=data.messages[0].content;
      if(typeof prompt!=="string"||!prompt.trim()||[...prompt.trim()].length>500||PRIVATE.test(prompt)||prompt.includes(key))return send(400,{error:"Question not eligible for public teaching"});
      payload={model:data.model,stream:false,options:{num_predict:128},messages:[{role:"system",content:"You are a factual teacher, not Zeref. Answer the public educational question briefly. Never request or repeat private information."},{role:"user",content:prompt.trim()}]};
    }
    // Fail closed if the global reservation is unavailable. No keys sent to the DO.
    let allowed;try{allowed=await reserve(kind);}catch{return send(503,{error:"Relay quota unavailable"});}
    if(!allowed)return send(429,{error:"Relay hourly limit"});
    const headers={Authorization:"Bearer "+key,Accept:"application/json"};
    if(payload)headers["Content-Type"]="application/json";
    const res=await call(UPSTREAM+url.pathname,{method,headers,body:payload?JSON.stringify(payload):undefined,redirect:"manual",cache:"no-store",signal:AbortSignal.timeout(25000)});
    if(res.status!==200){
      await res.body?.cancel();
      return send([401,402,403,404,429].includes(res.status)?res.status:502,{error:"Ollama teacher unavailable"});
    }
    const data=await boundedJSON(res,65536);
    if(kind==="tags"){
      const models=Array.isArray(data?.models)?data.models:[];
      return send(200,{models:models.map(m=>m?.name||m?.model).filter(m=>MODELS.has(m)).map(name=>({name}))});
    }
    const content=data?.message?.content;
    if(typeof content!=="string"||!content.trim()||content.length>4000||PRIVATE.test(content)||content.includes(key))return send(502,{error:"Teacher returned ineligible content"});
    return send(200,{message:{role:"assistant",content},done:true,role:"TEACHER_NOT_BEAST_VOICE"});
  }catch{return send(502,{error:"Relay unavailable"});}
}
