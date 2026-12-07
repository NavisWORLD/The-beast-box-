import assert from "node:assert/strict";
import { test } from "node:test";
import {readFileSync} from "node:fs";
import {
  HER54_DIM,
  HER54_SCHEMA,
  RECORDED_IBM_SEED,
  deriveRecordedIbmInitialState,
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


test("default HER54 initial state is derived from the recorded IBM Marrakesh run", () => {
  const state = deriveRecordedIbmInitialState();
  const runtime = createHer54Runtime();
  assert.equal(state.length, HER54_DIM);
  assert.deepEqual(runtime.snapshot().state, state);
  assert.equal(RECORDED_IBM_SEED.sourceClass, "RECORDED_IBM_HARDWARE");
  assert.equal(RECORDED_IBM_SEED.resparkId, "her54-respark-db4l2uclf4us73c2td10-v1");
  assert.equal(RECORDED_IBM_SEED.backend, "ibm_marrakesh");
  assert.equal(RECORDED_IBM_SEED.jobId, "db4l2uclf4us73c2td10");
  assert.equal(RECORDED_IBM_SEED.totalShots, 8192);
  assert.deepEqual(RECORDED_IBM_SEED.pubs.map(pub => pub.pubIndex), [1, 0]);
  assert.ok(state.every(value => Number.isFinite(value) && Math.abs(value) <= 1));
});

test("consented derived voice, face, and measured channels drive the shared 54D state", () => {
  const sample = {
    channels: {
      brightness: {label: "MEASURED", value: 0.7},
      hue: {label: "MEASURED", value: 180},
      frame_motion: {label: "MEASURED", value: 0.2},
      device_motion: {label: "MEASURED", value: 0.1},
      sound: {label: "MEASURED", value: 0.35},
      pulse_bpm: {label: "MEASURED", value: 72, source: "fingertip_ppg"},
    },
    face: {
      face: {present: true, scale: 0.25, x: -0.1, y: 0.2, blink: 0.3},
      pulse: {bpm: 77, sqi: 0.5},
      heartbeat_label: "ESTIMATE",
    },
  };
  const sensed = createHer54Runtime().advance("same workload", sample, {pitchHz: 220});
  const textOnly = createHer54Runtime().advance("same workload");
  assert.notDeepEqual(sensed.state, textOnly.state);
  assert.equal(sensed.sensor.rawMediaUsed, false);
  assert.ok(sensed.sensor.sources.includes("sound"));
  assert.ok(sensed.sensor.sources.includes("voice.pitch_hz"));
  assert.ok(sensed.sensor.sources.includes("face.present"));
  assert.ok(sensed.sensor.sources.includes("face.scale"));
  assert.ok(sensed.sensor.sources.includes("pulse_bpm"));
  assert.ok(sensed.sensor.sources.includes("face.pulse_estimate_bpm"));
});

test("estimated camera pulse and absent channels are not treated as measured sensor input", () => {
  const sample = {
    channels: {
      brightness: {label: "ABSENT", value: null},
      hue: {label: "ABSENT", value: null},
      frame_motion: {label: "ABSENT", value: null},
      device_motion: {label: "ABSENT", value: null},
      sound: {label: "ABSENT", value: null},
      pulse_bpm: {label: "ABSENT", value: null},
    },
    face: {face: null, pulse: {bpm: 72, sqi: 0.6}, heartbeat_label: "ESTIMATE"},
  };
  const withEstimateOnly = createHer54Runtime().advance("same workload", sample);
  const withoutSensors = createHer54Runtime().advance("same workload");
  assert.deepEqual(withEstimateOnly.state, withoutSensors.state);
  assert.equal(withEstimateOnly.sensor.sources.includes("pulse_bpm"), false);
  assert.equal(withEstimateOnly.sensor.sources.includes("face.pulse_estimate_bpm"), true);
});


test("the HER54 seed matches the preserved IBM Marrakesh source receipt", () => {
  const receipt = JSON.parse(readFileSync(new URL("../public/spark/ibm-marrakesh-reality-probe-20261009.json", import.meta.url), "utf8"));
  assert.equal(receipt.source_class, RECORDED_IBM_SEED.sourceClass);
  assert.equal(receipt.source_backend, RECORDED_IBM_SEED.backend);
  assert.equal(receipt.source_job_id, RECORDED_IBM_SEED.jobId);
  assert.equal(receipt.source_counts_digest_sha256, RECORDED_IBM_SEED.countsDigestSha256);
  assert.equal(receipt.runs.reduce((sum, run) => sum + run.s, 0), RECORDED_IBM_SEED.totalShots);
  for (const pub of RECORDED_IBM_SEED.pubs) {
    const source = receipt.runs.find(run => run.p === pub.pubIndex);
    assert.ok(source);
    assert.equal(source.s, pub.shots);
    assert.deepEqual(
      Object.fromEntries(source.c.split(",").map(part => {
        const [key, value] = part.split(":");
        return [key, Number(value)];
      })),
      pub.counts,
    );
  }
});
