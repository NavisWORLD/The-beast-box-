# CST Token Infinity applied to actual C131 model weights

Research and architecture: Cory Shane Davis, Cosmic Synapse Theory. Shadow only; no change to checkpoint, public pin, model parameters, native output, or device preflight. All five public model chunks verified from manifest pin 60144 (checkpoint 78b074e5281512264f0e82ae85925f7dd7ee0b17a8e8d265b46126d190fee554).

Existing beastbox/token_infinity.py contributes the immutable hash-consed binary DAG, structural IDs, balancing, and bounded exact reads. A compact binary interchange envelope stores each unique leaf and concat once. Every restore reconstructs node IDs, rejects forward references/tampering/oversized outputs, verifies canonical expanded SHA and tests 32 random ranges. The optional conventional DEFLATE leaf codec is a separate storage operation; it is not attributed to CST. Actual serialized files (not estimates):

| Graph | Raw bytes | DAG only | DAG + DEFLATE per leaf |
| --- | ---: | ---: | ---: |
| Original FP32 | 206285266 | 206313979 | 189666825 |
| Earlier FP16 storage / FP32 compute candidate | 105876450 | 105891147 | 92265375 |

Exact reconstruction for both graphs, both arms, 32/32 ranges each and maximum output range 1048576 bytes. Whole graph SHA exact. All fixed 1 MiB leaves were unique: this dense checkpoint does not compress by duplicate-block folding alone. Separate 4 KiB/64 KiB/1 MiB fixed and tensor-aligned probes are recorded, including the failure to find meaningful redundancy (only 48 repeated bytes at tensor boundaries). Their hypothetical binary size accounting is *not* an actual archive. Standard per-leaf compression saves storage, while the existing approximate FP16 graph conversion is responsible for much of the total reduction. 92.3 MB is a transport archive, not resident model bytes. It expands to the byte-identical 105.9 MB compact graph (the previously measured CPU/WASM 9/9 model); exact FP32 remains separately available. Hosted shadow workflow now runs actual browser parity on the reconstructed graphs, not the packed bytes. Existing loader still requires the whole ONNX runtime session; true per-layer weight residency, physical Safari memory, and device deployment remain unproven. No lowering of safety budgets.
