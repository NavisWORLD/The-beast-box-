# Runner freshness: independent publisher (v2)

The existing source-box forever runner still owns N and t. The observer never
launches a runner, writes its state, touches Azure, or creates a new identity.

The source-box operator must first confirm the existing state and lease, then
roll the existing runner forward using its existing supervisor, not start a
second process. Legacy t/N checkpoints can resume unchanged; only the next
atomic v2 checkpoint has the embedded UTC checkpoint clock and digest needed
for a new independent receipt. A legacy file's mtime is not freshness proof.

Configure the existing isolated worktree for the public data branch
`zeref-runner-heartbeat`, path `zeref/runner-step.json`. Do not bootstrap the
branch with simulated or synthetic state. Start only one read-only observer
via the existing source supervisor:
`python -m scripts.zeref_runner_observer --publish-worktree /path/to/isolated/worktree --watch`.
The state path is the existing ZEREF_SPARK_LIVE_STATE (or existing default).
The 120s period plus 90s bounded publish work leaves 270s for transport,
consumer polling and scheduling. This is a budget, not observed uptime.
The serialized watcher refuses a second observer; the source runner's own
lease remains independent. Publication must be confirmed against the official
remote ref. A stalled state produces no new receipt. A corrupt or regressing
state is an integrity error, not permission to restart the runner.

HER54 measurements remain independent; the watchdog reads the authenticated
immutable Git source and the independent receipt, not a raw CDN clock alone.
The independent step is pin-independent: consumers must still verify their
own served pin and never renew foreign round slots. The 480s cutoff remains
unchanged. Old v1 independent documents are not timestamp attestations by themselves. During a live transition, two consecutive verified Git commits with strictly advancing t, distinct state hashes and monotone observation times permit a conservative lower-bound clock at the previous observer time. The resulting schema is zeref-runner-checkpoint-observed/v1, not a v2 checkpoint. Repeated or regressing t, missing parent, or wrong bytes fail closed. This keeps the active observer usable without trusting mtime alone.
