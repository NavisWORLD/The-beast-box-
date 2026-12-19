# Public corpus contract

The public corpus contains reviewed, redistributable knowledge units only.

Each future corpus record should include:
- `id`: stable content identifier
- `title`: concise title
- `content`: reviewed lesson or factual knowledge
- `source`: source URL or stable source identifier
- `license`: SPDX identifier or explicit license statement
- `provenance`: author/provider and retrieval date
- `review_status`: pending, approved, rejected, or superseded
- `sha256`: digest of canonical record content
- `created_at` and `updated_at`: UTC timestamps

No private conversations, raw user diary entries, credentials, or personally identifying information belong here.

Teacher-generated material is stored as a proposal until independently checked. Keep teacher attribution and model/provider metadata. The corpus should be useful without requiring Azure access, and a downloaded source archive should contain the same public corpus snapshot as the Git commit.

This directory intentionally starts with policy and schema guidance only. Runtime readers, sync commands, installer prompts, and promotion gates must be implemented and tested before claiming that public corpus ingestion is live.
