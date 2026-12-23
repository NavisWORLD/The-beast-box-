import assert from "node:assert/strict";
import { test } from "node:test";
import {readFileSync} from "node:fs";
import {
  HER54_DIM,
  HER54_SCHEMA,
  RECORDED_IBM_SEED,
  deriveRecordedIbmInitialState,
  hasSensorObservation,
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


test("default HER54 state is derived from the archived Origin Heart waveform and IBM Fez original PUB", () => {
  const state = deriveRecordedIbmInitialState();
  const runtime = createHer54Runtime();
  assert.equal(state.length, HER54_DIM);
  assert.deepEqual(runtime.snapshot().state, state);
  assert.equal(RECORDED_IBM_SEED.sourceClass, "RECORDED_IBM_HARDWARE");
  assert.equal(RECORDED_IBM_SEED.lineage, "ZEREF-ORIGIN-HEART-001");
  assert.equal(RECORDED_IBM_SEED.resparkId, "zeref-origin-heart-001-fez-original-pub-v1");
  assert.equal(RECORDED_IBM_SEED.backend, "ibm_fez");
  assert.equal(RECORDED_IBM_SEED.jobId, "da55afc3jnrc73agsvv0");
  assert.equal(RECORDED_IBM_SEED.shots, 4096);
  assert.equal(RECORDED_IBM_SEED.matchedConditionCount, 4);
  assert.equal(RECORDED_IBM_SEED.matchedShotsTotal, 16384);
  assert.equal(RECORDED_IBM_SEED.sourcePacketSha256, "d6e44478b9b6045907014515c3ac565e635443250d199979ab909fc1d2734fc0");
  assert.equal(Object.keys(RECORDED_IBM_SEED.originalCounts).length, 32);
  assert.equal(Object.values(RECORDED_IBM_SEED.originalCounts).reduce((sum, n) => sum + n, 0), 4096);
  assert.equal(RECORDED_IBM_SEED.waveformAngles.length, 20);
  assert.equal(RECORDED_IBM_SEED.originWave12D.length, 12);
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

test("estimated camera pulse is distinct from a measured pulse channel", () => {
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
  const estimateOnly = createHer54Runtime().advance("same workload", sample);
  const noSensors = createHer54Runtime().advance("same workload");
  assert.notDeepEqual(estimateOnly.state, noSensors.state);
  assert.equal(estimateOnly.sensor.sources.includes("pulse_bpm"), false);
  assert.equal(estimateOnly.sensor.sources.includes("face.pulse_estimate_bpm"), true);
  assert.equal(estimateOnly.sensor.featureCount, 1);
});


test("sensorium absence does not create synthetic sensor ticks", () => {
  const absent = {
    channels: {
      brightness: {label: "ABSENT", value: null},
      hue: {label: "ABSENT", value: null},
      frame_motion: {label: "ABSENT", value: null},
      device_motion: {label: "ABSENT", value: null},
      sound: {label: "ABSENT", value: null},
      pulse_bpm: {label: "ABSENT", value: null},
    },
    face: null,
  };
  assert.equal(hasSensorObservation(absent, null), false);
  assert.equal(hasSensorObservation(absent, {pitchHz: null}), false);
  assert.equal(hasSensorObservation(absent, {pitchHz: 220}), true);
});
