import test from 'node:test';
import assert from 'node:assert/strict';
import {genesisState,stepDiary,verifyChain} from '../lib/zeref/zeref-diary.mjs';
import {diaryGardenEntry,publicGardenVault,PRINCIPLES} from '../lib/zeref/memory-garden.mjs';
test('CST Garden adds one new diary receipt; preserves existing hashes and projection',()=>{
 const pin={training_steps:61104,checkpoint_sha256:'a'.repeat(64),promotion:{release_tag:'zeref-006-cycle-134-aaaaaaaaaaaa',ledger_accounting:{S_taught:9,S_lived:1}}};
 const initial=genesisState(),first=stepDiary(initial,{now:'2027-01-01T00:00:00Z'});
 const oldHash=first.entry.hash;
 const second=stepDiary(first.state,{now:'2027-01-01T00:30:00Z',thought:{text:'PRIVATE FIXTURE',by:'fixture'}});
 const result=diaryGardenEntry({...second,entries:[first.entry],pin});
 assert.equal(first.entry.hash,oldHash);
 assert.equal(result.entry.prev_hash,oldHash);
 assert.deepEqual(result.entry.thought,second.entry.thought);
 const {last_entry_hash:_,...after}=result.state,{last_entry_hash:__,...before}=second.state;
 assert.deepEqual(after,before);
 assert.equal(verifyChain([first.entry,result.entry],initial.identity).ok,true);
 assert.equal(result.entry.memory_garden.starterPrinciples.principles.length,PRINCIPLES.length);
 assert.ok(Math.abs(Object.values(result.entry.memory_garden.probabilities).reduce((s,v)=>s+v,0)-1)<1e-10);
 const vault=publicGardenVault({...result,entries:[first.entry,result.entry],pin,reading:[{chosen_by:'zeref-chooses',kind:'gutenberg',sha256:'b'.repeat(64),reason:'PRIVATE REASON'}]});
 assert.equal(vault.manifest.head,result.entry.hash);
 assert.equal(Object.keys(vault.files).length,7);
 for(const text of Object.values(vault.files)){assert.match(text,/pin: 61104/);assert.match(text,/cycle: 134/);assert.ok(!text.includes('PRIVATE'));}
 assert.match(vault.files['Reading.md'],/bbbbbbbb/);
 const promoted=publicGardenVault({...result,entries:[first.entry,result.entry],pin:{...pin,training_steps:61424,promotion:{...pin.promotion,release_tag:'zeref-006-cycle-135-aaaaaaaaaaaa'}}});
 assert.equal(promoted.manifest.head,vault.manifest.head);assert.equal(promoted.manifest.pin,61424);
 assert.throws(()=>publicGardenVault({...result,entries:[{...first.entry,xp:0},result.entry],pin}));
 console.log('CST_PUBLIC_GARDEN '+JSON.stringify({tick:result.entry.tick,skill:result.entry.memory_garden.skill,probabilities:result.entry.memory_garden.probabilities,files:Object.keys(vault.files),chainVerified:true,existingStateExact:true,privateFixtureExcluded:true,promotionMirrorHeadUnchanged:true}));
});
