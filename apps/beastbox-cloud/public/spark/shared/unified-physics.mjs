/**
 * Browser-side Unified Physics runtime for the Spark / Onyxx surface.
 *
 * Provider-independent: the selected language model never enters the
 * mathematical update. A successful turn supplies the same user text
 * input to this deterministic 54-coordinate recurrence regardless of
 * which provider returned the reply.
 *
 * The default initial condition is derived from recorded IBM Marrakesh
 * Bell XX and Bell ZZ measurement counts. The QPU run is historical.
 * All recurrence steps after ingestion are classical browser computation.
 *
 * State layout is X54 = X12 || X42. The sparse symmetric coupling is
 * P[i,i] = gain and P[i,i-1] = P[i,i+1] = coupling, with wraparound.
 * One tick is N' = sin(PN + b), elementwise.
 *
 * Sensorium input contains derived numeric features only. Raw audio,
 * video frames, and transcripts are never passed to this runtime.
 * Face pulse remains an estimate. Only fingertip or wearable pulse
 * channels labelled MEASURED are used as measured pulse input.
 *
 * Runtime state remains page-memory only. It does not replace the
 * durable Zeref / Onyxx identity or append-only ledger.
 * Zero em dashes.
 */

export const HER54_DIM = 54;
export const HER12_DIM = 12;
export const HER42_DIM = 42;
export const HER54_SCHEMA = "beastbox-her54-browser-runtime-v2";

export const RECORDED_IBM_SEED = Object.freeze({
  schema: "spark-beasts-public-seed-shard-v1",
  sourceClass: "RECORDED_IBM_HARDWARE",
  resparkId: "her54-respark-db4l2uclf4us73c2td10-v1",
  backend: "ibm_marrakesh",
  jobId: "db4l2uclf4us73c2td10",
  countsDigestSha256: "6b5438dc3ad1ab02cd6440822ea8fe89e1b66fa664174454c9471a65196d2910",
  totalShots: 8192,
  mapping: "cyclic-centered-pub-frequency-v1",
  pubs: Object.freeze([
    Object.freeze({
      label: "bell-xx",
      pubIndex: 1,
      shots: 4096,
      countsSha256: "8722018cf2e7c23cb09aea30072eb375dac111d6106fddc6ce27365813cf5e19",
      counts: Object.freeze({"00": 1994, "01": 27, "10": 18, "11": 2057}),
    }),
    Object.freeze({
      label: "bell-zz",
      pubIndex: 0,
      shots: 4096,
      countsSha256: "9ab6237bef9799575f9ffb557d442e8b2975839b53f7a19848e218ac14adb7b8",
      counts: Object.freeze({"00": 2057, "01": 24, "10": 35, "11": 1980}),
    }),
  ]),
});

const finite = (value, name) => {
  const number = Number(value);
  if (!Number.isFinite(number)) throw new TypeError(name + " must be finite");
  return number;
};

const clamp = (value, min = -1, max = 1) => Math.min(max, Math.max(min, value));

function hash32(text) {
  let hash = 2166136261;
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 16777619) >>> 0;
  }
  return hash >>> 0;
}

function driveVector(text) {
  const source = String(text ?? "").normalize("NFKC").slice(0, 8192);
  return Array.from({ length: HER54_DIM }, (_, index) => {
    const value = hash32(source + ":" + index) / 0xffffffff;
    return value * 2 - 1;
  });
}

export function deriveRecordedIbmInitialState() {
  const features = RECORDED_IBM_SEED.pubs.flatMap(pub =>
    ["00", "01", "10", "11"].map(outcome =>
      (pub.counts[outcome] / pub.shots - 0.25) * 2
    )
  );
  return Array.from({ length: HER54_DIM }, (_, index) => features[index % features.length]);
}

function observationFeatures(sample, voiceFeatures) {
  const values = [];
  const sources = [];
  const channels = sample?.channels && typeof sample.channels === "object" ? sample.channels : {};
  const addChannel = (name, transform = value => clamp(value * 2 - 1)) => {
    const channel = channels[name];
    if (channel?.label !== "MEASURED" || !Number.isFinite(channel.value)) return;
    const value = transform(channel.value);
    if (!Number.isFinite(value)) return;
    values.push(clamp(value));
    sources.push(name);
  };

  addChannel("brightness");
  addChannel("hue", value => Math.sin(value * Math.PI / 180));
  addChannel("frame_motion");
  addChannel("device_motion");
  addChannel("sound");
  addChannel("pulse_bpm", value => clamp((value - 125) / 95));

  const face = sample?.face?.face;
  if (face && typeof face.present === "boolean") {
    values.push(face.present ? 1 : -1);
    sources.push("face.present");
    for (const [key, value] of [
      ["face.scale", face.scale],
      ["face.x", face.x],
      ["face.y", face.y],
      ["face.blink", face.blink],
    ]) {
      if (!Number.isFinite(value)) continue;
      values.push(clamp(key === "face.scale" || key === "face.blink" ? value * 2 - 1 : value));
      sources.push(key);
    }
  }

  const estimatedPulse = sample?.face?.pulse;
  if (sample?.face?.heartbeat_label === 'ESTIMATE' && Number.isFinite(estimatedPulse?.bpm)) {
    values.push(clamp((estimatedPulse.bpm - 125) / 95));
    sources.push('face.pulse_estimate_bpm');
  }

  const pitchHz = voiceFeatures?.pitchHz;
  if (Number.isFinite(pitchHz) && pitchHz > 0) {
    const normalizedPitch = (Math.log(pitchHz) - Math.log(80)) / (Math.log(800) - Math.log(80));
    values.push(clamp(normalizedPitch * 2 - 1));
    sources.push("voice.pitch_hz");
  }

  return {values, sources};
}

