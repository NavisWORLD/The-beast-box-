# CHSH bounded guard, 2026-12-20

Cory delegation, verbatim: "It will work just gotta find the fix using my math lol but you pick".
Emeth picked: approve the 10800-second instance for CHSH under Cory bounded math.

## The math

Bounded spend, unbounded record. Rate limit yes, lifetime record never deleted.

- Spend bound: one CHSH job per UTC day, server-enforced max_execution_time 20 QPU seconds.
- Instance acceptance: limit, consumed and remaining must all be read from the IBM
  preflight receipt. Unknown, missing, non-finite or inconsistent numbers fail closed.
- Fit rule: consumed + 20 <= limit and remaining >= 20, checked before submission.
- Exactly once: date job tag plus append-only date ledger. A second same-day result
  is skipped, never replacing the recorded entry. Reruns recover, never resubmit.
- Record: completed results are labelled RECORDED IBM hardware with the job ID.
  No live quantum link is claimed. The record is never deleted.

## Why

Run 50663722036 failed pre-submission with 0 QPU seconds used because the old guard
accepted only a confirmed 600-second Open Plan limit. Preflight 50669998472 read
limit 10800, consumed 0, remaining 10800. The instance is large; the spend is not.
The bound that protects Cory is the 20-second daily cap, not the instance size.

The default preflight guard for every other caller is unchanged: 600 seconds only.
Only the CHSH daily referee passes the explicit bounded daily cap.
