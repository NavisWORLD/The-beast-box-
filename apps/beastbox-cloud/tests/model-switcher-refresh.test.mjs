import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const root = new URL('../', import.meta.url);
const modelSwitcher = await readFile(new URL('components/model-switcher.tsx', root), 'utf8');
const studio = await readFile(new URL('components/studio.tsx', root), 'utf8');

test('model catalog requests are bounded and superseded requests are cancelled', () => {
  assert.match(modelSwitcher, /timeoutMs=12000/);
  assert.match(modelSwitcher, /controller\.signal,90000/);
  assert.match(modelSwitcher, /catalogRequest\.current\?\.abort\(\)/);
  assert.match(modelSwitcher, /hfRequest\.current\?\.abort\(\)/);
  assert.match(modelSwitcher, /switchRequest\.current\?\.abort\(\)/);
});

test('switching a brain updates the active label without reloading the whole Studio', () => {
  assert.match(modelSwitcher, /onSwitched\(selected,remote\)/);
  assert.doesNotMatch(modelSwitcher, /await Promise\.all\(\[refresh\(\),refreshHF\(\)\]\)/);
  assert.match(studio, /onSwitched=\{\(selected,remote\)=>\{setModel\(selected\)/);
  assert.doesNotMatch(studio, /onSwitched=\{\(\)=>void load\(\)\}/);
});
