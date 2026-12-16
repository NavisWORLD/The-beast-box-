import test from 'node:test';
import assert from 'node:assert/strict';
import {buildTalkMemoryEvent,writeImmutableExperience,IDENTITY_ID} from '../scripts/zeref-talk-memory-gate.mjs';

const reply={edited:false,checkpoint_sha256:'a'.repeat(64),step:50864,release_tag:'rawrphos-native',cory:'What is 7?',zeref:'Seven is prime.',empty:false};
const env={ZEREF_TALK_EVENT_ID:'comment-123',ZEREF_TALK_SOURCE:'issue_comment',ZEREF_TALK_ISSUE:'1134',ZEREF_TALK_COMMENT_ID:'123'};

test('records a conversation as experience, not verified knowledge or training',()=>{
 const event=buildTalkMemoryEvent(reply,env);
 assert.equal(event.identity_id,IDENTITY_ID);
 assert.equal(event.classification,'experience_unverified');
 assert.equal(event.training_eligible,false);
 assert.equal(event.learning_effect,'none_claimed');
 assert.equal(event.user_text,'What is 7?');
 assert.equal(event.assistant_text,'Seven is prime.');
 assert.match(event.event_sha256,/^[a-f0-9]{64}$/);
});

test('rejects edited, empty, or unpinned responses',()=>{
 assert.throws(()=>buildTalkMemoryEvent({...reply,edited:true},env),/unedited/);
 assert.throws(()=>buildTalkMemoryEvent({...reply,empty:true,zeref:''},env),/Empty/);
 assert.throws(()=>buildTalkMemoryEvent({...reply,checkpoint_sha256:''},env),/checkpoint/);
});

test('create-only write is idempotent and refuses changed content',async()=>{
 const event=buildTalkMemoryEvent(reply,env);
 const store=new Map();let writes=0;
 const io={
  ensureContainer:async()=>{},
  getBlob:async(_cfg,name)=>store.has(name)?{text:store.get(name)}:null,
  putBlob:async(_cfg,name,body,opts)=>{assert.equal(opts.ifNoneMatch,'*');writes++;if(store.has(name))throw Error('precondition failed');store.set(name,body);}
 };
 const first=await writeImmutableExperience({},event,io);
 const second=await writeImmutableExperience({},event,io);
 assert.equal(first.status,'recorded');
 assert.equal(second.status,'already_recorded');
 assert.equal(writes,1);
 const changed=buildTalkMemoryEvent({...reply,zeref:'Changed answer.'},{...env,ZEREF_TALK_EVENT_ID:'comment-123'});
 await assert.rejects(()=>writeImmutableExperience({},changed,io),/refusing overwrite/);
});
