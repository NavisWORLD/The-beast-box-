# Endsupdate status

`Endsupdate/` is a vendored snapshot copy of the repository tree inside the
repository. It is not a second source of truth.

- Canonical code lives at the repository root (`beastbox/`, `world/`,
  `scripts/`, `apps/`, `docs/`). Fixes land there first.
- `Endsupdate/` copies drift by design: root fixes do not automatically
  appear inside the snapshot, and snapshot files must not be edited as if
  they were canonical.
- Nothing is removed by this note. The snapshot stays for provenance until
  Cory decides its fate; this doc only records which tree wins when the
  two disagree. Root wins.
- When a fix must also exist inside the snapshot for a snapshot-local
  workflow, say so in the PR and mirror it deliberately, file by file,
  instead of assuming the trees match.
