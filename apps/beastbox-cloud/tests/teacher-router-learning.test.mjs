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
