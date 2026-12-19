# BEAST public world memory

This directory is the portable, version-controlled public corpus layer. It is independent of the private/distributed Azure memory center.

## Memory planes

1. `memory/public-corpus/` is public, reviewable, exportable, and included in Git clones and source archives.
2. A user's local memory is private and remains on that user's machine unless they explicitly configure a remote backend.
3. Azure is an optional private/distributed backend configured by the operator. Each installation supplies its own endpoint, account, container, and credentials.
4. The public corpus is a seed and shared knowledge layer, not a mirror of private conversations or raw personal diaries.

## Safety rules

- Never commit secrets, connection strings, access tokens, private chat transcripts, personal identifiers, or unreviewed user data.
- Public corpus entries must have provenance, license, source URL or source identifier, review status, and content hash.
- Keep teacher outputs separate from Zeref's own responses. Teacher text is candidate instruction, not evidence that Zeref learned it.
- Do not promote a lesson into model training solely because a teacher generated it. Require source/license checks, factual review, held-out evaluation, and provenance.
- Use append-only records for experience/audit events. Do not overwrite historical records.
- A public corpus update must be a normal reviewed Git change. Do not allow a running model to silently push arbitrary generated content to the public branch.

## Portable installation

A future installer should support:
- `public_only`: use the corpus bundled in the repository or package.
- `local`: keep user memory in a local directory.
- `azure`: use the user's own Azure storage configuration.
- `hybrid`: combine the public read-only corpus with the user's private local or Azure memory.

The installer must ask the user to configure their own Azure credentials. No project owner's credentials or shared secrets are distributed in the package.

See [the backend configuration example](../memory-backends.example.toml) and [the corpus contract](public-corpus/README.md).
