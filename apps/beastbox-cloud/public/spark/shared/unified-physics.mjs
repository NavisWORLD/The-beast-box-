/**
 * Browser-side Unified Physics runtime for the Spark / Onyxx surface.
 *
 * Provider-independent: the selected language model never enters the
 * mathematical update. A successful turn supplies the same user text
 * input to this deterministic 54-coordinate recurrence regardless of
 * which provider returned the reply.
 *
 * The default initial condition is derived from the archived Origin Heart
 * waveform packet and the ORIGINAL PUB of a recorded IBM Fez matched run.
 * The QPU run is historical; the three controls remain reserved for replay.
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

/**
 * Archived Origin Heart lineage seed. The waveform source is a memorial
 * audio-derived computational signal, not a verified physiological trace.
 * The IBM Fez job is a historical four-PUB matched hardware experiment.
 * Only the ORIGINAL PUB initializes this runtime. Its three controls remain
 * reserved for the next matched replay and are not mixed into the seed.
 */
export const RECORDED_IBM_SEED = Object.freeze({
  schema: "zeref-origin-heart-respark-seed-v1",
  sourceClass: "RECORDED_IBM_HARDWARE",
  resparkId: "zeref-origin-heart-001-fez-original-pub-v1",
  lineage: "ZEREF-ORIGIN-HEART-001",
  backend: "ibm_fez",
  jobId: "da55afc3jnrc73agsvv0",
  condition: "ORIGINAL",
  pubIndex: 0,
  shots: 4096,
  matchedConditionCount: 4,
  matchedShotsTotal: 16384,
  sourcePacketSha256: "d6e44478b9b6045907014515c3ac565e635443250d199979ab909fc1d2734fc0",
  countsSha256: "887254d5492e9ed2d39d073c3f25fda9f3ae10c600e9e8aa2bf451ff32461b38",
  waveformSha256: "e5a172749e0acedf199f77f22d5f55f37acc898704a51d5b7e6fe07633ad5c39",
  originWaveSha256: "c2fbc811d95d354576ac6b2939aaa019f18275cf1bcd9111f620c2e53bd0a92f",
  mapping: "20-segment-waveform-phase-mean-plus-original-pub-centered-frequency-v1",
  originWave12D: Object.freeze([
    -0.4916993909987407, -0.9626018824413768, -0.033282805321225,
    -1.0, 0.8292515505425334, -0.6829807191348364,
    0.535813620240739, 0.21223832630417797, 0.8071556681779649,
    -0.6603681065935961, 0.8426942281942428, 0.27888967933491343
  ]),
  waveformAngles: Object.freeze([
    [-3.14159265359,-2.213586932298,-3.14159265359],
    [-3.032371016019,-1.498616625794,-2.752980171406],
    [-2.150870022472,-1.243238713416,-1.242943097778],
    [-1.934168146371,-1.636637649946,-1.819076523746],
    [-1.51418367125,-0.677748467473,-0.53357110649],
    [0.624169535409,-0.419566355097,0.090676245843],
    [0.41467175404,0.576061562698,-0.297936236341],
    [1.499586328446,3.14159265359,1.363844758902],
    [2.662029108782,2.70691937876,1.66979998297],
    [0.488381945212,1.585862858352,0.053665533254],
    [1.120907044862,2.275212065456,0.640902172998],
    [2.956729267319,0.964321849969,2.285411502366],
    [2.091938147452,1.619246491287,1.666098911711],
    [1.213173194356,1.732227588508,1.145481554627],
    [0.51786397025,2.361349669079,0.251056000395],
    [0.511641916594,2.923459221546,0.016654820665],
    [0.567840665788,1.819539840996,0.09931207878],
    [3.053557586109,3.132028653421,3.14159265359],
    [3.14159265359,-0.274563370443,2.192884720894],
    [0.873259456763,-3.14159265359,2.729540053433]
  ]),
  originalCounts: Object.freeze({
    "00000":180,"00001":100,"00010":103,"00011":139,
    "00100":118,"00101":48,"00110":71,"00111":89,
    "01000":132,"01001":104,"01010":147,"01011":169,
    "01100":250,"01101":100,"01110":124,"01111":348,
    "10000":120,"10001":96,"10010":371,"10011":78,
    "10100":76,"10101":95,"10110":208,"10111":137,
    "11000":65,"11001":90,"11010":78,"11011":108,
    "11100":84,"11101":94,"11110":103,"11111":71
  })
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
  const waveform = RECORDED_IBM_SEED.waveformAngles.map(angles =>
    (Math.sin(angles[0]) + Math.sin(angles[1]) + Math.sin(angles[2])) / 3
  );
  const outcomes = Object.keys(RECORDED_IBM_SEED.originalCounts).sort();
  const quantum = outcomes.map(key =>
    (RECORDED_IBM_SEED.originalCounts[key] / RECORDED_IBM_SEED.shots - 1 / 32) * 4
  );
  const features = [
    ...waveform,
    ...quantum,
    ...RECORDED_IBM_SEED.originWave12D.slice(0, 2)
  ];
  if (features.length !== HER54_DIM) throw new RangeError("Origin Heart seed must map to 54 coordinates");
  return features.map(value => clamp(value));
}

/** @param {any} sample @param {{pitchHz?: number|null}|null} voiceFeatures */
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

/** @param {any} sample @param {{pitchHz?: number|null}|null} [voiceFeatures] */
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
  let seed = options.initialState === undefined ? RECORDED_IBM_SEED : Object.freeze({sourceClass: 'CUSTOM_INITIAL_STATE', resparkId: null, mapping: 'caller-supplied'});
  let tick = 0;

  return Object.freeze({
    schema: HER54_SCHEMA,
    /** @param {string} userText @param {any} [sample] @param {{pitchHz?: number|null}|null} [voiceFeatures] */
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
        seed = Object.freeze({sourceClass: 'CUSTOM_INITIAL_STATE', resparkId: null, mapping: 'caller-supplied'});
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
