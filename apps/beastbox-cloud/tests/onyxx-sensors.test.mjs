import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';
import {
  analyzeFrame, analyzeAudio,
  getOptIn, setSightOptIn, setSoundOptIn, optInReceipt,
  summarizeSight, summarizeSound, labelDerivedWorldLight,
  summarizePerception, buildOnyxxSummary, isNumericOnyxxSummary,
} from '../lib/companion/onyxx-sensors.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, '../lib/companion/onyxx-sensors.mjs'), 'utf8');

/** Minimal localStorage stand-in for node tests. */
function fakeStore() {
  const data = {};
  return {
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => { data[k] = String(v); },
  };
}

const FRAME = {brightness: 0.72, hue: 140, motion: 0.06, gazeX: 0.2, gazeY: -0.1};
const AUDIO = {loudness: 0.45, pitchHz: 220};
const WORLD = {brightness: 0.8, band: 'bright', trend: 'rising', feeling: 'joy', event: null, hue_family: 'blue', sun_elev: 0.5, day_weight: 0.9};

test('both toggles default off and off sends nothing', () => {
  const store = fakeStore();
  assert.deepEqual(getOptIn(store), {sight: false, sound: false});
  const s = buildOnyxxSummary({sightAnalysis: FRAME, soundAnalysis: AUDIO, worldLight: WORLD, optIn: getOptIn(store)});
  assert.equal(s.sight, null);
  assert.equal(s.sound, null);
  assert.equal(s.world.brightness, 0.8);
  assert.equal(s.world.label, 'DERIVED');
  assert.ok(isNumericOnyxxSummary(s));
});

test('sight on only sends sight, sound stays null', () => {
  const store = fakeStore();
  setSightOptIn(true, store);
  assert.deepEqual(getOptIn(store), {sight: true, sound: false});
  const s = buildOnyxxSummary({sightAnalysis: FRAME, soundAnalysis: AUDIO, optIn: getOptIn(store)});
  assert.equal(s.sight.label, 'MEASURED');
  assert.equal(s.sight.brightness, 0.72);
  assert.equal(s.sound, null);
  assert.ok(isNumericOnyxxSummary(s));
});

test('sound on only sends sound, sight stays null', () => {
  const store = fakeStore();
  setSoundOptIn(true, store);
  const s = buildOnyxxSummary({sightAnalysis: FRAME, soundAnalysis: AUDIO, optIn: getOptIn(store)});
  assert.equal(s.sight, null);
  assert.equal(s.sound.label, 'MEASURED');
  assert.equal(s.sound.pitchHz, 220);
  assert.ok(isNumericOnyxxSummary(s));
});

test('opt-in receipt round-trips and seq grows', () => {
  const store = fakeStore();
  const r0 = optInReceipt(store);
  assert.equal(r0.sight, false);
  assert.equal(r0.seq, 0);
  const r1 = setSightOptIn(true, store);
  assert.equal(r1.sight, true);
  assert.equal(r1.seq, 1);
  const r2 = setSoundOptIn(true, store);
  assert.equal(r2.seq, 2);
  assert.deepEqual(optInReceipt(store), r2);
});

test('turning a toggle off stops that channel', () => {
  const store = fakeStore();
  setSightOptIn(true, store);
  setSightOptIn(false, store);
  const s = buildOnyxxSummary({sightAnalysis: FRAME, optIn: getOptIn(store)});
  assert.equal(s.sight, null);
});

test('numbers only: no image or audio payload survives', () => {
  const store = fakeStore();
  setSightOptIn(true, store);
  setSoundOptIn(true, store);
  const s = buildOnyxxSummary({sightAnalysis: {...FRAME, image: 'data:image/png;base64,xx'}, soundAnalysis: {...AUDIO, audio: [0, 1]}, optIn: getOptIn(store)});
  assert.ok(isNumericOnyxxSummary(s));
  assert.equal('image' in s.sight, false);
  assert.equal('audio' in s.sound, false);
  const bad = {...s, sight: {...s.sight, image: 'x'}};
  assert.equal(isNumericOnyxxSummary(bad), false);
  const bad2 = {...s, sight: {...s.sight, brightness: 'bright'}};
  assert.equal(isNumericOnyxxSummary(bad2), false);
});

test('MEASURED for device data, DERIVED for engine sky', () => {
  const store = fakeStore();
  setSightOptIn(true, store);
  const s = buildOnyxxSummary({sightAnalysis: FRAME, worldLight: WORLD, optIn: getOptIn(store)});
  assert.equal(s.sight.label, 'MEASURED');
  assert.equal(s.world.label, 'DERIVED');
  assert.equal('band' in s.world, false);
  assert.equal('feeling' in s.world, false);
});

test('real analyzers feed the summaries', () => {
  const store = fakeStore();
  setSightOptIn(true, store);
  setSoundOptIn(true, store);
  const w = 4, h = 2;
  const dark = new Uint8ClampedArray(w * h * 4).fill(0);
  const bright = new Uint8ClampedArray(w * h * 4).fill(255);
  const f0 = analyzeFrame(dark, null, w, h);
  const f1 = analyzeFrame(bright, f0.gray, w, h);
  const sr = 8000, buf = new Float32Array(2048).map((_, i) => 0.5 * Math.sin(2 * Math.PI * 200 * i / sr));
  const a = analyzeAudio(buf, sr);
  const s = buildOnyxxSummary({sightAnalysis: f1, soundAnalysis: a, optIn: getOptIn(store)});
  assert.equal(s.sight.brightness, 1);
  assert.equal(s.sight.motion, 1);
  assert.ok(s.sound.loudness > 0.5);
  assert.ok(Math.abs(s.sound.pitchHz - 200) < 15);
  assert.ok(isNumericOnyxxSummary(s));
});

test('summarizePerception splits one experience record', () => {
  const store = fakeStore();
  setSightOptIn(true, store);
  const p = {brightness: 0.5, hue: 90, motion: 0.1, gazeX: 0, gazeY: 0, loudness: 0.3, pitchHz: 180};
  const out = summarizePerception(p, getOptIn(store));
  assert.equal(out.sight.brightness, 0.5);
  assert.equal(out.sound, null);
});

test('no Math.random anywhere in sense code', () => {
  assert.equal(source.includes('Math.random'), false);
  assert.equal(source.includes('getUserMedia'), false);
});