export function hasSensorObservation(sample, voiceFeatures = null) {
  return observationFeatures(sample, voiceFeatures).values.length > 0;
}

function rms(values) {
  if (!values.length) return 0;
  return Math.sqrt(values.reduce((sum, value) => sum + value * value, 0) / values.length);
}

function validateState(state) {
  if (!Array.isArray(state) || state.length !== HER54_DIM) {
    throw new TypeError("HER54 state must contain exactly 54 coordinates");
  }
  return state.map((value, index) => finite(value, "state[" + index + "]"));
}

export function sparkStepScalar(n, gain, bias = 0) {
  const result = Math.sin(finite(gain, "gain") * finite(n, "n") + finite(bias, "bias"));
  if (!Number.isFinite(result) || Math.abs(result) > 1) {
    throw new RangeError("Spark scalar update escaped [-1, 1]");
  }
  return result;
}

export function sparkStepVector(state, {
  gain = 1,
  coupling = 0.02,
  bias = null,
} = {}) {
  const input = validateState(state);
  const p = finite(gain, "gain");
  const c = finite(coupling, "coupling");
  const drive = bias === null ? Array(HER54_DIM).fill(0) : validateState(bias);
  return input.map((value, index) => {
    const left = input[(index + HER54_DIM - 1) % HER54_DIM];
    const right = input[(index + 1) % HER54_DIM];
    const next = Math.sin(p * value + c * (left + right) + drive[index]);
    if (!Number.isFinite(next) || Math.abs(next) > 1) {
      throw new RangeError("Spark vector update escaped [-1, 1]");
    }
    return next;
  });
}

export function createHer54Runtime(options = {}) {
  const gain = finite(options.gain ?? 1, "gain");
  const coupling = finite(options.coupling ?? 0.02, "coupling");
  const driveAmplitude = finite(options.driveAmplitude ?? 0.01, "driveAmplitude");
  const sensorAmplitude = finite(options.sensorAmplitude ?? 0.02, "sensorAmplitude");
  if (Math.abs(driveAmplitude) > 1) throw new RangeError("driveAmplitude must be within [-1, 1]");
  if (Math.abs(sensorAmplitude) > 1) throw new RangeError("sensorAmplitude must be within [-1, 1]");
  let state = validateState(options.initialState ?? deriveRecordedIbmInitialState());
  let seed = options.initialState === undefined ? RECORDED_IBM_SEED : Object.freeze({sourceClass: 'CUSTOM_INITIAL_STATE', mapping: 'caller-supplied'});
  let tick = 0;

  return Object.freeze({
    schema: HER54_SCHEMA,
    advance(userText, sample = null, voiceFeatures = null) {
      const textDrive = driveVector(userText).map(value => value * driveAmplitude);
      const observed = observationFeatures(sample, voiceFeatures);
      const sensorDrive = Array(HER54_DIM).fill(0);
      if (observed.values.length) {
        for (let index = 0; index < HER54_DIM; index += 1) {
          sensorDrive[index] = observed.values[index % observed.values.length] * sensorAmplitude;
        }
      }
      const drive = textDrive.map((value, index) => value + sensorDrive[index]);
      state = sparkStepVector(state, {gain, coupling, bias: drive});
      tick += 1;
      const core = state.slice(0, HER12_DIM);
      const expansion = state.slice(HER12_DIM);
      const sensorFingerprint = observed.values.length
        ? hash32(observed.values.map(value => value.toFixed(6)).join(",")).toString(16).padStart(8, "0")
        : null;
      return Object.freeze({
        schema: HER54_SCHEMA,
        tick,
        dimensions: Object.freeze({core: HER12_DIM, expansion: HER42_DIM, total: HER54_DIM}),
        gain,
        coupling,
        seed,
        inputFingerprint: hash32(String(userText ?? "").normalize("NFKC").slice(0, 8192)).toString(16).padStart(8, "0"),
        sensor: Object.freeze({
          featureCount: observed.values.length,
          sources: Object.freeze(observed.sources.slice()),
          fingerprint: sensorFingerprint,
          rawMediaUsed: false,
        }),
        maxAbs: Math.max(...state.map(Math.abs)),
        rms12: rms(core),
        rms42: rms(expansion),
        state: Object.freeze(state.slice()),
      });
    },
    snapshot() {
      return Object.freeze({
        schema: HER54_SCHEMA,
        tick,
        seed,
        state: Object.freeze(state.slice()),
      });
    },
    reset(nextState) {
      if (nextState === undefined) {
        state = deriveRecordedIbmInitialState();
        seed = RECORDED_IBM_SEED;
      } else {
        state = validateState(nextState);
        seed = Object.freeze({sourceClass: 'CUSTOM_INITIAL_STATE', mapping: 'caller-supplied'});
      }
      tick = 0;
      return this.snapshot();
    },
  });
}

export const sharedHer54Runtime = createHer54Runtime();

export function attachPhysicsToTurn(result, userText, runtime = sharedHer54Runtime, sample = null, voiceFeatures = null) {
  if (!result || result.ok !== true) return result;
  return {...result, physics: runtime.advance(userText, sample, voiceFeatures)};
}
