# Recursive token composition (research layer)

## Purpose

The pinned RAWRPHØS tokenizer remains the fixed 4,096-entry byte-level BPE used
by the existing checkpoint. This module adds a separate, lossless symbolic
composition layer for storage, memory transport, and long structured records.

It does not resize embeddings, alter the tokenizer hash, increase the model's
native context window, or make a fixed model understand new concepts by itself.

## Representation

Let the byte alphabet be (B = \{0,\ldots,255\}\). A composition rule creates
a new symbol from two earlier symbols:

\[
z_{256+k} = (z_i,z_j), \qquad i,j < 256+k
\]

A stream is a finite sequence of base or composed symbols. Since each rule only
references earlier symbols, the rule set is a directed acyclic graph. Decoding
expands the graph back to the original bytes in order.

The number of possible compositions is unbounded as a mathematical family:
for any finite depth, further compositions can be defined. Each actual packet
is finite, and this implementation enforces rule-count and output-size limits.

## Why this is not an infinite neural vocabulary

Dynamic composition IDs are not embedding rows. They must be decompressed before
being passed to the existing RAWRPHØS tokenizer. This allows compact, reusable
representations without changing the pinned vocabulary or model weights.
It can reduce repeated-symbol counts on compressible inputs, but the JSON packet
overhead may outweigh savings for short or random data.

## Safety and integrity

- Exact byte-for-byte reconstruction, with strict UTF-8 decoding for text.
- Deterministic pair selection and rule construction.
- SHA-256 verification after reconstruction.
- Backward-only rule references prevent cycles.
- Bounded rule count and decompressed output size limit expansion attacks.
- No model checkpoint, tokenizer file, production identity, or pinned weights are modified.

## Scope

This is a research codec, not yet wired into live chat, the browser model loader,
training, or persistent memory. Integration requires separate benchmarks and
proof that the transport layer preserves existing tokenization and checkpoint
lineage. The term "token infinity" describes the unbounded family of possible
compositions, not infinite storage, compute, context, or learned parameters.

## Relationship to the Cosmic Synapse recurrence

The bounded recurrence

\[
N_{t+1}=\sin(pN_t)
\]

can be used as a bounded latent-state or gating dynamic in the wider CST/HER54 system. It is not, by itself, a lossless codec: many different inputs can map to the same bounded state, so the original byte sequence cannot generally be recovered from (N_t). The recursive grammar carries the exact reversible information; a bounded CST state may help select, route, or prioritize compositions around it. This keeps mathematical state dynamics separate from the exact decompression contract.
