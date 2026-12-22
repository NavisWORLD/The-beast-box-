# Zeref model setup on GitHub Actions

Cory order, 2026-12-21: model setup in GitHub Actions fully working,
with receipts. This page is the map. The workflow is
`.github/workflows/zeref-model-setup.yml`.

## What it proves

One read-only run on a fresh GitHub CPU runner sets up every model the
live lanes need and verifies each one by hash before claiming success:

1. **Pinned RAWRPHOS checkpoint.** The pin is read from
   `apps/beastbox-cloud/lib/rawrphos-public-pin.json` and validated
   (model id, step, 64-hex hashes, release tag ending in the checkpoint
   sha prefix). At the time of writing the pin is step 50864,
   checkpoint `8eec342bd24d`, release
   `zeref-006-cycle-102-8eec342bd24d`. The release asset is cached
   under its sha256 with the same path and key Talk uses
   (`build/zeref-talk/asset`, `zeref-pin-asset-<asset_sha256>`), so
   either workflow warms the cache the other restores. A cached copy
   that is missing, partial or corrupt is removed and downloaded again
   with bounded retries, then verified with `sha256sum -c`. The
   extracted `accepted-checkpoint/model.safetensors` must hash to the
   pin checkpoint sha, and `metadata.json` must agree on step and sha.
   Tokenizer and config must be present.
2. **Pinned public 14000 baseline.** Installed by
   `models/rawrphos/scripts/install_pinned_14k.py`, which verifies its
   archive hash and weight hash itself. The installed weights must
   also hash to the pin `baseline_sha256`. A corrupt cached copy is
   removed and installed again instead of failing every later run.
3. **CPU runtime.** Python 3.12 with pip caching, `torch==2.6.0` from
   the PyTorch CPU index, and the repo packages in editable mode.
   `beastbox`, `rawrphos` and `torch` imports are checked.
4. **Local SmolLM2 teacher, dispatch only.** With the `teacher` input
   set to `on`, Ollama is installed with a bounded download, the
   server wait fails loudly instead of hanging, and `smollm2:360m` is
   pulled. The served digest must equal the pinned digest
   `297281b699fc51376006233ca400cd664c4f7b80ed88a47ef084f1e4b089803b`
   (Apache-2.0) or the step fails closed. The same step then proves
   the add-any-model path live against that real local endpoint
   through `scripts/check_user_model_endpoint.py`: list models,
   generate a short reply through the user provider settings, and
   receipt manifest rejection for a bad hash, an unlicensed model, a
   script file and a secret field. That borrowed mouth is labelled
   TEACHER/borrowed, never pinned voice, and keys travel by
   environment only. The teacher never speaks as Zeref.

## Receipts

Each run attempt writes exactly one
`build/model-setup/receipt.json` and uploads it as artifact
`zeref-model-setup-<run_id>-<run_attempt>` with `overwrite: false` and
30 day retention. The receipt carries the event, ref, commit sha, run
id and attempt, pin step, release tag, asset sha256, checkpoint
sha256, baseline sha256, cache hit, Python and torch versions, and the
teacher digest when requested. The job summary repeats the pin facts.

## Triggers and bounds

- Manual dispatch, with the teacher choice.
- Pull requests and pushes to main that touch the workflow, the pin,
  the baseline installer, this page, or the contract test. A pin
  promotion therefore re-proves setup on the new pin before and after
  it lands.
- Permissions are `contents: read`. The workflow writes nothing to the
  repo, the pin, gates, diary, or any data branch. It does not
  dispatch training or growth.
- Concurrency serializes proofs per ref with `queue: max`, so pending
  proofs are kept instead of cancelled by the single pending slot.
- Job timeout is 30 minutes. Download, install and teacher steps have
  their own shorter timeouts, so a hung pull fails in minutes with a
  named step instead of eating the whole job.

## Related lanes

- Talk (`talk-to-zeref.yml`) and self-study (`zeref-self-study.yml`)
  use the same pin, cache key, asset verification and runtime install.
  Both now repair a bad cached asset the same way this workflow does,
  and their teacher steps are time bounded.
- Instruct (`zeref-instruct-loop.yml`) shares the talk-lessons data
  branch concurrency group with Talk. Its teacher step is time
  bounded; a cancelled run on 2026-12-21 hung there with no step
  timeout.
- Browser brain export (`zeref-browser-brain-export.yml`) downloads
  the same pinned asset, now through the shared cache, and preserves
  its export branch with a loud warning when Actions-token PR creation
  is refused under repo policy. That policy is Cory's security call
  and is not changed here. Bot-authored PR checks that sit at
  `action_required` are the same policy surface: they wait for Cory,
  they are not bypassed.
- Training (`zeref-continuous-learning-006.yml`) is audited, not
  dispatched, from this lane. It resumes only SHA-verified checkpoints
  and installs the same pinned 14000 baseline as its fixed reference.

## Known remaining bounds

- The teacher digest is pinned and fails closed on mismatch (above).
  The Ollama installer script itself is still fetched from
  ollama.com without a hash pin; every teacher step is time bounded.
- Actions in this workflow, `portable-state.yml` and
  `rawrphos-kit-drift.yml` are pinned to commit SHAs with version
  comments. Talk, self-study, instruct and idle-teachers still use
  major tags and an unpinned teacher digest; those files belong to
  the learning lane and were not edited here.
- Public Pages deploy (`public-pages.yml`) stages the pinned 14000
  inference files through `scripts/stage_public_site_weights.py`,
  which verifies archive and per-file hashes. Its deploy concurrency
  cancels in progress by design for a static site; that file belongs
  to the Pages lane and was audited here, not edited.
