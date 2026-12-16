import test from 'node:test';
import assert from 'node:assert/strict';
import {selectRandomModel} from '../scripts/zeref-guest-tutor-test.mjs';

test('selects from the complete live catalog without a pinned fallback', () => {
  const models = [{name: 'model-a'}, {model: 'model-b'}, {name: 'model-c'}];
  assert.equal(selectRandomModel(models, max => max - 1), 'model-c');
  assert.equal(selectRandomModel(models, () => 0), 'model-a');
});

test('deduplicates model IDs before uniform selection', () => {
  const models = [{name: 'model-a'}, {name: 'model-a'}, {name: 'model-b'}];
  assert.equal(selectRandomModel(models, max => max - 1), 'model-b');
});

test('returns null for an empty catalog and rejects invalid random indices', () => {
  assert.equal(selectRandomModel([]), null);
  assert.throws(() => selectRandomModel([{name: 'model-a'}], () => 1), RangeError);
});

test('uses the small downloadable local model as the free default', () => {
  assert.equal(selectRandomModel([{name: 'qwen2.5:0.5b'}]), 'qwen2.5:0.5b');
});
