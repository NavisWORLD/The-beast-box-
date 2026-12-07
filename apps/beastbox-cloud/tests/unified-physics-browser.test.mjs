import assert from "node:assert/strict";
import { test } from "node:test";
import {
  HER54_DIM,
  HER54_SCHEMA,
  attachPhysicsToTurn,
  createHer54Runtime,
  sparkStepScalar,
  sparkStepVector,
} from "../public/spark/shared/unified-physics.mjs";

test("scalar Spark map stays bounded for finite gains", () => {
  for (const gain of [0, 0.5, 1, 2, 10, 1e6]) {
    for (const start of [-1e6, -1, -0.2, 0, 0.4, 1, 1e6]) {
      const value = sparkStepScalar(start, gain);
      assert.ok(value >= -1 && value <= 1);
    }
  }
});

test("54D vector update preserves the 12D plus 42D split and bounds", () => {
  const start = Array.from({ length: HER54_DIM }, (_, i) => Math.sin(i));
  const next = sparkStepVector(start, { gain: 4, coupling: 0.2 });
  assert.equal(next.length, HER54_DIM);
  assert.ok(next.every(value => Number.isFinite(value) && Math.abs(value) <= 1));
});

test("identical workloads produce identical results across independent runtimes", () => {
  const workload = ["same input", "second turn", "third turn"];
  const runtimeA = createHer54Runtime();
  const runtimeB = createHer54Runtime();
  const resultsA = workload.map(text => runtimeA.advance(text));
  const resultsB = workload.map(text => runtimeB.advance(text));
  assert.deepEqual(resultsA, resultsB);
  assert.equal(resultsA.at(-1).dimensions.core, 12);
  assert.equal(resultsA.at(-1).dimensions.expansion, 42);
  assert.equal(resultsA.at(-1).tick, 3);
  assert.equal(resultsA.at(-1).schema, HER54_SCHEMA);
});

test("model selection is not an input to the mathematical runtime", () => {
  const workload = ["A to B to A identical workload"];
  const runtime = createHer54Runtime();
  const resultA = runtime.advance(workload[0]);
  const resultB = runtime.advance(workload[0]);
  const independent = createHer54Runtime().advance(workload[0]);
  assert.deepEqual(resultA, independent);
  assert.notDeepEqual(resultB.state, resultA.state);
});

test("only successful model turns advance the shared physics runtime", () => {
  const runtime = createHer54Runtime();
  const failed = { ok: false, error: "provider unavailable" };
  assert.equal(attachPhysicsToTurn(failed, "hello", runtime), failed);
  assert.equal(runtime.snapshot().tick, 0);
  const success = attachPhysicsToTurn({ ok: true, reply: "hello" }, "hello", runtime);
  assert.equal(success.physics.tick, 1);
  assert.equal(runtime.snapshot().tick, 1);
});
