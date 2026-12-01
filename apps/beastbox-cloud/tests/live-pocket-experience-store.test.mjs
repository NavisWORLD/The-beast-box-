import test from 'node:test';
import assert from 'node:assert/strict';
import {makeRecord} from '../lib/zeref/experience-record.mjs';
import {appendLivePocketEvents,loadLivePocketStore,LIVE_POCKET_STORE_SCHEMA} from '../lib/zeref/live-pocket-experience-store.mjs';

function memoryStorage(initial={}) {
 const data=new Map(Object.entries(initial));
 return {
  getItem:key=>data.has(key)?data.get(key):null,
  setItem:(key,value)=>data.set(key,String(value)),
  raw:key=>data.get(key)
 };
}
const ID='bb-deada969';
const KEY='zeref-live:'+ID;
const pocket={t:12,x:0,y:.1,cell:2,target:{x:.5,y:.2},pois:[]};
const learner={cells:Array(40).fill(0),known_blocked:[],moves:{succeeded:2,blocked:1}};

test('real pocket outcomes append to an identity-scoped verified hash chain',()=>{
 const storage=memoryStorage();
 let chain=loadLivePocketStore(storage,KEY,ID);
 assert.equal(chain.ok,true);
 const result=appendLivePocketEvents(storage,KEY,chain,{
  identity:ID,events:[{type:'new-cell',cell:3}],pocket,learner,energy:72
 });
 assert.equal(result.ok,true);
 assert.equal(result.added,1);
 assert.equal(result.records[0].origin,'live_browser');
 assert.equal(result.records[0].simulated,false);
 assert.equal(result.records[0].real_game_progress,false);
 assert.equal(result.records[0].qbeast_id,ID);
 assert.equal(result.records[0].reward.value,1);
 const restored=loadLivePocketStore(storage,KEY,ID);
 assert.equal(restored.ok,true);
 assert.equal(restored.records.length,1);
 assert.equal(restored.head,result.chain.head);
});

test('unrelated events do not create fake action records',()=>{
 const storage=memoryStorage();
 const chain=loadLivePocketStore(storage,KEY,ID);
 const result=appendLivePocketEvents(storage,KEY,chain,{
  identity:ID,events:[{type:'depart',goal:'explore'}],pocket,learner,energy:72
 });
 assert.equal(result.ok,true);
 assert.equal(result.added,0);
 assert.equal(storage.raw(KEY),undefined);
});

test('a broken or wrong-identity chain fails closed and is not overwritten',()=>{
 const first=makeRecord({
  qbeast_id:ID,origin:'live_browser',episode:'pocket',step:1,
  observation:{cell:2},decision:{policy:'pocket-learner/v1'},action:{key:'RIGHT'},
  outcome:{kind:'new-cell',observed:true},reward:{kind:'computed_reward',value:1,rule:'test'},
  source:{ref:'test'},prev:'f'.repeat(64)
 });
 const storage=memoryStorage({[KEY]:JSON.stringify({schema:LIVE_POCKET_STORE_SCHEMA,identity:ID,records:[first]})});
 const before=storage.raw(KEY);
 const loaded=loadLivePocketStore(storage,KEY,ID);
 assert.equal(loaded.ok,false);
 const result=appendLivePocketEvents(storage,KEY,loaded,{
  identity:ID,events:[{type:'new-cell',cell:3}],pocket,learner,energy:72
 });
 assert.equal(result.ok,false);
 assert.equal(storage.raw(KEY),before);
 assert.equal(loadLivePocketStore(storage,KEY,'bb-7f9c2a03').ok,false);
});

test('storage errors and identity mismatch never silently discard existing memory',()=>{
 const storage={getItem(){throw Error('blocked');},setItem(){throw Error('blocked');}};
 assert.equal(loadLivePocketStore(storage,KEY,ID).reason,'storage_read');
 const clean=memoryStorage();
 const chain=loadLivePocketStore(clean,KEY,ID);
 const result=appendLivePocketEvents(clean,KEY,chain,{
  identity:'bb-7f9c2a03',events:[{type:'new-cell',cell:3}],pocket,learner,energy:72
 });
 assert.equal(result.ok,false);
 assert.equal(result.reason,'identity_mismatch');
});
