import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const root=new URL('../',import.meta.url);
const workshop=readFileSync(new URL('components/brain-bay-workshop.tsx',root),'utf8');
const styles=readFileSync(new URL('components/brain-bay-workshop.module.css',root),'utf8');

test('Brain Bay mounts the real conversation inline instead of opening the global overlay',()=>{
  assert.match(workshop,/<BeastTalkPanel surface="panel" compact/);
  assert.match(workshop,/data-brain-bay-inline-chat="true"/);
  assert.doesNotMatch(workshop,/beastbox:open-chat/);
});

test('Brain Bay keeps the same Beast identity and visual state while switching brains',()=>{
  assert.match(workshop,/beastIdentity\(beast\)/);
  assert.match(workshop,/visualStateFromBeast\(beast\)/);
  assert.match(workshop,/PixelBeast genome=\{beast\.genome\}/);
  assert.match(workshop,/Keep your Beast/);
});

test('Brain Bay cosmic revamp includes responsive and reduced-motion styling',()=>{
  assert.match(styles,/radial-gradient/);
  assert.match(styles,/@media\(max-width:760px\)/);
  assert.match(styles,/@media\(max-width:520px\)/);
  assert.match(styles,/@media\(prefers-reduced-motion:reduce\)/);
});
