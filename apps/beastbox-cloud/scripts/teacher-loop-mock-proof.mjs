import assert from 'node:assert/strict';
import {mkdirSync,writeFileSync} from 'node:fs';

process.env.ZEREFS_TEACHERS='mock-only-not-a-real-token';
process.env.AZURE_STORAGE_CONTAINER_SAS_URL='https://storage.test/beastbox?sv=mock&sig=mock';
process.env.AZURE_STORAGE_CONNECTION_STRING='';
process.env.IDLE_TEACHER_CAP='1';

const writes=[];
const blobs=new Map();
globalThis.fetch=async(input,options={})=>{
 const url=new URL(String(input));
 if(url.hostname==='ollama.com'&&url.pathname==='/api/tags'){
  return new Response(JSON.stringify({models:[{name:'gpt-oss:20b'}]}),{status:200,headers:{'content-type':'application/json'}});
 }
 if(url.hostname==='ollama.com'&&url.pathname==='/api/chat'){
  return new Response(JSON.stringify({message:{content:'The Moon reflects sunlight. It does not make its own light.'}}),{status:200,headers:{'content-type':'application/json'}});
 }
 if(url.hostname==='storage.test'){
  const name=decodeURIComponent(url.pathname.replace(/^\\/beastbox\\//,''));
  if(options.method==='GET'){
   const item=blobs.get(name);
   return item?new Response(item.body,{status:200,headers:{etag:item.etag}}):new Response('',{status:404});
  }
  if(options.method==='PUT'){
   const body=String(options.body||'');
   writes.push({name,body});
   blobs.set(name,{body,etag:'"mock-etag"'});
   return new Response('',{status:201,headers:{etag:'"mock-etag"'}});
  }
 }
 throw new Error('Unexpected network request in offline teacher proof: '+url.hostname+url.pathname);
};

const logs=[];
const originalLog=console.log;
console.log=(...args)=>logs.push(args.join(' '));
try {
 await import('./idle-teacher-lessons.mjs?offline-proof');
} finally {
 console.log=originalLog;
}

const summaryLine=[...logs].reverse().find(line=>line.startsWith('{'));
assert.ok(summaryLine,'teacher loop must emit a JSON summary');
const summary=JSON.parse(summaryLine);
assert.equal(summary.attempted,1);
assert.equal(summary.stored,1);
assert.equal(summary.lessons_stored,1);
assert.equal(summary.lesson_store_failures,0);
assert.equal(summary.no_teacher_reply,0);
assert.equal(writes.length,2,'expected approved-pair write and Zeref lesson write');

const pairWrite=writes.find(row=>row.name.startsWith('teacher-distill/approved/'));
const lessonWrite=writes.find(row=>row.name.startsWith('beasts/bb-deada969/lessons/'));
assert.ok(pairWrite,'approved teacher pair must be persisted');
assert.ok(lessonWrite,'lesson must be persisted in canonical Zeref folder');
const pair=JSON.parse(pairWrite.body);
const lesson=JSON.parse(lessonWrite.body);
assert.equal(pair.role,'TEACHER_NOT_BEAST_VOICE');
assert.equal(pair.consent,'generated-no-visitor-data');
assert.equal(lesson.beast_id,'bb-deada969');
assert.equal(lesson.kind,'APPROVED_TEACHER_LESSON');
assert.equal(lesson.teacher_is_not_zeref_voice,true);
assert.equal(lesson.prompt,pair.prompt);
assert.equal(lesson.teacher_reply,pair.teacher_reply);

const receipt={
 schema:'beastbox-teacher-loop-offline-proof/v1',
 status:'PASSED',
 mode:'offline-mocked-provider-and-blob-http',
 provider_calls:{tags:1,chat:1},
 blob_writes:writes.map(row=>row.name),
 summary,
 real_ollama_calls:0,
 real_azure_writes:0,
 training_or_pin_changes:0,
 note:'Proves teacher routing, response screening, approved-pair persistence, and Zeref lesson-store code path. Does not claim live provider or Azure connectivity.'
};
mkdirSync('build/teacher-loop-proof',{recursive:true});
writeFileSync('build/teacher-loop-proof/receipt.json',JSON.stringify(receipt,null,2)+'\\n');
originalLog(JSON.stringify(receipt));
