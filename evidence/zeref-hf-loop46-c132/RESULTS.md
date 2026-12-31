# Published Hugging Face loop in the current native house: shadow integration

Research and architecture: Cory Shane Davis, Cosmic Synapse Theory.

Source: https://huggingface.co/spaces/phera-ra/zeref-loop-chat/tree/3347ba877d70f90deb4921e9f8858462ba6eb79f/weights
All four chunks matched their immutable SHA-256 digests; 2,498,450 bytes, aggregate SHA-256 09736aaa6daeb5f4d775dc888f6ace70b356935860ac08a473da3dfbeb76cd35, 27 tensors. The old loop has FFN width 414. C132 has FFN width 1531 but identical 256 hidden width, 4 attention heads, 54 state and 62 input condition dimensions. Retain the compact loop without padding or reinitializing it. The existing native loop46 remains intact. The historical HF loop is a separate explicit shadow option, not a production checkpoint or replacement architecture.

## Derivation and receipts

For each k: x = h_prev + A h0 + e_k; the original shared Block produces h_k, s_k, Omega_k. lambda_k = sigmoid(w [RMSNorm(h_k), s_k, Omega_k, cond62] + b). p_k = lambda_k product_{j<k}(1-lambda_j), with remaining mass at K. Soft outputs mix the pass states and project the hidden residual h0 + Wo sum_k p_k(h_k-h0). Fixed and hard use the selected pass. The original HF published implementation and native block source were compared (RMSNorm through Block text identical); on a synthetic 8-position input, none/fixed/soft/hard modes all had max hidden/state difference exactly 0. Native C132 bypass logits equal exactly, enabled maximum change 2.874570846557617 on one probe, frozen base 49,994,832 parameters, loop 622,679, combined shadow 50,617,511. Four tests passed including actual sidecar decode, zero output equivalence, normalized probabilities, forced global early stop, corruption rejection. No native checkpoint writes.

The actual C132, full-prefix shadow panel (seed 73603) produced 32 verbatim replies, 8 per mode. Target-label hits none 0/8, fixed2 0/8, hard 0/8, soft 0/8. Hard all 84 forward calls executed 4 global passes in this panel. This is not an improved language/recall or adaptive compute result. Native base parameter hash restored exactly, journal head e8543e9a86392a9fb6c2dfefd594dd05e832a60e7595aa9c401e970b91903d10.

Single shared-pass ONNX kernel: 2,532,300 bytes, SHA-256 370b512559f9b84f25e74a3b5009281568bf16c76bdc70bb77814bebeda2481e. Actual ONNX Runtime CPU parity 12/12 cases (zero/nonzero past, multiple batch/query lengths and pass IDs); maximum absolute error 8.940696716308594e-07. This graph is not a complete mouth. It exposes explicit layer boundary, state, lambda, residual and KV/state cache; browser controller, same-pass cache/carry, integrated native ONNX and guest/owner device parity are still required. No live routing.
