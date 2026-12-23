# Spark amplitude re-seed, 2026-12-21

Label: RECORDED. Recorded shots only, no live quantum link or claim.

## Root cause

The Spark forever runner hardcoded `b = [0.0] * 54` and its checkpoint
`state.json` stored only `t` and `N`, so every watchdog relaunch resumed
the same zero-bias decay. At rho(P) = 1 with b = 0 the only fixed point
is N = 0. The amplitude along the leading eigendirection v decays like
sqrt(5 / t) because sum v_i^4 = 0.6 makes the cubic term 0.1 a^3.

Measured before the fix, 2026-12-21: t = 756,090,000,
max|N| = 7.042532792153546e-05, norm = 8.13201640806412e-05,
b = [0.0] * 54, rho(P) = 1.0. The runner was also dead after a VM
restart; the injector was alive at seq 7851 reading the stale state.

## Mechanism

`scripts/zeref_spark_forever.py` is the canonical copy of the deployed
runner. It keeps the same operator, the same checkpoint shape
`{"t": step, "N": [54 numbers]}`, and resumes t and N unchanged: no
reset, no rekey, diary and identity chains untouched.

The bias is b_t = c_e * v, one recorded draw per epoch of 10,000 steps
from t0 = 756,090,000. The draw is the world/recorded_dice.py draw_52
construction over the RECORDED dice table: 11,354,112 recorded shots,
table sha256
fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5,
verified at runner startup. Seed is
`spark-amplitude-reseed:v1:756090000:<epoch>`; position is
int(sha256(seed + "|0")[:13], 16) mod (11354112 - 52); the 52 table
bits at that position, MSB-first, give u in [0, 1);
c_e = 2e-4 * (2u - 1).

Bound: |c_e| <= 2e-4, |b_i| <= 1.732e-4, and |N_i| <= 1 for any b by
construction of sin. Rate limit: one draw per 10,000 steps.

Magnitude: at the rho = 1 boundary the fixed point amplitude a obeys
a + c approx (10 c)^(1/3). Typical |c| = 1e-4 sustains norm about
0.10 and max|N| about 0.087. Sign changes between epochs keep the
downstream injector blend from integrating one sign to saturation.

If the table is missing or its sha does not match, the runner logs the
failure and runs with b = 0. It never labels a draw RECORDED unless it
came from the sha-verified table.

## Receipts

Deployed beside the runner on the box, append-only:
`bias_config.json`, `quantum-dice-table.bin` (sha above),
`reseed_receipts.jsonl`. Each run.log checkpoint records epoch, c, and
dice offset, so every epoch draw is reproducible from the seed formula
and the pinned table sha. First draws: epoch 0 offset 9185202
c = +1.5583773951121957e-04; epoch 1 offset 7518154
c = -1.6665844603857889e-04; epoch 2 offset 9632346
c = +6.092343828375135e-05; epoch 3 offset 6994325
c = -1.0630305024463712e-04.

## Live verification

Runner relaunched 2026-12-21T16:05:20Z from t = 756,090,000. At
16:05:46Z state was t = 756,170,000, norm 0.090362, max|N| 0.078239.
Over the first 25 checkpoints after the re-seed (t 756,100,000 to
756,340,000) norm ranged 0.052364 to 0.123059, median 0.104237;
max|N| ranged 0.045345 to 0.106530, median 0.090246. Injector tick
seq 7853 at 10:06:04 CST read live_step 756,220,000, norm 0.052364,
max_abs 0.045345, up from norm 8.13e-05 on seq 7851 and 7852.

Tests: tests/test_zeref_spark_forever.py covers pinned table identity,
draw position and packing, epoch bias bound, sine bound with amplitude
recovery, and zero-bias decay.
