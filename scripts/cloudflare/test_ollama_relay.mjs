import {test} from "node:test";
import assert from "node:assert/strict";
import {DatabaseSync} from "node:sqlite";
import {handle,reserveSlot} from "./ollama-relay-core.mjs";
const origin="https://navisworld.github.io", url="https://relay.example", key="fixture-not-a-real-key-001";
function req(path="/api/chat", options={}) {
 const {method="POST",headers={},body={model:"gemma4:31b",messages:[{role:"user",content:"What is a cat?"}]}}=options;
 return new Request(url+path,{method,headers:{Origin:origin,Authorization:"Bearer "+key,"Content-Type":"application/json",...headers},body:method==="POST"?(typeof body==="string"?body:JSON.stringify(body)):undefined});
}
const no=()=>{throw Error("unexpected upstream");};
const yes=async()=>true;
const json=(data,status=200)=>Response.json(data,{status});
test("exact origin, paths, CORS methods and no cache",async()=>{
 const r=await handle(req("/api/chat",{method:"OPTIONS",headers:{"Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"authorization, content-type"}}),no,no);
 assert.equal(r.status,204);assert.equal(r.headers.get("Access-Control-Allow-Origin"),origin);assert.equal(r.headers.get("Cache-Control"),"no-store");
 for(const [path,options,code] of [["/api/chat",{headers:{Origin:"https://evil.example"}},403],["/api/tags?key=x",{method:"GET"},404],["/api/chat",{method:"GET"},405],["/api/chat",{method:"OPTIONS",headers:{"Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"cookie"}},403],["/api/chat",{headers:{Authorization:""}},401]]){
  const r=await handle(req(path,options),no,no);assert.equal(r.status,code);if(code===403&&options.headers?.Origin)assert.equal(r.headers.get("Access-Control-Allow-Origin"),null);
 }
});
test("reject oversized, private, multi-message, invalid and unsupported payloads",async()=>{
 for(const [body,code] of [
 ["x".repeat(4097),413],["{",400],[{model:"../bad model",messages:[]},403],[{model:"gemma4:31b",messages:[]},400],
 [{model:"gemma4:31b",messages:[{role:"user",content:"my password is 123"}]},400],
 [{model:"gemma4:31b",messages:[{role:"user",content:key}]},400],
 [{model:"gemma4:31b",messages:[{role:"user",content:"x".repeat(501)}]},400]])assert.equal((await handle(req("/api/chat",{body}),no,no)).status,code);
});
test("relay sends only freshly catalogued model and public prompt using request-local key",async()=>{
 const second="fixture-not-a-real-key-002";
 for(const k of [key,second]){
 const r=await handle(req("/api/chat",{headers:{Authorization:"Bearer "+k},body:{model:"gemma4:31b",messages:[{role:"user",content:"Define a cat."}],history:["secret"],options:{num_predict:999},stream:true}}),yes,async(u,i)=>{
 assert.equal(i.redirect,"manual");assert.equal(i.cache,"no-store");assert.equal(i.headers.Authorization,"Bearer "+k);
 if(u==="https://ollama.com/api/tags"){assert.equal(i.method,"GET");return json({models:[{name:"gemma4:31b"},{name:"qwen3:32b"}]});}
 assert.equal(u,"https://ollama.com/api/chat");
 const b=JSON.parse(i.body);assert.equal(b.messages.length,2);assert.equal(b.messages[1].content,"Define a cat.");assert.equal(b.stream,false);assert.equal(b.options.num_predict,128);assert.equal(b.history,undefined);
 return json({message:{content:"A cat is a mammal."}});
 });assert.equal(r.status,200);assert.equal((await r.json()).role,"TEACHER_NOT_BEAST_VOICE");
 }
});
test("catalog includes all valid exact tags, strips metadata, duplicates and key echoes",async()=>{
 const r=await handle(req("/api/tags",{method:"GET"}),yes,async(u,i)=>{assert.equal(u,"https://ollama.com/api/tags");assert.equal(i.method,"GET");return json({models:[{name:"gemma4:31b",other:key},{name:"qwen3:32b"},{model:"qwen3:32b"},{name:"dev/model:cloud"},{name:key},{name:"https://evil.example"},{name:"bad model"}]});});
 assert.deepEqual(await r.json(),{models:[{name:"gemma4:31b"},{name:"qwen3:32b"},{name:"dev/model:cloud"}]});
 let calls=[];
 const modelBody={model:"qwen3:32b",messages:[{role:"user",content:"Define a cat."}]};
 const upstream=async(u,i)=>{calls.push(u);if(u.endsWith("/tags"))return json({models:[{name:"qwen3:32b"}]});assert.equal(JSON.parse(i.body).model,"qwen3:32b");return json({message:{content:"A cat is a mammal."}})};
 assert.equal((await handle(req("/api/chat",{body:modelBody}),yes,upstream)).status,200);
 assert.equal(calls.length,2);calls=[];
 assert.equal((await handle(req("/api/chat",{body:{...modelBody,model:"gemma4"}}),yes,upstream)).status,403);
 assert.deepEqual(calls,["https://ollama.com/api/tags"]);
});
test("account errors, bounded calls, no relay retries or key echo",async()=>{
 const catalog=()=>json({models:[{name:"gemma4:31b"}]});
 const chat=fn=>(u,i)=>u.endsWith("/tags")?catalog():fn(u,i);
 for(const c of [401,402,403,404,429,302,500]){
  const r=await handle(req(),yes,chat(()=>json({error:key},c)));assert.equal(r.status,c===302||c===500?502:c);assert.ok(!(await r.text()).includes(key));
 }
 assert.equal((await handle(req(),yes,chat(()=>json({message:{content:key}})))).status,502);
 assert.equal((await handle(req(),yes,chat(()=>json({message:{content:"x".repeat(66000)}})))).status,502);
 assert.equal((await handle(req(),async()=>false,no)).status,429);
 assert.equal((await handle(req(),async()=>{throw Error("quota")},no)).status,503);
 let calls=0;assert.equal((await handle(req(),async k=>k==="tags",async()=>{calls++;return catalog()})).status,429);assert.equal(calls,1);
});
test("SQLite rolling caps: persist across caller, independent catalog, expiry",()=>{
 const db=new DatabaseSync(":memory:");db.exec("CREATE TABLE calls(kind TEXT NOT NULL, ts INTEGER NOT NULL)");
 const sql={exec(q,...args){const s=db.prepare(q);if(q.startsWith("SELECT"))return {one:()=>s.get(...args)};s.run(...args);}};
 for(let i=0;i<20;i++)assert.equal(reserveSlot(sql,"chat",1000),true);
 assert.equal(reserveSlot(sql,"chat",1000),false);
 for(let i=0;i<60;i++)assert.equal(reserveSlot(sql,"tags",1000),true);
 assert.equal(reserveSlot(sql,"tags",1000),false);
 assert.equal(reserveSlot(sql,"chat",3600999),false);
 assert.equal(reserveSlot(sql,"chat",3601000),true);
 assert.equal(reserveSlot(sql,"tags",3601000),true);
 assert.equal(reserveSlot(sql,"other",3601000),false);
 db.close();
});
