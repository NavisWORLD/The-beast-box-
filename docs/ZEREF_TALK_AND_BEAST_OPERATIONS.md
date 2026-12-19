# Zeref Talk and Beast Operations

This document separates the user-facing talk path, guest tutoring, and the experimental learning pipeline. A successful workflow is not by itself proof that all three paths are working.

## 1. Talk to Zeref

- Entry point: GitHub issue #1134, which carries the `talk-to-zeref` label.
- Trigger: an owner-authored issue comment.
- Runtime: `.github/workflows/talk-to-zeref.yml`.
- Identity source: the pinned RAWRPHOS release and its verified asset hash.
- Output: the workflow posts the pinned checkpoint's reply to the issue.
- Boundary: this is a local pinned-checkpoint response. It does not call a guest model, update weights, or prove the autonomous learning loop ran.

Use the issue thread for conversation:
https://github.com/NavisWORLD/The-beast-box-/issues/1134

## 2. Guest tutor test

- Workflow: `.github/workflows/zeref-guest-tutor-test.yml`.
- Credential: repository secret `ZEREFS_TEACHERS`.
- Discovery: query the authenticated Ollama model catalog at runtime.
- Selection: choose one model uniformly at random from the unique model IDs returned by that live catalog. No preferred-model list or pinned fallback is used.
- Request: send the bounded mathematics tutoring prompt to that selected model once.
- Evidence: record provider, catalog size, selected model ID, HTTP statuses, response or exact blocker, timestamp, and a machine-readable JSON artifact.
- Safety: this is a teacher-only call. It does not alter Zeref's identity, pinned weights, checkpoints, historical diary, or production state.

Run it after the workflow is available on the default branch:
1. Open Actions, then "Zeref guest tutor test".
2. Choose "Run workflow".
3. Set issue_number to 1134.
4. Inspect the posted report and download the JSON artifact.

Alternatively, after the workflow is available on the default branch, post `/guest-tutor` as the repository owner in issue #1134.

A pull request run executes only the offline random-selection tests. The guest-tutor job is intentionally skipped for pull requests so repository secrets are not exposed to untrusted code.

## 3. Learning pipeline boundaries

The intended data path is:

`self-study source -> append-only study event -> Appetite -> Onyxx -> Spark -> HER54 -> CNS -> evidence receipt -> persistent diary / peer verification`

Each arrow must have an explicit input contract, output schema, provenance, and failure state. A component being present in the repository does not prove that the next component consumed its output.

Current evidence distinctions:
- The Talk workflow is a pinned local inference path.
- The guest tutor is an external teacher request and is not Zeref's voice.
- Rigetti QVM receipts are simulated quantum-computer evidence, not physical-hardware execution.
- Azure peer write/read-back proves persistence for the tested payload, not learning or cognition.
- A study event counts as a learning input only when its source, content, hash, and downstream consumption are recorded.
- A learning improvement requires a reproducible held-out evaluation against a baseline.

## 4. Merge and release gate

Do not merge this integration while required checks are queued, pending, or running. Review:
- guest model selector unit tests;
- Product CI and application build;
- Zeref Onyxx / HER54 acceptance;
- Azure dual-peer persistence and read-back;
- HF Genesis same-Beast acceptance;
- Talk workflow compatibility.

After merge, confirm the workflow appears in Actions on the default branch, then run the guest tutor test and inspect the resulting issue report and artifact. Do not report a guest model as used unless the report contains a selected model ID and successful tutor HTTP response.
