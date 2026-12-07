/**
 * Browser-side Unified Physics runtime for the Spark / Onyxx surface.
 *
 * Provider-independent: the selected language model never enters the
 * mathematical update. A successful turn supplies the same user text
 * input to this deterministic 54-coordinate recurrence regardless of
 * whether the reply came from RAWRPHOS, Ollama, Hugging Face, or Brain Bay.
 *
 * State layout is X54 = X12 || X42. The sparse symmetric coupling is
 * P[i,i] = gain and P[i,i-1] = P[i,i+1] = coupling, with wraparound.
 * One tick is N' = sin(PN + b), elementwise, where b is a bounded,
 * deterministic text-derived drive. This is a browser runtime
 * implementation, not a claim that remote model inference runs locally.
 *
 * Runtime state is page-memory only in this first integration. It does
 * not overwrite or replace the durable Zeref / Onyxx identity or ledger.
 * Zero em dashes.
 */

export const HER54_DIM = 54;
export const HER12_DIM = 12;
export const HER42_DIM = 42;
export const HER54_SCHEMA = "beastbox-her54-browser-runtime-v1";

const finite = (value, name) => {
  const number = Number(value);
  if (!Number.isFinite(number)) throw new TypeError(name + " must be finite");
  return number;
};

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
    return (value * 2 - 1);
  });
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
  if (Math.abs(driveAmplitude) > 1) throw new RangeError("driveAmplitude must be within [-1, 1]");
  let state = validateState(options.initialState ?? Array(HER54_DIM).fill(0));
  let tick = 0;

  return Object.freeze({
    schema: HER54_SCHEMA,
    advance(userText) {
      const drive = driveVector(userText).map(value => value * driveAmplitude);
      state = sparkStepVector(state, { gain, coupling, bias: drive });
      tick += 1;
      const core = state.slice(0, HER12_DIM);
      const expansion = state.slice(HER12_DIM);
      return Object.freeze({
        schema: HER54_SCHEMA,
        tick,
        dimensions: Object.freeze({ core: HER12_DIM, expansion: HER42_DIM, total: HER54_DIM }),
        gain,
        coupling,
        inputFingerprint: hash32(String(userText ?? "").normalize("NFKC").slice(0, 8192)).toString(16).padStart(8, "0"),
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
        state: Object.freeze(state.slice()),
      });
    },
    reset(nextState = Array(HER54_DIM).fill(0)) {
      state = validateState(nextState);
      tick = 0;
      return this.snapshot();
    },
  });
}

const browserRuntime = createHer54Runtime();

/**
 * Attach one provider-independent HER54 step to a verified model turn.
 * Failed provider requests must not advance the physics runtime.
 */
export function attachPhysicsToTurn(result, userText, runtime = browserRuntime) {
  if (!result || result.ok !== true) return result;
  return { ...result, physics: runtime.advance(userText) };
}
