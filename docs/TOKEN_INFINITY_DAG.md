# Token Infinity: shared recursive memory DAG

## Purpose

Token Infinity is an additive representation layer for durable, composable BEAST BOX data. It stores finite primitive byte payloads and immutable composition nodes in a content-addressed directed acyclic graph (DAG). Identical nodes are hash-consed and shared. Large repeated sequences can therefore be represented by a small number of references and expanded only when a bounded range is requested.

This is not a claim of infinite physical storage, zero-latency computation, or an infinite neural vocabulary. The graph can describe extremely long structured sequences compactly; actual bytes still require finite storage, bandwidth, and time when materialized.

## Core model

- Leaf node: an immutable byte payload with a domain-separated SHA-256 structural identifier.
- Concat node: two earlier node references, the exact combined byte length, and a structural identifier derived from child identifiers and lengths.
- Structural node ID: a domain-separated SHA-256 of a leaf payload or exact child references. This verifies a particular DAG representation and is intentionally fold-shape dependent.
- Canonical content identity: SHA-256 of the fully expanded byte sequence. `content_sha256` computes this independently of fold shape, but must read every represented byte and therefore enforces an explicit byte quota.
- Metadata envelope: optional application metadata alongside roots. Metadata does not change node identity. A stable cross-container life identity should be a versioned manifest over canonical event/content digests and lineage, not merely a representation-specific root ID.
- Hash-consing: equal leaf payloads and equal child pairs map to the same node.
- Lazy reads: range reads descend only into intersecting branches and enforce a caller-supplied output-byte quota.

A repeated single-byte sequence of length 2^60 can be built using one leaf and 60 shared doubling nodes: 61 nodes total. This is a structural representation result, not a benchmark claim about physical memory or inference speed.

## API

```python
from beastbox.token_infinity import TokenInfinityStore

store = TokenInfinityStore()
atom = store.add_bytes(b"Z")
root = store.repeat(atom, 2**60)

assert store.length(root) == 2**60
assert store.byte_at(root, 10**17) == ord("Z")
assert store.read_range(root, 0, 16) == b"Z" * 16
assert store.verify()
```

Persist a selected set of roots with `export_json`, then restore with `TokenInfinityStore.from_json`. Import requires child nodes to precede their parents, rejecting forward references and cycles. The importer recomputes identifiers and lengths rather than trusting serialized values.

## Connecting BEAST layers safely

A root may represent a serialized diary segment, event batch, checkpoint manifest, sensor window, model artifact manifest, or another finite byte payload. Application metadata can label the root with a layer name, schema version, step, or source receipt. Cross-layer relationships should be explicit root references in a higher-level manifest, not implicit assumptions about byte adjacency.

The initial implementation is deliberately isolated. It does not replace the existing memory database, diary hash chain, 4,096-entry RAWRPHOS tokenizer, embedding table, model weights, pinned checkpoint, canonical identity, or live chat/model loader. Dynamic DAG node identifiers are storage references, never neural token IDs. Before inference, an adapter must read a bounded byte range, decode it under a declared schema, and pass ordinary text through the existing tokenizer.

HER54/Spark vectors may be attached as separately versioned metadata or referenced payloads. They are contextual state, not a substitute for the original records and not proof that a compressed representation preserves semantics. Hebbian promotion/folding policy is a future layer that needs its own tests and evidence.

## Safety and complexity

- Output is bounded by `max_output_bytes` on every range read.
- Node count and composition depth are bounded at construction/import.
- Composition references must point to already-existing nodes.
- Structural identifiers are recomputed on import and by `verify`.
- Python integers preserve exact lengths without fixed-width overflow.
- `byte_at` follows one path through the DAG; its cost is proportional to path depth.
- `read_range` visits only intersecting branches plus the emitted bytes, subject to the stored tree shape.
- `balanced_root` constructs a balanced composition over supplied roots, giving logarithmic depth at O(number of parts) construction cost.
- `concat` creates one internal node in O(1) new-node work, but repeated one-sided appends can create a skewed tree. Constant new-node append and guaranteed logarithmic access are not simultaneously promised for arbitrary append histories; rebalance or use a balanced persistent sequence structure.
- Repeated doubling is logarithmic in the repeat count. Arbitrary or incompressible content still requires storage proportional to its actual payload.
- The binary-tree counting bound applies to worst-case leaf depth: some leaf must be at depth at least ceil(log2(L)); a balanced tree reaches that order for all leaves. It does not imply every tree or every access has logarithmic depth.

Structural hashes are shape-dependent. Canonical SHA-256 content identity is shape-independent but costs O(L) time and reads all L bytes. This is deliberate: a cryptographic digest of arbitrary expanded content cannot be inferred from the current child-structure hashes alone. The 2^60 structural demonstration therefore does not imply a constant-time cryptographic content digest for 2^60 bytes.

The current JSON exporter is a portable interchange format, not a database engine. Production persistence needs transactional writes, crash recovery, quotas, schema migration, garbage collection, and backup/restore tests before it can be the canonical memory backend.

## Validation scope

The tests cover the 2^60 / 61-node construction, random access at large indexes, exact range reconstruction, hash-consing, shape-independent content hashing for bounded sequences, balanced construction, round-trip serialization, tampering/forward-reference rejection, and node/depth/output quotas. They do not establish the performance figures in the separate Token Infinity proposal. Those measurements require the original prototype and reproducible benchmark methodology.
