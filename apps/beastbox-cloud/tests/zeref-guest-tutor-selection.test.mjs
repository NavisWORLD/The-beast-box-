import test from 'node:test';
import assert from 'node:assert/strict';
import {selectRandomModel, evaluateTutorResponse} from '../scripts/zeref-guest-tutor-test.mjs';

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

test('rejects the inaccurate guest lesson that confuses boundedness with convergence', () => {
  const result = evaluateTutorResponse('Boundedness means lim N_t = L. The contraction inequality is invalid.');
  assert.equal(result.accepted, false);
  assert.ok(result.missing.length > 0);
});

test('accepts a lesson that covers the verified derivative and nonconvergence cases', () => {
  const response = [
    'Sine maps every state into [-1, 1], so the recurrence is bounded.',
    'The derivative is p cos(p N + b), whose absolute value is at most |p|.',
    'For fixed b and p < 1, this is a contraction.',
    'At p = 1 there is no strict global contraction guarantee.',
    'At p > 1 there is no global contraction guarantee.',
    'For varying b_t, let p = 0 and alternate b_t between pi/2 and -pi/2. Then N alternates between 1 and -1 and is not convergent.'
  ].join(' ');
  const result = evaluateTutorResponse(response);
  assert.equal(result.accepted, true, JSON.stringify(result));
});
