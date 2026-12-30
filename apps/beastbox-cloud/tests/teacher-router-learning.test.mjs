import test from 'node:test';
import assert from 'node:assert/strict';
import {messageKind,pickTeachers} from '../lib/companion/teacher-router.mjs';

test('lesson and study prompts are classified as learning before generic reasoning',()=>{
 assert.equal(messageKind('Teach Zeref a lesson about the sine recurrence.'),'learning');
 assert.equal(messageKind('Explain why boundedness does not imply convergence.'),'learning');
 assert.equal(messageKind('What is 7 * 8?'),'reasoning');
});

test('SmolLM2 360M is the deterministic first teacher for learning tasks',()=>{
 const models=['qwen3:8b','gpt-oss:20b','smollm2:360m','llama3.2:3b'];
 const result=pickTeachers('Teach Zeref a lesson about contraction mappings.',models,{
  fallback:'gpt-oss:20b',
  random:()=>0
 });
 assert.equal(result.kind,'learning');
 assert.equal(result.order[0],'smollm2:360m');
 assert.equal(result.explored,false);
});

test('learning falls back cleanly when SmolLM2 is absent',()=>{
 const result=pickTeachers('Teach Zeref a lesson about fixed points.',['qwen3:8b','gpt-oss:20b'],{
  fallback:'gpt-oss:20b'
 });
 assert.equal(result.kind,'learning');
 assert.equal(result.order[0],'qwen3:8b');
 assert.ok(result.order.includes('gpt-oss:20b'));
});

test('preferred model allowlist remains respected for learning',()=>{
 const result=pickTeachers('Teach a lesson.',['smollm2:360m','qwen3:8b'],{
  preferred:'qwen3:8b',
  fallback:'gpt-oss:20b'
 });
 assert.equal(result.order[0],'qwen3:8b');
});

test('other SmolLM sizes do not masquerade as the 360M teacher',()=>{
 const models=['smollm2:1.7b','smollm:135m','qwen3:8b','gpt-oss:20b'];
 const result=pickTeachers('Teach Zeref a lesson about recurrence.',models,{
  fallback:'gpt-oss:20b',
  random:()=>0
 });
 assert.equal(result.order[0],'qwen3:8b');
 assert.ok(!result.order.includes('smollm2:360m'));
});

test('every idle-teacher prompt is explicitly routed as a learning task',()=>{
 const forms=[
  'What is the moon?',
  'Explain water to a curious little creature in two sentences.',
  'Why does gravity matter?',
  'Say something kind about friendship.',
  'How does light work?',
  'Tell me one fun fact about stars.'
 ];
 for(const form of forms){
  assert.equal(messageKind('Teach Zeref: '+form),'learning',form);
 }
});

import {teacherAttemptOrder,teacherFailureScope} from '../lib/companion/teacher-router.mjs';

test('attempt order walks past dead models so the fallback is reachable',()=>{
 const order=['qwen3-coder:480b','qwen3-vl:235b','qwen3-next:80b','gpt-oss:20b'];
 const dead=new Set(['qwen3-coder:480b','qwen3-vl:235b','qwen3-next:80b']);
 assert.deepEqual(teacherAttemptOrder(order,{dead}),['gpt-oss:20b']);
});

test('attempt order dedupes and stays bounded per lesson',()=>{
 const order=['a','a','b','c','d','e','f','g','h','i'];
 assert.deepEqual(teacherAttemptOrder(order,{max:3}),['a','b','c']);
 assert.deepEqual(teacherAttemptOrder([],{}),[]);
 assert.deepEqual(teacherAttemptOrder(null,{}),[]);
});

test('a rejected key stops the whole teacher run; a generic model status does not',()=>{
 assert.equal(teacherFailureScope(401),'account');
 for(const status of [402,403,404,429,500,503])assert.equal(teacherFailureScope(status),'model',String(status));
});

import {LOCAL_TEACHER_MODEL,isLocalFallbackStatus,shouldUseLocalFallback} from '../lib/companion/teacher-router.mjs';

test('local fallback teacher is the same SmolLM2 360M self-study uses',()=>{
 assert.equal(LOCAL_TEACHER_MODEL,'smollm2:360m');
});

test('access and billing failures trigger local fallback, server errors do not',()=>{
 for(const status of [401,402,403,404,429])assert.equal(isLocalFallbackStatus(status),true,String(status));
 for(const status of [200,400,500,503,'network','empty_reply'])assert.equal(isLocalFallbackStatus(status),false,String(status));
});

test('cloud reply always wins over local fallback',()=>{
 assert.equal(shouldUseLocalFallback({hasKey:true,cloudReply:'The moon reflects sunlight.',statuses:[402]}),false);
});

test('missing secret or billing failure with no cloud reply uses local teacher',()=>{
 assert.equal(shouldUseLocalFallback({hasKey:false}),true);
 assert.equal(shouldUseLocalFallback({hasKey:true,cloudReply:'',statuses:[402,402,400]}),true);
 assert.equal(shouldUseLocalFallback({hasKey:true,cloudReply:'',statuses:[500,'network']}),false);
 assert.equal(shouldUseLocalFallback({hasKey:true,cloudReply:'',statuses:[]}),false);
});

import {FREE_LOCAL_TEACHERS,resolveLocalTeacher} from '../lib/companion/teacher-router.mjs';

test('local fallback is free models only with verified license',()=>{
 assert.deepEqual(FREE_LOCAL_TEACHERS,{'smollm2:360m':'Apache-2.0'});
 assert.deepEqual(resolveLocalTeacher('smollm2:360m'),{model:'smollm2:360m',license:'Apache-2.0',free:true,requested:'smollm2:360m'});
 assert.equal(resolveLocalTeacher('').model,'smollm2:360m');
});

test('paid or unknown local model overrides resolve back to free SmolLM2',()=>{
 for(const bad of ['gpt-oss:120b-cloud','some-paid-api','smollm2:1.7b']){
  const r=resolveLocalTeacher(bad);
  assert.equal(r.model,'smollm2:360m',bad);
  assert.equal(r.license,'Apache-2.0',bad);
  assert.equal(r.free,true,bad);
 }
});

// Observed 2026-12-30 cloud route errors: System One model mismatch and
// explicit account payment block. No paid retry is needed for that account.
assert.deepEqual(teacherAttemptOrder(['clef-2:35b-a3b','clef:27b','nimble','gemma4:31b','gpt-oss:20b']),['gemma4:31b','gpt-oss:20b']);
assert.equal(teacherFailureScope(402,'Add usage credits or subscribe and save up to 66%'),'account');
assert.equal(teacherFailureScope(402,''),'model');
assert.equal(teacherFailureScope(402,'model requires a higher plan'),'model');
